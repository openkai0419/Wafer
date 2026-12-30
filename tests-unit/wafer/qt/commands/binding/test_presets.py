import pytest

from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.mouse.store import MouseBindingStore
from wafer.qt.commands.command.core import CommandRegistry


@pytest.mark.parametrize("store_class", [KeyBindingStore, MouseBindingStore])
def test_every_global_binding_of_the_standard_preset_names_a_registered_command(fresh_bindings, tmp_path, store_class):
    store = store_class.instance()
    store.load_from_file(str(tmp_path / "missing.json"))
    preset = store.get_all()
    registry = CommandRegistry.instance()

    assert preset
    assert [scopes["*"].id for scopes in preset.values() if "*" in scopes and not registry.has_command(scopes["*"].id)] == []
