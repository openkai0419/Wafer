import json

import pytest

from wafer.core.platform.workspace_lock import WorkspaceLock
from wafer.core.store.workspace import (
    BarSpec,
    PathPreset,
    QueryPreset,
    UIPreset,
    WindowSlot,
    WorkspaceStore,
)


@pytest.fixture
def store(tmp_path):
    return WorkspaceStore(path=str(tmp_path / "ws.json"))


def put_slots(store, *slots):
    store.update(lambda raw: raw["slots"].update({slot.slot_id: slot.to_dict() for slot in slots}))


class TestRecord:
    def test_from_dict_ignores_unknown_and_null_keys(self):
        slot = WindowSlot.from_dict({"slot_id": "s", "name": None, "ui": {"a": 1}, "gone": 1})
        assert (slot.slot_id, slot.name, slot.ui) == ("s", "", {"a": 1})

    def test_from_dict_of_a_non_dict_is_the_default(self):
        assert UIPreset.from_dict(None).window_state == {}

    def test_query_preset_turns_bar_dicts_into_bar_specs(self):
        preset = QueryPreset.from_dict({"bars": [{"filter": "text", "params": {"k": 1}, "op": "OR"}]})
        assert preset.bars == [BarSpec(filter="text", params={"k": 1}, op="OR")]

    def test_query_preset_contained_order_defaults_to_separate(self):
        assert QueryPreset.from_dict({"contained_order": "grouped"}).contained_order == "grouped"
        assert QueryPreset.from_dict({}).contained_order == "separate"


class TestPresets:
    @pytest.mark.parametrize(
        "preset",
        [
            UIPreset(name="Default", window_state={"geo": "x"}, component_states={"grid": {"h": 200}}),
            PathPreset(name="Photos", database_name="default", expanded=["/a"], selected=["/a/b"]),
            QueryPreset(name="cats+dogs", bars=[BarSpec(params={"keywords": "cat"}), BarSpec(params={"keywords": "dog"}, op="OR")], sort_by="none"),
        ],
    )
    def test_roundtrip(self, store, preset):
        store.save_preset(preset)
        assert store.get_preset(type(preset), preset.preset_id) == preset
        assert store.list_presets(type(preset)) == [preset]

    def test_all_presets_reads_every_kind_at_once(self, store):
        store.save_preset(UIPreset(name="U"))
        store.save_preset(PathPreset(name="P"))
        store.save_preset(QueryPreset(name="Q"))
        assert {cls.__name__: [p.name for p in presets] for cls, presets in store.all_presets().items()} == {
            "UIPreset": ["U"],
            "PathPreset": ["P"],
            "QueryPreset": ["Q"],
        }

    def test_save_preset_replaces_the_stored_one(self, store):
        preset = UIPreset(name="U", window_state={"old": 1})
        store.save_preset(preset)
        preset.window_state = {"new": 2}
        store.save_preset(preset)
        assert store.get_preset(UIPreset, preset.preset_id).window_state == {"new": 2}
        assert len(store.list_presets(UIPreset)) == 1

    def test_rename_rejects_a_name_taken_by_another_preset(self, store):
        a, b = UIPreset(name="A"), UIPreset(name="B")
        store.save_preset(a)
        store.save_preset(b)
        assert store.rename_preset(UIPreset, b.preset_id, "A") is False
        assert store.rename_preset(UIPreset, b.preset_id, "C") is True
        assert store.get_preset(UIPreset, b.preset_id).name == "C"

    def test_same_name_in_another_kind_is_allowed(self, store):
        ui, path = UIPreset(name="A"), PathPreset(name="B")
        store.save_preset(ui)
        store.save_preset(path)
        assert store.rename_preset(PathPreset, path.preset_id, "A") is True

    def test_rename_and_delete_missing_return_false(self, store):
        assert store.rename_preset(UIPreset, "missing", "x") is False
        assert store.delete_preset(UIPreset, "missing") is False

    def test_delete(self, store):
        preset = PathPreset(name="P")
        store.save_preset(preset)
        assert store.delete_preset(PathPreset, preset.preset_id) is True
        assert store.get_preset(PathPreset, preset.preset_id) is None


