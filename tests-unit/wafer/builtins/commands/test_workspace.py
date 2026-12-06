from unittest.mock import MagicMock, patch

import pytest

from wafer.builtins.commands import workspace as workspace_commands
from wafer.core.store.workspace import BarSpec, PathPreset, QueryPreset, UIPreset, WindowSlot, WorkspaceStore

KINDS = {"ui": UIPreset, "path": PathPreset, "query": QueryPreset}
LABELS = {"ui": "UI", "path": "Path", "query": "Query"}


class _Ctx:
    def __init__(self, window=None, **instances):
        self._instances = {"MainWindow": window} if window is not None else {}
        self._instances.update(instances)

    def get_instance(self, name):
        return self._instances.get(name)


@pytest.fixture
def store(tmp_path):
    store = WorkspaceStore(str(tmp_path / "workspace.json"))
    with patch.object(WorkspaceStore, "instance", return_value=store):
        yield store


@pytest.fixture
def background():
    """Runs the background writes when the test calls run(), like the utility pool would later."""
    queued = []
    with patch.object(workspace_commands, "in_background", side_effect=queued.append):

        def run():
            while queued:
                queued.pop(0)()

        run.queued = queued
        yield run


@pytest.fixture
def notices():
    with patch.object(workspace_commands.Notifier, "info") as info, patch.object(workspace_commands.Notifier, "warning") as warning:
        yield info, warning


def window(slot_id="current"):
    win = MagicMock()
    win.slot_id = slot_id
    win.ui_coord.capture.return_value = {"window_state": {"geometry": "new"}, "component_states": {"grid": {"zoom": 2}}}
    win.path_coord.capture.return_value = {"database_name": "db", "expanded": ["/a"], "selected": ["/a/b"]}
    win.query_coord.capture.return_value = {"bars": [{"filter": "text", "params": {"keywords": "dog"}}], "sort_by": "path", "ascending": False}
    return win


def command(path):
    return next(item for item in workspace_commands.WorkspaceCommands.commands() if getattr(item, "path", "") == path)


def run_command(path, ctx, **args):
    return command(path).func(ctx, **args)


class TestApply:
    def test_ui_preset_can_skip_window_state(self, store, notices):
        store.save_preset(UIPreset(preset_id="p1", name="Current", window_state={"geometry": "old"}, component_states={"grid": {"zoom": 1}}))
        win = window()
        workspace_commands.ui_preset_apply(_Ctx(win), preset_id="p1", restore_window_state=False)
        win.ui_coord.restore.assert_called_once_with({"window_state": {"geometry": "old"}, "component_states": {"grid": {"zoom": 1}}}, skip_window_state=True)

    @pytest.mark.parametrize("restore_sort", [True, False])
    def test_query_preset_restores_sort_only_when_asked(self, store, notices, restore_sort):
        store.save_preset(QueryPreset(preset_id="q1", name="Filter", bars=[BarSpec(params={"keywords": "cat"})], sort_by="name", ascending=True))
        win = window()
        workspace_commands.query_preset_apply(_Ctx(win), preset_id="q1", restore_sort=restore_sort)
        win.search_row_widget.apply_bars.assert_called_once_with([BarSpec(params={"keywords": "cat"}).to_dict()], mode="replace")
        assert win.search_row_widget.set_sort.called is restore_sort
        win.sync_service_from_ui.assert_called_once_with()

    @pytest.mark.parametrize(("stored", "expected"), [("grouped", "grouped"), ("bogus", "separate")])
    def test_query_preset_applies_contained_order_with_the_sort(self, store, notices, stored, expected):
        store.save_preset(QueryPreset(preset_id="q1", name="Filter", contained_order=stored))
        win = window()
        workspace_commands.query_preset_apply(_Ctx(win), preset_id="q1")
        win.search_service.set_param.assert_called_once_with("contained_order", expected)

    def test_query_preset_keeps_contained_order_without_restore_sort(self, store, notices):
        store.save_preset(QueryPreset(preset_id="q1", name="Filter", contained_order="grouped"))
        win = window()
        workspace_commands.query_preset_apply(_Ctx(win), preset_id="q1", restore_sort=False)
        win.search_service.set_param.assert_not_called()

    @pytest.mark.parametrize(("captured", "expected"), [("grouped_reversed", "grouped_reversed"), ("bogus", "separate"), (None, "separate")])
    def test_capture_query_stores_contained_order(self, captured, expected):
        win = window()
        state = win.query_coord.capture.return_value
        if captured is not None:
            state["contained_order"] = captured
        assert workspace_commands.capture_query(win).contained_order == expected

    @pytest.mark.parametrize("kind", KINDS)
    def test_applying_tells_the_user(self, store, notices, kind):
        store.save_preset(KINDS[kind](preset_id="p1", name="Old"))
        getattr(workspace_commands, f"{kind}_preset_apply")(_Ctx(window()), preset_id="p1")
        notices[0].assert_called_once_with(f"{LABELS[kind]} preset applied: Old")

    @pytest.mark.parametrize("kind", KINDS)
    def test_a_missing_preset_is_reported(self, store, notices, kind):
        getattr(workspace_commands, f"{kind}_preset_apply")(_Ctx(window()), preset_id="nope")
        notices[1].assert_called_once_with(f"{LABELS[kind]} preset not found")


