import json

import pytest
import shiboken6
from PySide6 import QtCore, QtWidgets

from wafer.qt.commands.binding.mouse.editors import MouseBindingEditor, MouseSection
from wafer.qt.commands.bridge import UI
from wafer.qt.commands.command.payload import CommandPayload

BUTTONS = ["LEFT", "RIGHT", "MIDDLE", "X1", "X2"]
ACTIONS = [f"{b} {c}" for b in BUTTONS for c in ("SINGLE", "DOUBLE")] + [f"{b} DRAG" for b in BUTTONS] + ["WHEEL UP", "WHEEL DOWN", "DROP"]
MODIFIER_TITLES = ["Shift +", "Ctrl +", "Alt +"]
GRID_DRAG_COMMANDS = ["Drag Files", "Rect Select Add", "Rect Select Remove", "Rect Select Replace"]


def expected_titles(action):
    if action == "DROP":
        return ["★ No Modifier", *MODIFIER_TITLES]
    if action.startswith("WHEEL"):
        return ["★ No Modifier", *(f"{b} +" for b in BUTTONS), *MODIFIER_TITLES]
    button = action.split()[0]
    return ["★ No Modifier", *(f"{b} +" for b in BUTTONS if b != button), *MODIFIER_TITLES]


def choose_action(dialog, label):
    dialog.list_actions.setCurrentItem(dialog.list_actions.findItems(label, QtCore.Qt.MatchExactly)[0])


def press_ok(dialog):
    dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()


