from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from ...app.viewer.workspace_launch import activate_workspace_window
from ...core.lang.manager import t
from ...core.logs import AppLogger
from ...core.platform.process import AppProcess
from ...core.platform.workspace_lock import WorkspaceLock
from ...plugin.query.composer import CONTAINED_ORDERS, CONTAINED_SEPARATE
from ...core.store.workspace import PathPreset, Preset, QueryPreset, UIPreset, WorkspaceStore
from ...qt.commands.bridge import ActionKit
from ...qt.commands.command.require import require
from ...qt.common.dispatcher import Dispatcher
from ...qt.common.notifier import Notifier
from ...qt.common.thread import utility_pool
from ...qt.widgets.dialogs import ConfirmDialog, InputDialog

_dispatcher: Dispatcher | None = None


def store() -> WorkspaceStore:
    return WorkspaceStore.instance()


def in_background(work: Callable[[], None]) -> None:
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = Dispatcher(utility_pool)
    _dispatcher.post(work)


def ask_name(parent, title: str, default: str = "") -> str:
    return (InputDialog.get_text("Name:", title=title, buttons=("Save", "Cancel"), parent=parent, default=default) or "").strip()


def unique_name(prefix: str, existing: list[str]) -> str:
    used = set(existing)
    i = 1
    while f"{prefix} {i}" in used:
        i += 1
    return f"{prefix} {i}"


@dataclass(frozen=True)
class PresetKind:
    key: str
    label: str
    new_name: str
    preset_class: type[Preset]
    capture: Callable[[object], Preset]

    @property
    def command_prefix(self) -> str:
        return f"{self.key}_preset"


def capture_ui(w) -> UIPreset:
    state = w.ui_coord.capture()
    return UIPreset(window_state=state["window_state"], component_states=state["component_states"])


def capture_path(w) -> PathPreset:
    state = w.path_coord.capture()
    return PathPreset(database_name=state["database_name"], expanded=state["expanded"], selected=state["selected"])


def known_contained_order(value) -> str:
    return value if value in CONTAINED_ORDERS else CONTAINED_SEPARATE


def capture_query(w) -> QueryPreset:
    state = w.query_coord.capture()
    return QueryPreset(bars=state["bars"], sort_by=state["sort_by"], ascending=state["ascending"], contained_order=known_contained_order(state.get("contained_order")))


UI_PRESETS = PresetKind("ui", "UI", "UI", UIPreset, capture_ui)
PATH_PRESETS = PresetKind("path", "Path", "Path", PathPreset, capture_path)
QUERY_PRESETS = PresetKind("query", "Query", "Filter", QueryPreset, capture_query)
PRESET_KINDS = (UI_PRESETS, PATH_PRESETS, QUERY_PRESETS)


def find_preset(kind: PresetKind, preset_id: str):
    preset = store().get_preset(kind.preset_class, preset_id)
    if preset is None:
        Notifier.warning(f"{kind.label} preset not found")
    return preset


def write_preset(kind: PresetKind, preset: Preset, done: str) -> str:
    def work():
        store().save_preset(preset)
        Notifier.info(f"{kind.label} preset {done}: {preset.name}")
        AppLogger.info(f"{kind.label} preset {done}: {preset.name} ({preset.preset_id})")

    in_background(work)
    return preset.preset_id


def overwrite_preset(kind: PresetKind, w, existing: Preset) -> str:
    preset = replace(kind.capture(w), preset_id=existing.preset_id, name=existing.name, created_at=existing.created_at)
    return write_preset(kind, preset, "overwritten")


def save_current_preset(kind: PresetKind, w, name: str) -> str:
    presets = store().list_presets(kind.preset_class)
    name = name.strip() or unique_name(kind.new_name, [p.name for p in presets])
    existing = next((p for p in presets if p.name == name), None)
    if existing is None:
        return write_preset(kind, replace(kind.capture(w), name=name), "saved")
    ok = t("Overwrite")
    if ConfirmDialog.ask(t('Overwrite "{name}"?', name=name), title=ok, buttons=(ok, t("Cancel")), parent=w) != ok:
        return ""
    return overwrite_preset(kind, w, existing)


