from __future__ import annotations

import copy
import os
import uuid
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime
from typing import Any, ClassVar, TypeVar

from ..common.atomic_file import retry_while_in_use
from ..common.json_io import read_json_file, write_json_file
from ..common.paths import resolve_data_path
from ..logs import AppLogger
from ..platform.process_lock import file_lock
from ..platform.workspace_lock import WorkspaceLock

STORE_FILENAME = "workspace.json"

RecordT = TypeVar("RecordT", bound="Record")
PresetT = TypeVar("PresetT", bound="Preset")


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Record:
    """A dataclass stored as a JSON object; unknown and null keys fall back to the field defaults."""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls: type[RecordT], data: Any) -> RecordT:
        if not isinstance(data, dict):
            return cls()
        names = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in names and value is not None})


@dataclass
class BarSpec(Record):
    filter: str = "text"
    params: dict[str, Any] = field(default_factory=dict)
    op: str | None = None
    enabled: bool = True


@dataclass
class Preset(Record):
    BUCKET: ClassVar[str] = ""

    preset_id: str = field(default_factory=new_id)
    name: str = ""
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)


@dataclass
class UIPreset(Preset):
    BUCKET: ClassVar[str] = "ui_presets"

    window_state: dict[str, Any] = field(default_factory=dict)
    component_states: dict[str, Any] = field(default_factory=dict)


@dataclass
class PathPreset(Preset):
    BUCKET: ClassVar[str] = "path_presets"

    database_name: str = ""
    expanded: list[str] = field(default_factory=list)
    selected: list[str] = field(default_factory=list)


@dataclass
class QueryPreset(Preset):
    BUCKET: ClassVar[str] = "query_presets"

    bars: list[BarSpec] = field(default_factory=list)
    sort_by: str = "none"
    ascending: bool = False
    contained_order: str = "separate"

    def __post_init__(self):
        self.bars = [bar if isinstance(bar, BarSpec) else BarSpec.from_dict(bar) for bar in self.bars]


PRESET_CLASSES: tuple[type[Preset], ...] = (UIPreset, PathPreset, QueryPreset)


@dataclass
class WindowSlot(Record):
    slot_id: str = field(default_factory=new_id)
    name: str = ""
    ui: dict[str, Any] = field(default_factory=dict)
    path: dict[str, Any] = field(default_factory=dict)
    query: dict[str, Any] = field(default_factory=dict)
    updated_at: str = field(default_factory=now_iso)


EMPTY_STORE: dict[str, Any] = {
    **{cls.BUCKET: {} for cls in PRESET_CLASSES},
    "slots": {},
    "restore_slot_ids": [],
    "restore_webui": False,
}


def with_defaults(data: Any) -> dict[str, Any]:
    raw = data if isinstance(data, dict) else {}
    for key, default in EMPTY_STORE.items():
        raw.setdefault(key, copy.copy(default))
    return raw


def ids_newest_first(slots: dict[str, Any]) -> list[str]:
    return sorted(slots, key=lambda slot_id: slots[slot_id].get("updated_at", ""), reverse=True)


