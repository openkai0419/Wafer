from PySide6 import QtWidgets

from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.commands.binding.key.sequence import KeySequence
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.bridge import Menu
from wafer.builtins.commands.file import FileCommands


class _BindWidget(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self, scope: str):
        super().__init__()
        self.init_command_binding(scope)


def _first_row_hotkey(menu: QtWidgets.QMenu) -> str:
    a0 = menu.actions()[0]
    w = a0.defaultWidget() if hasattr(a0, "defaultWidget") else None
    return str(getattr(w, "_hotkey", "") or "") if w is not None else ""


def test_menu_hotkey_is_resolved_from_bindings(qtbot):
    FileCommands.register()
    w = _BindWidget("*")
    qtbot.addWidget(w)
    w.set_shortcut_bindings({KeySequence(["Ctrl", "C"]): CommandPayload("file.copy", {})})
    m = Menu.session(w).menu(["file.copy"]).build()
    assert _first_row_hotkey(m) == "Ctrl+C"


def test_showing_the_menu_gives_all_hotkeys_one_width(qtbot):
    FileCommands.register()
    w = _BindWidget("*")
    qtbot.addWidget(w)
    w.set_shortcut_bindings({KeySequence(["Ctrl", "C"]): CommandPayload("file.copy", {}), KeySequence(["Ctrl", "Shift", "Alt", "X"]): CommandPayload("file.cut", {})})
    m = Menu.session(w).menu(["file.copy", "file.cut"]).build()

    m.aboutToShow.emit()

    labels = [action.defaultWidget()._hotkey_label for action in m.actions()]
    assert [label.minimumWidth() == label.maximumWidth() for label in labels] == [True, True]
    assert labels[0].maximumWidth() == labels[1].maximumWidth()
    assert labels[0].maximumWidth() >= labels[1].fontMetrics().horizontalAdvance(labels[1].text())
