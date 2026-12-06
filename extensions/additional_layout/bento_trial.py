import math
import random

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._bento_frames import BAND_UNITS, FRAME_SIDES, MAX_BAND_UNITS, band_patterns
from ._geometry import orient

UNITS_PER_BASE = 3
MIN_SHARE = 0.2
THREE_BONUS = 0.05
FIT_JITTER = 0.08
SPLIT_TOLERANCE = 1.3


def clean_aspect(aspect):
    return aspect if aspect and math.isfinite(aspect) and aspect > 0 else 1.0


def shares(weights):
    total = sum(weights)
    fractions = [w / total for w in weights]
    if min(fractions) >= MIN_SHARE:
        return fractions
    while min(fractions) < MIN_SHARE - 1e-9:
        small = [f < MIN_SHARE for f in fractions]
        rest = 1 - MIN_SHARE * sum(small)
        free = sum(f for f, s in zip(fractions, small) if not s)
        fractions = [MIN_SHARE if s else f * rest / free for f, s in zip(fractions, small)]
    return fractions


def cut(region, weights, across):
    x, y, w, h = region
    parts, start = [], 0.0
    for fraction in shares(weights):
        if across:
            parts.append((x + w * start, y, w * fraction, h))
        else:
            parts.append((x, y + h * start, w, h * fraction))
        start += fraction
    return parts


def row(aspects):
    return sum(aspects)


def column(aspects):
    return 1 / sum(1 / a for a in aspects)


def arrangements(region, aspects):
    if len(aspects) == 1:
        return [[region]]
    inverse = [1 / a for a in aspects]
    found = [cut(region, aspects, True), cut(region, inverse, False)]
    if len(aspects) == 3:
        a, b, c = aspects
        left, right = cut(region, [a, column([b, c])], True)
        found.append([left, *cut(right, [1 / b, 1 / c], False)])
        left, right = cut(region, [column([a, b]), c], True)
        found.append([*cut(left, [1 / a, 1 / b], False), right])
        top, bottom = cut(region, [1 / a, 1 / row([b, c])], False)
        found.append([top, *cut(bottom, [b, c], True)])
        top, bottom = cut(region, [1 / row([a, b]), 1 / c], False)
        found.append([*cut(top, [a, b], True), bottom])
    return found


class BentoTrialCalculator(BaseLayoutCalculator):
    COUNTS = (2, 3)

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
        base = self.base_size
        aspects = [clean_aspect(a) if hz else 1 / clean_aspect(a) for a in self.aspect_ratios]
        span = container + spacing
        natural_units = span * UNITS_PER_BASE / (base + spacing)
        units = max(FRAME_SIDES.start, min(MAX_BAND_UNITS, round(natural_units)))
        pitch = span / units
        stretch = max(1.0, natural_units / units)
        patterns, _ = band_patterns(units)

        def crop(aspect, region):
            return abs(math.log(aspect * max(1.0, region[3] - spacing) / max(1.0, region[2] - spacing)))

        def mean_crop(window, slots):
            return sum(crop(a, s) for a, s in zip(window, slots)) / len(slots)

        def fill(region, start, rng, out, goal):
            if start >= n:
                return start
            if region[2] * region[3] > goal * SPLIT_TOLERANCE:
                parts = 3 if rng.random() < 0.5 else 2
                weights = [rng.uniform(0.8, 1.25) for _ in range(parts)]
                longer = region[2] * rng.uniform(0.8, 1.25) > region[3]
                if region[2] * region[3] / parts > goal * SPLIT_TOLERANCE:
                    for part in cut(region, weights, longer):
                        start = fill(part, start, rng, out, goal)
                    return start
                state = rng.getstate()
                best = None
                for across in (longer, not longer):
                    rng.setstate(state)
                    slots = []
                    end = start
                    for part in cut(region, weights, across):
                        end = fill(part, end, rng, slots, goal)
                    score = mean_crop(aspects[start:end], slots) if slots else 0.0
                    if best is None or score < best[0]:
                        best = score, slots, end, rng.getstate()
                _, slots, end, after = best
                rng.setstate(after)
                out.extend(slots)
                return end
            best = None
            for count in sorted({min(c, n - start) for c in self.COUNTS}):
                window = aspects[start : start + count]
                for slots in arrangements(region, window):
                    score = mean_crop(window, slots)
                    score += rng.uniform(0, FIT_JITTER) - (THREE_BONUS if count == 3 else 0)
                    if best is None or score < best[0]:
                        best = score, slots
            out.extend(best[1])
            return start + len(best[1])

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
            frames = []
            for f in pattern:
                col = units - f.col - f.width if flip_x else f.col
                row_ = BAND_UNITS - f.row - f.height if flip_y else f.row
                frames.append((row_, col, f.width, f.height))
            for row_, col, width, height in sorted(frames):
                frame = (col * pitch, band * band_pitch + row_ * pitch, width * pitch, height * pitch)
                index = fill(frame, index, rng, regions, frame[2] * frame[3] / stretch**2)
                if index >= n:
                    break
            band += 1

        cells = []
        for x, y, w, h in regions:
            sec, prim = round(x), round(y)
            sec_size = max(1, round(x + w) - spacing - sec)
            prim_size = max(1, round(y + h) - spacing - prim)
            cells.append((sec, prim, sec_size, prim_size))

        total_primary = round(band * band_pitch - spacing)
        if total_primary > SCROLLBAR_INT_MAX:
            total_primary = SCROLLBAR_INT_MAX
            AppLogger.debug(f"[BentoTrialLayout] clamped total_primary to {SCROLLBAR_INT_MAX}")
        self._emit(orient(cells, hz, reverse, container, total_primary), total_primary, hz)


class BentoTrialOneToThreeCalculator(BentoTrialCalculator):
    COUNTS = (1, 2, 3)


class BentoTrialLayout(BaseLayoutPlugin):
    NAME = "bentoTrial23"
    DISPLAY_NAME = "Bento trial (2-3)"
    DEFAULT_ENABLED = True
    CALCULATOR = BentoTrialCalculator

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return cls.CALCULATOR(aspect_ratios, base_size, spacing, container_width, container_height, orientation)


class BentoTrialOneToThreeLayout(BentoTrialLayout):
    NAME = "bentoTrial13"
    DISPLAY_NAME = "Bento trial (1-3)"
    CALCULATOR = BentoTrialOneToThreeCalculator
