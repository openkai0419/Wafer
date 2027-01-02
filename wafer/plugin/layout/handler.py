from __future__ import annotations

from ..kinds import PLUGIN_KIND_LAYOUT
from ..registry import PluginRegistry

layout_registry = PluginRegistry(PLUGIN_KIND_LAYOUT)


def layout_name_in_use(mode: str) -> str:
    return mode if layout_registry.get(mode) else "justified"
