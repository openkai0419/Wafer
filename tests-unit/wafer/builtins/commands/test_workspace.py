from unittest.mock import MagicMock, call, patch

import pytest

from wafer.builtins.commands import workspace as workspace_commands
from wafer.core.store.workspace import BarSpec, PathPreset, QueryPreset, UIPreset, WindowSlot


class _Ctx:
    def __init__(self, window=None, **instances):
        self._instances = {"MainWindow": window} if window is not None else {}
        self._instances.update(instances)
        self.window = window

    def get_instance(self, name):
        return self._instances.get(name)


class TestWorkspaceCommands:
    def test_ui_preset_apply_can_skip_window_state(self):
        win = MagicMock()
        store = MagicMock()
        store.get_ui_preset.return_value = UIPreset(
            preset_id="p1",
            name="Current",
            window_state={"geometry": "old"},
            component_states={"grid": {"zoom": 1}},
        )

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.ui_preset_apply(_Ctx(win), preset_id="p1", restore_window_state=False)

        win.ui_coord.restore.assert_called_once_with(
            {"window_state": {"geometry": "old"}, "component_states": {"grid": {"zoom": 1}}},
            skip_window_state=True,
        )

    def test_ui_preset_overwrite_uses_current_ui_state(self):
        win = MagicMock()
        win.ui_coord.capture.return_value = {
            "window_state": {"geometry": "new"},
            "component_states": {"grid": {"zoom": 2}},
        }
        store = MagicMock()
        store.get_ui_preset.return_value = UIPreset(preset_id="p1", name="Current")
        store.update_ui_preset.return_value = True

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.ui_preset_overwrite(_Ctx(win), preset_id="p1")

        store.update_ui_preset.assert_called_once_with(
            "p1",
            {"geometry": "new"},
            {"grid": {"zoom": 2}},
        )

    def test_query_preset_apply_restores_sort_when_requested(self):
        win = MagicMock()
        store = MagicMock()
        store.get_query_preset.return_value = QueryPreset(
            preset_id="q1",
            name="Filter",
            bars=[BarSpec(filter="text", params={"keywords": "cat"})],
            sort_by="name",
            ascending=True,
        )

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.query_preset_apply(_Ctx(win), preset_id="q1", restore_sort=True)

        win.search_row_widget.set_sort.assert_called_once_with("name", True)

    def test_query_preset_apply_skips_sort_when_not_requested(self):
        win = MagicMock()
        store = MagicMock()
        store.get_query_preset.return_value = QueryPreset(
            preset_id="q1",
            name="Filter",
            bars=[BarSpec(filter="text", params={"keywords": "cat"})],
            sort_by="name",
            ascending=True,
        )

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.query_preset_apply(_Ctx(win), preset_id="q1", restore_sort=False)

        win.search_row_widget.set_sort.assert_not_called()

    def test_query_preset_overwrite_always_saves_sort_fields(self):
        win = MagicMock()
        win.query_coord.capture.return_value = {
            "bars": [{"filter": "text", "params": {"keywords": "dog"}}],
            "sort_by": "path",
            "ascending": False,
        }
        store = MagicMock()
        store.get_query_preset.return_value = QueryPreset(preset_id="q1", name="Filter")
        store.update_query_preset.return_value = True

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.query_preset_overwrite(_Ctx(win), preset_id="q1")

        args = store.update_query_preset.call_args[0]
        assert args[0] == "q1"
        assert args[2] == "path"
        assert args[3] is False

    def open_slot(self, slot_id, *, current="current", known=True, open_ids=frozenset(), activated=True):
        win = MagicMock()
        win.slot_id = current
        store = MagicMock()
        store.get_slot.return_value = WindowSlot(slot_id=slot_id) if known else None
        with (
            patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store),
            patch.object(workspace_commands.WorkspaceLock, "open_slot_ids", return_value=set(open_ids)) as open_slot_ids,
            patch.object(workspace_commands, "activate_workspace_window", return_value=activated) as activate,
            patch.object(workspace_commands.AppProcess, "new_main") as new_main,
            patch.object(workspace_commands.AppLogger, "info") as info,
        ):
            workspace_commands.open_slot(_Ctx(win), slot_id=slot_id)
        return open_slot_ids, activate, new_main, info

    def test_open_slot_activates_open_workspace(self):
        _, activate, new_main, _ = self.open_slot("s2", open_ids={"s2"})
        activate.assert_called_once_with("s2")
        new_main.assert_not_called()

    def test_open_slot_spawns_closed_workspace(self):
        open_ids, activate, new_main, _ = self.open_slot("s2")
        open_ids.assert_called_once_with(["s2"])
        new_main.assert_called_once_with("--viewer", "--slot", "s2")
        activate.assert_not_called()

    def test_open_slot_ignores_current_window(self):
        open_ids, activate, new_main, _ = self.open_slot("s2", current="s2")
        open_ids.assert_not_called()
        activate.assert_not_called()
        new_main.assert_not_called()

    def test_open_slot_without_owner_window_logs_and_does_nothing(self):
        _, activate, new_main, info = self.open_slot("s2", open_ids={"s2"}, activated=False)
        activate.assert_called_once_with("s2")
        new_main.assert_not_called()
        info.assert_called_once()

    def test_open_slot_ignores_an_unknown_workspace(self):
        open_ids, activate, new_main, info = self.open_slot("ghost", known=False)
        open_ids.assert_not_called()
        activate.assert_not_called()
        new_main.assert_not_called()
        info.assert_called_once()

    def test_workspace_menu_registers_open_slot_not_restore_slot(self):
        paths = [item.path for item in workspace_commands.WorkspaceCommands.commands() if hasattr(item, "path")]
        assert "ws.open_slot" in paths
        assert "ws.restore_slot" not in paths

    def test_rename_slot_updates_store(self):
        win = MagicMock()
        store = MagicMock()
        store.get_slot.return_value = WindowSlot(slot_id="slot1", name="Old")
        store.rename_slot.return_value = True

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.rename_slot(_Ctx(win), slot_id="slot1", name="New")

        store.rename_slot.assert_called_once_with("slot1", "New")

    def test_rename_slot_broadcasts_rename(self):
        win = MagicMock()
        win.slot_id = "current"
        store = MagicMock()
        store.get_slot.return_value = WindowSlot(slot_id="s2", name="Old")
        store.rename_slot.return_value = True

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.rename_slot(_Ctx(win), slot_id="s2", name="New")

        win._bridge.node.send.assert_called_once_with("slot.renamed", {"slot_id": "s2", "name": "New"}, dst="viewer")
        win._update_title.assert_not_called()

    def test_rename_current_slot_updates_own_title_without_broadcast(self):
        win = MagicMock()
        win.slot_id = "s2"
        win._slot_entry = WindowSlot(slot_id="s2", name="Old")
        store = MagicMock()
        store.get_slot.return_value = WindowSlot(slot_id="s2", name="Old")
        store.rename_slot.return_value = True

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.rename_slot(_Ctx(win), slot_id="s2", name="New")

        assert win._slot_entry.name == "New"
        win._update_title.assert_called_once_with()
        win._bridge.node.send.assert_not_called()

    def test_rename_slot_missing_does_not_mutate_store(self):
        win = MagicMock()
        store = MagicMock()
        store.get_slot.return_value = None

        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            workspace_commands.rename_slot(_Ctx(win), slot_id="missing", name="New")

        store.rename_slot.assert_not_called()

    def delete_slot(self, slot_id, *, known=True, open_ids=frozenset()):
        store = MagicMock()
        store.get_slot.return_value = WindowSlot(slot_id=slot_id) if known else None
        store.forget_slot_snapshot.return_value = True
        with (
            patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store),
            patch.object(workspace_commands.WorkspaceLock, "open_slot_ids", return_value=set(open_ids)),
            patch.object(workspace_commands.WorkspaceLock, "delete_file_if_unused") as delete_file,
            patch.object(workspace_commands.Notifier, "info") as notify,
        ):
            workspace_commands.delete_slot(_Ctx(MagicMock()), slot_id=slot_id)
        return store, delete_file, notify

    def test_delete_slot_forgets_saved_snapshot_and_its_lock_file(self):
        store, delete_file, _ = self.delete_slot("slot1")
        store.forget_slot_snapshot.assert_called_once_with("slot1")
        store.get_active_slot_ids.assert_not_called()
        delete_file.assert_called_once_with("slot1")

    def test_delete_slot_missing_does_not_mutate_store(self):
        store, delete_file, _ = self.delete_slot("missing", known=False)
        store.forget_slot_snapshot.assert_not_called()
        delete_file.assert_not_called()

    def test_delete_slot_refuses_an_open_workspace(self):
        store, delete_file, notify = self.delete_slot("slot1", open_ids={"slot1"})
        store.forget_slot_snapshot.assert_not_called()
        delete_file.assert_not_called()
        notify.assert_called_once()

    def test_open_viewer_saves_then_spawns_picker(self):
        win = MagicMock()
        win.slot_id = "s1"
        order = MagicMock()
        order.attach_mock(win._save_slot, "save")
        with patch.object(workspace_commands.AppProcess, "new_main") as new_main:
            order.attach_mock(new_main, "spawn")
            workspace_commands.open_viewer(_Ctx(win))

        assert order.mock_calls == [
            call.save(),
            call.spawn("--viewer", "--pick", "--seed-slot", "s1"),
        ]

    def test_open_viewer_without_a_window_spawns_picker_without_seed(self):
        with patch.object(workspace_commands.AppProcess, "new_main") as new_main:
            workspace_commands.open_viewer(_Ctx())

        new_main.assert_called_once_with("--viewer", "--pick")

    def test_process_menu_has_open_viewer(self):
        from wafer.builtins.commands.window import WindowRestartCommands

        commands = {item.path: item for item in WindowRestartCommands.commands() if hasattr(item, "path")}
        assert commands["ws.open_viewer"].display == "Open Viewer"
        assert "ws.open_workspace" not in commands
        assert "win.new_window" not in commands

    def test_new_workspace_saves_then_opens_a_copy_of_this_window(self):
        win = MagicMock()
        win.slot_id = "s1"
        store = MagicMock()
        store.create_slot_from.return_value = "new1"
        order = MagicMock()
        order.attach_mock(win._save_slot, "save")
        order.attach_mock(store.create_slot_from, "create")
        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store), patch.object(workspace_commands.AppProcess, "new_main") as new_main:
            order.attach_mock(new_main, "spawn")
            workspace_commands.new_workspace(_Ctx(win))

        assert order.mock_calls == [
            call.save(),
            call.create("s1"),
            call.spawn("--viewer", "--slot", "new1"),
        ]

    def test_workspace_menu_registers_new_workspace_as_hidden(self):
        commands = {item.path: item for item in workspace_commands.WorkspaceCommands.commands() if hasattr(item, "path")}
        assert commands["ws.new_workspace"].hidden is True

    def test_workspace_menu_uses_popup_commands_instead_of_panel_toggle(self):
        from wafer.qt.layout.manager import LayoutManager

        items = workspace_commands.WorkspaceCommands.commands()
        paths = [item.path for item in items if hasattr(item, "path")]
        assert "ws.show_ui_popup" in paths
        assert "ws.show_path_popup" in paths
        assert "ws.show_filter_popup" in paths
        assert "ws.show_recent_popup" in paths
        assert "ws.rename_slot" in paths
        assert "ws.reset_panel_layout" not in paths
        assert LayoutManager._command_id("Workspace") not in items


