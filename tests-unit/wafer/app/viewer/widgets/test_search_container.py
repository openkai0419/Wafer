import pytest
from unittest.mock import patch, MagicMock

from PySide6 import QtCore, QtWidgets

from wafer.builtins.filters import TextFilter, DirectoryFilter, ContainedFilesFilter
from wafer.plugin.query.widgets import KeyStore
from wafer.plugin.query.widgets import _KeySelectorPopup
from wafer.app.viewer.widgets.search_container import SearchContainer, FilterRow, merge_key_counts
from wafer.plugin.query.composer import SearchComposer


@pytest.fixture()
def qapp():
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    return app


@pytest.fixture(autouse=True)
def _reset_popup():
    _KeySelectorPopup._instance = None
    yield
    _KeySelectorPopup._instance = None


def close_next_popup():
    def close_popup():
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is None:
            QtCore.QTimer.singleShot(0, close_popup)
            return
        popup.close()

    QtCore.QTimer.singleShot(0, close_popup)


def open_menu(show):
    close_next_popup()
    show()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def menu_objects(widget):
    return {kind.__name__: len(widget.findChildren(kind)) for kind in (QtWidgets.QMenu, QtWidgets.QWidgetAction, QtWidgets.QWidget)}


def objects_after_opening(widget, show, times):
    for _ in range(times):
        open_menu(show)
    return menu_objects(widget)


def _menu_action_label(action):
    widget = action.defaultWidget() if isinstance(action, QtWidgets.QWidgetAction) else None
    if widget is not None:
        labels = [label.text() for label in widget.findChildren(QtWidgets.QLabel) if label.objectName() != "checkMark" and label.text()]
        if labels:
            return labels[0]
    return action.text()


def _menu_labels(menu):
    labels = []
    for action in menu.actions():
        if action.isSeparator():
            continue
        text = _menu_action_label(action)
        if text:
            labels.append(text)
        if action.menu():
            labels.extend(_menu_labels(action.menu()))
    return labels


class _SelectableParamWidget(QtWidgets.QWidget):
    changed = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected = False

    def select(self):
        self.selected = True

    def clear_selection(self):
        self.selected = False

    def has_selection(self):
        return self.selected


class _SelectableFilter:
    NAME = "selectable"
    DISPLAY_NAME = "Selectable"

    @classmethod
    def create_widget(cls, parent=None):
        return _SelectableParamWidget(parent)

    @classmethod
    def read_params(cls, widget):
        return {}

    @classmethod
    def write_params(cls, widget, params):
        pass

    @classmethod
    def inheritable_params(cls, params):
        return {}

    @classmethod
    def bind_key_store(cls, widget, key_store):
        pass


def _find_menu_action(menu, text):
    for action in menu.actions():
        if _menu_action_label(action) == text:
            return action
        if action.menu():
            found = _find_menu_action(action.menu(), text)
            if found is not None:
                return found
    return None


