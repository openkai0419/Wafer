from __future__ import annotations

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt, Signal

from ..commands.bridge import ActionKit, Menu
from ..common.dpi import dpix
from ..theme import ThemeManager


def input_style() -> str:
    p = ThemeManager.instance().palette
    return f"background: {p.bg_primary}; color: {p.text_primary}; border: 1px solid {p.border_subtle}; border-radius: {dpix(3)}px; padding: {dpix(2)}px {dpix(4)}px; font-size: {dpix(11)}px;"


def button_style(*, align_left: bool = False, checkable: bool = False) -> str:
    p = ThemeManager.instance().palette
    align = " text-align: left;" if align_left else ""
    checked = f"QPushButton:checked {{ border-color: {p.accent}; }}" if checkable else ""
    return (
        f"QPushButton {{ color: {p.text_primary}; background: transparent; "
        f"border: 1px solid {p.border_subtle}; border-radius: {dpix(3)}px; "
        f"padding: {dpix(3)}px {dpix(8)}px; font-size: {dpix(11)}px;{align} }}"
        f"QPushButton:hover {{ background: {p.bg_hover}; }}{checked}"
    )


def spinbox_style() -> str:
    p = ThemeManager.instance().palette
    bw = dpix(16)
    ah = dpix(4)
    arrow = f"width: 0; height: 0; border-left: {ah}px solid transparent; border-right: {ah}px solid transparent;"
    return (
        f"QSpinBox {{ background: {p.bg_primary}; color: {p.text_primary}; "
        f"border: 1px solid {p.border_subtle}; border-radius: {dpix(3)}px; "
        f"padding: {dpix(2)}px {bw + dpix(2)}px {dpix(2)}px {dpix(4)}px; font-size: {dpix(11)}px; }}"
        f"QSpinBox::up-button, QSpinBox::down-button {{ width: {bw}px; border: none; background: transparent; }}"
        f"QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {p.bg_hover}; }}"
        f"QSpinBox::up-arrow {{ {arrow} border-bottom: {ah}px solid {p.text_secondary}; }}"
        f"QSpinBox::down-arrow {{ {arrow} border-top: {ah}px solid {p.text_secondary}; }}"
    )


def line_edit(text: str = "", placeholder: str = "", parent=None) -> QtWidgets.QLineEdit:
    edit = QtWidgets.QLineEdit(text, parent)
    edit.setPlaceholderText(placeholder)
    edit.setStyleSheet(input_style())
    return edit


def spinbox(prefix: str, value: int, minimum: int, maximum: int, parent=None) -> QtWidgets.QSpinBox:
    box = QtWidgets.QSpinBox(parent)
    box.setRange(minimum, maximum)
    box.setValue(value)
    box.setPrefix(prefix)
    box.setStyleSheet(spinbox_style())
    return box


def action_button(text: str, parent=None) -> QtWidgets.QPushButton:
    button = QtWidgets.QPushButton(text, parent)
    button.setStyleSheet(button_style())
    return button


class DropdownButton(QtWidgets.QPushButton):
    """A button that shows "label: value" and picks the value from a menu."""

    value_changed = Signal(str)

    def __init__(self, label, choices, current="", parent=None):
        super().__init__(parent)
        self._label = label
        self._choices = list(choices)
        self._value = current or (self._choices[0] if self._choices else "")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(button_style(align_left=True))
        self._update_text()
        self.clicked.connect(self._show_menu)

    def _show_menu(self):
        uid = f"{id(self):x}"
        actions = [ActionKit.Action(path=f"inline.dropdown.{uid}.{i}", display=str(choice), func=lambda ctx, v=choice: self._pick(v)) for i, choice in enumerate(self._choices)]
        spec = Menu.session(self).menu(actions)
        if spec is not None:
            spec.exec(self.mapToGlobal(QtCore.QPoint(0, self.height())))

    def _pick(self, value):
        self._value = value
        self._update_text()
        self.value_changed.emit(value)

    def _update_text(self):
        self.setText(f"{self._label}: {self._value}")

    def value(self):
        return self._value


class ToggleButton(QtWidgets.QPushButton):
    """A checkable button with a ▸ / ▾ marker, for showing and hiding a section."""

    def __init__(self, label, checked=False, parent=None):
        super().__init__(parent)
        self._label = label
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(button_style(align_left=True, checkable=True))
        self.setChecked(checked)
        self._update_text()
        self.toggled.connect(lambda _: self._update_text())

    def _update_text(self):
        indicator = "▾" if self.isChecked() else "▸"
        self.setText(f"{indicator} {self._label}")