def rename_preset(kind: PresetKind, w, preset_id: str, name: str) -> None:
    preset = store().get_preset(kind.preset_class, preset_id)
    if preset is None:
        return
    name = name.strip() or ask_name(w, f"Rename {kind.label} Preset", default=preset.name)
    if not name or name == preset.name:
        return

    def work():
        if store().rename_preset(kind.preset_class, preset_id, name):
            Notifier.info(f"Renamed: {name}")
        else:
            Notifier.warning(f"Name already exists: {name}")

    in_background(work)


def delete_preset(kind: PresetKind, preset_id: str) -> None:
    def work():
        if store().delete_preset(kind.preset_class, preset_id):
            Notifier.info(f"{kind.label} preset deleted")

    in_background(work)


@require(w="MainWindow")
def ui_preset_apply(ctx, w, preset_id: str = "", restore_window_state: bool = True):
    preset = find_preset(UI_PRESETS, preset_id)
    if preset is None:
        return
    w.ui_coord.restore({"window_state": preset.window_state, "component_states": preset.component_states}, skip_window_state=not restore_window_state)
    Notifier.info(f"UI preset applied: {preset.name}")


@require(w="MainWindow")
def path_preset_apply(ctx, w, preset_id: str = ""):
    preset = find_preset(PATH_PRESETS, preset_id)
    if preset is None:
        return
    w.path_coord.restore({"database_name": preset.database_name, "expanded": preset.expanded, "selected": preset.selected}, on_complete=w.on_folder_selected)
    Notifier.info(f"Path preset applied: {preset.name}")


@require(w="MainWindow")
def query_preset_apply(ctx, w, preset_id: str = "", mode: str = "replace", restore_sort: bool = True):
    preset = find_preset(QUERY_PRESETS, preset_id)
    if preset is None:
        return
    w.search_row_widget.apply_bars([bar.to_dict() for bar in preset.bars], mode=mode if mode in ("replace", "append") else "replace")
    if restore_sort:
        w.search_row_widget.set_sort(preset.sort_by, preset.ascending)
        w.search_service.set_param("contained_order", known_contained_order(preset.contained_order))
    w.sync_service_from_ui()
    Notifier.info(f"Query preset applied: {preset.name}")


def preset_id_param(kind: PresetKind) -> ActionKit.Param:
    return ActionKit.Param(
        name="preset_id",
        value=lambda: [(p.preset_id, p.name) for p in store().list_presets(kind.preset_class)],
        description="Preset",
        required=True,
        persist=False,
    )


def preset_commands(kind: PresetKind, apply: Callable, apply_params: list[ActionKit.Param]) -> list:
    @require(w="MainWindow")
    def save_current(ctx, w, name: str = "") -> str:
        return save_current_preset(kind, w, name)

    @require(w="MainWindow")
    def rename(ctx, w, preset_id: str = "", name: str = ""):
        rename_preset(kind, w, preset_id, name)

    def delete(ctx, preset_id: str = ""):
        delete_preset(kind, preset_id)

    @require(w="MainWindow")
    def overwrite(ctx, w, preset_id: str = ""):
        existing = find_preset(kind, preset_id)
        if existing is not None:
            overwrite_preset(kind, w, existing)

    prefix, label = kind.command_prefix, kind.label
    return [
        f":{label}",
        ActionKit.Command(path=f"{prefix}.save_current", display=f"Save {label} Preset", func=save_current, params=[ActionKit.Param(name="name", value="")]),
        ActionKit.Command(path=f"{prefix}.apply", display=f"Apply {label} Preset", func=apply, params=[preset_id_param(kind), *apply_params]),
        ActionKit.Command(
            path=f"{prefix}.rename",
            display=f"Rename {label} Preset",
            func=rename,
            params=[preset_id_param(kind), ActionKit.Param(name="name", value="", persist=False)],
        ),
        ActionKit.Command(path=f"{prefix}.delete", display=f"Delete {label} Preset", func=delete, params=[preset_id_param(kind)]),
        ActionKit.Command(path=f"{prefix}.overwrite", display=f"Overwrite {label} Preset", func=overwrite, params=[preset_id_param(kind)]),
    ]


@require(w="MainWindow")
def open_slot(ctx, w, slot_id: str = ""):
    if not slot_id or slot_id == w.slot_id:
        return
    if store().get_slot(slot_id) is None:
        AppLogger.info(f"open_slot: unknown workspace {slot_id}")
        return
    if WorkspaceLock.open_slot_ids([slot_id]):
        if not activate_workspace_window(slot_id):
            AppLogger.info(f"open_slot: workspace is open but its window is not ready yet ({slot_id})")
        return
    AppProcess.new_main("--viewer", "--slot", slot_id)