class TestSaveAndOverwrite:
    @pytest.mark.parametrize("kind", KINDS)
    def test_save_current_writes_in_the_background(self, store, background, notices, kind):
        preset_id = run_command(f"{kind}_preset.save_current", _Ctx(window()), name="Home")
        assert store.list_presets(KINDS[kind]) == []
        background()
        saved = store.get_preset(KINDS[kind], preset_id)
        assert saved.name == "Home"
        notices[0].assert_called_once_with(f"{LABELS[kind]} preset saved: Home")

    def test_save_without_a_name_numbers_it(self, store, background, notices):
        store.save_preset(QueryPreset(name="Filter 1"))
        run_command("query_preset.save_current", _Ctx(window()), name="")
        background()
        assert sorted(p.name for p in store.list_presets(QueryPreset)) == ["Filter 1", "Filter 2"]

    def test_saved_ui_preset_holds_the_current_ui(self, store, background, notices):
        preset_id = run_command("ui_preset.save_current", _Ctx(window()), name="U")
        background()
        saved = store.get_preset(UIPreset, preset_id)
        assert (saved.window_state, saved.component_states) == ({"geometry": "new"}, {"grid": {"zoom": 2}})

    def test_overwrite_keeps_id_name_and_creation_time(self, store, background, notices):
        old = QueryPreset(preset_id="q1", name="Filter", created_at="2026-01-01T00:00:00+00:00")
        store.save_preset(old)
        run_command("query_preset.overwrite", _Ctx(window()), preset_id="q1")
        background()
        got = store.get_preset(QueryPreset, "q1")
        assert (got.name, got.created_at) == ("Filter", "2026-01-01T00:00:00+00:00")
        assert (got.bars, got.sort_by, got.ascending) == ([BarSpec(params={"keywords": "dog"})], "path", False)
        notices[0].assert_called_once_with("Query preset overwritten: Filter")

    def test_overwriting_a_missing_preset_writes_nothing(self, store, background, notices):
        run_command("path_preset.overwrite", _Ctx(window()), preset_id="nope")
        assert background.queued == []
        notices[1].assert_called_once_with("Path preset not found")


