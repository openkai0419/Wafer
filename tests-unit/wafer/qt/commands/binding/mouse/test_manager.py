import pytest
from PySide6 import QtCore, QtGui

from wafer.qt.commands.binding.mouse.manager import MouseStateManager, click_key, wheel_click_type
from wafer.qt.commands.binding.mouse.types import ClickType, ModifierKey, MouseButton

LMB = QtCore.Qt.MouseButton.LeftButton
RMB = QtCore.Qt.MouseButton.RightButton
NO_BTN = QtCore.Qt.MouseButton.NoButton
NO_MOD = QtCore.Qt.KeyboardModifier.NoModifier
CTRL = QtCore.Qt.KeyboardModifier.ControlModifier


def _release(button, buttons=NO_BTN, mods=NO_MOD):
    p = QtCore.QPointF(5, 5)
    return QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonRelease, p, p, button, buttons, mods)


def _wheel(angle_y=0, pixel_y=0):
    p = QtCore.QPointF(5, 5)
    return QtGui.QWheelEvent(p, p, QtCore.QPoint(0, pixel_y), QtCore.QPoint(0, angle_y), NO_BTN, NO_MOD, QtCore.Qt.ScrollPhase.NoScrollPhase, False)


class TestClickKey:
    def test_single(self):
        key = click_key(_release(LMB), False)
        assert (key.button, key.click_type, key.held_buttons, key.modifiers) == (MouseButton.LEFT, ClickType.SINGLE, frozenset(), frozenset())

    def test_double_with_a_held_button_and_a_modifier(self):
        key = click_key(_release(LMB, RMB, CTRL), True)
        assert (key.button, key.click_type, key.held_buttons, key.modifiers) == (MouseButton.LEFT, ClickType.DOUBLE, {MouseButton.RIGHT}, {ModifierKey.CTRL})


@pytest.mark.parametrize(
    ("angle_y", "pixel_y", "expected"),
    [
        (120, 0, ClickType.WHEEL_UP),
        (-120, 0, ClickType.WHEEL_DOWN),
        (0, 30, ClickType.WHEEL_UP),
        (0, -30, ClickType.WHEEL_DOWN),
        (-120, 30, ClickType.WHEEL_DOWN),
        (0, 0, None),
    ],
)
def test_wheel_click_type_follows_the_angle_then_the_pixel_delta(angle_y, pixel_y, expected):
    assert wheel_click_type(_wheel(angle_y, pixel_y)) is expected


def test_each_suppressed_button_skips_one_click():
    state = MouseStateManager()
    state.add_suppress_group((MouseButton.LEFT, MouseButton.RIGHT))
    assert state.should_suppress_single(MouseButton.LEFT) is True
    assert state.should_suppress_single(MouseButton.RIGHT) is True
    assert state.should_suppress_single(MouseButton.LEFT) is False
