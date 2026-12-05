import math

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._geometry import orient

PHI = (1 + 5**0.5) / 2
MIN_CELL_RATIO = 0.7
MAX_PAGE_ASPECT = PHI**2
MIRROR_ALTERNATE_PAGES = True
CUT_SIDES = ("left", "top", "right", "bottom")


def next_cut(step, landscape):
    for offset in range(len(CUT_SIDES)):
        index = (step + offset) % len(CUT_SIDES)
        if (CUT_SIDES[index] in ("left", "right")) == landscape:
            return index
    raise ValueError("CUT_SIDES needs one horizontal and one vertical side")


def spiral_cells(width, height, spacing, min_cell, limit):
    cells = []
    x, y, w, h = 0.0, 0.0, float(width), float(height)
    step = 0
    while len(cells) < limit - 1:
        long_side, short_side = max(w, h), min(w, h)
        piece = (long_side - spacing) / PHI
        rest = long_side - spacing - piece
        if min(rest, short_side) < min_cell or rest <= 0:
            break
        index = next_cut(step, w >= h)
        cut = CUT_SIDES[index]
        if cut == "left":
            cells.append((x, y, piece, h))
            x, w = x + piece + spacing, rest
        elif cut == "right":
            cells.append((x + rest + spacing, y, piece, h))
            w = rest
        elif cut == "top":
            cells.append((x, y, w, piece))
            y, h = y + piece + spacing, rest
        else:
            cells.append((x, y + rest + spacing, w, piece))
            h = rest
        step = index + 1
    cells.append((x, y, w, h))
    return cells


def page_length(across, viewport, base):
    length = across / PHI
    if viewport:
        length = max(across / MAX_PAGE_ASPECT, min(viewport, length))
    return max(1, round(max(base, length)))


def to_pixels(cells):
    pixels = []
    for x, y, w, h in cells:
        left, top = round(x), round(y)
        pixels.append((left, top, max(1, round(x + w) - left), max(1, round(y + h) - top)))
    return pixels


class GoldenSpiralCalculator(BaseLayoutCalculator):
    @profiler.profile
    def run(self):
        hz = self.orientation < 2
        reverse = self.orientation % 2 == 1
        n = len(self.aspect_ratios)
        if n == 0:
            self._emit([], 0, hz)
            return

        container = self.container_width if hz else self.container_height
        viewport = self.container_height if hz else self.container_width
        if container is None:
            raise ValueError("Golden Spiral layout requires container dimension")

        spacing = self.spacing
        page_width = max(1, container)
        page_height = page_length(page_width, viewport, self.base_size)
        page_pitch = page_height + spacing
        min_cell = self.base_size * MIN_CELL_RATIO
        templates = {}

        def template(limit, mirrored):
            key = (limit, mirrored)
            if key not in templates:
                cells = to_pixels(spiral_cells(page_width, page_height, spacing, min_cell, limit))
                if mirrored:
                    cells = [(page_width - x - w, y, w, h) for x, y, w, h in cells]
                templates[key] = cells
            return templates[key]

        cells = []
        index = 0
        page = 0
        while index < n:
            if self._cancelled:
                return
            mirrored = MIRROR_ALTERNATE_PAGES and page % 2 == 1
            page_cells = template(math.inf, mirrored)
            if n - index < len(page_cells):
                page_cells = template(n - index, mirrored)
            prim_start = page * page_pitch
            cells.extend((x, prim_start + y, w, h) for x, y, w, h in page_cells)
            index += len(page_cells)
            page += 1

        total_primary = page * page_pitch - spacing
        if total_primary > SCROLLBAR_INT_MAX:
            total_primary = SCROLLBAR_INT_MAX
            AppLogger.debug(f"[GoldenSpiralLayout] clamped total_primary to {SCROLLBAR_INT_MAX}")
        self._emit(orient(cells, hz, reverse, container, total_primary), total_primary, hz)


class GoldenSpiralLayout(BaseLayoutPlugin):
    NAME = "goldenSpiral"
    DISPLAY_NAME = "Golden Spiral"
    PRIORITY = 82
    DEFAULT_ENABLED = True

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return GoldenSpiralCalculator(aspect_ratios, base_size, spacing, container_width, container_height, orientation)
