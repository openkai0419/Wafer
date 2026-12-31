import pytest

from PySide6 import QtWidgets

from wafer.qt.common.dispatcher import Dispatcher
from wafer.plugin.key_filter import KeyFilter, MODE_BLACKLIST, MODE_WHITELIST

MODULE = "wafer.builtins.key_filter.panel"

KEY_ROWS = [("IFD0:Make", 100), ("IFD0:Model", 80), ("File:FileType", 50)]


class _SyncDispatcher(Dispatcher):
    def __init__(self):
        self._pool = None

    def post(self, fn, priority=5, cancel=None):
        fn()

    def invoke(self, fn):
        fn()


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    ini = tmp_path / "viewer_plugins.ini"
    monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: str(ini))
    monkeypatch.setattr(KeyFilter, "_broadcast_reload", staticmethod(lambda: None))
    KeyFilter._cache = None
    KeyFilter._subscribers = []
    yield
    KeyFilter._cache = None
    KeyFilter._subscribers = []


def _make_tab(qtbot, monkeypatch, prefix="exif"):
    from unittest.mock import patch

    with patch(f"{MODULE}._query_prefix_keys", return_value=list(KEY_ROWS)):
        from wafer.builtins.key_filter.panel import _FilterTab

        tab = _FilterTab(prefix, _SyncDispatcher())
        qtbot.addWidget(tab)
        tab.ensure_loaded()
    return tab


