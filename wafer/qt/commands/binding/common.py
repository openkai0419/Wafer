from __future__ import annotations

from dataclasses import dataclass

from PySide6 import QtWidgets


@dataclass(frozen=True, slots=True)
class WidgetRef:
    name: str
    widget: QtWidgets.QWidget

    def __str__(self) -> str:
        return self.name


TEXT_ENTRY_TYPES = (
    QtWidgets.QLineEdit,
    QtWidgets.QPlainTextEdit,
    QtWidgets.QTextEdit,
    QtWidgets.QComboBox,
    QtWidgets.QAbstractSpinBox,
)


def is_text_entry_focused() -> bool:
    return isinstance(QtWidgets.QApplication.focusWidget(), TEXT_ENTRY_TYPES)