class TestSavePresetWithExistingName:
    def save(self, store, background, answer, name="Work"):
        store.save_preset(UIPreset(preset_id="p1", name="Work", window_state={"geometry": "old"}))
        with patch.object(workspace_commands.ConfirmDialog, "ask", return_value=answer) as ask:
            result = run_command("ui_preset.save_current", _Ctx(window()), name=name)
        background()
        return ask, result

    def test_confirmed_save_overwrites_the_preset_with_that_name(self, store, background, notices):
        ask, result = self.save(store, background, workspace_commands.t("Overwrite"))
        ask.assert_called_once()
        assert result == "p1"
        assert [(p.preset_id, p.window_state) for p in store.list_presets(UIPreset)] == [("p1", {"geometry": "new"})]

    def test_cancelled_save_changes_nothing(self, store, background, notices):
        _, result = self.save(store, background, workspace_commands.t("Cancel"))
        assert result == ""
        assert [p.window_state for p in store.list_presets(UIPreset)] == [{"geometry": "old"}]

    def test_new_name_saves_without_asking(self, store, background, notices):
        ask, _ = self.save(store, background, None, name="Home")
        ask.assert_not_called()
        assert sorted(p.name for p in store.list_presets(UIPreset)) == ["Home", "Work"]


class TestRenameAndDeletePreset:
    @pytest.mark.parametrize("kind", KINDS)
    def test_renaming_tells_the_user(self, store, background, notices, kind):
        store.save_preset(KINDS[kind](preset_id="p1", name="Old"))
        run_command(f"{kind}_preset.rename", _Ctx(window()), preset_id="p1", name="New")
        background()
        assert store.get_preset(KINDS[kind], "p1").name == "New"
        notices[0].assert_called_once_with("Renamed: New")

    def test_a_taken_name_is_refused(self, store, background, notices):
        store.save_preset(UIPreset(preset_id="p1", name="A"))
        store.save_preset(UIPreset(preset_id="p2", name="B"))
        run_command("ui_preset.rename", _Ctx(window()), preset_id="p2", name="A")
        background()
        assert store.get_preset(UIPreset, "p2").name == "B"
        notices[1].assert_called_once_with("Name already exists: A")

    def test_the_same_name_writes_nothing(self, store, background, notices):
        store.save_preset(UIPreset(preset_id="p1", name="A"))
        run_command("ui_preset.rename", _Ctx(window()), preset_id="p1", name="A")
        assert background.queued == []

    @pytest.mark.parametrize("kind", KINDS)
    def test_delete(self, store, background, notices, kind):
        store.save_preset(KINDS[kind](preset_id="p1", name="Old"))
        run_command(f"{kind}_preset.delete", _Ctx(window()), preset_id="p1")
        background()
        assert store.get_preset(KINDS[kind], "p1") is None
        notices[0].assert_called_once_with(f"{LABELS[kind]} preset deleted")


class TestPresetCommands:
    def params(self, path):
        return {p.name: p for p in command(path).params}

    @pytest.mark.parametrize("kind", KINDS)
    @pytest.mark.parametrize("action", ["apply", "rename", "delete", "overwrite"])
    def test_menu_lists_presets_by_name_and_passes_the_id(self, store, kind, action):
        for preset_id in ("p1", "p2"):
            store.save_preset(KINDS[kind](preset_id=preset_id, name="Work"))
        param = self.params(f"{kind}_preset.{action}")["preset_id"]
        assert param.choice_items() == [("p1", "Work"), ("p2", "Work")]
        assert param.is_value_satisfied("p2") is True
        assert param.is_value_satisfied("") is False
        assert param.required is True
        assert param.persist is False

    @pytest.mark.parametrize("kind", KINDS)
    def test_rename_does_not_remember_the_new_name(self, kind):
        assert self.params(f"{kind}_preset.rename")["name"].persist is False

    def test_every_kind_has_the_same_commands(self):
        paths = {item.path: item.display for item in workspace_commands.WorkspaceCommands.commands() if hasattr(item, "path")}
        for kind, label in LABELS.items():
            assert paths[f"{kind}_preset.save_current"] == f"Save {label} Preset"
            assert paths[f"{kind}_preset.apply"] == f"Apply {label} Preset"
            assert paths[f"{kind}_preset.rename"] == f"Rename {label} Preset"
            assert paths[f"{kind}_preset.delete"] == f"Delete {label} Preset"
            assert paths[f"{kind}_preset.overwrite"] == f"Overwrite {label} Preset"

    def test_apply_options_are_kept(self):
        assert set(self.params("ui_preset.apply")) == {"preset_id", "restore_window_state"}
        assert set(self.params("path_preset.apply")) == {"preset_id"}
        assert set(self.params("query_preset.apply")) == {"preset_id", "mode", "restore_sort"}