class TestFilterRow:
    def test_read_entry_returns_tuple(self, qapp):
        row = FilterRow(TextFilter, show_op=False)
        entry = row.read_entry()
        assert entry is not None
        cls, params, op = entry
        assert cls is TextFilter
        assert isinstance(params, dict)
        assert op is None
        assert FilterRow(TextFilter, show_op=True).read_entry()[2] == "AND"

    def test_write_entry(self, qapp):
        row = FilterRow(TextFilter, show_op=True)
        row.write_entry("text", {"keywords": "hello", "query_mode": "LIKE"}, "OR")
        entry = row.read_entry()
        cls, params, op = entry
        assert params["keywords"] == "hello"
        assert params["query_mode"] == "LIKE"
        assert op == "OR"

    def test_write_entry_wrong_type_ignored(self, qapp):
        row = FilterRow(TextFilter, show_op=True)
        row.write_entry("directory", {"directories": ["/a"]}, "OR")
        assert row.filter_cls is TextFilter

    def test_set_removable(self, qapp):
        row = FilterRow(TextFilter)
        row.show()
        row.set_removable(False)
        assert not row.remove_button.isVisibleTo(row)
        row.set_removable(True)
        assert row.remove_button.isVisibleTo(row)
        row.close()

    def test_set_enabled_false_skips_entry(self, qapp):
        row = FilterRow(TextFilter, show_op=False)
        row.set_enabled(False)
        assert row.is_enabled() is False
        assert row.read_entry() is None
        row.set_enabled(True)
        assert row.read_entry() is not None

    def test_set_enabled_does_not_emit_changed(self, qapp):
        row = FilterRow(TextFilter)
        signals = []
        row.changed.connect(lambda: signals.append(True))
        row.set_enabled(False)
        assert signals == []

    def test_disabled_grays_out_param_widget(self, qapp):
        row = FilterRow(TextFilter, show_op=True)
        w = row.get_param_widget()
        assert w.isEnabled() is True
        assert row.op_combo.isEnabled() is True
        row.set_enabled(False)
        assert w.isEnabled() is False
        assert row.op_combo.isEnabled() is False
        row.set_enabled(True)
        assert w.isEnabled() is True
        assert row.op_combo.isEnabled() is True

    def test_remove_button_context_request_uses_global_position(self, qapp):
        row = FilterRow(TextFilter)
        received = []
        row.context_requested.connect(lambda r, pos: received.append((r, pos)))
        row.remove_button.customContextMenuRequested.emit(QtCore.QPoint(1, 2))
        assert received[0][0] is row
        assert isinstance(received[0][1], QtCore.QPoint)


