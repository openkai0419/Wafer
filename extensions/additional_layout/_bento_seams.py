from collections import namedtuple

Slot = namedtuple("Slot", "col row width height")

EMPTY = -1


class SeamGrid:
    def __init__(self, cols: int, rows: int):
        self.cols = cols
        self.rows = rows
        self.owner = [[EMPTY] * cols for _ in range(rows)]

    def fill(self, slot: Slot, owner: int) -> None:
        for y in range(slot.row, slot.row + slot.height):
            self.owner[y][slot.col : slot.col + slot.width] = [owner] * slot.width

    def vertical_flags(self, x: int) -> list[bool]:
        if not 0 < x < self.cols:
            return []
        return [differs(row[x - 1], row[x]) for row in self.owner]

    def horizontal_flags(self, y: int) -> list[bool]:
        if not 0 < y < self.rows:
            return []
        above, below = self.owner[y - 1], self.owner[y]
        return [differs(a, b) for a, b in zip(above, below)]

    def runs_touching(self, slot: Slot) -> tuple[int, int]:
        rows = (slot.row, slot.row + slot.height)
        cols = (slot.col, slot.col + slot.width)
        vertical = max(longest_run(self.vertical_flags(x), *rows) for x in (cols[0], cols[1]))
        horizontal = max(longest_run(self.horizontal_flags(y), *cols) for y in (rows[0], rows[1]))
        return vertical, horizontal

    def longest(self) -> tuple[int, int]:
        vertical = max((longest_run(self.vertical_flags(x), 0, self.rows) for x in range(1, self.cols)), default=0)
        horizontal = max((longest_run(self.horizontal_flags(y), 0, self.cols) for y in range(1, self.rows)), default=0)
        return vertical, horizontal


def differs(a: int, b: int) -> bool:
    return a >= 0 and b >= 0 and a != b


def longest_run(flags: list[bool], lo: int, hi: int) -> int:
    best = 0
    start = None
    for i, flag in enumerate([*flags, False]):
        if flag:
            if start is None:
                start = i
        elif start is not None:
            if start < hi and i > lo:
                best = max(best, i - start)
            start = None
    return best
