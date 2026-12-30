import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.commands.command.menu_builder import StickyMenu


@pytest.fixture
def menu(qtbot):
    m = StickyMenu()
    qtbot.addWidget(m)
    return m


@pytest.fixture
def hovered(monkeypatch):
    calls = []
    monkeypatch.setattr(QtWidgets.QMenu, "mouseMoveEvent", lambda self, event: calls.append(self.actionAt(event.position().toPoint())))
    return calls


def add_submenu(parent, title):
    sub = QtWidgets.QMenu(title, parent)
    sub.addAction("item")
    parent.addMenu(sub)
    return sub.menuAction()


def mouse_event(menu, kind, action, button):
    center = menu.actionGeometry(action).center()
    return QtGui.QMouseEvent(kind, QtCore.QPointF(center), QtCore.QPointF(menu.mapToGlobal(center)), button, button, QtCore.Qt.NoModifier)


def click(menu, action):
    menu.mouseReleaseEvent(mouse_event(menu, QtCore.QEvent.MouseButtonRelease, action, QtCore.Qt.LeftButton))


def hover_opens(menu, hovered, action):
    hovered.clear()
    menu.mouseMoveEvent(mouse_event(menu, QtCore.QEvent.MouseMove, action, QtCore.Qt.NoButton))
    return hovered == [action]


def test_without_a_click_hovering_a_submenu_opens_it(menu, hovered):
    add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")

    assert hover_opens(menu, hovered, second)


def test_a_clicked_submenu_stays_open_while_hovering_another(menu, hovered):
    first = add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")

    click(menu, first)

    assert not hover_opens(menu, hovered, second)
    assert hover_opens(menu, hovered, first)


def test_clicking_the_same_submenu_again_releases_it(menu, hovered):
    first = add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")

    click(menu, first)
    click(menu, first)

    assert hover_opens(menu, hovered, second)


def test_clicking_another_submenu_keeps_that_one_open(menu, hovered):
    first = add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")

    click(menu, first)
    click(menu, second)

    assert not hover_opens(menu, hovered, first)
    assert hover_opens(menu, hovered, second)


def test_clicking_a_plain_entry_releases_the_submenu(menu, hovered):
    first = add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")
    plain = menu.addAction("plain")

    click(menu, first)
    click(menu, plain)

    assert hover_opens(menu, hovered, second)


def test_the_submenu_is_released_after_a_while(menu, hovered, qtbot, monkeypatch):
    monkeypatch.setattr(StickyMenu, "_STICKY_DURATION_MS", 20)
    first = add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")

    click(menu, first)

    qtbot.waitUntil(lambda: hover_opens(menu, hovered, second), timeout=1000)


def test_hiding_the_menu_releases_the_submenu(menu, hovered):
    first = add_submenu(menu, "Sub1")
    second = add_submenu(menu, "Sub2")

    click(menu, first)
    menu.hideEvent(QtGui.QHideEvent())

    assert hover_opens(menu, hovered, second)
