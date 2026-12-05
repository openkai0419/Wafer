from __future__ import annotations


from ....core.common.paths import get_resource_path

_mouse_preset: str = "standard"
_key_preset: str = "standard"


def get_mouse_preset_path() -> str:
    return str(get_resource_path() / "mouse_bindings" / f"{_mouse_preset}.json")


def get_key_preset_path() -> str:
    return str(get_resource_path() / "key_bindings" / f"{_key_preset}.json")
