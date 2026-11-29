import pytest
from PySide6 import QtCore, QtWidgets

from wafer.qt.widgets.anchored_popup import AnchoredPopup


class Box(AnchoredPopup):
    def __init__(self, target):
        super().__init__(target, fade_ms=20)
        self.setFixedSize(40, 20)

    def anchor_position(self):
        return self.target.mapToGlobal(QtCore.QPoint(5, 5))


def watch_destroyed(widget):
    destroyed = []
    widget.destroyed.connect(lambda: destroyed.append(True))
    return destroyed


def make_window(qtbot):
    window = QtWidgets.QWidget()
    window.resize(300, 200)
    target = QtWidgets.QLineEdit(window)
    target.move(30, 40)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window, target


def test_popup_is_owned_by_target_window_and_not_always_on_top(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)

    flags = popup.windowFlags()
    assert popup.parent() is window
    assert popup.isWindow()
    assert not flags & QtCore.Qt.WindowStaysOnTopHint
    assert flags & QtCore.Qt.FramelessWindowHint
    assert flags & QtCore.Qt.WindowTransparentForInput
    assert popup.windowType() == QtCore.Qt.Tool
    assert popup.testAttribute(QtCore.Qt.WA_TranslucentBackground)
    assert popup.testAttribute(QtCore.Qt.WA_ShowWithoutActivating)
    window.close()


def test_popup_fades_in_at_its_anchor(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)

    popup.show()

    assert popup.isVisible()
    assert popup.pos() == target.mapToGlobal(QtCore.QPoint(5, 5))
    assert popup.track_timer.interval() == 100
    assert popup.track_timer.isActive()
    qtbot.waitUntil(lambda: popup.windowOpacity() == 1.0, timeout=2000)
    window.close()


def test_popup_follows_target_when_window_moves(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    popup.show()
    start = popup.pos()

    window.move(window.x() + 50, window.y() + 30)

    qtbot.waitUntil(lambda: popup.pos() == start + QtCore.QPoint(50, 30), timeout=2000)
    assert popup.pos() == target.mapToGlobal(QtCore.QPoint(5, 5))
    window.close()


def test_popup_hides_with_target_and_stops_tracking(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    popup.show()

    target.hide()
    popup.reposition()

    assert not popup.isVisible()
    assert not popup.track_timer.isActive()
    window.close()


def test_popup_closes_when_target_is_deleted(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    popup.show()

    destroyed = watch_destroyed(popup)

    target.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    popup.reposition()

    qtbot.waitUntil(lambda: bool(destroyed), timeout=2000)
    window.close()


def test_show_does_nothing_while_target_is_hidden(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    target.hide()

    popup.show()

    assert not popup.isVisible()
    assert not popup.track_timer.isActive()
    window.close()


def test_show_closes_when_target_is_already_deleted(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    destroyed = watch_destroyed(popup)
    target.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)

    popup.show()

    assert not popup.isVisible()
    qtbot.waitUntil(lambda: bool(destroyed), timeout=2000)
    window.close()


def test_popup_does_not_take_focus(qtbot):
    window, target = make_window(qtbot)
    window.activateWindow()
    target.setFocus()
    deadline = QtCore.QDeadlineTimer(1000)
    while QtWidgets.QApplication.focusWidget() is not target and not deadline.hasExpired():
        qtbot.wait(10)
    if QtWidgets.QApplication.focusWidget() is not target or QtWidgets.QApplication.activeWindow() is not window:
        window.close()
        pytest.skip("the test window could not become the active window")
    popup = Box(target)

    popup.show()
    qtbot.waitUntil(lambda: popup.windowOpacity() == 1.0, timeout=2000)

    assert QtWidgets.QApplication.focusWidget() is target
    assert QtWidgets.QApplication.activeWindow() is window
    assert not popup.isActiveWindow()
    window.close()


def test_a_dismissed_popup_does_not_show_again(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    popup.show()
    popup.dismiss()

    popup.show()

    assert not popup.track_timer.isActive()
    assert popup.fade.endValue() == 0.0
    with qtbot.waitSignal(popup.dismissed, timeout=2000):
        pass
    assert not popup.isVisible()
    window.close()


def test_dismiss_fades_out_then_emits_and_closes(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    popup.show()

    with qtbot.waitSignal(popup.dismissed, timeout=2000):
        popup.dismiss()

    assert not popup.track_timer.isActive()
    assert not popup.isVisible()
    window.close()


def test_popup_closes_with_its_owner(qtbot):
    window, target = make_window(qtbot)
    popup = Box(target)
    popup.show()
    destroyed = watch_destroyed(popup)

    window.deleteLater()

    qtbot.waitUntil(lambda: bool(destroyed), timeout=2000)
