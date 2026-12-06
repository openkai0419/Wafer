import math
import random
from itertools import pairwise

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._bento_frames import BAND_UNITS, FRAME_SIDES, MAX_BAND_UNITS, band_patterns
from ._geometry import orient

UNITS_PER_BASE = 3
MIN_SHARE = 0.2
FIT_JITTER = 0.08
SPLIT_TOLERANCE = 1.3
IMAGES_PER_FRAME = 3


def clean_aspect(aspect):
    return aspect if aspect and math.isfinite(aspect) and aspect > 0 else 1.0


def shares(weights):
    total = sum(weights)
    fractions = [w / total for w in weights]
    while min(fractions) < MIN_SHARE - 1e-9:
        small = [f < MIN_SHARE for f in fractions]
        rest = 1 - MIN_SHARE * sum(small)
        free = sum(f for f, s in zip(fractions, small) if not s)
        fractions = [MIN_SHARE if s else f * rest / free for f, s in zip(fractions, small)]
    return fractions


def cut(region, weights, across):
    left, top, right, bottom = region
    low, high = (left, right) if across else (top, bottom)
    edges, done = [low], 0.0
    for fraction in shares(weights)[:-1]:
        done += fraction
        edges.append(low + (high - low) * done)
    edges.append(high)
    if across:
        return [(a, top, b, bottom) for a, b in pairwise(edges)]
    return [(left, a, right, b) for a, b in pairwise(edges)]


def width(region):
    return region[2] - region[0]


def height(region):
    return region[3] - region[1]


def side_by_side(*aspects):
    return sum(aspects)


def stacked(*aspects):
    return 1 / sum(1 / a for a in aspects)


def ideal_aspects(aspects):
    if len(aspects) == 1:
        return (aspects[0],)
    if len(aspects) == 2:
        return (side_by_side(*aspects), stacked(*aspects))
    a, b, c = aspects
    return (
        side_by_side(a, b, c),
        stacked(a, b, c),
        side_by_side(a, stacked(b, c)),
        side_by_side(stacked(a, b), c),
        stacked(a, side_by_side(b, c)),
        stacked(side_by_side(a, b), c),
    )


def arrange(region, shape, aspects):
    if len(aspects) == 1:
        return [region]
    inverse = [1 / a for a in aspects]
    if shape == 0:
        return cut(region, aspects, True)
    if shape == 1:
        return cut(region, inverse, False)
    a, b, c = aspects
    if shape == 2:
        left, right = cut(region, (a, stacked(b, c)), True)
        return [left, *cut(right, inverse[1:], False)]
    if shape == 3:
        left, right = cut(region, (stacked(a, b), c), True)
        return [*cut(left, inverse[:2], False), right]
    if shape == 4:
        top, bottom = cut(region, (1 / a, 1 / side_by_side(b, c)), False)
        return [top, *cut(bottom, (b, c), True)]
    top, bottom = cut(region, (1 / side_by_side(a, b), 1 / c), False)
    return [*cut(top, (a, b), True), bottom]


class BentoCalculator(BaseLayoutCalculator):
    @profiler.profile
    def run(self):
        hz = self.orientation < 2
        reverse = self.orientation % 2 == 1
        n = len(self.aspect_ratios)
        if n == 0:
            self._emit([], 0, hz)
            return
        container = self.container_width if hz else self.container_height
        if container is None:
            raise ValueError("Bento layout requires container dimension")

        spacing = self.spacing
        aspects = [clean_aspect(a) if hz else 1 / clean_aspect(a) for a in self.aspect_ratios]
        span = container + spacing
        natural_units = span * UNITS_PER_BASE / (self.base_size + spacing)
        units = max(FRAME_SIDES.start, min(MAX_BAND_UNITS, round(natural_units)))
        pitch = span / units
        stretch = max(1.0, natural_units / units)
        patterns, _ = band_patterns(units)
        min_side = FRAME_SIDES.start * pitch / stretch

        def log_shape(region):
            return math.log(max(1.0, width(region) - spacing) / max(1.0, height(region) - spacing))

        def misfit(region, start):
            target = log_shape(region)
            return min(abs(math.log(ideal) - target) for ideal in ideal_aspects(aspects[start : start + IMAGES_PER_FRAME]))

        def place(region, start, rng, out):
            window = aspects[start : start + IMAGES_PER_FRAME]
            target = log_shape(region)
            ideals = ideal_aspects(window)
            shape = min(range(len(ideals)), key=lambda k: abs(math.log(ideals[k]) - target) + rng.uniform(0, FIT_JITTER))
            out.extend(arrange(region, shape, window))
            return start + len(window)

        def fill(region, start, rng, out, goal):
            if start >= n:
                return start
            area = width(region) * height(region)
            across = width(region) * rng.uniform(0.8, 1.25) > height(region)

            def room(option):
                return (width(region) if option else height(region)) / min_side

            if area <= goal * SPLIT_TOLERANCE or room(across) < 2:
                return place(region, start, rng, out)
            parts = 3 if rng.random() < 0.5 and room(across) >= 3 else 2
            weights = [rng.uniform(0.8, 1.25) for _ in range(parts)]
            if min(shares(weights)) * room(across) < 1:
                weights = [1.0] * parts
            if area / parts <= goal * SPLIT_TOLERANCE and n - start >= IMAGES_PER_FRAME * parts:
                smallest = min(shares(weights))
                across = min(
                    (option for option in (across, not across) if smallest * room(option) >= 1),
                    key=lambda option: sum(misfit(part, start + IMAGES_PER_FRAME * i) for i, part in enumerate(cut(region, weights, option))),
                )
            for part in cut(region, weights, across):
                start = fill(part, start, rng, out, goal)
            return start

        regions = []
        index = 0
        band = 0
        band_pitch = BAND_UNITS * pitch
        while index < n:
            if self._cancelled:
                return
            rng = random.Random(f"{units}:{band}")
            pattern = patterns[rng.randrange(len(patterns))]
            flip_x, flip_y = rng.random() < 0.5, rng.random() < 0.5
            frames = sorted((BAND_UNITS - f.row - f.height if flip_y else f.row, units - f.col - f.width if flip_x else f.col, f.width, f.height) for f in pattern)
            for row, col, cols, rows in frames:
                top = band * BAND_UNITS + row
                frame = (col * pitch, top * pitch, (col + cols) * pitch, (top + rows) * pitch)
                index = fill(frame, index, rng, regions, cols * rows * pitch**2 / stretch**2)
                if index >= n:
                    break
            band += 1

        cells = []
        for left, top, right, bottom in regions:
            sec, prim = round(left), round(top)
            cells.append((sec, prim, max(1, round(right) - spacing - sec), max(1, round(bottom) - spacing - prim)))

        total_primary = round(band * band_pitch - spacing)
        if total_primary > SCROLLBAR_INT_MAX:
            total_primary = SCROLLBAR_INT_MAX
            AppLogger.debug(f"[BentoLayout] clamped total_primary to {SCROLLBAR_INT_MAX}")
        self._emit(orient(cells, hz, reverse, container, total_primary), total_primary, hz)


class BentoLayout(BaseLayoutPlugin):
    NAME = "bento"
    DISPLAY_NAME = "Bento"
    DEFAULT_ENABLED = True

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return BentoCalculator(aspect_ratios, base_size, spacing, container_width, container_height, orientation)
