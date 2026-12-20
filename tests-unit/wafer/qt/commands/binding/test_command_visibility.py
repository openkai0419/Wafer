import itertools
from dataclasses import replace

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.builtins.commands.menu import AppMenuRegistrar
from wafer.qt.commands.binding.key import editors as key_editors
from wafer.qt.commands.binding.key.sequence import Key
from wafer.qt.commands.binding.key.shortcutmanager import ShortcutManager
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.mouse.store import MouseBindingStore
from wafer.qt.commands.bridge import UI, Command, Menu, Settings
from wafer.qt.commands.command.core import CommandMeta, CommandVisibility
from wafer.qt.commands.command.menu import DragMenuGroup, MenuGroup, MenuHub
from wafer.qt.commands.command.payload import CommandPayload

NORMAL, HIDDEN, PRIVATE = CommandVisibility.NORMAL, CommandVisibility.HIDDEN, CommandVisibility.PRIVATE
SCOPE = "VisibilityView"

_stamps = itertools.count(1_700_000_000)


@pytest.fixture(autouse=True)
def empty_menu_hub(monkeypatch, register_commands):
    monkeypatch.setattr(MenuHub, "_instance", None)


def meta(path, visibility=NORMAL, runs=None):
    command_id = path.split("/")[-1]
    return CommandMeta(path=path, display=command_id, visibility=visibility, func=lambda ctx: runs.append(command_id) if runs is not None else None)


def register_group(name, entries, base=MenuGroup):
    type("VisibilityGroup", (base,), {"NAME": name, "commands": classmethod(lambda cls: list(entries))}).register()


def rows(menu, folder=""):
    for action in menu.actions():
        sub = action.menu()
        if sub is not None:
            sub.aboutToShow.emit()
            yield from rows(sub, f"{folder}{sub.title()}/")
        else:
            yield f"{folder}{'-' if action.isSeparator() else action.data() or ':'}", action


def paths(menu):
    return [path for path, _ in rows(menu)]


def choose(popup, path):
    action = dict(rows(popup))[path]
    popup.close()
    action.trigger()


def press_ok(dialog):
    dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()


def pick_mouse(ui, dialog, label, use):
    dialog.list_actions.setCurrentItem(dialog.list_actions.findItems(label, QtCore.Qt.MatchExactly)[0])
    section = dialog.sections[0]
    return ui.run_popup(section.btn_global.click, use)


@pytest.fixture
def capture_keys(monkeypatch):
    def capture(*keys):
        monkeypatch.setattr(key_editors._TwoKeyCaptureDialog, "exec", lambda self: QtWidgets.QDialog.Accepted)
        monkeypatch.setattr(key_editors._TwoKeyCaptureDialog, "result_sequence", lambda self: Key(*keys))

    return capture


@pytest.fixture
def view(preset_bindings, scoped_host, qtbot, monkeypatch):
    preset_bindings()
    widget = scoped_host.add(SCOPE)
    scoped_host.widget.resize(200, 200)
    widget.resize(200, 200)
    scoped_host.widget.show()
    qtbot.waitExposed(scoped_host.widget)
    mode = ShortcutManager.scope_mode()
    ShortcutManager.set_scope_mode("cursor")
    monkeypatch.setattr(QtWidgets.QApplication, "widgetAt", staticmethod(lambda *a: widget))
    yield widget
    ShortcutManager.set_scope_mode(mode)
    scoped_host.widget.close()


def send(widget, event):
    event.setTimestamp(next(_stamps))
    QtWidgets.QApplication.sendEvent(widget, event)


def click(widget, button):
    local = QtCore.QPointF(50, 50)
    for kind, buttons in ((QtCore.QEvent.Type.MouseButtonPress, button), (QtCore.QEvent.Type.MouseButtonRelease, QtCore.Qt.NoButton)):
        send(widget, QtGui.QMouseEvent(kind, local, QtCore.QPointF(widget.mapToGlobal(local)), button, buttons, QtCore.Qt.NoModifier))


def tap(widget, key):
    for kind in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease):
        send(widget, QtGui.QKeyEvent(kind, key, QtCore.Qt.NoModifier))


def reload_bindings():
    MouseBindingStore.instance().set_all({})
    KeyBindingStore.instance().set_all({})
    Settings.activate()


def mixed_entries():
    return [":Sample", meta("v.a"), meta("v.hidden", HIDDEN), meta("v.private", PRIVATE), "-", meta("v.alone", HIDDEN), "-", meta("Sub/v.deep", HIDDEN), meta("v.b")]


def test_ordinary_menus_look_as_if_hidden_and_private_commands_were_not_there(qtbot, monkeypatch):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    register_group("Mixed", [entry for entry in mixed_entries() if isinstance(entry, str) or entry.visibility is NORMAL])
    expected = paths(Menu.session(parent).all_roots().build()), paths(Menu.session(parent).from_folder("Mixed").build())
    assert "Mixed/v.a" in expected[0] and "v.a" in expected[1]

    monkeypatch.setattr(MenuHub, "_instance", None)
    register_group("Mixed", mixed_entries())
    register_group("OnlyHidden", [meta("v.only", HIDDEN)])

    assert (paths(Menu.session(parent).all_roots().build()), paths(Menu.session(parent).from_folder("Mixed").build())) == expected


