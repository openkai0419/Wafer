import pytest
from PySide6 import QtGui, QtWidgets

from wafer.builtins.filters import TextFilter
from wafer.qt.palette import DARK
from wafer.qt.theme import ThemeManager
from wafer.core.store.state import StateStore
from wafer.plugin.query.widgets import CheckableCombo, KeyCatalogTree, KeyPickerPopup, _CATALOG_KEY_ROLE, _KeySelectorPopup


def _active_key_set():
    return _KeySelectorPopup.instance().active_key_set()


def _catalog_keys():
    return [k for k, _ in _KeySelectorPopup.instance().catalog_data()]


def _tree_item_for_key(popup, key):
    root = popup.catalog.tree.invisibleRootItem()
    for i in range(root.childCount()):
        top_item = root.child(i)
        if top_item.data(0, _CATALOG_KEY_ROLE) == key:
            return top_item
        for j in range(top_item.childCount()):
            child = top_item.child(j)
            if child.data(0, _CATALOG_KEY_ROLE) == key:
                return child
    return None


def _group_item(popup, prefix):
    root = popup.catalog.tree.invisibleRootItem()
    for i in range(root.childCount()):
        item = root.child(i)
        if item.text(0).split("  (")[0] == prefix:
            return item
    return None


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture(autouse=True)
def _reset_popup():
    previous_state = StateStore._instance
    StateStore._instance = None
    _KeySelectorPopup._instance = None
    yield
    _KeySelectorPopup._instance = None
    StateStore._instance = previous_state


class TestTextFilterReadParams:
    def test_default_keys_none_when_combo_empty(self, qapp):
        w = TextFilter.create_widget()
        params = TextFilter.read_params(w)
        assert params["keys"] is None

    def test_keys_empty_list_when_all_unchecked(self, qapp):
        w = TextFilter.create_widget()
        w.keys_combo.remake([("path", 10), ("prompt", 5)])
        w.keys_combo.set_checked([])
        params = TextFilter.read_params(w)
        assert params["keys"] == []

    def test_keys_after_remake(self, qapp):
        w = TextFilter.create_widget()
        w.keys_combo.remake([("path", 10), ("prompt", 5)])
        params = TextFilter.read_params(w)
        assert params["keys"] == ["path"]

    def test_after_typing(self, qapp):
        w = TextFilter.create_widget()
        w.search_bar.setText("hello")
        params = TextFilter.read_params(w)
        assert params["keywords"] == "hello"


class TestTextFilterWriteParams:
    def test_roundtrip(self, qapp):
        w = TextFilter.create_widget()
        original = {
            "keywords": "foo bar",
            "query_mode": "LIKE",
            "keyword_mode": "OR",
            "keyword_separator": ";",
        }
        TextFilter.write_params(w, original)
        result = TextFilter.read_params(w)
        assert result["keywords"] == original["keywords"]
        assert result["query_mode"] == original["query_mode"]
        assert result["keyword_mode"] == original["keyword_mode"]
        assert result["keyword_separator"] == original["keyword_separator"]

    def test_write_trim_keywords(self, qapp):
        w = TextFilter.create_widget()
        TextFilter.write_params(w, {"trim_keywords": False})
        assert TextFilter.read_params(w)["trim_keywords"] is False

    def test_trim_keywords_inheritable(self, qapp):
        assert TextFilter.inheritable_params({"trim_keywords": False}) == {"trim_keywords": False}


class TestCheckableComboRemake:
    def test_remake_emits_action_changed(self, qapp):
        w = TextFilter.create_widget()
        signals = []
        w.keys_combo.action_changed.connect(lambda: signals.append(True))
        w.keys_combo.remake([("path", 10), ("prompt", 5)])
        assert len(signals) == 1


