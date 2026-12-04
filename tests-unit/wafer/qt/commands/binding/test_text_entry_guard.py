from PySide6 import QtWidgets

from wafer.qt.commands.binding.common import is_text_entry_focused


class TestIsTextEntryFocused:
    def test_line_edit_focused(self, qtbot):
        w = QtWidgets.QLineEdit()
        qtbot.addWidget(w)
        w.show()
        w.activateWindow()
        w.setFocus()
        qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is w)
        assert is_text_entry_focused() is True

    def test_plain_widget_not_text_entry(self, qtbot):
        w = QtWidgets.QPushButton("x")
        qtbot.addWidget(w)
        w.show()
        w.activateWindow()
        w.setFocus()
        qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is w)
        assert is_text_entry_focused() is False