def test_menus_built_while_showing_hidden_commands_have_them_where_they_are_placed(qtbot, monkeypatch):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    released = [replace(entry, visibility=NORMAL) if not isinstance(entry, str) and entry.path == "v.alone" else entry for entry in mixed_entries()]
    register_group("Mixed", released)
    expected = paths(Menu.session(parent).all_roots().build())

    monkeypatch.setattr(MenuHub, "_instance", None)
    register_group("Mixed", mixed_entries())
    hidden = paths(Menu.session(parent).all_roots().build())
    with MenuHub.instance().showing(["v.alone"]):
        shown = paths(Menu.session(parent).all_roots().build())

    assert "Mixed/v.alone" in expected and "Mixed/v.alone" not in hidden
    assert shown == expected
    assert paths(Menu.session(parent).all_roots().build()) == hidden


def test_a_menu_that_names_a_hidden_command_shows_it(qtbot):
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    register_group("Mixed", mixed_entries())
    register_group("Other", ["v.hidden", meta("v.c")])

    assert paths(Menu.session(parent).menu(["v.hidden"]).build()) == ["v.hidden"]
    assert paths(Menu.session(parent).from_folder("Other").build()) == ["v.hidden", "v.c"]


def test_the_binding_pickers_list_hidden_commands_in_the_folder_they_are_defined_in_but_not_private_ones(view, ui, capture_keys):
    register_group("Mixed", mixed_entries())
    register_group("OnlyHidden", [meta("v.only", HIDDEN)])
    register_group("OnlyPrivate", [meta("v.secret", PRIVATE)])
    expected = ["Mixed/v.a", "Mixed/v.hidden", "Mixed/v.alone", "Mixed/Sub/v.deep", "Mixed/v.b", "OnlyHidden/v.only"]
    capture_keys("M")

    def commands(popup):
        return [path for path in paths(popup) if "v." in path]

    mouse = ui.run_modal(lambda: UI.open_mouse_binding_editor(view), lambda dialog: pick_mouse(ui, dialog, "X1 SINGLE", commands))
    add, search = ui.run_modal(
        lambda: UI.open_shortcut_binding_editor(view),
        lambda dialog: (ui.run_popup(dialog.btn_add_binding.click, commands), ui.run_popup(dialog.btn_search.click, commands)),
    )
    assert mouse == add == search == expected


def test_the_drag_picker_offers_hidden_commands_but_not_private_ones(view, ui):
    callbacks = {"start": lambda ctx: None}
    register_group(
        "Drags",
        [CommandMeta(path=f"v.drag_{v.name}", display=v.name, category="drag", drag_callbacks=callbacks, visibility=v) for v in CommandVisibility],
        base=DragMenuGroup,
    )

    offered = ui.run_modal(lambda: UI.open_mouse_binding_editor(view), lambda dialog: pick_mouse(ui, dialog, "LEFT DRAG", paths))

    assert [path for path in offered if path.startswith("v.")] == ["v.drag_HIDDEN", "v.drag_NORMAL"]


@pytest.mark.parametrize("visibility", list(CommandVisibility))
def test_invoke_runs_a_command_of_any_visibility(visibility):
    runs = []
    register_group("Mixed", [meta("v.run", visibility, runs)])

    Command.invoke("v.run")

    assert runs == ["v.run"]


def test_a_saved_binding_to_a_private_command_runs_and_shows_its_name(view, ui):
    runs = []
    private = meta("v.private", PRIVATE, runs)
    private.display = "Private Command"
    register_group("Mixed", [private])
    KeyBindingStore.instance().set_all({Key("M"): {"*": CommandPayload("v.private")}})
    Settings.commit()
    reload_bindings()

    tap(view, QtCore.Qt.Key_M)
    shown = ui.run_modal(lambda: UI.open_shortcut_binding_editor(view), lambda dialog: dialog.section_layout.itemAt(0).widget().global_edit.text())

    assert runs == ["v.private"]
    assert shown == "Private Command"


ALL_MENU_PATH = "Widgets/Menus/allmenu"


@pytest.fixture
def all_menu(view):
    type("OwnMenus", (AppMenuRegistrar,), {}).register()
    register_group("Mixed", [meta("v.a")])
    return view


def test_all_menu_bound_to_another_button_in_the_editor_opens_after_a_reload(all_menu, ui):
    def bind(dialog):
        pick_mouse(ui, dialog, "X2 SINGLE", lambda popup: choose(popup, ALL_MENU_PATH))
        press_ok(dialog)

    ui.run_modal(lambda: UI.open_mouse_binding_editor(all_menu), bind)
    reload_bindings()

    shown = ui.run_popup(lambda: click(all_menu, QtCore.Qt.XButton2), paths)
    assert "Mixed/v.a" in shown
    assert ALL_MENU_PATH not in shown


def test_all_menu_bound_to_a_key_in_the_editor_opens_after_a_reload(all_menu, ui, capture_keys):
    capture_keys("M")

    def bind(dialog):
        ui.run_popup(dialog.btn_add_binding.click, lambda popup: choose(popup, ALL_MENU_PATH))
        press_ok(dialog)

    ui.run_modal(lambda: UI.open_shortcut_binding_editor(all_menu), bind)
    reload_bindings()

    shown = ui.run_popup(lambda: tap(all_menu, QtCore.Qt.Key_M), paths)
    assert "Mixed/v.a" in shown
    assert ALL_MENU_PATH not in shown
