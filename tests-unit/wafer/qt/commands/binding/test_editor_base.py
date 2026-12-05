from unittest.mock import MagicMock

from wafer.qt.commands.binding.editors_common import BindingEditorBase, DraftOverlay
from wafer.qt.commands.command.payload import CommandPayload


def _pay(name: str) -> CommandPayload:
    return CommandPayload(name, {})


def _make_store(data=None):
    store = MagicMock()
    store.get_all.return_value = dict(data or {})
    store.save_to_file = MagicMock()
    store._seed_data.return_value = {}
    store.set_all = MagicMock()
    return store


class TestMergedData:
    def test_returns_store_data_when_no_draft(self, qtbot):
        store = _make_store({"k1": {"*": _pay("cmd1")}})
        editor = BindingEditorBase.__new__(BindingEditorBase)
        editor.scopes = ["viewer"]
        editor._store = store
        editor._draft = DraftOverlay()
        result = editor._merged_data()
        assert "k1" in result
        assert result["k1"]["*"].id == "cmd1"

    def test_draft_overrides_store(self, qtbot):
        store = _make_store({"k1": {"*": _pay("orig")}})
        editor = BindingEditorBase.__new__(BindingEditorBase)
        editor.scopes = ["viewer"]
        editor._store = store
        editor._draft = DraftOverlay()
        editor._draft.update("k1", {"*": _pay("updated")})
        result = editor._merged_data()
        assert result["k1"]["*"].id == "updated"


class TestSaveStore:
    def test_calls_save_to_file(self, qtbot):
        store = _make_store()
        editor = BindingEditorBase.__new__(BindingEditorBase)
        editor._store = store
        editor._draft = DraftOverlay()
        editor.scopes = []
        editor._save_store("/tmp/test.json")
        store.save_to_file.assert_called_once_with("/tmp/test.json")

    def test_handles_save_error(self, qtbot):
        store = _make_store()
        store.save_to_file.side_effect = OSError("disk full")
        editor = BindingEditorBase.__new__(BindingEditorBase)
        editor._store = store
        editor._draft = DraftOverlay()
        editor.scopes = []
        editor._save_store("/tmp/test.json")


class TestResetDraftToSeed:
    def test_replaces_draft_with_seed(self, qtbot):
        seed_data = {"k1": {"*": _pay("default")}}
        store = _make_store()
        store._seed_data.return_value = seed_data
        editor = BindingEditorBase.__new__(BindingEditorBase)
        editor._store = store
        editor._draft = DraftOverlay()
        editor._draft.update("k2", {"*": _pay("custom")})
        editor.scopes = []
        editor._reset_draft_to_seed()
        merged = editor._merged_data()
        assert "k1" in merged
        assert merged["k1"]["*"].id == "default"

    def test_drops_keys_and_scopes_only_the_store_has(self, qtbot):
        store = _make_store({"k1": {"*": _pay("default"), "GridView": _pay("custom")}, "k3": {"*": _pay("saved")}})
        store._seed_data.return_value = {"k1": {"*": _pay("default")}}
        editor = BindingEditorBase.__new__(BindingEditorBase)
        editor._store = store
        editor._draft = DraftOverlay()
        editor.scopes = []
        editor._reset_draft_to_seed()
        merged = editor._merged_data()
        assert {key: {scope: p.id for scope, p in scopes.items()} for key, scopes in merged.items()} == {"k1": {"*": "default"}}
