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

    def vertical_run(self, x: int, lo: int, hi: int) -> int:
        if not 0 < x < self.cols:
            return 0
        owner = self.owner
        x0 = x - 1
        best = 0
        y = lo
        while y < hi:
            row = owner[y]
            a, b = row[x0], row[x]
            if a < 0 or b < 0 or a == b:
                y += 1
                continue
            start = y
            while start > 0:
                row = owner[start - 1]
                a, b = row[x0], row[x]
                if a < 0 or b < 0 or a == b:
                    break
                start -= 1
            y += 1
            while y < self.rows:
                row = owner[y]
                a, b = row[x0], row[x]
                if a < 0 or b < 0 or a == b:
                    break
                y += 1
            best = max(best, y - start)
        return best

    def horizontal_run(self, y: int, lo: int, hi: int) -> int:
        if not 0 < y < self.rows:
            return 0
        above, below = self.owner[y - 1], self.owner[y]
        best = 0
        x = lo
        while x < hi:
            a, b = above[x], below[x]
            if a < 0 or b < 0 or a == b:
                x += 1
                continue
            start = x
            while start > 0:
                a, b = above[start - 1], below[start - 1]
                if a < 0 or b < 0 or a == b:
                    break
                start -= 1
            x += 1
            while x < self.cols:
                a, b = above[x], below[x]
                if a < 0 or b < 0 or a == b:
                    break
                x += 1
            best = max(best, x - start)
        return best

    def runs_touching(self, slot: Slot) -> tuple[int, int]:
        left, right = slot.col, slot.col + slot.width
        top, bottom = slot.row, slot.row + slot.height
        vertical = max(self.vertical_run(left, top, bottom), self.vertical_run(right, top, bottom))
        horizontal = max(self.horizontal_run(top, left, right), self.horizontal_run(bottom, left, right))
        return vertical, horizontal

    def longest(self) -> tuple[int, int]:
        vertical = max((self.vertical_run(x, 0, self.rows) for x in range(1, self.cols)), default=0)
        horizontal = max((self.horizontal_run(y, 0, self.cols) for y in range(1, self.rows)), default=0)
        return vertical, horizontal