class TestFilterTab:
    def test_starts_clean(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        assert tab.is_dirty() is False

    def test_apply_persists_to_keyfilter(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._filter_keys = {"IFD0:Make"}
        assert tab.is_dirty() is True
        tab.apply()
        assert tab.is_dirty() is False
        assert KeyFilter.get("exif") == (MODE_BLACKLIST, frozenset({"IFD0:Make"}))

    def test_mode_change_inverts_selection(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._filter_keys = {"IFD0:Make"}
        tab._mode_combo.setCurrentIndex(1)
        assert tab._filter_mode == MODE_WHITELIST
        assert tab._filter_keys == {"IFD0:Model", "File:FileType"}

    @pytest.mark.parametrize("key", ["IFD0:Make", "Gone:Key"])
    def test_only_changing_the_mode_allows_nothing_new(self, qtbot, monkeypatch, key):
        """`Gone:Key` is blocked and no file has it any more."""
        KeyFilter.set_keys("exif", MODE_BLACKLIST, [key])
        tab = _make_tab(qtbot, monkeypatch)
        tab._mode_combo.setCurrentIndex(1)
        assert tab.blocked_delta() == (False, False)
        tab._filter_keys.add(key)
        assert tab.blocked_delta() == (False, True)

    def test_revert_restores_saved(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._filter_keys = {"IFD0:Make"}
        tab.revert()
        assert tab._filter_keys == set()
        assert tab.is_dirty() is False

    def test_check_all_toggles(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._on_check_all()
        assert tab._filter_keys == {"IFD0:Make", "IFD0:Model", "File:FileType"}
        tab._on_check_all()
        assert tab._filter_keys == set()

    def test_check_all_label_follows_the_search(self, qtbot, monkeypatch):
        from wafer.core.lang.manager import t

        tab = _make_tab(qtbot, monkeypatch)
        tab._search.setText("IFD0")
        tab._on_check_all()
        assert tab._filter_keys == {"IFD0:Make", "IFD0:Model"}
        assert tab._check_all_btn.text() == t("Uncheck All")
        tab._search.setText("")
        assert tab._check_all_btn.text() == t("Check All")

    def test_compute_delete_keys_blacklist(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._filter_keys = {"IFD0:Make"}
        assert tab.compute_delete_keys() == ["exif.IFD0:Make"]

    def test_compute_delete_keys_whitelist(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._filter_mode = MODE_WHITELIST
        tab._filter_keys = {"IFD0:Make"}
        deletes = set(tab.compute_delete_keys())
        assert deletes == {"exif.IFD0:Model", "exif.File:FileType"}


class TestSyncFromStore:
    def test_clean_tab_follows_store(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        KeyFilter.set_keys("exif", MODE_BLACKLIST, {"IFD0:Make"})
        tab.sync_from_store()
        assert tab._saved_keys == {"IFD0:Make"}
        assert tab._filter_keys == {"IFD0:Make"}
        assert tab.is_dirty() is False

    def test_clean_tab_follows_mode_change(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        KeyFilter.set_keys("exif", MODE_WHITELIST, {"IFD0:Make"})
        tab.sync_from_store()
        assert tab._filter_mode == MODE_WHITELIST
        assert tab._mode_combo.currentIndex() == 1
        assert tab.is_dirty() is False

    def test_dirty_tab_keeps_edits_updates_baseline(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        tab._filter_keys = {"IFD0:Model"}
        KeyFilter.set_keys("exif", MODE_BLACKLIST, {"IFD0:Make"})
        tab.sync_from_store()
        assert tab._filter_keys == {"IFD0:Model"}
        assert tab._saved_keys == {"IFD0:Make"}
        assert tab.is_dirty() is True

    def test_no_op_when_store_unchanged(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        rebuilt = []
        monkeypatch.setattr(tab, "_build_tree", lambda: rebuilt.append(True))
        tab.sync_from_store()
        assert rebuilt == []


class TestFilterChangeSubscription:
    def _make_widget(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._build_tabs", lambda self: None)
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._connect_bridge", lambda self: None)
        from wafer.builtins.key_filter.panel import KeyFilterWidget

        widget = KeyFilterWidget()
        widget._dispatcher = _SyncDispatcher()
        qtbot.addWidget(widget)
        return widget

    def test_show_subscribes_hide_unsubscribes(self, qtbot, monkeypatch):
        from PySide6 import QtGui

        widget = self._make_widget(qtbot, monkeypatch)
        widget.showEvent(QtGui.QShowEvent())
        assert widget._filter_callback in KeyFilter._subscribers
        widget.hideEvent(QtGui.QHideEvent())
        assert widget._filter_callback not in KeyFilter._subscribers

    def test_notify_routes_to_matching_tab(self, qtbot, monkeypatch):
        widget = self._make_widget(qtbot, monkeypatch)
        called = []

        class _T:
            def sync_from_store(self):
                called.append(True)

        widget._prefix_tabs = {"exif": _T()}
        widget._on_filter_changed("exif")
        widget._on_filter_changed("other")
        assert called == [True]


class TestBuildTabs:
    def _make_widget(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._build_tabs", lambda self: None)
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._connect_bridge", lambda self: None)
        monkeypatch.setattr(f"{MODULE}._query_prefix_keys", lambda prefix: [])
        from wafer.builtins.key_filter.panel import KeyFilterWidget

        widget = KeyFilterWidget()
        widget._dispatcher = _SyncDispatcher()
        qtbot.addWidget(widget)
        return widget

    def test_populate_tabs_alphabetical(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.collector_resolver.names", lambda: ["exif"])
        monkeypatch.setattr(f"{MODULE}.parser_resolver.names", lambda: [])
        widget = self._make_widget(qtbot, monkeypatch)
        widget._populate_tabs(["zebra", "alpha"])
        labels = [widget._tabs.tabText(i) for i in range(widget._tabs.count())]
        assert labels == ["alpha", "exif", "zebra"]

    def test_populate_tabs_dedupes(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.collector_resolver.names", lambda: ["exif"])
        monkeypatch.setattr(f"{MODULE}.parser_resolver.names", lambda: [])
        widget = self._make_widget(qtbot, monkeypatch)
        widget._populate_tabs(["exif", "wd14"])
        labels = [widget._tabs.tabText(i) for i in range(widget._tabs.count())]
        assert labels == ["exif", "wd14"]

    def test_populate_tabs_includes_parsers(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.collector_resolver.names", lambda: ["exif"])
        monkeypatch.setattr(f"{MODULE}.parser_resolver.names", lambda: ["novelai"])
        widget = self._make_widget(qtbot, monkeypatch)
        widget._populate_tabs([])
        labels = [widget._tabs.tabText(i) for i in range(widget._tabs.count())]
        assert labels == ["exif", "novelai"]


class _FakeTab:
    def __init__(self, prefix, dirty=True):
        self.prefix = prefix
        self._dirty = dirty
        self.applied = False
        self.stale = False

    def is_dirty(self):
        return self._dirty

    def apply(self):
        self.applied = True

    def compute_delete_keys(self):
        return [f"{self.prefix}.k"]

    def blocked_delta(self):
        return True, True

    def mark_stale(self):
        self.stale = True


class TestOnSaveReCollect:
    def _make_widget(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._build_tabs", lambda self: None)
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._connect_bridge", lambda self: None)
        from wafer.builtins.key_filter.panel import KeyFilterWidget

        widget = KeyFilterWidget()
        widget._dispatcher = _SyncDispatcher()
        qtbot.addWidget(widget)
        return widget

    def test_parser_prefix_forces_no_recollect(self, qtbot, monkeypatch):
        sent = []
        monkeypatch.setattr(f"{MODULE}.list_setting_db_names", lambda: ["db1"])
        monkeypatch.setattr(f"{MODULE}.parser_resolver.names", lambda: ["novelai"])
        monkeypatch.setattr(
            f"{MODULE}.Recollect",
            type("R", (), {"reset": staticmethod(lambda *, db_scope, collector=None, keys=None, delete=False, re_collect=True, **k: sent.append((collector, re_collect)))}),
        )

        class _Dlg:
            def __init__(self, *a, **k):
                pass

            def exec(self):
                return QtWidgets.QDialog.Accepted

            def delete_data(self):
                return True

            def recollect(self):
                return True

        monkeypatch.setattr(f"{MODULE}.FilterSaveConfirmDialog", _Dlg)
        widget = self._make_widget(qtbot, monkeypatch)
        widget._prefix_tabs = {"exif": _FakeTab("exif"), "novelai": _FakeTab("novelai")}
        widget._on_save()
        result = dict(sent)
        assert result["exif"] is True
        assert result["novelai"] is False


class TestReactiveReflection:
    def _make_widget(self, qtbot, monkeypatch):
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._build_tabs", lambda self: None)
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._connect_bridge", lambda self: None)
        monkeypatch.setattr(f"{MODULE}._query_prefix_keys", lambda prefix: [])
        monkeypatch.setattr(f"{MODULE}.collector_resolver.names", lambda: [])
        monkeypatch.setattr(f"{MODULE}.parser_resolver.names", lambda: [])
        from wafer.builtins.key_filter.panel import KeyFilterWidget

        widget = KeyFilterWidget()
        widget._dispatcher = _SyncDispatcher()
        qtbot.addWidget(widget)
        return widget

    def test_db_update_marks_dirty_when_hidden(self, qtbot, monkeypatch):
        widget = self._make_widget(qtbot, monkeypatch)
        reloaded = []
        monkeypatch.setattr(widget, "_reload", lambda: reloaded.append(True))
        widget._on_db_updated("db1")
        assert widget._dirty is True
        assert reloaded == []

    def test_show_flushes_dirty(self, qtbot, monkeypatch):
        from PySide6 import QtGui

        widget = self._make_widget(qtbot, monkeypatch)
        reloaded = []
        monkeypatch.setattr(widget, "_reload", lambda: reloaded.append(True))
        widget._dirty = True
        widget.showEvent(QtGui.QShowEvent())
        assert widget._dirty is False
        assert reloaded == [True]

    def test_merge_adds_new_tab_and_marks_stale(self, qtbot, monkeypatch):
        widget = self._make_widget(qtbot, monkeypatch)
        widget._populate_tabs(["alpha"])
        existing = widget._prefix_tabs["alpha"]
        existing._loaded = True
        widget._merge_prefixes(["alpha", "zebra"])
        assert "zebra" in widget._prefix_tabs
        labels = [widget._tabs.tabText(i) for i in range(widget._tabs.count())]
        assert labels == ["alpha", "zebra"]

    def test_ensure_loaded_refreshes_when_stale(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        loads = []
        monkeypatch.setattr(tab, "_load_keys", lambda: loads.append(True))
        tab.mark_stale()
        assert tab._stale is True
        tab.ensure_loaded()
        assert loads == [True]
        assert tab._stale is False


@pytest.fixture
def data_db(tmp_path, monkeypatch):
    from wafer.core.db.file_db import FileDB

    db = FileDB(tmp_path / "db1.db")
    db.start()
    db.initialize_database()
    monkeypatch.setattr(f"{MODULE}.list_setting_db_names", lambda: ["db1"])
    monkeypatch.setattr(f"{MODULE}.data_db_path", lambda name: tmp_path / f"{name}.db")

    def write(metas=(), tags=()):
        paths = sorted({path for path, *_ in metas} | {path for path, *_ in tags})
        db.upsert_sources([(path, f"hash:{path}", 1, 0.0, None, None) for path in paths], [(path, path, None, 1.0, None) for path in paths], [(*row, None) for row in metas])
        db.upsert_results([], [], [(*row, None) for row in tags], [])
        return db

    yield write
    db.close()


class TestQuerySampleValues:
    def test_returns_meta_paths_and_tag_hashes(self, data_db):
        from wafer.builtins.key_filter.panel import _query_sample_values

        data_db(metas=[("/a.jpg", "exif.Make", "Canon")], tags=[("/b.jpg", "exif.Make", "Nikon")])
        rows = _query_sample_values("exif.Make")
        assert sorted(rows) == [("db1", "/a.jpg", "Canon"), ("db1", "hash:/b.jpg", "Nikon")]

    def test_respects_limit(self, data_db):
        from wafer.builtins.key_filter.panel import _query_sample_values

        data_db(metas=[("/a.jpg", "exif.Make", "Canon")], tags=[("/b.jpg", "exif.Make", "Nikon")])
        rows = _query_sample_values("exif.Make", limit=1)
        assert len(rows) == 1

    def test_orders_by_value_length_desc(self, data_db):
        from wafer.builtins.key_filter.panel import _query_sample_values

        data_db(metas=[(f"/{i}.jpg", "k.v", val) for i, val in enumerate(["ab", "abcd", "a", "abc"])])
        rows = _query_sample_values("k.v", limit=3)
        assert [r[2] for r in rows] == ["abcd", "abc", "ab"]

    def test_fills_remaining_with_empty(self, data_db):
        from wafer.builtins.key_filter.panel import _query_sample_values

        data_db(metas=[("/x.jpg", "k.v", "meaningful"), ("/y.jpg", "k.v", None), ("/z.jpg", "k.v", "")])
        rows = _query_sample_values("k.v", limit=3)
        assert rows[0][2] == "meaningful"
        assert len(rows) == 3
        assert all(v in (None, "") for v in [r[2] for r in rows[1:]])


class TestPrefixQueries:
    def test_lists_prefixes_of_stored_meta_and_tag_keys(self, data_db):
        from wafer.builtins.key_filter.panel import _list_prefixes

        db = data_db(metas=[("/a.jpg", "exif.Make", "Canon"), ("/a.jpg", "prompt", "x"), ("/a.jpg", "gone.key", "x")], tags=[("/b.jpg", "wd14.cat", "0.9")])
        db.reset_collection(keys=["gone.key"], re_collect=False)
        assert _list_prefixes() == ["exif", "wd14"]

    def test_counts_keys_of_a_prefix_across_meta_and_tags(self, data_db):
        from wafer.builtins.key_filter.panel import _query_prefix_keys

        db = data_db(
            metas=[("/a.jpg", "exif.Make", "Canon"), ("/b.jpg", "exif.Make", "Nikon"), ("/a.jpg", "exif.Gone", "x"), ("/a.jpg", "exifx.Model", "y")],
            tags=[("/c.jpg", "exif.Make", "Sony"), ("/c.jpg", "exif.Lens", "50mm")],
        )
        db.reset_collection(keys=["exif.Gone"], re_collect=False)
        assert _query_prefix_keys("exif") == [("Lens", 1), ("Make", 3)]


class _QueuedDispatcher(_SyncDispatcher):
    def __init__(self):
        super().__init__()
        self.tasks = []

    def post(self, fn, priority=5, cancel=None):
        self.tasks.append(fn)

    def run_all(self):
        while self.tasks:
            self.tasks.pop(0)()


class TestKeyLoadAndPreview:
    def test_widget_uses_utility_pool(self, qtbot, monkeypatch):
        from wafer.qt.common.thread import utility_pool

        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._build_tabs", lambda self: None)
        monkeypatch.setattr(f"{MODULE}.KeyFilterWidget._connect_bridge", lambda self: None)
        from wafer.builtins.key_filter.panel import KeyFilterWidget

        widget = KeyFilterWidget()
        qtbot.addWidget(widget)
        assert widget._dispatcher._pool is utility_pool

    def test_preview_does_not_cancel_key_loading(self, qtbot, monkeypatch):
        tab = _make_tab(qtbot, monkeypatch)
        dispatcher = _QueuedDispatcher()
        tab._dispatcher = dispatcher
        monkeypatch.setattr(f"{MODULE}._query_prefix_keys", lambda prefix: KEY_ROWS + [("New:Key", 5)])
        monkeypatch.setattr(f"{MODULE}._query_sample_values", lambda key: [])
        tab.refresh()
        item = tab._tree.topLevelItem(0)
        while item.childCount():
            item = item.child(0)
        tab._show_key_preview(item)
        dispatcher.run_all()
        assert ("New:Key", 5) in tab._key_data
        assert not tab._loading._timer.isActive()