class TestCheckableComboActiveKeys:
    def test_active_keys_has_default_after_empty_remake(self, qapp):
        combo = CheckableCombo()
        combo.remake([])
        assert combo.active_keys == ["path"]

    def test_checked_items_default_key(self, qapp):
        combo = CheckableCombo()
        combo.remake([("path", 10), ("prompt", 5)])
        assert combo.checked_items() == ["path"]

    def test_set_checked_toggles_state(self, qapp):
        combo = CheckableCombo()
        combo.remake([("path", 10), ("prompt", 5)])
        combo.set_checked(["prompt"])
        assert "prompt" in combo.checked_items()
        assert "path" not in combo.checked_items()

    def test_set_checked_empty_unchecks_all(self, qapp):
        combo = CheckableCombo()
        combo.remake([("path", 10), ("prompt", 5)])
        combo.set_checked([])
        assert combo.checked_items() == []
        assert combo.active_keys

    def test_set_checked_adds_missing_keys(self, qapp):
        combo = CheckableCombo()
        combo.remake([("path", 10), ("prompt", 5)])
        combo.set_checked(["artist"])
        assert "artist" in combo.active_keys
        assert "artist" in combo.checked_items()

    def test_per_combo_checked_state(self, qapp):
        combo_a = CheckableCombo()
        combo_b = CheckableCombo()
        combo_a.remake([("path", 10), ("prompt", 5)])
        combo_a.set_checked(["prompt"])
        assert combo_a.checked_items() == ["prompt"]
        assert combo_b.checked_items() == ["path"]

    def test_remove_active_key_propagates(self, qapp):
        combo_a = CheckableCombo()
        combo_b = CheckableCombo()
        combo_a.remake([("path", 10), ("prompt", 5)])
        combo_b.set_checked(["prompt"])
        popup = _KeySelectorPopup.instance()
        popup._remove_active_key("prompt")
        popup._notify_active_keys_changed({"prompt"})
        assert "prompt" not in combo_a.checked_items()
        assert "prompt" not in combo_b.checked_items()


class TestKeySelectorPopupGroups:
    def test_prefixed_keys_grouped(self, qapp):
        combo = CheckableCombo()
        combo.remake(
            [
                ("path", 100),
                ("exif.width", 50),
                ("exif.height", 50),
                ("nai.prompt", 30),
            ]
        )
        popup = _KeySelectorPopup.instance()
        tree = popup.catalog.tree
        root = tree.invisibleRootItem()
        group_labels = []
        for i in range(root.childCount()):
            group_labels.append(root.child(i).text(0))
        assert any("exif" in label for label in group_labels)
        assert any("nai" in label for label in group_labels)

    def test_search_filters_catalog(self, qapp):
        combo = CheckableCombo()
        combo.remake(
            [
                ("path", 100),
                ("exif.width", 50),
                ("exif.height", 50),
                ("nai.prompt", 30),
            ]
        )
        popup = _KeySelectorPopup.instance()
        popup.catalog.search.setText("exif")
        root = popup.catalog.tree.invisibleRootItem()
        visible = []
        for i in range(root.childCount()):
            item = root.child(i)
            if not item.isHidden():
                visible.append(item.text(0))
        assert any("exif" in v for v in visible)
        assert not any("nai" in v for v in visible)

    def test_save_state_includes_expanded_groups_and_splitter_sizes(self, qapp):
        combo = CheckableCombo()
        combo.remake(
            [
                ("path", 100),
                ("exif.width", 50),
                ("exif.height", 50),
            ]
        )
        popup = _KeySelectorPopup.instance()
        popup.resize(320, 420)
        popup.show()
        qapp.processEvents()
        popup._splitter.setSizes([90, 270])
        group = _group_item(popup, "exif")
        group.setExpanded(True)

        state = popup._save_state()

        assert state["keys"] == ["path"]
        assert state["expanded"] == ["exif"]
        assert len(state["splitter_sizes"]) == 2
        assert any(state["splitter_sizes"])

    def test_restore_state_applies_expanded_groups_after_catalog_rebuild(self, qapp):
        popup = _KeySelectorPopup.instance()
        popup._restore_state({"keys": ["path"], "expanded": ["exif"]})
        popup.set_catalog(
            [
                ("path", 100),
                ("exif.width", 50),
                ("exif.height", 50),
            ]
        )

        group = _group_item(popup, "exif")

        assert group.isExpanded()

    def test_restore_state_applies_splitter_sizes(self, qapp):
        popup = _KeySelectorPopup.instance()
        popup.resize(320, 420)
        popup.show()
        qapp.processEvents()

        popup._restore_state({"splitter_sizes": [80, 240]})
        qapp.processEvents()

        sizes = popup._splitter.sizes()
        assert sizes[0] < sizes[1]

    def test_catalog_colors_are_muted_until_active(self, qapp):
        combo = CheckableCombo()
        combo.remake([("path", 100), ("prompt", 5)])
        popup = _KeySelectorPopup.instance()
        palette = ThemeManager.instance().palette

        path_item = _tree_item_for_key(popup, "path")
        prompt_item = _tree_item_for_key(popup, "prompt")

        assert path_item.foreground(0).color() == QtGui.QColor(palette.text_primary)
        assert prompt_item.foreground(0).color() == QtGui.QColor(palette.text_muted)

    def test_catalog_added_key_is_checked_only_for_current_combo(self, qapp):
        combo_a = CheckableCombo()
        combo_b = CheckableCombo()
        combo_a.remake([("path", 10), ("prompt", 5)])
        popup = _KeySelectorPopup.instance()
        popup.open_for(combo_a)
        qapp.processEvents()

        prompt_item = _tree_item_for_key(popup, "prompt")
        popup.catalog.on_item_clicked(prompt_item, 0)

        assert "prompt" in combo_a.checked_items()
        assert "prompt" in combo_b.active_keys
        assert "prompt" not in combo_b.checked_items()

        popup.open_for(combo_b)
        qapp.processEvents()
        assert not popup._active_items["prompt"].checked

    def test_rows_sharing_a_key_store_rebuild_the_catalog_once(self, qapp, monkeypatch):
        from wafer.plugin.query.widgets import KeyStore

        combos = [CheckableCombo() for _ in range(3)]
        popup = _KeySelectorPopup.instance()
        rebuilds = []
        monkeypatch.setattr(popup.catalog, "rebuild", lambda: rebuilds.append(True))
        store = KeyStore()
        for combo in combos:
            store.updated.connect(combo.remake)

        store.set_data([("path", 10), ("prompt", 5)])

        assert len(rebuilds) == 1
        assert _catalog_keys() == ["path", "prompt"]
        store.set_data([("path", 11)])
        assert len(rebuilds) == 2


