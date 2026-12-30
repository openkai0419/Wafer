import json

import pytest

from wafer.qt.commands.binding.store_base import BindingStoreBase, resolve_for_widget
from wafer.qt.commands.binding.key.sequence import KeySequence
from wafer.qt.commands.command.payload import CommandPayload


class _TestStore(BindingStoreBase[KeySequence]):
    key_type = KeySequence
    seed_path = ""

    def _seed_file_path(self):
        return self.seed_path


SEED = {
    KeySequence(["A"]): {"*": CommandPayload("cmd.a")},
    KeySequence(["B"]): {"*": CommandPayload("cmd.b", {"x": 1})},
    KeySequence(["C"]): {"*": CommandPayload("cmd.c"), "Grid": CommandPayload("cmd.c_grid")},
}


def items(data):
    return [{"key": key.to_dict(), "scopes": {scope: payload.to_dict() if payload else None for scope, payload in scopes.items()}} for key, scopes in data.items()]


def as_dicts(data):
    return {str(key): {scope: payload.to_dict() for scope, payload in scopes.items()} for key, scopes in data.items()}


@pytest.fixture
def store(tmp_path, monkeypatch):
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"items": items(SEED)}), encoding="utf-8")
    monkeypatch.setattr(_TestStore, "_instance", None)
    monkeypatch.setattr(_TestStore, "seed_path", str(seed))
    return _TestStore.instance()


class TestResolveForWidget:
    def test_widget_scope_overrides_global(self):
        data = {
            KeySequence(["A"]): {
                "*": CommandPayload("cmd.global"),
                "Viewer": CommandPayload("cmd.viewer"),
            },
        }
        result = resolve_for_widget(data, "Viewer")
        assert result[KeySequence(["A"])].id == "cmd.viewer"

    def test_unknown_widget_falls_back_to_global(self):
        data = {
            KeySequence(["A"]): {
                "*": CommandPayload("cmd.global"),
                "Viewer": CommandPayload("cmd.viewer"),
            },
        }
        result = resolve_for_widget(data, "Unknown")
        assert result[KeySequence(["A"])].id == "cmd.global"

    def test_no_matching_scope(self):
        data = {
            KeySequence(["A"]): {"Viewer": CommandPayload("cmd.viewer")},
        }
        result = resolve_for_widget(data, "Unknown")
        assert KeySequence(["A"]) not in result

    def test_empty_data(self):
        assert resolve_for_widget({}, "Viewer") == {}

    def test_multiple_keys(self):
        data = {
            KeySequence(["A"]): {"*": CommandPayload("cmd.a")},
            KeySequence(["B"]): {"Grid": CommandPayload("cmd.b")},
        }
        result = resolve_for_widget(data, "Grid")
        assert result[KeySequence(["A"])].id == "cmd.a"
        assert result[KeySequence(["B"])].id == "cmd.b"


class TestBindingStoreBaseSetAll:
    def test_set_all_invalid_key_type_raises(self, store):
        with pytest.raises(TypeError, match="KeySequence"):
            store.set_all({("Control", "A"): {"*": CommandPayload("cmd.a")}})

    def test_set_all_replaces(self, store):
        store.set_all({KeySequence(["A"]): {"*": CommandPayload("cmd.a")}})
        store.set_all({KeySequence(["B"]): {"*": CommandPayload("cmd.b")}})
        data = store.get_all()
        assert KeySequence(["A"]) not in data
        assert KeySequence(["B"]) in data


class TestSaveAndLoad:
    def test_saving_writes_only_what_differs_from_the_seed(self, store, tmp_path):
        store.set_all({
            KeySequence(["A"]): {"*": CommandPayload("cmd.a", {})},
            KeySequence(["B"]): {"*": CommandPayload("cmd.b", {"x": 2})},
            KeySequence(["C"]): {"*": CommandPayload("cmd.c")},
            KeySequence(["D"]): {"*": CommandPayload("cmd.d")},
        })
        path = tmp_path / "bindings.json"
        store.save_to_file(str(path))

        saved = {item["key"]["key"]: item["scopes"] for item in json.loads(path.read_text(encoding="utf-8"))["items"]}
        assert saved == {
            "B": {"*": {"id": "cmd.b", "args": {"x": 2}}},
            "C": {"Grid": None},
            "D": {"*": {"id": "cmd.d", "args": {}}},
        }

    def test_loading_what_was_saved_restores_the_same_bindings(self, store, tmp_path):
        current = {
            KeySequence(["B"]): {"*": CommandPayload("cmd.b", {"x": 2}), "Grid": CommandPayload("cmd.b_grid")},
            KeySequence(["Control", "D"]): {"*": CommandPayload("cmd.d")},
        }
        store.set_all(current)
        path = tmp_path / "bindings.json"
        store.save_to_file(str(path))
        store.set_all({})

        assert store.load_from_file(str(path)) is True
        assert as_dicts(store.get_all()) == as_dicts(current)

    def test_loading_skips_entries_it_cannot_read(self, store, tmp_path):
        path = tmp_path / "bindings.json"
        path.write_text(json.dumps({"items": [
            "not a dict",
            {"key": {"bad": "format"}, "scopes": {"*": {"id": "cmd.x"}}},
            {"scopes": {"*": {"id": "cmd.y"}}},
            *items({KeySequence(["A"]): {"*": None}}),
        ]}), encoding="utf-8")

        assert store.load_from_file(str(path)) is True
        assert as_dicts(store.get_all()) == as_dicts({k: v for k, v in SEED.items() if k != KeySequence(["A"])})

    @pytest.mark.parametrize("content", [None, "not json", '{"data": []}'])
    def test_a_file_that_cannot_be_loaded_falls_back_to_the_seed(self, store, tmp_path, content):
        path = tmp_path / "bindings.json"
        if content is not None:
            path.write_text(content, encoding="utf-8")
        store.set_all({KeySequence(["Z"]): {"*": CommandPayload("cmd.stale")}})

        assert store.load_from_file(str(path)) is False
        assert as_dicts(store.get_all()) == as_dicts(SEED)
