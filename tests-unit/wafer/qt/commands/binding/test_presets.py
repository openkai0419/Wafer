from pathlib import Path

from wafer.core.common.paths import get_resource_path
from wafer.qt.commands.binding.key.sequence import KeySequence
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.mouse.types import MouseActionKey
from wafer.qt.commands.binding.mouse.store import MouseBindingStore
from wafer.qt.commands.binding.presets import get_key_preset_path, get_mouse_preset_path
from wafer.qt.commands.command.core import CommandRegistry


def test_the_standard_presets_are_read_from_the_resources():
    assert Path(get_mouse_preset_path()) == get_resource_path() / "mouse_bindings" / "standard.json"
    assert Path(get_key_preset_path()) == get_resource_path() / "key_bindings" / "standard.json"


def test_preset_mouse_bindings_load():
    data = MouseBindingStore.instance()._seed_data()
    assert data
    assert all(isinstance(k, MouseActionKey) for k in data.keys())


def test_preset_key_bindings_load():
    data = KeyBindingStore.instance()._seed_data()
    assert data
    assert all(isinstance(k, KeySequence) for k in data.keys())


def test_preset_key_bindings_reference_registered_commands():
    data = KeyBindingStore.instance()._seed_data()
    registry = CommandRegistry.instance()

    validated_keys = [
        KeySequence(["Down"]),
        KeySequence(["Del"]),
        KeySequence(["Control", "A"]),
        KeySequence(["Up"]),
        KeySequence(["1"]),
        KeySequence(["Control", "X"]),
        KeySequence(["Control", "V"]),
        KeySequence(["Control", "C"]),
        KeySequence(["K"]),
        KeySequence(["Control", "N"]),
        KeySequence(["Space"]),
    ]
    missing = [data[key]["*"].id for key in validated_keys if registry.get_command(data[key]["*"].id) is None]
    assert missing == []