class TestSearchContainer:
    def test_default_has_one_row(self, qapp):
        container = SearchContainer()
        assert len(container._rows) == 1
        assert container._rows[0].filter_cls is TextFilter

    def test_default_row_removable(self, qapp):
        container = SearchContainer()
        container.show()
        assert container._rows[0].remove_button.isVisibleTo(container)

    def test_sort_button_is_shown_unless_unsortable(self, qapp):
        for sortable in (True, False):
            container = SearchContainer(sortable=sortable)
            container.show()
            assert container._sort_button.isVisibleTo(container) is sortable
            container.apply_bars([])
            assert container._sort_button.isVisibleTo(container) is sortable
            container.apply_bars([{"filter": "text", "params": {}}])
            qapp.processEvents()
            assert container._sort_button.isVisibleTo(container) is sortable
            assert container._add_button.isVisibleTo(container)
            container.close()

    def test_add_row(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        assert len(container._rows) == 2
        assert container._rows[1]._has_op

    def test_remove_filter(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        second = container._rows[1]
        container._on_remove_row(second)
        assert len(container._rows) == 1

    def test_remove_all_rows(self, qapp):
        container = SearchContainer()
        first = container._rows[0]
        container._on_remove_row(first)
        assert len(container._rows) == 0
        assert not container._empty_row.isHidden()

    def test_remove_first_updates_op_visibility(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        assert container._rows[1]._has_op
        first = container._rows[0]
        container._on_remove_row(first)
        assert len(container._rows) == 1
        assert not container._rows[0]._has_op

    def test_tools_move_to_last_row(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        assert container._tools_host is container._rows[-1]

    def test_tools_in_empty_state(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        assert container._tools_host is None
        assert not container._empty_row.isHidden()

    def test_build_filter_entries_no_directories(self, qapp):
        container = SearchContainer()
        entries = container.build_filter_entries()
        assert len(entries) == 1
        cls, params, op = entries[0]
        assert cls is TextFilter
        assert op is None

    def test_build_filter_entries_with_directories(self, qapp):
        container = SearchContainer()
        entries = container.build_filter_entries(directories=["/photos"])
        assert len(entries) == 2
        assert entries[0][0] is TextFilter
        assert entries[0][2] is None
        assert entries[1][0] is DirectoryFilter
        assert entries[1][1]["directories"] == ["/photos"]

    def test_build_filter_entries_excludes_contained_files_when_disabled(self, qapp):
        container = SearchContainer()
        entries = container.build_filter_entries(include_contained_files=False)
        assert len(entries) == 2
        assert entries[0][0] is TextFilter
        assert entries[1][0] is ContainedFilesFilter
        assert entries[1][1] == {"include": False}

    def test_internal_filters_are_hidden_from_add_menu(self, qapp):
        container = SearchContainer()
        assert ContainedFilesFilter not in container._available_filter_classes()

    def test_build_entries_preserves_not_operator(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        idx = container._rows[1].op_combo.findData("NOT")
        container._rows[1].op_combo.setCurrentIndex(idx)
        entries = container.build_filter_entries()
        assert entries[1][2] == "NOT"

    def test_build_entries_empty(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        entries = container.build_filter_entries()
        assert len(entries) == 0

    def test_set_sort(self, qapp):
        container = SearchContainer()
        container.set_sort("modified", True)
        sort_name, ascending = container.get_sort()
        assert sort_name == "modified"
        assert ascending is True
        container.set_ascending(False)
        container.set_sort_by("name")
        assert container.get_sort() == ("name", False)

    def test_sort_menu_syncs(self, qapp):
        container = SearchContainer()
        container.set_sort("size", True)
        menu = container._build_sort_menu()
        size_action = _find_menu_action(menu, "Size")
        ascending_action = _find_menu_action(menu, "Ascending")
        descending_action = _find_menu_action(menu, "Descending")
        assert size_action is not None
        assert size_action.isChecked()
        assert ascending_action is not None
        assert ascending_action.isChecked()
        assert descending_action is not None
        assert not descending_action.isChecked()

    def test_get_values_empty(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        assert container.get_values() == {}

    def test_filter_changed_signal(self, qapp):
        container = SearchContainer()
        signals = []
        container.filter_changed.connect(lambda: signals.append(True))
        container._add_row(TextFilter)
        assert len(signals) >= 1

    def test_row_menu_enabled_action_sets_state(self, qapp):
        container = SearchContainer()
        menu = container._build_row_menu(container._rows[0])
        enabled_action = _find_menu_action(menu, "Enabled")
        assert enabled_action is not None
        enabled_action.trigger()
        assert container._rows[0].is_enabled() is False

    def test_toggle_row_enabled_from_menu_action(self, qapp):
        container = SearchContainer()
        signals = []
        container.filter_changed.connect(lambda: signals.append(True))
        container._toggle_row_enabled(container._rows[0])
        assert container._rows[0].is_enabled() is False
        assert len(signals) == 1

    def test_add_row_after_inserts_after_target(self, qapp):
        container = SearchContainer()
        first = container._rows[0]
        container._add_row(TextFilter)
        second = container._rows[1]
        container._add_row_after(first, TextFilter)
        assert len(container._rows) == 3
        assert container._rows[0] is first
        assert container._rows[2] is second
        assert container._rows[1].filter_cls is TextFilter

    def test_insert_row_updates_op_visibility(self, qapp):
        container = SearchContainer()
        container._insert_row(0, TextFilter)
        assert len(container._rows) == 2
        assert not container._rows[0]._has_op
        assert container._rows[1]._has_op

    def test_insert_row_inherits_from_previous_rows_only(self, qapp):
        container = SearchContainer()
        first = container._rows[0].get_param_widget()
        first.write_params({"query_mode": "LIKE"})
        container._add_row(TextFilter)
        second = container._rows[1].get_param_widget()
        second.write_params({"query_mode": "GLOB"})
        container._add_row_after(container._rows[0], TextFilter)
        inserted = container._rows[1].get_param_widget()
        assert inserted.read_params()["query_mode"] == "LIKE"

    def test_move_row_down(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        first, second = container._rows
        container._move_row(first, 1)
        assert container._rows == [second, first]
        container._move_row(first, 0)
        assert container._rows == [first, second]

    def test_move_row_updates_layout_order(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        first, second = container._rows
        container._move_row(first, 1)
        assert container._filter_stack.itemAt(0).widget() is second
        assert container._filter_stack.itemAt(1).widget() is first

    def test_move_row_updates_op_visibility(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        container._move_row(container._rows[1], 0)
        assert not container._rows[0]._has_op
        assert container._rows[1]._has_op

    def test_move_row_preserves_enabled_state(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        first, second = container._rows
        second.set_enabled(False)
        container._move_row(second, 0)
        assert container._rows[0] is second
        assert container._rows[0].is_enabled() is False
        assert container._rows[1] is first
        assert container._rows[1].is_enabled() is True

    def test_move_row_updates_tool_placement(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        last = container._rows[-1]
        container._move_row(last, 0)
        assert container._tools_host is container._rows[-1]

    def test_move_row_emits_once(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        signals = []
        container.filter_changed.connect(lambda: signals.append(True))
        container._move_row(container._rows[1], 0)
        assert len(signals) == 1


class TestSearchContainerState:
    def test_save_state(self, qapp):
        container = SearchContainer()
        state = container.save_state()
        assert "bars" in state
        assert "sort_by" in state
        assert "ascending" in state
        assert len(state["bars"]) == 1
        assert state["bars"][0]["filter"] == "text"

    def test_restore_state(self, qapp):
        container = SearchContainer()
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "restored", "query_mode": "LIKE"}, "op": None},
            ],
            "sort_by": "modified",
            "ascending": True,
        }
        container.restore_state(state)
        assert len(container._rows) == 1
        sort_name, ascending = container.get_sort()
        assert sort_name == "modified"
        assert ascending is True

    def test_restore_multiple_rows(self, qapp):
        container = SearchContainer()
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "first"}, "op": None},
                {"filter": "text", "params": {"keywords": "second"}, "op": "OR"},
            ],
            "sort_by": "path",
            "ascending": False,
        }
        container.restore_state(state)
        assert len(container._rows) == 2
        assert not container._rows[0]._has_op
        assert container._rows[1]._has_op

    def test_restore_not_operator(self, qapp):
        container = SearchContainer()
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "first"}, "op": None},
                {"filter": "text", "params": {"keywords": "second"}, "op": "NOT"},
            ],
            "sort_by": "path",
            "ascending": False,
        }
        container.restore_state(state)
        assert container._rows[1].read_op() == "NOT"

    def test_restore_empty_rows_keeps_existing(self, qapp):
        container = SearchContainer()
        state = {"bars": [], "sort_by": "size", "ascending": True}
        container.restore_state(state)
        assert len(container._rows) == 1
        sort_name, ascending = container.get_sort()
        assert sort_name == "size"
        assert ascending is True

    def test_restore_updates_tool_placement(self, qapp):
        container = SearchContainer()
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "a"}, "op": None},
                {"filter": "text", "params": {"keywords": "b"}, "op": "OR"},
            ],
            "sort_by": "path",
            "ascending": True,
        }
        container.restore_state(state)
        assert container._tools_host is container._rows[-1]

    def test_save_preserves_disabled_rows(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        container._rows[1].set_enabled(False)
        state = container.save_state()
        assert len(state["bars"]) == 2
        assert state["bars"][0]["enabled"] is True
        assert state["bars"][1]["enabled"] is False

    def test_disabled_row_excluded_from_filter_entries(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        container._rows[1].set_enabled(False)
        entries = container.build_filter_entries()
        assert len(entries) == 1

    def test_restore_enabled_state(self, qapp):
        container = SearchContainer()
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "a"}, "op": None, "enabled": True},
                {"filter": "text", "params": {"keywords": "b"}, "op": "OR", "enabled": False},
            ],
            "sort_by": "path",
            "ascending": False,
        }
        container.restore_state(state)
        assert container._rows[0].is_enabled() is True
        assert container._rows[1].is_enabled() is False

    def test_restore_legacy_state_defaults_enabled(self, qapp):
        container = SearchContainer()
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "legacy"}, "op": None},
            ],
            "sort_by": "path",
            "ascending": False,
        }
        container.restore_state(state)
        assert container._rows[0].is_enabled() is True

    def test_roundtrip_disabled_row(self, qapp):
        container1 = SearchContainer()
        container1._add_row(TextFilter)
        container1._rows[1].set_enabled(False)
        state = container1.save_state()
        container2 = SearchContainer()
        container2.restore_state(state)
        assert len(container2._rows) == 2
        assert container2._rows[1].is_enabled() is False


