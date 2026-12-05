from PySide6 import QtCore
from wafer.plugin.layout import BaseLayoutPlugin, BaseLayoutCalculator, SCROLLBAR_INT_MAX
from wafer.core.profiling import profiler
from wafer.core.logs import AppLogger

MIN_SIDE_RATIO = 0.25
MIN_AREA_SHARE = 0.3


def split_length(length, ratio, spacing, min_side):
    if length >= 2 * min_side + spacing:
        first = int(length * ratio) - spacing // 2
        return max(min_side, min(first, length - spacing - min_side)), spacing
    gap = min(spacing, max(0, length - 2))
    return max(1, min(int((length - gap) * ratio), length - gap - 1)), gap


class OrganicPartitionCalculator(BaseLayoutCalculator):
    def partition(self, start, count, x, y, w, h):
        if count <= 0 or w <= 0 or h <= 0:
            return
        if count == 1:
            self.sorted_rects[start] = QtCore.QRect(x, y, w, h)
            return
        if self._cancelled:
            return

        spacing = self.spacing
        min_side = self.min_side
        split_x = self.sorted_ar[start + count // 2] < w / h
        if split_x and (w * 0.3) / h < 0.2:
            split_x = False
        elif not split_x and w / (h * 0.3) > 5.0:
            split_x = True
        splittable = 2 * min_side + spacing
        if split_x and w < splittable <= h:
            split_x = False
        elif not split_x and h < splittable <= w:
            split_x = True

        left_count = count // 2
        prefix = self.ar_prefix if split_x else self.inv_prefix
        left = prefix[start + left_count] - prefix[start]
        total = prefix[start + count] - prefix[start]
        ratio = max(0.1, min(0.9, left / total if total > 0 else left_count / count))
        area = w * h
        lo = left_count * self.min_area / area
        hi = 1 - (count - left_count) * self.min_area / area
        ratio = max(lo, min(hi, ratio)) if lo <= hi else left_count / count

        if split_x:
            left_w, gap = split_length(w, ratio, spacing, min_side)
            self.partition(start, left_count, x, y, left_w, h)
            self.partition(start + left_count, count - left_count, x + left_w + gap, y, max(1, w - left_w - gap), h)
        else:
            top_h, gap = split_length(h, ratio, spacing, min_side)
            self.partition(start, left_count, x, y, w, top_h)
            self.partition(start + left_count, count - left_count, x, y + top_h + gap, w, max(1, h - top_h - gap))

    @profiler.profile
    def _calculate(self):
        hz = self.orientation < 2
        reverse = self.orientation % 2 == 1
        spacing = self.spacing
        base = self.base_size
        aspects = self.aspect_ratios
        n = len(aspects)
        if n == 0:
            self._emit([], 0, hz)
            return

        container = self.container_width if hz else self.container_height
        if container is None:
            raise ValueError("Partition layout requires container dimension")

        ar = [a if a and a > 0 else 1.0 for a in aspects]

        num_lanes = max(1, round((container + spacing) / (base + spacing)))
        block_size = max(8, num_lanes * num_lanes)

        order = list(range(n))
        for bs in range(0, n, block_size):
            be = min(bs + block_size, n)
            order[bs:be] = sorted(order[bs:be], key=lambda i: ar[i])
        self.sorted_ar = [ar[order[j]] for j in range(n)]

        self.ar_prefix = [0.0] * (n + 1)
        self.inv_prefix = [0.0] * (n + 1)
        for i, a in enumerate(self.sorted_ar):
            self.ar_prefix[i + 1] = self.ar_prefix[i] + a
            self.inv_prefix[i + 1] = self.inv_prefix[i] + 1.0 / a

        total_rows = max(1, -(-n // num_lanes))
        total_primary = int(total_rows * base + max(0, total_rows - 1) * spacing)

        if total_primary > SCROLLBAR_INT_MAX:
            total_primary = SCROLLBAR_INT_MAX
            AppLogger.debug(f"[PartitionLayout] clamped total_primary to {SCROLLBAR_INT_MAX}")

        self.min_side = max(1, int(base * MIN_SIDE_RATIO))
        self.min_area = MIN_AREA_SHARE * container * total_primary / n
        self.sorted_rects = sorted_rects = [None] * n
        if hz:
            self.partition(0, n, 0, 0, container, total_primary)
        else:
            self.partition(0, n, 0, 0, total_primary, container)

        if self._cancelled:
            return

        for bs in range(0, n, block_size):
            be = min(bs + block_size, n)
            old_rects = sorted_rects[bs:be]
            cell_rank = sorted(range(be - bs), key=lambda k: old_rects[k].width() / max(1, old_rects[k].height()))
            for rank, k in enumerate(cell_rank):
                sorted_rects[bs + rank] = old_rects[k]

        rects = [None] * n
        for j in range(n):
            rects[order[j]] = sorted_rects[j]

        if hz and reverse:
            for i in range(n):
                r = rects[i]
                rects[i] = QtCore.QRect(container - r.x() - r.width(), r.y(), r.width(), r.height())
        elif not hz and reverse and total_primary > 0:
            for i in range(n):
                r = rects[i]
                rects[i] = QtCore.QRect(total_primary - r.x() - r.width(), r.y(), r.width(), r.height())

        self._emit(rects, total_primary, hz)

    @profiler.profile
    def run(self):
        self._calculate()


class OrganicPartitionLayout(BaseLayoutPlugin):
    NAME = "ratioPartition"
    DISPLAY_NAME = "Partition (Aspect)"
    PRIORITY = 87

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return OrganicPartitionCalculator(
            aspect_ratios,
            base_size,
            spacing,
            container_width,
            container_height,
            orientation,
        )