class TestTextFilterKeyStoreBinding:
    def test_rebinding_follows_only_the_new_store(self, qapp):
        from wafer.plugin.query.widgets import KeyStore, TextFilterWidget

        widget = TextFilterWidget()
        old, new = KeyStore(), KeyStore()
        widget.bind_key_store(old)
        widget.bind_key_store(new)

        old.set_data([("old_key", 1)])
        assert "old_key" not in _catalog_keys()
        new.set_data([("new_key", 1)])
        assert "new_key" in _catalog_keys()

    def test_rebinding_after_the_old_store_is_deleted(self, qapp):
        import shiboken6
        from wafer.plugin.query.widgets import KeyStore, TextFilterWidget

        widget = TextFilterWidget()
        old, new = KeyStore(), KeyStore()
        widget.bind_key_store(old)
        shiboken6.delete(old)
        widget.bind_key_store(new)
        widget.bind_key_store(None)

        new.set_data([("new_key", 1)])
        assert "new_key" not in _catalog_keys()


def test_catalog_tree_groups_by_prefix_and_filters(qtbot):
    tree = KeyCatalogTree()
    qtbot.addWidget(tree)
    tree.set_catalog([("path", 10), ("exif.width", 5), ("exif.height", 5), ("wd14.tags", 3)])
    root = tree.tree.invisibleRootItem()
    labels = [root.child(i).text(0) for i in range(root.childCount())]
    assert labels[0].startswith("path") and any(text.startswith("exif") for text in labels)
    tree.search.setText("wd14")
    visible = [root.child(i).text(0) for i in range(root.childCount()) if not root.child(i).isHidden()]
    assert len(visible) == 1 and visible[0].startswith("wd14")


def test_picker_emits_picked_key_and_extras_come_first(qtbot):
    popup = KeyPickerPopup()
    qtbot.addWidget(popup)
    popup.set_catalog([("path", 10), ("file_hash", 10)], extras=[("color.palette", "[Color] Palette")])
    root = popup.catalog.tree.invisibleRootItem()
    assert root.child(0).text(0) == "[Color] Palette"
    picked = []
    popup.picked.connect(picked.append)
    popup.catalog.key_clicked.emit("file_hash", 10)
    assert picked == ["file_hash"]
    assert not popup.isVisible()


@pytest.fixture()
def dark_theme(monkeypatch):
    monkeypatch.setattr(ThemeManager.instance(), "_palette", DARK)