class TestOpenSlot:
    def open_slot(self, slot_id, *, current="current", known=True, open_ids=(), activated=True):
        store = MagicMock()
        store.get_slot.return_value = WindowSlot(slot_id=slot_id) if known else None
        with (
            patch.object(WorkspaceStore, "instance", return_value=store),
            patch.object(workspace_commands.WorkspaceLock, "open_slot_ids", return_value=list(open_ids)) as open_slot_ids,
            patch.object(workspace_commands, "activate_workspace_window", return_value=activated) as activate,
            patch.object(workspace_commands.AppProcess, "new_main") as new_main,
            patch.object(workspace_commands.AppLogger, "info") as info,
        ):
            workspace_commands.open_slot(_Ctx(window(current)), slot_id=slot_id)
        return open_slot_ids, activate, new_main, info

    def test_activates_an_open_workspace(self):
        _, activate, new_main, _ = self.open_slot("s2", open_ids=["s2"])
        activate.assert_called_once_with("s2")
        new_main.assert_not_called()

    def test_spawns_a_closed_workspace(self):
        open_ids, activate, new_main, _ = self.open_slot("s2")
        open_ids.assert_called_once_with(["s2"])
        new_main.assert_called_once_with("--viewer", "--slot", "s2")
        activate.assert_not_called()

    def test_ignores_the_current_window(self):
        open_ids, activate, new_main, _ = self.open_slot("s2", current="s2")
        open_ids.assert_not_called()
        activate.assert_not_called()
        new_main.assert_not_called()

    def test_an_open_workspace_without_a_window_yet_is_logged(self):
        _, activate, new_main, info = self.open_slot("s2", open_ids=["s2"], activated=False)
        activate.assert_called_once_with("s2")
        new_main.assert_not_called()
        info.assert_called_once()

    def test_ignores_an_unknown_workspace(self):
        open_ids, activate, new_main, info = self.open_slot("ghost", known=False)
        open_ids.assert_not_called()
        new_main.assert_not_called()
        info.assert_called_once()


class TestRenameSlot:
    def test_another_window_is_told_and_the_store_written_in_the_background(self, store, background, notices):
        store.save_slot(WindowSlot(slot_id="s2", name="Old"))
        win = window("current")
        workspace_commands.rename_slot(_Ctx(win), slot_id="s2", name="New")
        win.send.assert_called_once_with("slot.renamed", {"slot_id": "s2", "name": "New"}, dst="viewer")
        win.set_slot_name.assert_not_called()
        assert store.get_slot("s2").name == "Old"
        background()
        assert store.get_slot("s2").name == "New"
        notices[0].assert_called_once_with("Workspace slot renamed: New")

    def test_this_window_renames_itself_without_a_broadcast(self, store, background, notices):
        store.save_slot(WindowSlot(slot_id="s2", name="Old"))
        win = window("s2")
        workspace_commands.rename_slot(_Ctx(win), slot_id="s2", name="New")
        win.set_slot_name.assert_called_once_with("New")
        win.send.assert_not_called()

    def test_a_missing_slot_changes_nothing(self, store, background, notices):
        win = window()
        workspace_commands.rename_slot(_Ctx(win), slot_id="missing", name="New")
        assert background.queued == []
        win.send.assert_not_called()
        notices[1].assert_called_once_with("Workspace slot not found")