class TestSavePresetWithExistingName:
    def save(self, answer, name="Work"):
        win = MagicMock()
        win.ui_coord.capture.return_value = {"window_state": {"geometry": "new"}, "component_states": {}}
        store = MagicMock()
        store.list_ui_presets.return_value = [UIPreset(preset_id="p1", name="Work")]
        store.update_ui_preset.return_value = True
        with (
            patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store),
            patch.object(workspace_commands.ConfirmDialog, "ask", return_value=answer) as ask,
        ):
            result = workspace_commands.ui_preset_save_current(_Ctx(win), name=name)
        return store, ask, result

    def test_confirmed_save_overwrites_the_preset_with_that_name(self):
        store, ask, result = self.save(workspace_commands.t("Overwrite"))
        ask.assert_called_once()
        store.save_ui_preset.assert_not_called()
        store.update_ui_preset.assert_called_once_with("p1", {"geometry": "new"}, {})
        assert result == "p1"

    def test_cancelled_save_changes_nothing(self):
        store, _, result = self.save(workspace_commands.t("Cancel"))
        store.save_ui_preset.assert_not_called()
        store.update_ui_preset.assert_not_called()
        assert result == ""

    def test_new_name_saves_without_asking(self):
        store, ask, _ = self.save(None, name="Home")
        ask.assert_not_called()
        assert store.save_ui_preset.call_args[0][0].name == "Home"


