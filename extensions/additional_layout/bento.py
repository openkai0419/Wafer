import math
from collections import namedtuple

from wafer.core.logs import AppLogger
from wafer.core.profiling import profiler
from wafer.plugin.layout import SCROLLBAR_INT_MAX, BaseLayoutCalculator, BaseLayoutPlugin

from ._geometry import edges, orient

Slot = namedtuple("Slot", "col row width height")
Block = namedtuple("Block", "name width slots")

CELL_SIZE_RATIO = 0.5
SLOT_BONUS = 0.25
REPEAT_PENALTY = 0.15
BIG_BLOCK = "big"
BIG_POSITIONS = (0.0, 1.0, 0.5)

BLOCKS = (
    Block("tall", 1, (Slot(0, 0, 1, 2),)),
    Block("big", 2, (Slot(0, 0, 2, 2),)),
    Block("pair", 1, (Slot(0, 0, 1, 1), Slot(0, 1, 1, 1))),
    Block("wide_pair", 2, (Slot(0, 0, 2, 1), Slot(0, 1, 2, 1))),
    Block("wide_and_two", 2, (Slot(0, 0, 2, 1), Slot(0, 1, 1, 1), Slot(1, 1, 1, 1))),
    Block("two_and_wide", 2, (Slot(0, 0, 1, 1), Slot(1, 0, 1, 1), Slot(0, 1, 2, 1))),
    Block("quad", 2, (Slot(0, 0, 1, 1), Slot(1, 0, 1, 1), Slot(0, 1, 1, 1), Slot(1, 1, 1, 1))),
)


def band_cells():
    return max(slot.row + slot.height for block in BLOCKS for slot in block.slots)


def big_column(band, cols, big):
    if big is None or cols <= big.width or not BIG_POSITIONS:
        return None
    position = BIG_POSITIONS[band % len(BIG_POSITIONS)]
    return int(position * (cols - big.width) + 0.5)


def slot_log_aspects(block, cell, spacing, hz):
    logs = []
    for slot in block.slots:
        sec = slot.width * cell + (slot.width - 1) * spacing
        prim = slot.height * cell + (slot.height - 1) * spacing
        logs.append(math.log(sec / prim if hz else prim / sec))
    return logs


def cheapest_block(choices, log_ar, start, remaining, max_width, previous):
    best = None
    best_cost = math.inf
    for block, slot_logs in choices:
        count = len(slot_logs)
        if block.width > max_width or count > remaining:
            continue
        crop = sum(abs(log_ar[start + k] - slot_log) for k, slot_log in enumerate(slot_logs))
        cost = (crop - SLOT_BONUS * count) / block.width
        if block.name == previous:
            cost += REPEAT_PENALTY
        if cost < best_cost:
            best, best_cost = block, cost
    return best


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
        cols = max(1, round((container + spacing) / (self.base_size * CELL_SIZE_RATIO + spacing)))
        sec_edges = edges(cols, container, spacing)
        cell = max(1.0, (container + spacing) / cols - spacing)
        row_pitch = cell + spacing
        rows = band_cells()
        band_pitch = rows * row_pitch

        log_ar = [math.log(a) if a and math.isfinite(a) and a > 0 else 0.0 for a in aspects]
        big = next((block for block in BLOCKS if block.name == BIG_BLOCK), None)
        choices = [(block, slot_log_aspects(block, cell, spacing, hz)) for block in BLOCKS if block is not big]
        fallback = Block("fallback", 1, (Slot(0, 0, 1, rows),))

        cells = []
        index = 0
        band = 0
        while index < n:
            if self._cancelled:
                return
            band_start = band * band_pitch
            big_col = big_column(band, cols, big)
            col = 0
            previous = None
            while col < cols and index < n:
                if col == big_col:
                    block = big
                else:
                    end = big_col if big_col is not None and col < big_col else cols
                    block = cheapest_block(choices, log_ar, index, n - index, end - col, previous) or fallback
                for slot in block.slots:
                    sec = sec_edges[col + slot.col]
                    sec_size = sec_edges[col + slot.col + slot.width] - sec - spacing
                    prim = round(band_start + slot.row * row_pitch)
                    prim_end = round(band_start + (slot.row + slot.height) * row_pitch - spacing)
                    cells.append((sec, prim, max(1, sec_size), max(1, prim_end - prim)))
                index += len(block.slots)
                col += block.width
                previous = block.name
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
