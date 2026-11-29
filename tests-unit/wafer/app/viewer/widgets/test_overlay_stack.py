from PySide6 import QtWidgets

from wafer.app.viewer.widgets.overlay_stack import OverlayStack


def make_stack(qtbot):
    host = QtWidgets.QWidget()
    host.resize(300, 200)
    qtbot.addWidget(host)
    stack = OverlayStack(host)
    host.show()
    qtbot.waitExposed(host)
    return host, stack


def make_item(height):
    item = QtWidgets.QWidget()
    item.setFixedSize(80, height)
    return item


def test_stack_follows_the_host_size(qtbot):
    host, stack = make_stack(qtbot)

    host.resize(420, 260)

    qtbot.waitUntil(lambda: stack.size() == host.size(), timeout=2000)
    host.close()


def test_persistent_items_stack_and_close_the_gap_when_hidden(qtbot):
    host, stack = make_stack(qtbot)
    first = stack.push_persistent(make_item(20), key="first")
    second = stack.push_persistent(make_item(30), key="second")
    stack.show_persistent("first")
    stack.show_persistent("second")

    assert stack.push_persistent(make_item(50), key="first") is first
    assert first.parent() is stack
    top = first.pos()
    qtbot.waitUntil(lambda: second.y() >= top.y() + first.height(), timeout=2000)

    stack.hide_persistent("first")
    qtbot.waitUntil(lambda: second.pos() == top, timeout=2000)
    assert not first.isVisible()

    stack.show_persistent("first")
    qtbot.waitUntil(lambda: first.pos() == top and second.y() > top.y(), timeout=2000)

    stack.remove_persistent("first")
    qtbot.waitUntil(lambda: second.pos() == top, timeout=2000)
    host.close()