class TestPresetIdParam:
    def params(self, path):
        meta = next(i for i in workspace_commands.WorkspaceCommands.commands() if getattr(i, "path", "") == path)
        return {p.name: p for p in meta.params}

    @pytest.mark.parametrize("kind", ["ui", "path", "query"])
    @pytest.mark.parametrize("action", ["apply", "rename", "delete", "overwrite"])
    def test_menu_lists_presets_by_name_and_passes_the_id(self, kind, action, tmp_path):
        store = workspace_commands.WorkspaceStore(str(tmp_path / "workspace.json"))
        preset_cls = {"ui": UIPreset, "path": PathPreset, "query": QueryPreset}[kind]
        for preset_id in ("p1", "p2"):
            getattr(store, f"save_{kind}_preset")(preset_cls(preset_id=preset_id, name="Work"))
        param = self.params(f"{kind}_preset.{action}")["preset_id"]
        with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
            assert param.choice_items() == [("p1", "Work"), ("p2", "Work")]
            assert param.is_value_satisfied("p2") is True
            assert param.is_value_satisfied("") is False
        assert param.required is True
        assert param.persist is False

    @pytest.mark.parametrize("kind", ["ui", "path", "query"])
    def test_rename_does_not_remember_the_new_name(self, kind):
        assert self.params(f"{kind}_preset.rename")["name"].persist is False