@require(w="MainWindow")
def rename_slot(ctx, w, slot_id: str = "", name: str = ""):
    slot = store().get_slot(slot_id)
    if slot is None:
        Notifier.warning("Workspace slot not found")
        return
    new_name = name.strip() or ask_name(w, "Rename Workspace Slot", default=slot.name)
    if not new_name or new_name == slot.name:
        return
    if slot_id == w.slot_id:
        w.set_slot_name(new_name)
    else:
        w.send("slot.renamed", {"slot_id": slot_id, "name": new_name}, dst="viewer")

    def work():
        if store().rename_slot(slot_id, new_name):
            Notifier.info(f"Workspace slot renamed: {new_name}")
            AppLogger.info(f"Workspace slot renamed: {new_name} ({slot_id})")

    in_background(work)


def delete_slot(ctx, slot_id: str = ""):
    if store().get_slot(slot_id) is None:
        Notifier.warning("Workspace slot not found")
        return
    if WorkspaceLock.open_slot_ids([slot_id]):
        AppLogger.info(f"workspace slot not deleted, it is open in a window: {slot_id}")
        Notifier.info(t("Close this workspace's window before deleting it"))
        return

    def work():
        if store().delete_slot(slot_id):
            WorkspaceLock.delete_file_if_unused(slot_id)
            Notifier.info("Workspace slot removed from Recent")
            AppLogger.info(f"Workspace slot removed from Recent: {slot_id}")

    in_background(work)


@require(tb="WorkspaceToolbarWidget")
def show_ui_popup(ctx, tb):
    tb.show_popup("ui")


@require(tb="WorkspaceToolbarWidget")
def show_path_popup(ctx, tb):
    tb.show_popup("path")


@require(tb="WorkspaceToolbarWidget")
def show_filter_popup(ctx, tb):
    tb.show_popup("query")


@require(tb="WorkspaceToolbarWidget")
def show_recent_popup(ctx, tb):
    tb.show_popup("recent")


def open_viewer(ctx):
    w = ctx.get_instance("MainWindow")
    if w is None:
        AppProcess.new_main("--viewer", "--pick")
        return
    w.save_slot(then=lambda: AppProcess.new_main("--viewer", "--pick", "--seed-slot", w.slot_id))


@require(w="MainWindow")
def new_workspace(ctx, w):
    w.save_slot(then=lambda: AppProcess.new_main("--viewer", "--slot", store().create_slot_from(w.slot_id)))


class WorkspaceCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.WORKSPACE

    @classmethod
    def commands(cls):
        return [
            ":Workspace",
            ActionKit.Command(path="ws.show_ui_popup", display="UI", func=show_ui_popup),
            ActionKit.Command(path="ws.show_path_popup", display="Path", func=show_path_popup),
            ActionKit.Command(path="ws.show_filter_popup", display="Filter", func=show_filter_popup),
            ActionKit.Command(path="ws.show_recent_popup", display="Recent", func=show_recent_popup),
            ActionKit.Command(path="ws.open_slot", display="Open Workspace Slot", func=open_slot, hidden=True, params=[ActionKit.Param(name="slot_id", value="")]),
            ActionKit.Command(path="ws.new_workspace", display="New Workspace", func=new_workspace, hidden=True),
            ActionKit.Command(
                path="ws.rename_slot",
                display="Rename Workspace Slot",
                func=rename_slot,
                hidden=True,
                params=[ActionKit.Param(name="slot_id", value=""), ActionKit.Param(name="name", value="")],
            ),
            ActionKit.Command(path="ws.delete_slot", display="Delete Workspace Slot", func=delete_slot, hidden=True, params=[ActionKit.Param(name="slot_id", value="")]),
            "-",
            *preset_commands(UI_PRESETS, ui_preset_apply, [ActionKit.Param(name="restore_window_state", value=True)]),
            "-",
            *preset_commands(PATH_PRESETS, path_preset_apply, []),
            "-",
            *preset_commands(
                QUERY_PRESETS,
                query_preset_apply,
                [ActionKit.Param(name="mode", value="replace"), ActionKit.Param(name="restore_sort", value=True)],
            ),
        ]
