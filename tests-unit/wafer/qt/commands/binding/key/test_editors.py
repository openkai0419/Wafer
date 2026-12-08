import json

import pytest
from PySide6 import QtWidgets

from wafer.qt.commands.binding.key.editors import KeyBindingEditor
from wafer.qt.commands.binding.key.sequence import Key
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.bridge import UI
from wafer.qt.commands.command.maker import MenuMaker
from wafer.qt.commands.command.menu_builder import MenuBuilder
from wafer.qt.commands.command.payload import CommandPayload

ALL_SECTIONS = ["Control+A", "A", "Control+C", "D"]
ALL_MODS = ["(All)", "(None)", "Control"]
ALL_MAIN = ["(All)", "A", "C", "D"]
CONTROL_SECTIONS = ["Control+A", "Control+C"]


def section_titles(dialog):
    layout = dialog.section_layout
    return [layout.itemAt(i).widget().title() for i in range(layout.count()) if layout.itemAt(i).widget() is not None]


def section(dialog, title):
    layout = dialog.section_layout
    return next(layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget() is not None and layout.itemAt(i).widget().title() == title)


def selection(dialog):
    return dialog.list_mods.currentItem().text(), dialog.list_main.currentItem().text()


def list_texts(widget):
    return [widget.item(i).text() for i in range(widget.count())]


def click_delete(key_section):
    next(b for b in key_section.findChildren(QtWidgets.QToolButton) if b.text() == "Delete").click()


def press_ok(dialog):
    dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()


def saved_items(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return {json.dumps(item["key"], sort_keys=True): item["scopes"] for item in data["items"]}


def key_of(*keys):
    return json.dumps(Key(*keys).to_dict(), sort_keys=True)


def payload(command_id):
    return {"id": command_id, "args": {}}


def preset_item(keys, scopes):
    return {"key": Key(*keys).to_dict(), "scopes": {scope: payload(command_id) for scope, command_id in scopes.items()}}


PRESET = [
    preset_item(["A"], {"*": "test.a"}),
    preset_item(["D"], {"*": "test.d"}),
    preset_item(["Control", "A"], {"*": "test.select_all", "MappingView": "test.view_select_all"}),
    preset_item(["Control", "C"], {"*": "test.copy"}),
]


@pytest.fixture
def open_editor(preset_bindings, scoped_host, ui):
    preset_bindings(key=PRESET)
    scoped_host.add("GridView")
    scoped_host.add("MappingView")
    scoped_host.add("MappingView")

    def run(scenario):
        return ui.run_modal(lambda: UI.open_shortcut_binding_editor(scoped_host.widget), scenario)

    return run


def test_the_editor_opens_with_every_binding_and_all_selected(open_editor):
    def scenario(dialog):
        return selection(dialog), section_titles(dialog), list_texts(dialog.list_mods), list_texts(dialog.list_main)

    assert open_editor(scenario) == (("(All)", "(All)"), ALL_SECTIONS, ALL_MODS, ALL_MAIN)


def test_choosing_a_key_list_entry_shows_its_sections(open_editor):
    def scenario(dialog):
        dialog.list_mods.setCurrentRow(list_texts(dialog.list_mods).index("Control"))
        control = section_titles(dialog)
        dialog.list_main.setCurrentRow(list_texts(dialog.list_main).index("A"))
        control_a = section_titles(dialog)
        dialog.list_mods.setCurrentRow(list_texts(dialog.list_mods).index("(None)"))
        none_a = section_titles(dialog)
        return control, control_a, none_a

    assert open_editor(scenario) == (CONTROL_SECTIONS, ["Control+A"], ["A"])


def test_adding_a_binding_selects_it_and_ok_saves_it(open_editor, binding_files):
    def scenario(dialog):
        dialog._on_select_command(Key("Control", "Q"), CommandPayload("test.next"))
        state = selection(dialog), section_titles(dialog), list_texts(dialog.list_main)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("Control", "Q"), ["Control+Q"], ALL_MAIN + ["Q"])
    assert saved_items(binding_files.key_bindings) == {key_of("Control", "Q"): {"*": payload("test.next")}}
    assert not binding_files.mouse_bindings.exists()


