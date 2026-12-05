from __future__ import annotations

from PySide6 import QtWidgets


TEXT_ENTRY_TYPES = (
    QtWidgets.QLineEdit,
    QtWidgets.QPlainTextEdit,
    QtWidgets.QTextEdit,
    QtWidgets.QComboBox,
    QtWidgets.QAbstractSpinBox,
)


def is_text_entry_focused() -> bool:
    return isinstance(QtWidgets.QApplication.focusWidget(), TEXT_ENTRY_TYPES)
