from __future__ import annotations

from typing import Any

from ...core.logs import AppLogger
from ...core.store.workspace import WorkspaceStore

RENAMED_PANELS = {"Grid View": "GridViewer", "Content Viewer": "FileViewer", "Meta Viewer": "MetaViewer"}


def with_new_names(value: Any) -> Any:
    if isinstance(value, dict):
        return {RENAMED_PANELS.get(key, key): with_new_names(item) for key, item in value.items()}
    if isinstance(value, list):
        return [with_new_names(item) for item in value]
    return RENAMED_PANELS.get(value, value) if isinstance(value, str) else value


def rename_saved_panels(store: WorkspaceStore) -> None:
    """Rewrite the layouts of windows and UI presets saved under the old panel names; writes nothing when there are none."""

    def change(raw):
        renamed = 0
        for ui in [*(slot.get("ui") for slot in raw["slots"].values()), *raw["ui_presets"].values()]:
            states = (ui or {}).get("component_states") or {}
            layout = states.get("layout")
            new_layout = with_new_names(layout)
            if new_layout != layout:
                states["layout"] = new_layout
                renamed += 1
        return renamed or False

    if renamed := store.update(change):
        AppLogger.info(f"renamed the panels in {renamed} saved layout(s)")
