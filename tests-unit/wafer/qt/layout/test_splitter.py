from PySide6 import QtWidgets

from wafer.qt.layout.splitter import build_splitter, snapshot_sizes
from wafer.qt.layout.tree import LayoutTree


def _tree(sizes_outer, sizes_inner):
    return LayoutTree.from_dict(
        {
            "root": {
                "type": "split",
                "orientation": "horizontal",
                "sizes": sizes_outer,
                "children": [
                    {"type": "leaf", "panel": "a"},
                    {
                        "type": "split",
                        "orientation": "vertical",
                        "sizes": sizes_inner,
                        "children": [{"type": "leaf", "panel": "b"}, {"type": "leaf", "panel": "c"}],
                    },
                ],
            }
        }
    ).root


def test_snapshot_sizes_reads_every_nested_splitter(qtbot):
    widgets = {n: QtWidgets.QWidget() for n in "abc"}
    root = build_splitter(_tree([1, 1], [1, 1]), widgets)
    qtbot.addWidget(root)
    root.resize(600, 400)
    root.show()
    qtbot.waitExposed(root)
    root.setSizes([150, 450])
    root.widget(1).setSizes([100, 300])

    node = _tree([1, 1], [1, 1])
    snapshot_sizes(node, root)

    assert node.sizes == root.sizes()
    assert node.children[1].sizes == root.widget(1).sizes()
    assert node.sizes != [1, 1] and node.children[1].sizes != [1, 1]