class TestSearchContainerFolderWorker:
    def test_duplicate_call_skipped(self, qapp):
        container = SearchContainer()
        with patch.object(container, "_dispatcher") as mock_disp:
            container.run_folder_worker("dummy.db", ["/a"])
            first = mock_disp.post.call_count
            container.run_folder_worker("dummy.db", ["/a"])
            assert mock_disp.post.call_count == first

    def test_different_paths_not_skipped(self, qapp):
        container = SearchContainer()
        with patch.object(container, "_dispatcher") as mock_disp:
            container.run_folder_worker("dummy.db", ["/a"])
            first = mock_disp.post.call_count
            container.run_folder_worker("dummy.db", ["/b"])
            assert mock_disp.post.call_count == first + 1

    @pytest.mark.parametrize(
        ("kwargs_a", "kwargs_b"),
        [
            ({"include_subfolders": True}, {"include_subfolders": False}),
            ({"include_contained_files": True}, {"include_contained_files": False}),
        ],
    )
    def test_different_scope_options_not_skipped(self, qapp, kwargs_a, kwargs_b):
        container = SearchContainer()
        with patch.object(container, "_dispatcher") as mock_disp:
            container.run_folder_worker("dummy.db", ["/a"], **kwargs_a)
            first = mock_disp.post.call_count
            container.run_folder_worker("dummy.db", ["/a"], **kwargs_b)
            assert mock_disp.post.call_count == first + 1

    def test_scope_options_propagate_to_list_all_keys(self, qapp):
        container = SearchContainer()
        with patch.object(container, "_dispatcher") as mock_disp:
            mock_disp.post.side_effect = lambda task, priority=6, cancel=None: task()
            mock_disp.invoke.side_effect = lambda fn: fn()
            with patch("wafer.app.viewer.widgets.search_container.SearchComposer.list_all_keys", return_value=[]) as mock_list:
                container.run_folder_worker(
                    "dummy.db",
                    ["/a"],
                    include_subfolders=False,
                    include_contained_files=False,
                )

        scoped = [call.args[1] for call in mock_list.call_args_list if call.args[1]]
        assert len(scoped) == 1
        entries = scoped[0]
        assert (DirectoryFilter, {"directories": ["/a"], "include_subfolders": False}, None) in entries
        assert (ContainedFilesFilter, {"include": False}, None) in entries


