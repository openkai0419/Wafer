from dataclasses import dataclass
from collections.abc import Callable, Iterable

KEEP_MODES = ("center_index", "center_path", "selection")


@dataclass(frozen=True, slots=True)
class ViewSnapshot:
    center: tuple[str, int, float] | None
    selected: tuple[str, float, bool] | None
    value: int


def primary_center(rect, hz: bool) -> float:
    center = rect.center()
    return center.y() if hz else center.x()


def primary_span(rect, hz: bool) -> tuple[float, float]:
    return (rect.top(), rect.bottom()) if hz else (rect.left(), rect.right())


def capture_view(
    rects,
    visible_indices: Iterable[int],
    path_at: Callable[[int], str | None],
    selected_index: int | None,
    value: int,
    viewport_len: int,
    hz: bool,
) -> ViewSnapshot:
    length = max(viewport_len, 1)

    def fraction(i):
        return (primary_center(rects[i], hz) - value) / length

    def on_screen(i):
        start, end = primary_span(rects[i], hz)
        return end > value and start < value + length

    candidates = [(abs(fraction(i) - 0.5), i) for i in visible_indices if on_screen(i) and path_at(i) is not None]
    center = None
    if candidates:
        _, index = min(candidates)
        center = (path_at(index), index, fraction(index))

    selected = None
    if selected_index is not None and 0 <= selected_index < len(rects):
        path = path_at(selected_index)
        if path is not None:
            selected = (path, fraction(selected_index), on_screen(selected_index))
    return ViewSnapshot(center, selected, int(value))


def resolve_scroll(
    snapshot: ViewSnapshot,
    keep_mode: str,
    rects,
    index_of_path: Callable[[str], int | None],
    viewport_len: int,
    hz: bool,
    index_value: Callable[[int], int],
    clamp: Callable[[float], int],
) -> int:
    def place(index, fraction):
        return clamp(round(primary_center(rects[index], hz) - fraction * viewport_len))

    def find(path):
        index = index_of_path(path)
        return index if index is not None and index < len(rects) else None

    def keep_center_index():
        if snapshot.center is None or not len(rects):
            return clamp(snapshot.value)
        _, index, fraction = snapshot.center
        return place(min(index, len(rects) - 1), fraction)

    if keep_mode == "selection" and snapshot.selected is not None:
        path, fraction, seen = snapshot.selected
        index = find(path)
        if index is not None:
            return place(index, fraction) if seen else clamp(index_value(index))
    if keep_mode == "center_path" and snapshot.center is not None:
        path, _, fraction = snapshot.center
        index = find(path)
        if index is not None:
            return place(index, fraction)
    return keep_center_index()