class TestDeleteSlot:
    def delete(self, store, background, slot_id, open_ids=()):
        with (
            patch.object(workspace_commands.WorkspaceLock, "open_slot_ids", return_value=list(open_ids)),
            patch.object(workspace_commands.WorkspaceLock, "delete_file_if_unused") as delete_file,
        ):
            workspace_commands.delete_slot(_Ctx(window()), slot_id=slot_id)
            background()
        return delete_file

    def test_forgets_the_saved_state_and_its_lock_file(self, store, background, notices):
        store.save_slot(WindowSlot(slot_id="s1"))
        delete_file = self.delete(store, background, "s1")
        assert store.get_slot("s1") is None
        delete_file.assert_called_once_with("s1")
        notices[0].assert_called_once_with("Workspace slot removed from Recent")

    def test_a_missing_slot_changes_nothing(self, store, background, notices):
        delete_file = self.delete(store, background, "missing")
        delete_file.assert_not_called()

    def test_refuses_an_open_workspace(self, store, background, notices):
        store.save_slot(WindowSlot(slot_id="s1"))
        delete_file = self.delete(store, background, "s1", open_ids=["s1"])
        assert store.get_slot("s1") is not None
        delete_file.assert_not_called()
        notices[0].assert_called_once()


class TestOpenNewWindows:
    def test_open_viewer_spawns_the_picker_after_saving(self):
        win = window("s1")
        with patch.object(workspace_commands.AppProcess, "new_main") as new_main:
            workspace_commands.open_viewer(_Ctx(win))
            new_main.assert_not_called()
            win.save_slot.call_args.kwargs["then"]()
        new_main.assert_called_once_with("--viewer", "--pick", "--seed-slot", "s1")

    def test_open_viewer_without_a_window_spawns_the_picker_without_seed(self):
        with patch.object(workspace_commands.AppProcess, "new_main") as new_main:
            workspace_commands.open_viewer(_Ctx())
        new_main.assert_called_once_with("--viewer", "--pick")

    def test_new_workspace_copies_this_window_after_saving(self, store):
        store.save_slot(WindowSlot(slot_id="s1", ui={"window_state": {"g": 1}}))
        win = window("s1")
        with patch.object(workspace_commands.AppProcess, "new_main") as new_main:
            workspace_commands.new_workspace(_Ctx(win))
            assert store.slot_ids() == ["s1"]
            win.save_slot.call_args.kwargs["then"]()
        new_id = new_main.call_args.args[2]
        assert new_main.call_args.args[:2] == ("--viewer", "--slot")
        assert store.get_slot(new_id).ui == {"window_state": {"g": 1}}


class TestMenu:
    def test_registers_open_slot_not_restore_slot(self):
        paths = [item.path for item in workspace_commands.WorkspaceCommands.commands() if hasattr(item, "path")]
        assert "ws.open_slot" in paths
        assert "ws.restore_slot" not in paths

    def test_process_menu_has_open_viewer(self):
        from wafer.builtins.commands.window import WindowRestartCommands

        commands = {item.path: item for item in WindowRestartCommands.commands() if hasattr(item, "path")}
        assert commands["ws.open_viewer"].display == "Open Viewer"
        assert "ws.open_workspace" not in commands
        assert "win.new_window" not in commands

    def test_new_workspace_is_hidden(self):
        assert command("ws.new_workspace").hidden is True

    @pytest.mark.parametrize(("path", "key"), [("ws.show_ui_popup", "ui"), ("ws.show_path_popup", "path"), ("ws.show_filter_popup", "query"), ("ws.show_recent_popup", "recent")])
    def test_popup_commands_open_their_section(self, path, key):
        toolbar = MagicMock()
        command(path).func(_Ctx(WorkspaceToolbarWidget=toolbar))
        toolbar.show_popup.assert_called_once_with(key)

    def test_uses_popup_commands_instead_of_panel_toggle(self):
        from wafer.qt.layout.manager import LayoutManager

        items = workspace_commands.WorkspaceCommands.commands()
        paths = [item.path for item in items if hasattr(item, "path")]
        assert {"ws.show_ui_popup", "ws.show_path_popup", "ws.show_filter_popup", "ws.show_recent_popup", "ws.rename_slot"} <= set(paths)
        assert "ws.reset_panel_layout" not in paths
        assert LayoutManager._command_id("Workspace") not in items
