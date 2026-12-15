from collections.abc import Callable


def line_of(rect, horizontal: bool) -> tuple[float, float]:
    return (rect.y(), rect.height()) if horizontal else (rect.x(), rect.width())


def run_around(rects, index: int, horizontal: bool) -> tuple[int, int]:
    line = line_of(rects[index], horizontal)
    first = index
    while first > 0 and line_of(rects[first - 1], horizontal) == line:
        first -= 1
    stop = index + 1
    while stop < len(rects) and line_of(rects[stop], horizontal) == line:
        stop += 1
    return first, stop


def crossing_center(rects, index: int, horizontal: bool) -> list[int]:
    start, size = line_of(rects[index], horizontal)
    center = start + size / 2
    found = []
    for i in rects.calculate_visible_indices(center, center):
        other_start, other_size = line_of(rects[i], horizontal)
        if other_start <= center < other_start + other_size:
            found.append(i)
    return found


def between_rows(rects, index: int, horizontal: bool, first: int, stop: int, value_at: Callable[[int], int]) -> int:
    middle = (first + stop) / 2
    if index >= middle:
        if stop >= len(rects):
            return value_at(index)
        neighbour = stop
    else:
        if first == 0:
            return value_at(index)
        neighbour = first - 1
    n_first, n_stop = run_around(rects, neighbour, horizontal)
    here, there = value_at(first), value_at(neighbour)
    ratio = (index - middle) / ((n_first + n_stop) / 2 - middle)
    return round(here + (there - here) * ratio)


def around_index(rects, index: int, horizontal: bool, viewport: int, value_at: Callable[[int], int], crossing: int) -> int:
    own = value_at(index)
    start, size = line_of(rects[index], horizontal)
    if size > viewport:
        return own
    span = 2 * max(1, crossing)
    low = max(0, index - span // 2)
    high = min(len(rects), index - span // 2 + span)
    near = [v for v in (value_at(i) for i in range(low, high)) if abs(v - own) <= viewport]
    return round(min(max(sum(near) / len(near), start + size - viewport), start))


def flow_scroll_value(rects, index: int, horizontal: bool, viewport: int, value_at: Callable[[int], int]) -> int:
    if not 0 <= index < len(rects):
        return value_at(index)
    first, stop = run_around(rects, index, horizontal)
    crossing = crossing_center(rects, index, horizontal)
    if set(crossing) == set(range(first, stop)):
        return between_rows(rects, index, horizontal, first, stop, value_at)
    return around_index(rects, index, horizontal, viewport, value_at, len(crossing))
