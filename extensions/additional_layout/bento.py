import math
import random
from collections import namedtuple
from functools import lru_cache
from operator import sub

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._geometry import edges, orient

Tile = namedtuple("Tile", "width height")
Slot = namedtuple("Slot", "col row width height")

TILES = (Tile(2, 2), Tile(3, 2), Tile(2, 3), Tile(2, 1), Tile(1, 2))
BAND_ROWS = 6
MIN_COLUMNS = 2
REGION_WIDTHS = (2, 3, 4)
MAX_SMALL_SHARE = 1 / 3
SMALL_TILE_AREA = 2
CANDIDATES = 16


@lru_cache(maxsize=None)
def tilings(width, rows, tiles, max_small_cells):
    found = []
    full = (1 << (width * rows)) - 1
    shapes = []
    for tile in tiles:
        bits = 0
        for dr in range(tile.height):
            for dc in range(tile.width):
                bits |= 1 << (dr * width + dc)
        small = tile.width * tile.height if tile.width * tile.height <= SMALL_TILE_AREA else 0
        shapes.append((tile, bits, small))

    def place(mask, slots, small_cells):
        if mask == full:
            found.append(tuple(sorted(slots, key=lambda s: (s.row, s.col))))
            return
        cell = (~mask & (mask + 1)).bit_length() - 1
        row, col = divmod(cell, width)
        for tile, bits, small in shapes:
            if col + tile.width > width or row + tile.height > rows or small_cells + small > max_small_cells:
                continue
            placed = bits << cell
            if mask & placed:
                continue
            slots.append(Slot(col, row, tile.width, tile.height))
            place(mask | placed, slots, small_cells + small)
            slots.pop()

    place(0, [], 0)
    return tuple(found)


def region_tilings(width):
    if width in REGION_WIDTHS:
        found = tilings(width, BAND_ROWS, TILES, int(width * BAND_ROWS * MAX_SMALL_SHARE))
    else:
        found = tilings(width, BAND_ROWS, TILES, width * BAND_ROWS)
    return found or ((Slot(0, 0, width, BAND_ROWS),),)


def mean_tile_side():
    total = 0.0
    count = 0
    for width in REGION_WIDTHS:
        for tiling in region_tilings(width):
            total += sum(math.sqrt(slot.width * slot.height) for slot in tiling)
            count += len(tiling)
    return total / count


def region_widths(cols, rng):
    widths = []
    remaining = cols
    smallest = min(REGION_WIDTHS)
    while remaining > 0:
        if remaining < smallest:
            widths.append(remaining)
            break
        options = [w for w in REGION_WIDTHS if w <= remaining and (w == remaining or remaining - w >= smallest)]
        width = rng.choice(options or [w for w in REGION_WIDTHS if w <= remaining])
        widths.append(width)
        remaining -= width
    return widths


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
                library[width] = [(tiling, tuple(slot_log(slot) for slot in tiling)) for tiling in region_tilings(width)]
            return library[width]

        def crop(window, logs):
            return sum(map(abs, map(sub, window, logs))) / min(len(window), len(logs))

        cells = []
        index = 0
        band = 0
        while index < n:
            if self._cancelled:
                return
            rng = random.Random(band)
            band_start = band * band_pitch
            col = 0
            for width in region_widths(cols, rng):
                if index >= n:
                    break
                choices = scored_tilings(width)
                window = log_ar[index : index + BAND_ROWS * width]
                candidates = rng.sample(choices, min(CANDIDATES, len(choices)))
                tiling = min(candidates, key=lambda scored: crop(window, scored[1]))[0]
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
