import math
import random
from collections import namedtuple
from functools import cache
from operator import sub

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._geometry import edges, orient

Tile = namedtuple("Tile", "width height")
Slot = namedtuple("Slot", "col row width height")

TILES = (Tile(2, 2), Tile(3, 2), Tile(2, 3), Tile(3, 3))
BAND_ROWS = 12
MIN_COLUMNS = 2
REGION_WIDTHS = (2, 3, 4, 5)
CANDIDATES = 8


@cache
def tilings(width, rows, tiles):
    found = []
    full = (1 << (width * rows)) - 1
    shapes = []
    for tile in tiles:
        bits = 0
        for dr in range(tile.height):
            for dc in range(tile.width):
                bits |= 1 << (dr * width + dc)
        shapes.append((tile, bits))

    def place(mask, slots):
        if mask == full:
            found.append(tuple(sorted(slots, key=lambda s: (s.row, s.col))))
            return
        cell = (~mask & (mask + 1)).bit_length() - 1
        row, col = divmod(cell, width)
        for tile, bits in shapes:
            if col + tile.width > width or row + tile.height > rows:
                continue
            placed = bits << cell
            if mask & placed:
                continue
            slots.append(Slot(col, row, tile.width, tile.height))
            place(mask | placed, slots)
            slots.pop()

    place(0, [])
    return tuple(found)


def region_tilings(width):
    found = tilings(width, BAND_ROWS, TILES)
    return found or ((Slot(0, 0, width, BAND_ROWS),),)


def mean_tile_side():
    total = 0.0
    count = 0
    for width in REGION_WIDTHS:
        for tiling in region_tilings(width):
            total += sum(math.sqrt(slot.width * slot.height) for slot in tiling)
            count += len(tiling)
    return total / count


def width_options(remaining):
    smallest = min(REGION_WIDTHS)
    return [w for w in REGION_WIDTHS if w == remaining or remaining - w >= smallest] or [remaining]


class BentoCalculator(BaseLayoutCalculator):
    @profiler.profile
    def run(self):
        hz = self.orientation < 2
        reverse = self.orientation % 2 == 1
        aspects = self.aspect_ratios
        n = len(aspects)
        if n == 0:
            self._emit([], 0, hz)
            return

        container = self.container_width if hz else self.container_height
        if container is None:
            raise ValueError("Bento layout requires container dimension")

        spacing = self.spacing
        cell_target = (self.base_size + spacing) / mean_tile_side() - spacing
        cols = max(MIN_COLUMNS, round((container + spacing) / (cell_target + spacing)))
        sec_edges = edges(cols, container, spacing)
        cell = max(1.0, (container + spacing) / cols - spacing)
        row_pitch = cell + spacing
        band_pitch = BAND_ROWS * row_pitch

        log_ar = [math.log(a) if a and math.isfinite(a) and a > 0 else 0.0 for a in aspects]
        library = {}

        def slot_log(slot):
            sec = slot.width * cell + (slot.width - 1) * spacing
            prim = slot.height * cell + (slot.height - 1) * spacing
            return math.log(sec / prim if hz else prim / sec)

        def scored_tilings(width):
            if width not in library:
                scored = [(tiling, tuple(slot_log(slot) for slot in tiling), len(tiling)) for tiling in region_tilings(width)]
                random.Random(width).shuffle(scored)
                library[width] = scored + scored[: CANDIDATES - 1]
            return library[width]

        cells = []
        index = 0
        band = 0
        while index < n:
            if self._cancelled:
                return
            rng = random.Random(band)
            band_start = band * band_pitch
            col = 0
            while col < cols and index < n:
                best_crop = math.inf
                for option in width_options(cols - col):
                    choices = scored_tilings(option)
                    window = log_ar[index : index + BAND_ROWS * option]
                    start = rng.randrange(len(choices) - CANDIDATES + 1) if len(choices) > CANDIDATES else 0
                    for candidate, logs, count in choices[start : start + CANDIDATES]:
                        crop = sum(map(abs, map(sub, window, logs))) / min(count, len(window))
                        if crop < best_crop:
                            best_crop, width, tiling = crop, option, candidate
                for slot in tiling[: n - index]:
                    sec = sec_edges[col + slot.col]
                    sec_size = sec_edges[col + slot.col + slot.width] - sec - spacing
                    prim = round(band_start + slot.row * row_pitch)
                    prim_end = round(band_start + (slot.row + slot.height) * row_pitch - spacing)
                    cells.append((sec, prim, max(1, sec_size), max(1, prim_end - prim)))
                index += min(len(tiling), n - index)
                col += width
            band += 1

        total_primary = round(band * band_pitch - spacing)
        if total_primary > SCROLLBAR_INT_MAX:
            total_primary = SCROLLBAR_INT_MAX
            AppLogger.debug(f"[BentoLayout] clamped total_primary to {SCROLLBAR_INT_MAX}")
        self._emit(orient(cells, hz, reverse, container, total_primary), total_primary, hz)


class BentoLayout(BaseLayoutPlugin):
    NAME = "bento"
    DISPLAY_NAME = "Bento"
    PRIORITY = 83
    DEFAULT_ENABLED = True

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return BentoCalculator(aspect_ratios, base_size, spacing, container_width, container_height, orientation)
