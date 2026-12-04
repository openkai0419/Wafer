from PySide6 import QtCore

from wafer.qt.layout.inference import infer_tree
from wafer.qt.layout.tree import LayoutTree


class _Dock:
    def __init__(self, x, y, w, h, *, visible=True, floating=False):
        self._rect = QtCore.QRect(x, y, w, h)
        self._visible = visible
        self._floating = floating

    def geometry(self):
        return self._rect

    def isVisible(self):
        return self._visible

    def isFloating(self):
        return self._floating


def _shape(node):
    tree = LayoutTree()
    tree.root = node
    return tree.to_dict()["root"]


def _leaf(name):
    return {"type": "leaf", "panel": name}


def _split(orientation, sizes, *children):
    return {"type": "split", "orientation": orientation, "sizes": sizes, "children": list(children)}


def test_side_by_side_docks_become_a_horizontal_split():
    docks = {"b": _Dock(205, 0, 400, 600), "a": _Dock(0, 0, 200, 600), "c": _Dock(610, 0, 290, 600)}

    assert _shape(infer_tree(docks)) == _split(
        "horizontal",
        [199, 694],
        _leaf("a"),
        _split("horizontal", [399, 289], _leaf("b"), _leaf("c")),
    )


def test_column_beside_a_stack_nests_a_vertical_split():
    docks = {"left": _Dock(0, 0, 200, 600), "top": _Dock(205, 0, 600, 100), "bottom": _Dock(205, 105, 600, 495)}

    assert _shape(infer_tree(docks)) == _split(
        "horizontal",
        [199, 599],
        _leaf("left"),
        _split("vertical", [99, 494], _leaf("top"), _leaf("bottom")),
    )


def test_the_wider_gap_decides_the_orientation():
    docks = {"a": _Dock(0, 0, 100, 100), "b": _Dock(110, 0, 100, 100), "c": _Dock(0, 130, 210, 100)}

    assert _shape(infer_tree(docks))["orientation"] == "vertical"


def test_overlapping_docks_are_split_in_half_horizontally():
    docks = {"a": _Dock(0, 0, 300, 300), "b": _Dock(100, 100, 300, 300), "c": _Dock(200, 0, 300, 300)}

    assert _shape(infer_tree(docks)) == _split(
        "horizontal",
        [299, 399],
        _leaf("a"),
        _split("horizontal", [299, 299], _leaf("b"), _leaf("c")),
    )


def test_hidden_and_floating_docks_are_left_out():
    docks = {"a": _Dock(0, 0, 200, 600), "hidden": _Dock(205, 0, 200, 600, visible=False), "floating": _Dock(410, 0, 200, 600, floating=True)}

    assert _shape(infer_tree(docks)) == _leaf("a")


def test_no_docked_panel_gives_no_tree():
    assert infer_tree({"floating": _Dock(0, 0, 200, 200, floating=True)}) is None
    assert infer_tree({}) is None
