from dataclasses import dataclass
from typing import Callable, Iterable

KEEP_MODES = ("view", "selection", "scrollbar")
MAX_VISIBLE = 64


@dataclass(frozen=True, slots=True)
class LayoutShape:
    base_height: int
    secondary: int
    orientation: int
    layout_mode: str
    spacing: float


@dataclass(frozen=True, slots=True)
class ViewSnapshot:
    visible: tuple[tuple[str, float], ...]
    selected: tuple[str, float, bool] | None
    value: int
    at_end: bool
    shape: LayoutShape | None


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
    at_end: bool,
    shape: LayoutShape | None,
    hz: bool,
    anchor_fraction: float,
) -> ViewSnapshot:
    length = max(viewport_len, 1)

    def fraction(i):
        return (primary_center(rects[i], hz) - value) / length

    def on_screen(i):
        start, end = primary_span(rects[i], hz)
        return end > value and start < value + length

    candidates = []
    for i in visible_indices:
        path = path_at(i)
        if path is not None and on_screen(i):
            f = fraction(i)
            candidates.append((abs(f - anchor_fraction), f, path))
    candidates.sort(key=lambda c: (c[0], c[1]))
    visible = tuple((path, f) for _, f, path in candidates[:MAX_VISIBLE])

    selected = None
    if selected_index is not None and 0 <= selected_index < len(rects):
        path = path_at(selected_index)
        if path is not None:
            selected = (path, fraction(selected_index), on_screen(selected_index))
    return ViewSnapshot(visible, selected, int(value), bool(at_end), shape)


def resolve_scroll(
    snapshot: ViewSnapshot,
    keep_mode: str,
    rects,
    index_of_path: Callable[[str], int | None],
    viewport_len: int,
    shape: LayoutShape | None,
    hz: bool,
    index_value: Callable[[int], int],
    end_value: int,
    clamp: Callable[[float], int],
) -> int:
    def place(index, fraction):
        return clamp(round(primary_center(rects[index], hz) - fraction * viewport_len))

    def keep_view():
        for path, fraction in snapshot.visible:
            index = index_of_path(path)
            if index is not None and index < len(rects):
                return place(index, fraction)
        return clamp(snapshot.value)

    if keep_mode == "selection" and snapshot.selected is not None:
        path, fraction, seen = snapshot.selected
        index = index_of_path(path)
        if index is not None and index < len(rects):
            return place(index, fraction) if seen else clamp(index_value(index))
    if keep_mode == "scrollbar" and snapshot.shape == shape:
        return end_value if snapshot.at_end else clamp(snapshot.value)
    return keep_view()