class TestUpdateKeyCombos:
    def test_filepath_present_when_in_results(self, qapp):
        container = SearchContainer()
        container._key_store.set_data([("path", 10), ("prompt", 5), ("artist", 3)])
        w = container._rows[0].get_param_widget()
        assert "path" in w.keys_combo.active_keys
        assert "path" in w.keys_combo.checked_items()
        assert dict(w.keys_combo._popup.catalog_data())["path"] == 10

    def test_empty_results_keeps_default_key(self, qapp):
        container = SearchContainer()
        container._key_store.set_data([])
        w = container._rows[0].get_param_widget()
        assert w.keys_combo.active_keys == ["path"]

    def test_all_rows_receive_data(self, qapp):
        container = SearchContainer()
        container._add_row(TextFilter)
        container._key_store.set_data([("path", 10), ("prompt", 5)])
        for row in container._rows:
            w = row.get_param_widget()
            assert "path" in w.keys_combo.active_keys
            catalog_keys = [k for k, _ in w.keys_combo._popup.catalog_data()]
            assert "prompt" in catalog_keys

    def test_new_row_receives_existing_data(self, qapp):
        container = SearchContainer()
        container._key_store.set_data([("path", 20), ("artist", 8)])
        container._add_row(TextFilter)
        w = container._rows[1].get_param_widget()
        assert "path" in w.keys_combo.active_keys
        catalog_keys = [k for k, _ in w.keys_combo._popup.catalog_data()]
        assert "artist" in catalog_keys

    def test_restored_rows_receive_existing_data(self, qapp):
        container = SearchContainer()
        container._key_store.set_data([("path", 15), ("prompt", 7)])
        state = {
            "bars": [
                {"filter": "text", "params": {"keywords": "a"}, "op": None},
                {"filter": "text", "params": {"keywords": "b"}, "op": "OR"},
            ],
            "sort_by": "path",
            "ascending": True,
        }
        container.restore_state(state)
        for row in container._rows:
            w = row.get_param_widget()
            assert "path" in w.keys_combo.active_keys