def test_picker_marks_used_keys(qtbot, dark_theme):
    popup = KeyPickerPopup()
    qtbot.addWidget(popup)
    popup.set_catalog([("path", 10), ("name", 10)])
    popup.set_used({"path"})
    root = popup.catalog.tree.invisibleRootItem()
    colors = {root.child(i).text(0).split(" (")[0]: root.child(i).foreground(0).color().name() for i in range(root.childCount())}
    assert colors["path"] != colors["name"]


def test_catalog_tree_keeps_expansion_and_highlight_across_rebuild(qtbot, dark_theme):
    tree = KeyCatalogTree()
    qtbot.addWidget(tree)
    tree.set_expanded_prefixes({"exif"})
    tree.set_highlighted({"exif.width"})
    tree.set_catalog([("exif.width", 5), ("nai.prompt", 3)])
    assert tree.expanded_prefixes() == {"exif"}
    tree.set_catalog([("exif.width", 5), ("nai.prompt", 3)])
    assert tree.expanded_prefixes() == {"exif"}
    exif = tree.tree.invisibleRootItem().child(0)
    nai = tree.tree.invisibleRootItem().child(1)
    assert exif.child(0).foreground(0).color().name() != nai.child(0).foreground(0).color().name()


def test_catalog_tree_click_emits_key_and_count(qtbot):
    tree = KeyCatalogTree()
    qtbot.addWidget(tree)
    tree.set_catalog([("exif.width", 5)])
    with qtbot.waitSignal(tree.key_clicked) as blocker:
        tree.tree.itemClicked.emit(tree.tree.invisibleRootItem().child(0).child(0), 0)
    assert blocker.args == ["exif.width", 5]


def test_catalog_tree_updates_counts_in_place(qtbot, monkeypatch):
    tree = KeyCatalogTree()
    qtbot.addWidget(tree)
    tree.set_catalog([("path", 10), ("exif.width", 5), ("exif.height", 4)])
    tree.tree.invisibleRootItem().child(1).setExpanded(True)
    tree.search.setText("width")
    rebuilds = []
    monkeypatch.setattr(tree, "rebuild", lambda: rebuilds.append(True))

    tree.set_catalog([("path", 3), ("exif.width", 0), ("exif.height", 1)])

    assert rebuilds == []
    root = tree.tree.invisibleRootItem()
    exif = root.child(1)
    assert root.child(0).text(0) == "path (3)"
    assert exif.child(0).text(0) == "width (0)"
    assert exif.child(1).text(0) == "height (1)"
    assert exif.isExpanded()
    assert root.child(0).isHidden() and not exif.child(0).isHidden()
    with qtbot.waitSignal(tree.key_clicked) as blocker:
        tree.tree.itemClicked.emit(exif.child(0), 0)
    assert blocker.args == ["exif.width", 0]


def test_catalog_tree_rebuilds_when_keys_change(qtbot, monkeypatch):
    tree = KeyCatalogTree()
    qtbot.addWidget(tree)
    tree.set_catalog([("path", 10), ("exif.width", 5)])
    rebuilds = []
    monkeypatch.setattr(tree, "rebuild", lambda: rebuilds.append(True))
    tree.set_catalog([("path", 10), ("exif.width", 5), ("nai.prompt", 1)])
    assert rebuilds == [True]


def test_active_key_counts_follow_the_catalog(qapp):
    popup = _KeySelectorPopup.instance()
    popup.set_catalog([("path", 10), ("prompt", 5)])
    popup.ensure_active_keys(["prompt", "gone"])
    popup.set_catalog([("path", 3), ("prompt", 0)])
    assert popup._active_items["prompt"].label.text() == "prompt (0)"
    assert popup._active_items["gone"].label.text() == "gone"


def test_restoring_many_active_keys_highlights_the_catalog_once(qtbot, monkeypatch):
    popup = _KeySelectorPopup.instance()
    popup.set_catalog([("exif.width", 5), ("exif.height", 5), ("nai.prompt", 3)])
    calls = []
    monkeypatch.setattr(popup.catalog, "set_highlighted", lambda keys: calls.append(set(keys)))
    popup.ensure_active_keys(["exif.width", "nai.prompt", "exif.width"])
    assert calls == [{"exif.width", "nai.prompt"}]
    assert popup.active_key_set() == {"exif.width", "nai.prompt"}
    popup.ensure_active_keys(["exif.width"])
    assert len(calls) == 1
