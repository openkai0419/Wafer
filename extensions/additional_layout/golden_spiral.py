import math

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._geometry import edges, orient

PHI = (1 + 5**0.5) / 2
PAGE_SIZE_RATIO = 5.0
MIN_CELL_RATIO = 0.4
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
        side = min(w, h)
        rest = max(w, h) - side - spacing
        if rest <= 0 or min(rest, side) < min_cell:
            break
        index = next_cut(step, w >= h)
        cut = CUT_SIDES[index]
        if cut == "left":
            cells.append((x, y, side, h))
            x, w = x + side + spacing, rest
        elif cut == "right":
            cells.append((x + w - side, y, side, h))
            w = rest
        elif cut == "top":
            cells.append((x, y, w, side))
            y, h = y + side + spacing, rest
        else:
            cells.append((x, y + h - side, w, side))
            h = rest
        step = index + 1
    cells.append((x, y, w, h))
    return cells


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
        if container is None:
            raise ValueError("Golden Spiral layout requires container dimension")

        spacing = self.spacing
        pages_per_row = max(1, round((container + spacing) / (self.base_size * PAGE_SIZE_RATIO + spacing)))
        page_edges = edges(pages_per_row, container, spacing)
        page_height = max(1, round(max(1.0, (container + spacing) / pages_per_row - spacing) / PHI))
        row_pitch = page_height + spacing
        min_cell = self.base_size * MIN_CELL_RATIO
        templates = {}

        def template(page_width, limit, mirrored):
            key = (page_width, limit, mirrored)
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
            column = page % pages_per_row
            sec_start = page_edges[column]
            page_width = max(1, page_edges[column + 1] - sec_start - spacing)
            prim_start = (page // pages_per_row) * row_pitch
            mirrored = MIRROR_ALTERNATE_PAGES and page % 2 == 1
            page_cells = template(page_width, math.inf, mirrored)
            if n - index < len(page_cells):
                page_cells = template(page_width, n - index, mirrored)
            cells.extend((sec_start + x, prim_start + y, w, h) for x, y, w, h in page_cells)
            index += len(page_cells)
            page += 1

        rows = -(-page // pages_per_row)
        total_primary = rows * row_pitch - spacing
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