class TestInvalidateKeyCache:
    def test_invalidate_allows_same_paths(self, qapp):
        container = SearchContainer()
        with patch.object(container, "_dispatcher") as mock_disp:
            container.run_folder_worker("db1.db", ["/a"])
            first = mock_disp.post.call_count
            container.invalidate_key_cache()
            container.run_folder_worker("db2.db", ["/a"])
            assert mock_disp.post.call_count > first


class TestFilterInheritance:
    def test_new_row_inherits_settings_from_existing(self, qapp):
        container = SearchContainer()
        primary = container._rows[0].get_param_widget()
        primary.write_params(
            {
                "query_mode": "LIKE",
                "keyword_mode": "OR",
                "keyword_separator": " ",
                "keys": ["prompt", "path"],
            }
        )
        container._add_row(TextFilter)
        second = container._rows[1].get_param_widget()
        params = second.read_params()
        assert params["query_mode"] == "LIKE"
        assert params["keyword_mode"] == "OR"
        assert params["keyword_separator"] == " "

    def test_new_row_does_not_inherit_keywords(self, qapp):
        container = SearchContainer()
        primary = container._rows[0].get_param_widget()
        primary.write_params({"keywords": "sunset"})
        container._add_row(TextFilter)
        second = container._rows[1].get_param_widget()
        params = second.read_params()
        assert params["keywords"] == ""

    def test_later_row_overwrites_earlier(self, qapp):
        container = SearchContainer()
        primary = container._rows[0].get_param_widget()
        primary.write_params({"query_mode": "LIKE"})
        container._add_row(TextFilter)
        second = container._rows[1].get_param_widget()
        second.write_params({"query_mode": "GLOB"})
        container._add_row(TextFilter)
        third = container._rows[2].get_param_widget()
        params = third.read_params()
        assert params["query_mode"] == "GLOB"

    def test_collect_inherited_params_empty_when_no_rows(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        assert container._collect_inherited_params() == {}

    def test_cross_filter_inheritance_keys(self, qapp):
        from extensions.additional_filters.regex_filter import RegexFilter

        container = SearchContainer()
        container._key_store.set_data([("path", 10), ("prompt", 5)])
        primary = container._rows[0].get_param_widget()
        primary.keys_combo.set_checked(["prompt"])
        container._add_row(RegexFilter)
        second = container._rows[1].get_param_widget()
        params = second.read_params()
        assert "prompt" in (params.get("keys") or [])


class TestSelectableParamWidgets:
    def test_filter_rows_returns_matching_rows(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        container._add_row(_SelectableFilter)
        container._add_row(TextFilter)

        rows = container.filter_rows("selectable")

        assert len(rows) == 1
        assert rows[0].filter_cls is _SelectableFilter

    def test_param_widgets_returns_matching_widgets(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        container._add_row(_SelectableFilter)
        container._add_row(_SelectableFilter)

        widgets = container.param_widgets("selectable")

        assert len(widgets) == 2
        assert all(isinstance(widget, _SelectableParamWidget) for widget in widgets)

    def test_param_widgets_can_filter_enabled_rows(self, qapp):
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        container._add_row(_SelectableFilter)
        container._add_row(_SelectableFilter)
        container._rows[1].set_enabled(False)

        widgets = container.param_widgets("selectable", enabled_only=True)

        assert len(widgets) == 1
        assert widgets[0] is container._rows[0].get_param_widget()


class TestAppliedRows:
    def test_applied_rows_behave_like_added_rows(self, qapp):
        container = SearchContainer()
        container.apply_bars(
            [
                {"filter": "text", "params": {"keywords": "first"}},
                {"filter": "text", "params": {"keywords": "second"}, "op": "OR", "enabled": False},
            ]
        )
        second = container._rows[1]
        assert second.read_op() == "OR"
        assert second.is_enabled() is False
        assert second.read_params()["keywords"] == "second"
        changed = []
        container.filter_changed.connect(lambda: changed.append(True))

        second.remove_requested.emit(second)

        assert len(container._rows) == 1
        assert changed == [True]


class TestUnavailableFilters:
    def test_bars_of_unavailable_filters_survive_a_round_trip(self, qapp):
        container = SearchContainer()
        missing = {"filter": "not_installed", "params": {"value": 3}, "op": "OR", "enabled": True}
        bars = [
            {"filter": "text", "params": {"keywords": "first"}, "op": None, "enabled": True},
            missing,
            {"filter": "text", "params": {"keywords": "last"}, "op": "AND", "enabled": False},
        ]

        with patch("wafer.app.viewer.widgets.search_container.AppLogger.warning") as warning:
            container.apply_bars(bars)

        warning.assert_called_once()
        assert len(container._rows) == 2
        saved = container.get_bars()
        assert [bar["filter"] for bar in saved] == ["text", "not_installed", "text"]
        assert saved[1] == missing

    def test_replacing_the_bars_drops_unavailable_ones(self, qapp):
        container = SearchContainer()
        container.apply_bars([{"filter": "not_installed", "params": {}}])

        container.apply_bars([{"filter": "text", "params": {"keywords": "x"}}])

        assert [bar["filter"] for bar in container.get_bars()] == ["text"]


def run_tasks_inline(container):
    posted = []
    dispatcher = patch.object(container, "_dispatcher").start()
    dispatcher.post.side_effect = lambda task, priority=6, cancel=None: posted.append(task)
    dispatcher.invoke.side_effect = lambda fn: fn()
    return posted


def run_all(posted):
    while posted:
        posted.pop(0)()


class TestKeyLoadCompletion:
    def teardown_method(self):
        patch.stopall()

    def test_failed_key_load_still_completes_and_can_be_retried(self, qapp):
        container = SearchContainer()
        posted = run_tasks_inline(container)
        done = []
        with patch("wafer.app.viewer.widgets.search_container.SearchComposer.list_all_keys", side_effect=RuntimeError("db is locked")):
            container.run_folder_worker("dummy.db", ["/a"], on_complete=lambda: done.append(True))
            run_all(posted)

        assert done == [True]
        container.run_folder_worker("dummy.db", ["/a"])
        assert len(posted) == 2

    def test_replaced_key_load_completes_with_the_newer_one(self, qapp):
        container = SearchContainer()
        posted = run_tasks_inline(container)
        done = []
        with patch("wafer.app.viewer.widgets.search_container.SearchComposer.list_all_keys", return_value=[("prompt", 1)]):
            container.run_folder_worker("dummy.db", ["/a"], on_complete=lambda: done.append("restore"))
            container.run_folder_worker("dummy.db", ["/b"])
            counts_a, _catalog, counts_b = posted
            counts_a()
            assert done == []
            counts_b()

        assert done == ["restore"]


CATALOG = [("path", 10), ("prompt", 5), ("artist", 3)]
SCOPED = {"/a": [("path", 2), ("prompt", 2)], "/b": [("artist", 1)], "/c": [("path", 1)]}


def fake_list_all_keys(self, engine, entries, sort_by_freq=False):
    if not entries:
        return CATALOG
    return SCOPED[entries[0][1]["directories"][0]]


def catalog_calls(mock):
    return [call for call in mock.call_args_list if not call.args[2]]


def test_merge_appends_keys_missing_from_the_catalog():
    assert merge_key_counts(CATALOG, [("artist", 2), ("new", 1)]) == [("path", 0), ("prompt", 0), ("artist", 2), ("new", 1)]


class TestWholeDbCatalog:
    def teardown_method(self):
        patch.stopall()

    def start(self):
        container = SearchContainer()
        posted = run_tasks_inline(container)
        mock = patch.object(SearchComposer, "list_all_keys", autospec=True, side_effect=fake_list_all_keys).start()
        return container, posted, mock

    def test_narrow_folder_keeps_every_db_key(self, qapp):
        container, posted, _ = self.start()
        container.run_folder_worker("dummy.db", ["/a"])
        run_all(posted)
        assert container._key_store.data == [("path", 2), ("prompt", 2), ("artist", 0)]

    def test_catalog_is_taken_once_per_db(self, qapp):
        container, posted, mock = self.start()
        container.run_folder_worker("dummy.db", ["/a"])
        run_all(posted)
        container.run_folder_worker("dummy.db", ["/b"])
        run_all(posted)
        assert len(catalog_calls(mock)) == 1
        assert mock.call_count == 3

    def test_whole_db_scope_counts_once(self, qapp):
        container, posted, mock = self.start()
        container.run_folder_worker("dummy.db", [])
        run_all(posted)
        assert mock.call_count == 1
        assert container._key_store.data == CATALOG

    def test_counts_do_not_wait_for_the_catalog(self, qapp):
        container, posted, _ = self.start()
        done = []
        container.run_folder_worker("dummy.db", ["/a"], on_complete=lambda: done.append(True))
        counts, catalog = posted
        counts()
        assert done == [True]
        assert container._key_store.data == []
        catalog()
        assert container._key_store.data == [("path", 2), ("prompt", 2), ("artist", 0)]

    def test_scope_change_after_an_update_shows_counts_with_the_old_catalog(self, qapp):
        container, posted, mock = self.start()
        container.run_folder_worker("dummy.db", ["/a"])
        run_all(posted)
        container.invalidate_key_cache()
        container.run_folder_worker("dummy.db", ["/b"])
        posted.pop(0)()
        assert len(catalog_calls(mock)) == 1
        assert container._key_store.data == [("path", 0), ("prompt", 0), ("artist", 1)]

    def test_scope_change_does_not_restart_a_catalog_retake(self, qapp):
        container, posted, mock = self.start()
        container.run_folder_worker("dummy.db", ["/a"])
        run_all(posted)
        container.invalidate_key_cache()
        container.run_folder_worker("dummy.db", ["/b"])
        container.run_folder_worker("dummy.db", ["/c"])
        assert len(posted) == 3
        run_all(posted)
        assert len(catalog_calls(mock)) == 2
        assert container._key_store.data == [("path", 1), ("prompt", 0), ("artist", 0)]

    def test_update_during_a_retake_retakes_once_more(self, qapp):
        container, posted, mock = self.start()
        container.run_folder_worker("dummy.db", ["/a"])
        container.invalidate_key_cache()
        container.run_folder_worker("dummy.db", ["/b"])
        run_all(posted)
        assert len(catalog_calls(mock)) == 2
        container.run_folder_worker("dummy.db", ["/c"])
        run_all(posted)
        assert len(catalog_calls(mock)) == 2

    def test_a_late_catalog_of_the_previous_db_is_dropped(self, qapp):
        container, posted, _ = self.start()
        container.run_folder_worker("db1.db", ["/a"])
        container.invalidate_key_cache()
        container.run_folder_worker("db2.db", [])
        _counts_db1, catalog_db1, counts_db2 = posted
        counts_db2()
        catalog_db1()
        assert container.current_catalog("db2.db") == CATALOG
        assert container.current_catalog("db1.db") is None

    def test_another_db_takes_its_own_catalog(self, qapp):
        container, posted, mock = self.start()
        container.run_folder_worker("db1.db", ["/a"])
        run_all(posted)
        container.run_folder_worker("db2.db", ["/b"])
        run_all(posted)
        assert len(catalog_calls(mock)) == 2
        assert container._key_store.data == [("path", 0), ("prompt", 0), ("artist", 1)]


def test_opening_the_sort_menu_again_adds_nothing(qtbot):
    container = SearchContainer()
    qtbot.addWidget(container)
    first = objects_after_opening(container, container._show_sort_menu, 1)
    assert objects_after_opening(container, container._show_sort_menu, 10) == first


def test_opening_the_row_menu_again_adds_nothing(qtbot):
    container = SearchContainer()
    qtbot.addWidget(container)
    row = container._rows[0]

    def show():
        container._show_row_menu(row, QtCore.QPoint(0, 0))

    first = objects_after_opening(container, show, 1)
    assert objects_after_opening(container, show, 10) == first