class TestSlots:
    def test_create_slot_from_copies_ui_and_database_only(self, store):
        store.save_slot(WindowSlot(slot_id="t", ui={"window_state": {"g": 1}}, path={"database_name": "main", "selected": ["F:/a"]}, query={"bars": [1]}))
        new = store.get_slot(store.create_slot_from("t"))
        assert new.slot_id != "t"
        assert (new.ui, new.path, new.query) == ({"window_state": {"g": 1}}, {"database_name": "main"}, {})

    @pytest.mark.parametrize("template", ["nope", None])
    def test_create_slot_from_unknown_template_is_empty(self, store, template):
        new = store.get_slot(store.create_slot_from(template))
        assert (new.ui, new.path, new.query) == ({}, {}, {})

    def test_create_slot_from_does_not_alias_template_ui(self, store):
        store.save_slot(WindowSlot(slot_id="t", ui={"window_state": {"g": 1}}))
        sid = store.create_slot_from("t")
        template = store.get_slot("t")
        template.ui["window_state"]["g"] = 2
        store.save_slot(template)
        assert store.get_slot(sid).ui == {"window_state": {"g": 1}}

    def test_slots_are_listed_newest_first(self, store):
        assert store.list_slots() == []
        assert store.latest_slot_id() is None
        put_slots(
            store,
            WindowSlot(slot_id="old", updated_at="2026-04-27T09:00:00+00:00"),
            WindowSlot(slot_id="new", updated_at="2026-04-27T11:00:00+00:00"),
            WindowSlot(slot_id="mid", updated_at="2026-04-27T10:00:00+00:00"),
        )
        assert store.slot_ids() == ["new", "mid", "old"]
        assert [s.slot_id for s in store.list_slots()] == ["new", "mid", "old"]
        assert [s.slot_id for s in store.list_recent_slots(limit=2)] == ["new", "mid"]
        assert store.latest_slot_id() == "new"

    def test_open_slot_ids_are_the_locked_slots_newest_first(self, store):
        put_slots(
            store,
            WindowSlot(slot_id="old", updated_at="2026-04-27T09:00:00+00:00"),
            WindowSlot(slot_id="new", updated_at="2026-04-27T10:00:00+00:00"),
            WindowSlot(slot_id="closed", updated_at="2026-04-27T11:00:00+00:00"),
        )
        locks = [WorkspaceLock.acquire("old"), WorkspaceLock.acquire("new")]
        try:
            assert store.open_slot_ids() == ["new", "old"]
        finally:
            for lock in locks:
                lock.release()
        assert store.open_slot_ids() == []

    def test_save_and_get_slot(self, store):
        store.save_slot(WindowSlot(slot_id="s", name="Work", path={"database_name": "main"}))
        got = store.get_slot("s")
        assert (got.name, got.path["database_name"]) == ("Work", "main")

    def test_slot_without_name_defaults_empty(self, store):
        store.update(lambda raw: raw["slots"].update({"legacy": {"slot_id": "legacy", "path": {"database_name": "db"}}}))
        assert store.get_slot("legacy").name == ""

    def test_save_slot_keeps_a_name_set_from_elsewhere(self, store):
        slot = WindowSlot(slot_id="s1", name="Old", path={"database_name": "old"})
        store.save_slot(slot)
        assert store.rename_slot("s1", "New") is True
        slot.path = {"database_name": "new"}
        store.save_slot(slot)
        got = store.get_slot("s1")
        assert (got.name, got.path["database_name"]) == ("New", "new")

    def test_rename_slot_allows_duplicates(self, store):
        store.save_slot(WindowSlot(slot_id="s1"))
        store.save_slot(WindowSlot(slot_id="s2"))
        assert store.rename_slot("s1", "Shared") is True
        assert store.rename_slot("s2", "Shared") is True
        assert store.get_slot("s2").name == "Shared"

    def test_rename_slot_missing_returns_false(self, store):
        assert store.rename_slot("missing", "Name") is False

    def test_delete_slot_drops_it_from_the_restore_list(self, store):
        store.save_slot(WindowSlot(slot_id="s"))
        store.set_restore_slot_ids(["s"])
        assert store.delete_slot("s") is True
        assert store.get_slot("s") is None
        assert store.get_restore_slot_ids() == []
        assert store.delete_slot("s") is False

    def test_last_used_database_is_from_the_newest_slot(self, store):
        assert store.get_last_used_database_name() == ""
        put_slots(
            store,
            WindowSlot(slot_id="a", path={"database_name": "old"}, updated_at="2026-04-27T09:00:00+00:00"),
            WindowSlot(slot_id="b", path={"database_name": "new"}, updated_at="2026-04-27T10:00:00+00:00"),
        )
        assert store.get_last_used_database_name() == "new"