def test_an_override_adds_a_scope_to_the_binding_and_ok_saves_it(open_editor, binding_files):
    def scenario(dialog):
        dialog._on_select_command(Key("Control", "Q"), CommandPayload("test.next"))
        added = section(dialog, "Control+Q")
        added._add_override("GridView")
        added._on_select("GridView", CommandPayload("test.select_all"))
        state = selection(dialog), section_titles(dialog), sorted(section(dialog, "Control+Q").override_edits)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("Control", "Q"), ["Control+Q"], ["GridView"])
    assert saved_items(binding_files.key_bindings) == {key_of("Control", "Q"): {"*": payload("test.next"), "GridView": payload("test.select_all")}}


def test_unsetting_an_override_removes_only_that_scope(open_editor, binding_files):
    def scenario(dialog):
        section(dialog, "Control+A")._on_select("MappingView", None)
        state = section_titles(dialog), sorted(section(dialog, "Control+A").override_edits)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (ALL_SECTIONS, [])
    assert saved_items(binding_files.key_bindings) == {key_of("Control", "A"): {"MappingView": None}}


def test_deleting_a_binding_keeps_the_list_entries_that_still_exist(open_editor, binding_files):
    def scenario(dialog):
        dialog._on_select_command(Key("Control", "Q"), CommandPayload("test.next"))
        click_delete(section(dialog, "Control+Q"))
        state = selection(dialog), section_titles(dialog), list_texts(dialog.list_main)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("Control", "(All)"), CONTROL_SECTIONS, ALL_MAIN)
    assert saved_items(binding_files.key_bindings) == {}


def test_deleting_a_default_binding_saves_it_as_null(open_editor, binding_files):
    def scenario(dialog):
        click_delete(section(dialog, "D"))
        state = selection(dialog), section_titles(dialog), list_texts(dialog.list_main)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("(All)", "(All)"), [t for t in ALL_SECTIONS if t != "D"], [k for k in ALL_MAIN if k != "D"])
    assert saved_items(binding_files.key_bindings) == {key_of("D"): {"*": None}}


def test_unset_from_the_add_picker_deletes_the_binding(open_editor, binding_files):
    def scenario(dialog):
        dialog.list_mods.setCurrentRow(list_texts(dialog.list_mods).index("(None)"))
        dialog._on_select_command(Key("A"), None)
        state = selection(dialog), section_titles(dialog)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("(None)", "(All)"), ["D"])
    assert saved_items(binding_files.key_bindings) == {key_of("A"): {"*": None}}


def test_reassigning_moves_every_scope_and_selects_the_new_keys(open_editor, binding_files):
    def scenario(dialog):
        old = section(dialog, "Control+A")
        old.on_reassign(old.sequence, Key("Control", "Q"), old.collect_scopes())
        state = selection(dialog), section_titles(dialog)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("Control", "Q"), ["Control+Q"])
    assert saved_items(binding_files.key_bindings) == {
        key_of("Control", "A"): {"*": None, "MappingView": None},
        key_of("Control", "Q"): {"*": payload("test.select_all"), "MappingView": payload("test.view_select_all")},
    }


def test_reset_to_defaults_drops_the_draft_and_selects_all(open_editor, binding_files):
    def scenario(dialog):
        dialog._on_select_command(Key("Control", "Q"), CommandPayload("test.next"))
        dialog.btn_reset_all.click()
        state = selection(dialog), section_titles(dialog), list_texts(dialog.list_main)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (("(All)", "(All)"), ALL_SECTIONS, ALL_MAIN)
    assert saved_items(binding_files.key_bindings) == {}