def saved_items(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return {json.dumps(item["key"], sort_keys=True): item["scopes"] for item in data["items"]}


def mouse_key(button, click, modifiers=()):
    return json.dumps({"button": button, "click": click, "held": [], "modifiers": list(modifiers)}, sort_keys=True)


@pytest.fixture
def open_editor(binding_files, scoped_host, ui):
    scoped_host.add("GridView")
    scoped_host.add("MappingView")
    scoped_host.add("MappingView")

    def run(scenario):
        return ui.run_modal(lambda: UI.open_mouse_binding_editor(scoped_host.widget), scenario)

    return run


def test_every_action_shows_its_qualifier_sections(open_editor):
    def scenario(dialog):
        actions = [dialog.list_actions.item(i).text() for i in range(dialog.list_actions.count())]
        titles = {}
        for action in actions:
            choose_action(dialog, action)
            titles[action] = [s.btn_global.text() for s in dialog.sections]
        return actions, titles

    actions, titles = open_editor(scenario)
    assert actions == ACTIONS
    assert titles == {action: expected_titles(action) for action in ACTIONS}


def test_drop_sections_are_one_per_modifier_with_no_held_button(open_editor):
    def scenario(dialog):
        choose_action(dialog, "DROP")
        return [s._current_key().to_dict() for s in dialog.sections]

    assert open_editor(scenario) == [
        {"button": "NONE", "click": "DROP", "held": [], "modifiers": []},
        {"button": "NONE", "click": "DROP", "held": [], "modifiers": ["SHIFT"]},
        {"button": "NONE", "click": "DROP", "held": [], "modifiers": ["CTRL"]},
        {"button": "NONE", "click": "DROP", "held": [], "modifiers": ["ALT"]},
    ]


@pytest.mark.parametrize(
    ("action", "scope", "expected"),
    [
        ("LEFT DRAG", "*", ["None (Unset)", "---", "(No drag commands)"]),
        ("LEFT DRAG", "MappingView", ["None (Unset)", "---", "(No drag commands)"]),
        ("LEFT DRAG", "GridView", ["None (Unset)", "---", *GRID_DRAG_COMMANDS]),
        ("DROP", "*", ["None (Unset)", "---", "(No drop commands)"]),
        ("DROP", "MappingView", ["None (Unset)", "---", "(No drop commands)"]),
    ],
)
def test_drag_and_drop_pickers_list_the_category_commands_after_none_unset(open_editor, ui, action, scope, expected):
    def scenario(dialog):
        choose_action(dialog, action)
        section = dialog.sections[0]
        if scope != "*":
            section._add_override(scope)

        def read(popup):
            return ui.popup_entries(popup), [a.isEnabled() for a in popup.actions() if not a.isSeparator()]

        return ui.run_popup(lambda: section._pick_cmd(scope), read)

    entries, enabled = open_editor(scenario)
    assert entries == expected
    assert enabled == [True] + [not entries[-1].startswith("(No ")] * (len(entries) - 2)


def test_the_drop_picker_lists_the_grid_drop_commands(open_editor, ui):
    def scenario(dialog):
        choose_action(dialog, "DROP")
        section = dialog.sections[0]
        section._add_override("GridView")
        return ui.run_popup(lambda: section._pick_cmd("GridView"), ui.popup_entries)

    entries = open_editor(scenario)
    assert entries[:2] == ["None (Unset)", "---"]
    assert len(entries) > 2
    assert not any(e.startswith("(No ") for e in entries)


def test_choosing_a_drag_command_sets_it_and_ok_saves_it(open_editor, ui, binding_files):
    def scenario(dialog):
        choose_action(dialog, "RIGHT DRAG")
        section = dialog.sections[0]
        section._add_override("GridView")
        ui.run_popup(lambda: section._pick_cmd("GridView"), lambda popup: ui.trigger_entry(popup, "Rect Select Add"))
        shown = section.override_edits["GridView"].text()
        press_ok(dialog)
        return shown

    assert open_editor(scenario) != ""
    assert saved_items(binding_files.mouse_bindings) == {mouse_key("RIGHT", "DRAG_START"): {"GridView": {"id": "grid.rect_select_add", "args": {}}}}
    assert not binding_files.key_bindings.exists()


def test_none_unset_in_the_drag_picker_clears_the_binding(open_editor, ui, binding_files):
    def scenario(dialog):
        choose_action(dialog, "LEFT DRAG")
        section = next(s for s in dialog.sections if "GridView" in s.override_edits)
        before = section.override_edits["GridView"].text()
        ui.run_popup(lambda: section._pick_cmd("GridView"), lambda popup: ui.trigger_entry(popup, "None (Unset)"))
        after = sorted(section.override_edits)
        press_ok(dialog)
        return before, after

    before, after = open_editor(scenario)
    assert before != ""
    assert after == ["ImageView"]
    assert saved_items(binding_files.mouse_bindings) == {mouse_key("LEFT", "DRAG_START"): {"GridView": None}}


def test_none_unset_on_a_click_section_clears_the_global_binding(open_editor, ui, binding_files):
    def scenario(dialog):
        choose_action(dialog, "RIGHT SINGLE")
        section = dialog.sections[0]
        before = section.global_edit.text()
        ui.run_popup(lambda: section._pick_cmd("*"), lambda popup: ui.trigger_entry(popup, "None (Unset)"))
        after = section.global_edit.text()
        press_ok(dialog)
        return before, after

    before, after = open_editor(scenario)
    assert before != ""
    assert after == ""
    assert saved_items(binding_files.mouse_bindings) == {mouse_key("RIGHT", "SINGLE"): {"*": None}}


def test_the_override_menu_offers_each_live_registered_scope(open_editor, scoped_host, ui):
    gone = scoped_host.add("GoneView")
    shiboken6.delete(gone)

    def scenario(dialog):
        choose_action(dialog, "X1 DOUBLE")
        return ui.popup_entries(dialog.sections[-1]._build_overrides_menu())

    entries = open_editor(scenario)
    assert entries[0] == "Override"
    assert set(entries[1:]) == {"GridView", "MappingView"}


def test_switching_actions_while_events_are_pending_builds_one_set_of_sections(qtbot, monkeypatch):
    editor = MouseBindingEditor([])
    qtbot.addWidget(editor)
    pending = [2]

    def process_events(*args, **kwargs):
        if pending:
            editor.list_actions.setCurrentRow(pending.pop())

    monkeypatch.setattr(QtWidgets.QApplication, "processEvents", staticmethod(process_events))
    editor.list_actions.setCurrentRow(1)

    in_layout = [editor.sections_layout.itemAt(i).widget() for i in range(editor.sections_layout.count())]
    shown = [w for w in in_layout if isinstance(w, MouseSection)]
    assert len(shown) == len(editor.sections)


def test_payloads_are_command_payloads(open_editor):
    def scenario(dialog):
        choose_action(dialog, "RIGHT SINGLE")
        return dialog.sections[0]._payloads["*"]

    assert isinstance(open_editor(scenario), CommandPayload)