class TestRecordWindows:
    def test_restore_ids_are_filtered_by_existing_slots(self, store):
        store.save_slot(WindowSlot(slot_id="s"))
        store.set_restore_slot_ids(["s", "gone"])
        assert store.get_restore_slot_ids() == ["s"]

    def test_joined_windows_are_added_once(self, store):
        put_slots(store, WindowSlot(slot_id="a"), WindowSlot(slot_id="b"))
        assert store.record_windows(joined=["a", "b", "a"]) is True
        assert store.record_windows(joined=["b"]) is False
        assert store.get_restore_slot_ids() == ["a", "b"]

    def test_open_now_replaces_the_list(self, store):
        put_slots(store, WindowSlot(slot_id="a"), WindowSlot(slot_id="b"))
        store.set_restore_slot_ids(["a", "b"])
        assert store.record_windows(open_now=["b"]) is True
        assert store.get_restore_slot_ids() == ["b"]

    def test_no_open_windows_keeps_the_list(self, store):
        put_slots(store, WindowSlot(slot_id="a"))
        store.set_restore_slot_ids(["a"])
        assert store.record_windows(open_now=[]) is False
        assert store.get_restore_slot_ids() == ["a"]

    def test_webui_is_set_only_when_given(self, store):
        assert store.get_restore_webui() is False
        assert store.record_windows(webui=True) is True
        assert store.record_windows(webui=None) is False
        assert store.record_windows(webui=True) is False
        assert store.get_restore_webui() is True
        assert store.record_windows(webui=False) is True
        assert store.get_restore_webui() is False

    def test_nothing_changed_writes_nothing(self, store, tmp_path):
        store.record_windows(webui=True)
        before = (tmp_path / "ws.json").stat().st_mtime_ns
        calls = []
        store.add_listener(lambda: calls.append(1))
        assert store.record_windows(webui=True) is False
        assert (tmp_path / "ws.json").stat().st_mtime_ns == before
        assert calls == []


class TestListeners:
    def test_listeners_run_after_each_write(self, store):
        calls = []
        listener = lambda: calls.append(store.get_slot("s") is not None)
        store.add_listener(listener)
        store.save_slot(WindowSlot(slot_id="s"))
        assert calls == [True]
        store.remove_listener(listener)
        store.rename_slot("s", "x")
        assert calls == [True]

    def test_a_failing_listener_does_not_stop_the_write(self, store):
        def fail():
            raise RuntimeError("boom")

        store.add_listener(fail)
        store.save_slot(WindowSlot(slot_id="s"))
        assert store.get_slot("s") is not None


class TestUnreadableStore:
    def test_update_sets_the_unreadable_file_aside(self, tmp_path):
        path = tmp_path / "ws.json"
        path.write_text('{"ui_presets": {"keep": ', encoding="utf-8")
        store = WorkspaceStore(path=str(path))

        store.save_preset(UIPreset(name="New"))

        assert (tmp_path / "ws.json.broken").read_text(encoding="utf-8") == '{"ui_presets": {"keep": '
        assert [p.name for p in store.list_presets(UIPreset)] == ["New"]

    def test_missing_store_is_not_set_aside(self, store, tmp_path):
        store.save_preset(UIPreset(name="New"))
        assert sorted(p.name for p in tmp_path.iterdir() if not p.name.endswith(".lock")) == ["ws.json"]

    def test_old_keys_in_the_file_are_ignored(self, tmp_path):
        path = tmp_path / "ws.json"
        path.write_text(json.dumps({"active_slot_ids": ["x"], "viewer_run": {"generation": 3}, "slots": {"x": {"slot_id": "x"}}}), encoding="utf-8")
        assert WorkspaceStore(path=str(path)).slot_ids() == ["x"]