def test_reset_to_defaults_drops_bindings_saved_earlier(open_editor, binding_files):
    binding_files.key_bindings.parent.mkdir(parents=True, exist_ok=True)
    binding_files.key_bindings.write_text(
        json.dumps({"items": [
            {"key": Key("Control", "Q").to_dict(), "scopes": {"*": payload("test.next")}},
            {"key": Key("Control", "A").to_dict(), "scopes": {"GridView": payload("test.next")}},
        ]}),
        encoding="utf-8",
    )
    KeyBindingStore.instance().load_from_file(str(binding_files.key_bindings))

    def scenario(dialog):
        saved_shown = "Control+Q" in section_titles(dialog)
        dialog.btn_reset_all.click()
        state = saved_shown, section_titles(dialog), sorted(section(dialog, "Control+A").override_edits)
        press_ok(dialog)
        return state

    assert open_editor(scenario) == (True, ALL_SECTIONS, ["MappingView"])
    assert saved_items(binding_files.key_bindings) == {}


def test_search_shows_only_the_bindings_of_the_chosen_command(open_editor, ui):
    def scenario(dialog):
        dialog._on_search_select(CommandPayload("test.select_all"))
        found = section_titles(dialog)
        entries = ui.run_popup(dialog.btn_search.click, lambda popup: ui.trigger_entry(popup, "None (Unset)"))
        return found, entries, section_titles(dialog)

    assert open_editor(scenario) == (["Control+A"], None, ALL_SECTIONS)


def test_the_command_picker_starts_with_none_unset_then_every_root(open_editor, ui, scoped_host):
    expected_roots = ui.popup_entries(MenuBuilder(MenuMaker(), scoped_host.widget).build_all_roots(selection_callback=lambda payload: None))

    def scenario(dialog):
        return ui.run_popup(dialog.btn_search.click, ui.popup_entries)

    entries = open_editor(scenario)
    assert entries[:2] == ["None (Unset)", "---"]
    assert entries[2:] == expected_roots


def test_ok_applies_through_the_binding_manager(qtbot, monkeypatch, preset_bindings, binding_files):
    preset_bindings(key=PRESET)
    store = KeyBindingStore.instance()
    applied = []
    monkeypatch.setattr(BindingManager.instance(), "apply_registered", lambda: applied.append(store.get_all()))
    store.set_all({})
    editor = KeyBindingEditor([])
    qtbot.addWidget(editor)
    editor._draft.update(Key("SC30"), {"*": CommandPayload("test.toggle")})
    editor._apply()
    assert len(applied) == 1
    assert Key("SC30") in applied[0]
    assert saved_items(binding_files.key_bindings)[key_of("SC30")] == {"*": payload("test.toggle")}


def test_the_override_menu_offers_each_scope_once_in_name_order(open_editor, ui):
    def scenario(dialog):
        return ui.popup_entries(section(dialog, "D")._build_overrides_menu())

    assert open_editor(scenario) == ["Override", "GridView", "MappingView"]


@pytest.fixture
def count_rebuilds(monkeypatch):
    calls = []
    original = KeyBindingEditor._rebuild_sections

    def counting(self):
        calls.append(1)
        return original(self)

    monkeypatch.setattr(KeyBindingEditor, "_rebuild_sections", counting)

    def take():
        n = len(calls)
        calls.clear()
        return n

    return take


def test_each_edit_rebuilds_the_sections_once(open_editor, count_rebuilds):
    def scenario(dialog):
        counts = {"open": count_rebuilds()}
        dialog._on_select_command(Key("Control", "Q"), CommandPayload("test.next"))
        counts["add"] = count_rebuilds()
        click_delete(section(dialog, "Control+Q"))
        counts["delete"] = count_rebuilds()
        dialog._on_select_command(Key("D"), None)
        counts["unset"] = count_rebuilds()
        old = section(dialog, "Control+A")
        old.on_reassign(old.sequence, Key("Control", "Q"), old.collect_scopes())
        counts["reassign"] = count_rebuilds()
        section(dialog, "Control+Q")._on_select("MappingView", None)
        counts["override"] = count_rebuilds()
        dialog.btn_reset_all.click()
        counts["reset"] = count_rebuilds()
        dialog.list_main.setCurrentRow(1)
        counts["choose"] = count_rebuilds()
        return counts

    assert open_editor(scenario) == {"open": 1, "add": 1, "delete": 1, "unset": 1, "reassign": 1, "override": 1, "reset": 1, "choose": 1}