PRESET_CLASSES = {"ui": UIPreset, "path": PathPreset, "query": QueryPreset}
PRESET_LABELS = {"ui": "UI", "path": "Path", "query": "Query"}


@pytest.fixture
def notices():
    with patch.object(workspace_commands.Notifier, "info") as info:
        yield info


def preset_store(kind):
    store = MagicMock()
    getattr(store, f"get_{kind}_preset").return_value = PRESET_CLASSES[kind](preset_id="p1", name="Old")
    getattr(store, f"rename_{kind}_preset").return_value = True
    return store


@pytest.mark.parametrize("kind", ["ui", "path", "query"])
def test_applying_a_preset_tells_the_user(kind, notices):
    with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=preset_store(kind)):
        getattr(workspace_commands, f"{kind}_preset_apply")(_Ctx(MagicMock()), preset_id="p1")

    notices.assert_called_once_with(f"{PRESET_LABELS[kind]} preset applied: Old")


@pytest.mark.parametrize("kind", ["ui", "path", "query"])
def test_renaming_a_preset_tells_the_user(kind, notices):
    with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=preset_store(kind)):
        getattr(workspace_commands, f"{kind}_preset_rename")(_Ctx(MagicMock()), preset_id="p1", name="New")

    notices.assert_called_once_with("Renamed: New")


def test_renaming_a_workspace_slot_tells_the_user(notices):
    store = MagicMock()
    store.get_slot.return_value = WindowSlot(slot_id="s2", name="Old")
    store.rename_slot.return_value = True

    with patch.object(workspace_commands.WorkspaceStore, "instance", return_value=store):
        workspace_commands.rename_slot(_Ctx(MagicMock()), slot_id="s2", name="New")

    notices.assert_called_once_with("Workspace slot renamed: New")