class WorkspaceStore:
    """Presets and the saved state of each Workspace window, in one JSON file shared by all processes."""

    _instance: WorkspaceStore | None = None

    @classmethod
    def instance(cls) -> WorkspaceStore:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self, path: str | None = None):
        self.path = path or resolve_data_path(STORE_FILENAME)
        self.lock_path = self.path + ".lock"
        self.listeners: list[Callable[[], None]] = []

    def add_listener(self, listener: Callable[[], None]) -> None:
        """Called after this process writes the store, on the thread that wrote it."""
        self.listeners.append(listener)

    def remove_listener(self, listener: Callable[[], None]) -> None:
        if listener in self.listeners:
            self.listeners.remove(listener)

    def load(self) -> dict[str, Any]:
        return with_defaults(read_json_file(self.path, default=None))

    def update(self, change: Callable[[dict[str, Any]], Any]) -> Any:
        """Run `change` on the stored data under the file lock and write it, unless `change` returns False."""
        with file_lock(self.lock_path):
            data = read_json_file(self.path, default=None)
            if not isinstance(data, dict) and os.path.exists(self.path):
                self.set_aside_unreadable()
            raw = with_defaults(data)
            result = change(raw)
            if result is not False:
                write_json_file(self.path, raw)
        if result is not False:
            self.notify_listeners()
        return result

    def notify_listeners(self) -> None:
        for listener in list(self.listeners):
            try:
                listener()
            except Exception as e:
                AppLogger.warning("a workspace store listener failed", exc=e)

    def set_aside_unreadable(self) -> None:
        broken = self.path + ".broken"
        retry_while_in_use(lambda: os.replace(self.path, broken))
        AppLogger.warning(f"{self.path} could not be read; moved it to {broken} and started from empty presets and windows")

    # --- Presets ---
    def list_presets(self, cls: type[PresetT]) -> list[PresetT]:
        return [cls.from_dict(data) for data in self.load()[cls.BUCKET].values()]

    def all_presets(self) -> dict[type[Preset], list[Preset]]:
        raw = self.load()
        return {cls: [cls.from_dict(data) for data in raw[cls.BUCKET].values()] for cls in PRESET_CLASSES}

    def get_preset(self, cls: type[PresetT], preset_id: str) -> PresetT | None:
        data = self.load()[cls.BUCKET].get(preset_id)
        return cls.from_dict(data) if data else None

    def save_preset(self, preset: Preset) -> None:
        preset.updated_at = now_iso()

        def change(raw):
            raw[preset.BUCKET][preset.preset_id] = preset.to_dict()

        self.update(change)

    def delete_preset(self, cls: type[Preset], preset_id: str) -> bool:
        return self.update(lambda raw: raw[cls.BUCKET].pop(preset_id, None) is not None)

    def rename_preset(self, cls: type[Preset], preset_id: str, name: str) -> bool:
        def change(raw):
            bucket = raw[cls.BUCKET]
            taken = any(other_id != preset_id and data.get("name") == name for other_id, data in bucket.items())
            if preset_id not in bucket or taken:
                return False
            bucket[preset_id] = {**bucket[preset_id], "name": name, "updated_at": now_iso()}
            return True

        return self.update(change)

    # --- Workspace windows ---
    def get_slot(self, slot_id: str) -> WindowSlot | None:
        data = self.load()["slots"].get(slot_id)
        return WindowSlot.from_dict(data) if data else None

    def slot_ids(self) -> list[str]:
        return ids_newest_first(self.load()["slots"])

    def list_slots(self) -> list[WindowSlot]:
        slots = self.load()["slots"]
        return [WindowSlot.from_dict(slots[slot_id]) for slot_id in ids_newest_first(slots)]

    def list_recent_slots(self, limit: int) -> list[WindowSlot]:
        return self.list_slots()[: max(0, limit)]

    def latest_slot_id(self) -> str | None:
        return next(iter(self.slot_ids()), None)

    def open_slot_ids(self) -> list[str]:
        """Workspaces open in a window now, newest first."""
        return WorkspaceLock.open_slot_ids(self.slot_ids())

    def get_last_used_database_name(self) -> str:
        slots = self.list_slots()
        return str(slots[0].path.get("database_name") or "") if slots else ""

    def save_slot(self, slot: WindowSlot) -> None:
        """Save a window's state; a name given from another window's Recent list is kept."""
        slot.updated_at = now_iso()

        def change(raw):
            data = slot.to_dict()
            stored_name = (raw["slots"].get(slot.slot_id) or {}).get("name")
            if stored_name:
                data["name"] = stored_name
            raw["slots"][slot.slot_id] = data

        self.update(change)

    def rename_slot(self, slot_id: str, name: str) -> bool:
        def change(raw):
            data = raw["slots"].get(slot_id)
            if data is None:
                return False
            raw["slots"][slot_id] = {**data, "name": name.strip(), "updated_at": now_iso()}
            return True

        return self.update(change)

    def delete_slot(self, slot_id: str) -> bool:
        return self.update(lambda raw: raw["slots"].pop(slot_id, None) is not None)

    def create_slot_from(self, template_slot_id: str | None) -> str:
        """A new Workspace with the UI and database of the template, without its folders and filters."""

        def change(raw):
            entry = WindowSlot()
            template = raw["slots"].get(template_slot_id) if template_slot_id else None
            if template:
                source = WindowSlot.from_dict(template)
                entry.ui = source.ui
                if "database_name" in source.path:
                    entry.path = {"database_name": source.path["database_name"]}
            raw["slots"][entry.slot_id] = entry.to_dict()
            return entry.slot_id

        return self.update(change)

    # --- What to open at the next start ---
    def get_restore_slot_ids(self) -> list[str]:
        raw = self.load()
        return [slot_id for slot_id in raw["restore_slot_ids"] if slot_id in raw["slots"]]

    def set_restore_slot_ids(self, slot_ids: Iterable[str]) -> None:
        ids = list(slot_ids)

        def change(raw):
            raw["restore_slot_ids"] = ids

        self.update(change)

    def get_restore_webui(self) -> bool:
        return bool(self.load()["restore_webui"])

    def record_windows(self, *, joined: Iterable[str] = (), open_now: list[str] | None = None, webui: bool | None = None) -> bool:
        """Add joined windows to the restore list, replace it with `open_now` when given, and set whether the WebUI window
        reopens; writes only if something changed."""

        def change(raw):
            restore = list(raw["restore_slot_ids"])
            restore += [slot_id for slot_id in dict.fromkeys(joined) if slot_id not in restore]
            if open_now:
                restore = list(open_now)
            changed = restore != raw["restore_slot_ids"]
            raw["restore_slot_ids"] = restore
            if webui is not None and raw["restore_webui"] != webui:
                raw["restore_webui"] = webui
                changed = True
            return changed

        return self.update(change)
