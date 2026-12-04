from __future__ import annotations

from itertools import pairwise

from PySide6 import QtCore, QtWidgets

from .tree import LeafNode, Orientation, SplitNode

Item = tuple[str, QtCore.QRect]


def infer_tree(docks: dict[str, QtWidgets.QDockWidget]) -> SplitNode | LeafNode | None:
    docked = [(name, dock.geometry()) for name, dock in docks.items() if dock.isVisible() and not dock.isFloating()]
    return _bisect(docked) if docked else None


def _bisect(items: list[Item]) -> SplitNode | LeafNode:
    if len(items) == 1:
        return LeafNode(items[0][0])
    orient, groups = _best_split(items)
    return SplitNode(
        orientation=orient,
        children=[_bisect(g) for g in groups],
        sizes=[_end(g, orient) - _start(g, orient) for g in groups],
    )


def _best_split(items: list[Item]) -> tuple[Orientation, list[list[Item]]]:
    best: tuple[int, Orientation, list[list[Item]]] | None = None
    for orient in (Orientation.HORIZONTAL, Orientation.VERTICAL):
        ordered = sorted(items, key=lambda t: _center(t[1], orient))
        gaps = [_span(b, orient)[0] - _span(a, orient)[1] for (_, a), (_, b) in pairwise(ordered)]
        cut = max(range(len(gaps)), key=gaps.__getitem__)
        if gaps[cut] < 0:
            continue
        groups = [ordered[: cut + 1], ordered[cut + 1 :]]
        gap = _start(groups[1], orient) - _end(groups[0], orient)
        if gap >= 0 and (best is None or gap > best[0]):
            best = (gap, orient, groups)
    if best is not None:
        return best[1], best[2]
    ordered = sorted(items, key=lambda t: _center(t[1], Orientation.HORIZONTAL))
    mid = len(ordered) // 2
    return Orientation.HORIZONTAL, [ordered[:mid], ordered[mid:]]


def _span(rect: QtCore.QRect, orient: Orientation) -> tuple[int, int]:
    if orient == Orientation.HORIZONTAL:
        return rect.left(), rect.right()
    return rect.top(), rect.bottom()


def _center(rect: QtCore.QRect, orient: Orientation) -> int:
    center = rect.center()
    return center.x() if orient == Orientation.HORIZONTAL else center.y()


def _start(group: list[Item], orient: Orientation) -> int:
    return min(_span(r, orient)[0] for _, r in group)


def _end(group: list[Item], orient: Orientation) -> int:
    return max(_span(r, orient)[1] for _, r in group)
