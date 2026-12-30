import ctypes
import sys

import pytest

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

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


def _os_mouse_capture() -> int | None:
    user32 = ctypes.windll.user32
    user32.GetCapture.restype = ctypes.c_void_p
    return user32.GetCapture()


@pytest.mark.skipif(sys.platform != "win32", reason="checks the Win32 mouse capture")
def test_dragging_a_dock_out_keeps_the_mouse_until_release(qtbot, window):
    left = create_dock("left", QtWidgets.QLabel("left"), window)
    right = create_dock("right", QtWidgets.QLabel("right"), window)
    window.splitDockWidget(left, right, Qt.Horizontal)
    qtbot.waitUntil(left.isVisible)
    title = QtCore.QPoint(left.width() // 2, 8)
    # Drop beside the main window: a drop over it may dock the panel again.
    frame = window.frameGeometry()
    beside = frame.right() + 60 if frame.right() + 200 < window.screen().availableGeometry().right() else frame.left() - 200
    outside = QtCore.QPoint(beside, left.mapToGlobal(title).y())

    QTest.mousePress(left, Qt.LeftButton, Qt.NoModifier, title)
    try:
        QTest.mouseMove(left, left.mapFromGlobal(outside))
        qtbot.waitUntil(left.isFloating)
        qtbot.wait(100)

        assert _os_mouse_capture() == int(left.winId())
        assert not _has_window_buttons(left)
    finally:
        # A dock left mid-drag corrupts the heap when the next test runs.
        QTest.mouseRelease(left, Qt.LeftButton, Qt.NoModifier, left.mapFromGlobal(outside))
    qtbot.waitUntil(lambda: _has_window_buttons(left))
    assert left.isFloating() and left.isVisible()


def _dock_by_title_double_click(qtbot, dock):
    title = dock.frameGeometry().topLeft() + QtCore.QPoint(100, 10)
    event = QtGui.QMouseEvent(
        QtCore.QEvent.NonClientAreaMouseButtonDblClick,
        QtCore.QPointF(dock.mapFromGlobal(title)),
        QtCore.QPointF(title),
        Qt.LeftButton,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    QtWidgets.QApplication.sendEvent(dock, event)
    qtbot.waitUntil(lambda: not dock.isFloating())


def _float_by_button(qtbot, dock):
    dock.findChild(QtWidgets.QAbstractButton, "qt_dockwidget_floatbutton").click()
    qtbot.waitUntil(lambda: _has_window_buttons(dock))


def test_a_dock_docked_while_maximized_floats_again_at_its_normal_size(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)
    _float(qtbot, dock)
    rect = QtCore.QRect(window.x() + 40, window.y() + 60, 333, 222)
    dock.setGeometry(rect)
    dock.showMaximized()
    qtbot.waitUntil(lambda: dock.isMaximized() and dock.width() > rect.width())

    _dock_by_title_double_click(qtbot, dock)
    _float_by_button(qtbot, dock)

    assert not dock.isMaximized()
    assert dock.geometry() == rect


def test_a_dock_restored_before_docking_floats_again_at_its_latest_size(qtbot, window):
    dock = create_dock("grid", QtWidgets.QWidget(), window)
    _float(qtbot, dock)
    before = QtCore.QRect(window.x() + 50, window.y() + 70, 321, 234)
    dock.setGeometry(before)
    dock.showMaximized()
    qtbot.waitUntil(lambda: dock.isMaximized() and dock.width() > before.width())
    dock.showNormal()
    qtbot.waitUntil(lambda: not dock.isMaximized() and dock.geometry() == before)
    dock.resize(377, 255)
    qtbot.waitUntil(lambda: dock.size() == QtCore.QSize(377, 255))

    _dock_by_title_double_click(qtbot, dock)
    _float_by_button(qtbot, dock)

    assert dock.size() == QtCore.QSize(377, 255)


@pytest.mark.parametrize("closable", [True, False])
def test_close_button_follows_closable(qtbot, window, closable):
    dock = create_dock("grid", QtWidgets.QWidget(), window, closable=closable)

    _float(qtbot, dock)

    assert bool(dock.windowFlags() & Qt.WindowCloseButtonHint) == closable
