import pytest
from PySide6 import QtCore, QtWidgets

from wafer.app.viewer.widgets.callout_overlay import CalloutOverlay
from wafer.qt.common.dpi import dpix
from wafer.qt.widgets.anchored_popup import AnchoredPopup


def make_target(qtbot):
    window = QtWidgets.QWidget()
    window.resize(400, 300)
    target = QtWidgets.QPushButton("Btn", window)
    target.move(100, 50)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window, target


def bottom_right_of(target):
    corner = target.mapToGlobal(QtCore.QPoint(target.width(), target.height()))
    return QtCore.QPoint(corner.x() - dpix(6), corner.y() + dpix(2))


def test_callout_is_an_owned_anchored_popup(qtbot):
    window, target = make_target(qtbot)
    overlay = CalloutOverlay(target, "Test callout")

    assert isinstance(overlay, AnchoredPopup)
    assert overlay.parent() is window
    assert not overlay.windowFlags() & QtCore.Qt.WindowStaysOnTopHint
    window.close()


def test_callout_sits_at_the_bottom_right_of_target(qtbot):
    window, target = make_target(qtbot)
    overlay = CalloutOverlay(target, "Test")

    overlay.show()

    assert overlay.anchor_position() == bottom_right_of(target)
    assert overlay.pos() == bottom_right_of(target)
    window.close()


def test_callout_follows_target(qtbot):
    window, target = make_target(qtbot)
    overlay = CalloutOverlay(target, "Follow me")
    overlay.show()

    target.move(150, 80)
    overlay.reposition()

    assert overlay.pos() == bottom_right_of(target)
    window.close()


def test_dismiss_emits_signal(qtbot):
    window, target = make_target(qtbot)
    overlay = CalloutOverlay(target, "Test callout")
    overlay.fade.setDuration(20)
    overlay.show()

    with qtbot.waitSignal(overlay.dismissed, timeout=2000):
        overlay.dismiss()

    assert not overlay.track_timer.isActive()
    window.close()


def test_hide_stops_timer(qtbot):
    window, target = make_target(qtbot)
    overlay = CalloutOverlay(target, "Test")
    overlay.show()
    assert overlay.track_timer.isActive()

    overlay.hide()

    assert not overlay.track_timer.isActive()
    window.close()


def test_callout_stays_visible_when_another_window_is_activated(qtbot):
    window, target = make_target(qtbot)
    overlay = CalloutOverlay(target, "Test")
    overlay.show()
    other = QtWidgets.QWidget()
    qtbot.addWidget(other)
    other.show()
    other.activateWindow()
    deadline = QtCore.QDeadlineTimer(1000)
    while QtWidgets.QApplication.activeWindow() is not other and not deadline.hasExpired():
        qtbot.wait(10)
    if QtWidgets.QApplication.activeWindow() is not other:
        other.close()
        window.close()
        pytest.skip("another window could not become the active window")

    qtbot.waitUntil(lambda: overlay.windowOpacity() == 1.0, timeout=2000)

    assert overlay.isVisible()
    assert overlay.track_timer.isActive()
    other.close()
    window.close()
