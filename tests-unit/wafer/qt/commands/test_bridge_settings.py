import json

import pytest

from wafer.core.common.paths import get_resource_path
from wafer.qt.commands.binding.key.sequence import Key
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.binding.mouse.store import MouseBindingStore
from wafer.qt.commands.binding.store_base import BindingStoreBase
from wafer.qt.commands.bridge import Settings
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.commands.command.state import CommandOptionStore


def _paths(root):
    return {
        "mouse_bindings": root / "binding" / "mouse_bindings.json",
        "key_bindings": root / "binding" / "key_bindings.json",
        "command_options": root / "binding" / "command_options.json",
    }


def _mouse_key(button, click):
    return json.dumps({"button": button, "click": click, "held": [], "modifiers": []}, sort_keys=True)


def _bundled_presets():
    return {p: p.read_bytes() for p in (get_resource_path() / "key_bindings" / "standard.json", get_resource_path() / "mouse_bindings" / "standard.json")}


def test_activate_does_not_write_binding_files(tmp_path, fresh_bindings):
    paths = _paths(tmp_path)
    Settings.configure(**paths)
    Settings.activate()
    assert not any(p.exists() for p in paths.values())


def test_activate_reads_each_binding_file_once(tmp_path, fresh_bindings, monkeypatch):
    loads = []
    original = BindingStoreBase.load_from_file
    monkeypatch.setattr(BindingStoreBase, "load_from_file", lambda self, path: loads.append(path) or original(self, path))
    paths = _paths(tmp_path)
    Settings.configure(**paths)
    Settings.activate()
    assert sorted(loads) == sorted([str(paths["mouse_bindings"]), str(paths["key_bindings"])])


def test_activate_lays_the_user_files_over_the_defaults_and_applies_them(tmp_path, fresh_bindings, scoped_host):
    paths = _paths(tmp_path)
    paths["key_bindings"].parent.mkdir(parents=True)
    paths["key_bindings"].write_text(
        json.dumps({"items": [{"key": {"modifier": "Control", "key": "Q"}, "scopes": {"*": {"id": "fv.next_file", "args": {}}}}, {"key": {"key": "Down"}, "scopes": {"*": None}}]}),
        encoding="utf-8",
    )
    paths["mouse_bindings"].write_text(
        json.dumps({"items": [{"key": {"button": "RIGHT", "click": "SINGLE", "held": [], "modifiers": []}, "scopes": {"*": None}}]}),
        encoding="utf-8",
    )
    Settings.configure(**paths)
    widget = scoped_host.add("PinView")
    Settings.activate()

    keys = KeyBindingStore.instance().get_all()
    assert keys[Key("Control", "Q")]["*"].id == "fv.next_file"
    assert Key("Down") not in keys
    assert Key("Up") in keys
    mouse = {json.dumps(k.to_dict(), sort_keys=True) for k in MouseBindingStore.instance().get_all()}
    assert _mouse_key("LEFT", "SINGLE") in mouse
    assert _mouse_key("RIGHT", "SINGLE") not in mouse
    assert _mouse_key("RIGHT", "SINGLE") not in {json.dumps(k.to_dict(), sort_keys=True) for k in widget.mouse_bindings}
    assert any(p.id == "fv.next_file" for p in widget.key_bindings.values())


def test_commit_writes_the_differences_and_the_options_to_the_configured_files(tmp_path, fresh_bindings):
    paths = _paths(tmp_path)
    presets = _bundled_presets()
    Settings.configure(**paths)
    Settings.activate()
    store = KeyBindingStore.instance()
    data = store.get_all()
    data[Key("Control", "Q")] = {"*": CommandPayload("fv.next_file")}
    store.set_all(data)
    CommandOptionStore.instance().set("fv.next_file", {"step": 2})

    Settings.commit()

    assert json.loads(paths["key_bindings"].read_text(encoding="utf-8")) == {"items": [{"key": {"modifier": "Control", "key": "Q"}, "scopes": {"*": {"id": "fv.next_file", "args": {}}}}]}
    assert json.loads(paths["mouse_bindings"].read_text(encoding="utf-8")) == {"items": []}
    assert json.loads(paths["command_options"].read_text(encoding="utf-8"))["fv.next_file"]["args"] == {"step": 2}
    assert _bundled_presets() == presets


def test_configuring_twice_is_refused_and_keeps_the_first_files(tmp_path, fresh_bindings):
    first = _paths(tmp_path / "first")
    Settings.configure(**first)
    with pytest.raises(RuntimeError):
        Settings.configure(**_paths(tmp_path / "second"))
    Settings.activate()
    Settings.commit()
    assert first["key_bindings"].exists()
    assert first["mouse_bindings"].exists()
    assert not (tmp_path / "second").exists()
    assert BindingManager.instance().key_bindings_path() == str(first["key_bindings"])


def test_activate_and_commit_need_configure_and_never_write_the_bundled_defaults(fresh_bindings):
    presets = _bundled_presets()
    with pytest.raises(RuntimeError):
        Settings.activate()
    with pytest.raises(RuntimeError):
        Settings.commit()
    assert _bundled_presets() == presets
