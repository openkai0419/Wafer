import pytest

from PySide6 import QtCore, QtWidgets

from wafer.qt.layout.dock import create_dock

Qt = QtCore.Qt


@pytest.fixture
def window(qtbot):
    win = QtWidgets.QMainWindow()
    win.setCentralWidget(QtWidgets.QLabel("center"))
    win.resize(600, 400)
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    return win


def _has_window_buttons(dock) -> bool:
    flags = dock.windowFlags()
    return bool(flags & Qt.WindowMinimizeButtonHint) and bool(flags & Qt.WindowMaximizeButtonHint)


def _float(qtbot, dock):
    dock.setFloating(True)
    qtbot.waitUntil(lambda: _has_window_buttons(dock))


def test_floating_dock_can_be_minimized_and_maximized(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)

    _float(qtbot, dock)

    assert dock.isFloating() and dock.isVisible()
    assert dock.windowType() == Qt.Window
    dock.showMaximized()
    qtbot.waitUntil(dock.isMaximized)
    dock.showNormal()
    dock.showMinimized()
    qtbot.waitUntil(dock.isMinimized)


def test_buttons_come_back_after_docking_and_floating_again(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)
    _float(qtbot, dock)

    dock.setFloating(False)
    qtbot.waitUntil(lambda: not dock.isFloating())
    assert not _has_window_buttons(dock)

    _float(qtbot, dock)
    assert dock.isFloating() and dock.isVisible()


def test_adding_buttons_keeps_the_floating_geometry(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)
    dock.setFloating(True)
    rect = QtCore.QRect(window.x() + 40, window.y() + 60, 333, 222)
    dock.setGeometry(rect)

    qtbot.waitUntil(lambda: _has_window_buttons(dock))

    assert dock.geometry() == rect


def test_dock_maximized_right_after_floating_stays_maximized(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)
    qtbot.waitUntil(dock.isVisible)
    dock.setFloating(True)
    rect = QtCore.QRect(window.x() + 40, window.y() + 60, 333, 222)
    dock.setGeometry(rect)
    dock.showMaximized()

    qtbot.waitUntil(lambda: _has_window_buttons(dock))

    qtbot.waitUntil(dock.isMaximized)
    assert dock.normalGeometry() == rect


def test_dock_hidden_right_after_floating_stays_hidden(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)
    qtbot.waitUntil(dock.isVisible)
    dock.setFloating(True)
    dock.hide()

    qtbot.wait(50)

    assert not dock.isVisible()


@pytest.mark.parametrize("closable", [True, False])
def test_close_button_follows_closable(qtbot, window, closable):
    dock = create_dock("grid", QtWidgets.QWidget(), window, closable=closable)

    _float(qtbot, dock)

    assert bool(dock.windowFlags() & Qt.WindowCloseButtonHint) == closable
