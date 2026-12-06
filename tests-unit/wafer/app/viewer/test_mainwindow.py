from unittest.mock import ANY, MagicMock, call, patch

import pytest
from PySide6 import QtCore

from wafer.qt.common.dispatcher import CancelSlot, CancelToken


class TestUpdateTitle:
    def _make_win(self, db_name="default", selected_paths=None, slot_name=None):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow
            from wafer.core.store.workspace import WindowSlot

            win = MainWindow.__new__(MainWindow)
            win.database_name = db_name
            win._slot_entry = WindowSlot(slot_id="s1", name=slot_name) if slot_name is not None else None
            win.folder_view = MagicMock()
            win.folder_view.get_selected_paths.return_value = selected_paths or []
            win.setWindowTitle = MagicMock()
            return win

    def test_folders_show_folder_names(self):
        win = self._make_win(selected_paths=["/home/user/photos", "/mnt/data/images"])
        win._update_title()
        win.setWindowTitle.assert_called_once_with("photos, images")

    def test_no_folders_shows_db_name(self):
        win = self._make_win(db_name="mydb", selected_paths=[])
        win._update_title()
        win.setWindowTitle.assert_called_once_with("mydb")

    def test_no_folders_no_db_shows_app_name(self):
        from wafer.app.viewer.mainwindow import APP_NAME

        win = self._make_win(db_name="", selected_paths=[])
        win._update_title()
        win.setWindowTitle.assert_called_once_with(APP_NAME)


    def test_named_workspace_shows_name_only(self):
        win = self._make_win(selected_paths=["/home/user/photos"], slot_name="Work")
        win._update_title()
        win.setWindowTitle.assert_called_once_with("Work")


class TestSlotRenamed:
    def _make_win(self, slot_id="s1", name="Old"):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow
            from wafer.core.store.workspace import WindowSlot

            win = MainWindow.__new__(MainWindow)
            win.slot_id = slot_id
            win._slot_entry = WindowSlot(slot_id=slot_id, name=name)
            win._update_title = MagicMock()
            return win

    def test_slot_renamed_updates_own_title(self):
        win = self._make_win()
        win._on_slot_renamed("s1", "New")
        assert win._slot_entry.name == "New"
        win._update_title.assert_called_once_with()

    def test_slot_renamed_ignores_other_slots(self):
        win = self._make_win()
        win._on_slot_renamed("s2", "New")
        assert win._slot_entry.name == "Old"
        win._update_title.assert_not_called()

    def test_slot_renamed_before_the_slot_is_loaded_keeps_no_entry(self):
        win = self._make_win()
        win._slot_entry = None
        win._on_slot_renamed("s1", "New")
        assert win._slot_entry is None

    def test_renaming_does_not_change_the_entry_a_background_save_holds(self):
        win = self._make_win()
        held = win._slot_entry
        win.set_slot_name("New")
        assert (held.name, win._slot_entry.name) == ("Old", "New")


class TestSaveSlot:
    def _make_win(self, ready=True):
        import threading

        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow
            from wafer.core.store.workspace import WindowSlot

            win = MainWindow.__new__(MainWindow)
            win.slot_id = "s1"
            win._slot_ready = ready
            win._slot_entry = WindowSlot(slot_id="s1", name="Work") if ready else None
            win._slot_version = 0
            win._slot_write_lock = threading.Lock()
            win._workspace_store = MagicMock()
            win._dispatcher = MagicMock()
            win.ui_coord = MagicMock()
            win.path_coord = MagicMock()
            win.query_coord = MagicMock()
            win.ui_coord.capture.return_value = {"window_state": {"g": 1}}
            win.path_coord.capture.return_value = {"database_name": "db"}
            win.query_coord.capture.return_value = {"bars": []}
            return win

    def queued(self, win):
        return [c.args[0] for c in win._dispatcher.post.call_args_list]

    def test_captures_now_and_writes_in_the_background(self):
        win = self._make_win()
        win.save_slot()
        win._workspace_store.save_slot.assert_not_called()
        self.queued(win)[0]()
        saved = win._workspace_store.save_slot.call_args.args[0]
        assert (saved.slot_id, saved.name, saved.ui, saved.path, saved.query) == ("s1", "Work", {"window_state": {"g": 1}}, {"database_name": "db"}, {"bars": []})

    def test_wait_writes_before_returning(self):
        win = self._make_win()
        win.save_slot(wait=True)
        win._dispatcher.post.assert_not_called()
        win._workspace_store.save_slot.assert_called_once()

    def test_an_older_background_write_never_overwrites_a_newer_one(self):
        win = self._make_win()
        win.save_slot()
        win.ui_coord.capture.return_value = {"window_state": {"g": 2}}
        win.save_slot(wait=True)
        self.queued(win)[0]()
        assert [c.args[0].ui for c in win._workspace_store.save_slot.call_args_list] == [{"window_state": {"g": 2}}]

    def test_then_runs_after_the_write(self):
        win = self._make_win()
        order = MagicMock()
        win._workspace_store = order.store
        win.save_slot(then=order.then)
        order.then.assert_not_called()
        self.queued(win)[0]()
        assert [name for name, *_ in order.mock_calls] == ["store.save_slot", "then"]

    def test_before_the_slot_is_loaded_only_then_runs(self):
        win = self._make_win(ready=False)
        then = MagicMock()
        win.save_slot(then=then)
        self.queued(win)[0]()
        win._workspace_store.save_slot.assert_not_called()
        then.assert_called_once_with()


class TestSearchResultDiffCheck:
    def _make_win(self, last_paths=None, last_aspects=None):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win._last_paths = last_paths
            win._last_aspects = last_aspects
            win._folder_changed = False
            win.grid_view = MagicMock()
            win.file_model = MagicMock()
            win.overlay_stack = MagicMock()
            win.loading_indicator = MagicMock()
            win.search_row_widget = MagicMock()
            win.database_path = "test.db"
            win.folder_view = MagicMock()
            win.folder_view.get_selected_paths.return_value = []
            win.search_service = MagicMock()
            win.search_service.get.side_effect = lambda key, default=None: default
            win.file_list_provider = MagicMock()
            win.grid_overlay_host = MagicMock()
            return win

    def test_skip_when_paths_unchanged(self):
        paths = ["a.png", "b.png"]
        win = self._make_win(last_paths=paths, last_aspects=[1.0, 1.5])
        win._on_search_finished(paths, ["a.png", "b.png"], [1.0, 1.5])
        win.grid_view.set_paths.assert_not_called()
        win.grid_view.layout_ready.emit.assert_called_once_with()
        win.search_row_widget.run_folder_worker.assert_called_once()

    def test_update_when_paths_changed(self):
        win = self._make_win(last_paths=["a.png"])
        new_paths = ["a.png", "b.png"]
        win._on_search_finished(new_paths, new_paths, [1.0, 1.5])
        win.grid_view.set_paths.assert_called_once()
        assert win._last_paths is new_paths

    def test_new_aspects_of_the_same_paths_update_only_the_grid(self):
        paths = ["a.png", "b.png"]
        win = self._make_win(last_paths=paths, last_aspects=[1.0, 1.0])
        index = {"a.png": 0, "b.png": 1}
        win._on_search_finished(paths, paths, [1.0, 1.5], index)
        win.grid_view.set_paths.assert_called_once_with(paths, paths, [1.0, 1.5], keep_scroll=True, path_index=index)
        win.file_list_provider.on_search_results.assert_not_called()
        assert win._last_aspects == [1.0, 1.5]

    def test_the_path_index_goes_to_the_grid_and_the_file_list(self):
        win = self._make_win(last_paths=["a.png"])
        paths = ["a.png", "b.png"]
        index = {"a.png": 0, "b.png": 1}
        win._on_search_finished(paths, paths, [1.0, 1.5], index)
        assert win.grid_view.set_paths.call_args.kwargs["path_index"] is index
        win.file_list_provider.on_search_results.assert_called_once_with(paths, paths, index)

    def test_first_search_always_updates(self):
        win = self._make_win(last_paths=None)
        paths = ["a.png"]
        win._on_search_finished(paths, paths, [1.0])
        win.grid_view.set_paths.assert_called_once()
        assert win._last_paths is paths


class TestOnDbUpdated:
    def _make_win(self, file_on=True, meta_on=True):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.search_row_widget = MagicMock()
            win.search_service = MagicMock()
            settings = {"auto_execute_on_file_update": file_on, "auto_execute_on_meta_update": meta_on}
            win.search_service.get.side_effect = lambda key, default=None: settings.get(key, default)
            win.search = MagicMock()
            win.database_path = "test.db"
            win.database_name = "testdb"
            return win

    @pytest.mark.parametrize("handler", ["_on_files_updated", "_on_meta_updated"])
    def test_an_update_invalidates_the_key_cache_and_searches(self, handler):
        win = self._make_win()
        getattr(win, handler)("testdb")
        win.search_row_widget.invalidate_key_cache.assert_called_once()
        win.search.assert_called_once_with(db_updated=True)

    @pytest.mark.parametrize(("handler", "off"), [("_on_files_updated", {"file_on": False}), ("_on_meta_updated", {"meta_on": False})])
    def test_a_disabled_update_skips_search_but_still_invalidates_the_key_cache(self, handler, off):
        win = self._make_win(**off)
        getattr(win, handler)("testdb")
        win.search_row_widget.invalidate_key_cache.assert_called_once()
        win.search.assert_not_called()

    def test_file_update_disabled_does_not_block_meta_update(self):
        win = self._make_win(file_on=False)
        win._on_meta_updated("testdb")
        win.search.assert_called_once_with(db_updated=True)

    def test_meta_update_disabled_does_not_block_file_update(self):
        win = self._make_win(meta_on=False)
        win._on_files_updated("testdb")
        win.search.assert_called_once_with(db_updated=True)

    def test_a_migrated_db_searches_even_when_file_updates_are_disabled(self):
        win = self._make_win(file_on=False, meta_on=False)
        win._on_db_migrated("testdb")
        win.search.assert_called_once_with(db_updated=True)

    @pytest.mark.parametrize("handler", ["_on_files_updated", "_on_meta_updated", "_on_db_migrated"])
    def test_ignores_other_db(self, handler):
        win = self._make_win()
        getattr(win, handler)("other_db")
        win.search_row_widget.invalidate_key_cache.assert_not_called()
        win.search.assert_not_called()


class TestDatabaseUpdating:
    @pytest.fixture
    def win(self, qtbot):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.overlay_stack = MagicMock()
            win.loading_indicator = MagicMock()
            win.database_update_overlay = MagicMock()
            hidden = [True]
            win.database_update_overlay.isHidden.side_effect = lambda: hidden[0]
            win.database_update_overlay.start.side_effect = lambda: hidden.__setitem__(0, False)
            win.database_update_overlay.stop.side_effect = lambda: hidden.__setitem__(0, True)
            win.search = MagicMock()
            win._database_update_recheck = QtCore.QTimer()
            win._database_update_recheck.setSingleShot(True)
            win._database_update_recheck.setInterval(10)
            win._database_update_recheck.timeout.connect(lambda: win.search(db_updated=True))
            yield win
            win._database_update_recheck.stop()

    def test_updating_replaces_the_spinner_with_the_overlay_and_searches_again_later(self, win, qtbot):
        win._on_database_updating()

        win.loading_indicator.stop.assert_called_once()
        win.overlay_stack.show_persistent.assert_called_once_with("database_updating")
        assert not win.database_update_overlay.isHidden()
        qtbot.waitUntil(lambda: win.search.called, timeout=1000)
        win.search.assert_called_once_with(db_updated=True)

    def test_a_search_while_updating_does_not_show_the_spinner(self, win):
        win._on_database_updating()
        win.loading_indicator.reset_mock()

        win._on_search_started()

        win.loading_indicator.start.assert_not_called()

    @pytest.mark.parametrize("end", [lambda w: w._end_database_update(["a"], ["a"], [1.0], {}), lambda w: w._on_search_failed()])
    def test_a_finished_or_failed_search_ends_the_update(self, win, end):
        win._on_database_updating()

        end(win)

        assert win.database_update_overlay.isHidden()
        win.overlay_stack.hide_persistent.assert_any_call("database_updating")
        assert not win._database_update_recheck.isActive()

    def test_the_spinner_shows_again_once_the_update_ended(self, win):
        win._on_database_updating()
        win._end_database_update()

        win._on_search_started()

        win.loading_indicator.start.assert_called_once()


class TestOnDbReloadFailed:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win._db_reload_cancel = MagicMock()
            win._db_reload_callbacks = []
            win._hide_loading = MagicMock()
            return win

    def test_runs_on_complete_after_failure(self):
        win = self._make_win()
        prompt = MagicMock()
        win._db_reload_callbacks = [prompt]
        with patch("wafer.app.viewer.mainwindow.Notifier"):
            win._on_db_reload_failed("db", RuntimeError("boom"), CancelToken())
        prompt.assert_called_once_with()
        assert win._db_reload_callbacks == []

    def test_no_on_complete_is_safe(self):
        win = self._make_win()
        with patch("wafer.app.viewer.mainwindow.Notifier"):
            win._on_db_reload_failed("db", RuntimeError("boom"), CancelToken())
        assert win._db_reload_cancel is None

    def test_failure_of_a_superseded_reload_leaves_its_callbacks_to_the_newer_one(self):
        win = self._make_win()
        prompt = MagicMock()
        win._db_reload_callbacks = [prompt]
        cancel = CancelToken()
        cancel.cancel()
        with patch("wafer.app.viewer.mainwindow.Notifier") as notifier:
            win._on_db_reload_failed("db", RuntimeError("boom"), cancel)
        prompt.assert_not_called()
        notifier.error.assert_not_called()
        assert win._db_reload_callbacks == [prompt]


class TestSupersededDbReload:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win._db_reload_cancel = None
            win._db_reload_callbacks = []
            win._dispatcher = MagicMock()
            win.folder_view = MagicMock()
            win.grid_overlay_host = MagicMock()
            win.refresh_search = MagicMock()
            win._check_folder_callout = MagicMock()
            return win

    def apply(self, win, call_index):
        task = win._dispatcher.post.call_args_list[call_index].args[0]
        with patch("wafer.app.viewer.mainwindow.SettingDB") as setting_db:
            setting_db.return_value.get_all_folder_settings.return_value = ([], [], [])
            task()
        win._dispatcher.invoke.call_args_list[-1].args[0]()

    def test_the_newer_reload_runs_the_callback_of_the_one_it_replaced(self):
        win = self._make_win()
        restore_done = MagicMock()
        win._reload_db_async("a", on_complete=restore_done)
        win._reload_db_async("b")
        self.apply(win, 1)
        restore_done.assert_called_once_with()
        win.refresh_search.assert_called_once_with()
        assert win._db_reload_callbacks == []

    def test_a_reload_with_its_own_callback_does_not_search_by_itself(self):
        win = self._make_win()
        first, second = MagicMock(), MagicMock()
        win._reload_db_async("a", on_complete=first)
        win._reload_db_async("b", on_complete=second)
        self.apply(win, 1)
        first.assert_called_once_with()
        second.assert_called_once_with()
        win.refresh_search.assert_not_called()

    def test_the_replaced_reload_finishing_late_does_nothing(self):
        win = self._make_win()
        restore_done = MagicMock()
        win._reload_db_async("a", on_complete=restore_done)
        with patch("wafer.app.viewer.mainwindow.SettingDB"):
            win._dispatcher.post.call_args.args[0]()
        win._reload_db_async("b")
        win._dispatcher.invoke.call_args.args[0]()
        restore_done.assert_not_called()
        win.folder_view.set_folders.assert_not_called()
        assert win._db_reload_callbacks == [restore_done]


class TestProgress:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.database_name = "db1"
            win.database_path = "db1.db"
            win.progress_bar = MagicMock()
            win._dispatcher = MagicMock()
            win._node = MagicMock()
            win._progress_query = CancelSlot()
            win.search_service = MagicMock()
            win.search_row_widget = MagicMock()
            win.refresh_db_selector = MagicMock()
            win._update_title = MagicMock()
            win._reload_db_async = MagicMock()
            return win

    def test_update_progress_shows_only_its_own_database(self):
        win = self._make_win()
        win.update_progress("other", 1, 2)
        win.progress_bar.setProgress.assert_not_called()
        win.update_progress("db1", 1, 2)
        win.progress_bar.setProgress.assert_called_once_with(1, 2)

    def test_query_progress_waits_for_the_node_off_the_main_thread(self):
        win = self._make_win()
        win.query_progress()
        win._node.wait_registered.assert_not_called()
        win._node.send.assert_not_called()
        win._dispatcher.post.call_args.args[0]()
        win._node.wait_registered.assert_called_once_with(5.0)
        win._node.send.assert_called_once_with("progress.query", dst="indexer", db="db1")

    def test_query_progress_sends_nothing_when_the_node_never_registers(self):
        win = self._make_win()
        win._node.wait_registered.return_value = False
        win.query_progress()
        win._dispatcher.post.call_args.args[0]()
        win._node.send.assert_not_called()

    def test_switching_database_queries_its_progress(self):
        win = self._make_win()
        win._node.wait_registered.return_value = True
        win.reload_database("db2")
        win.progress_bar.setProgress.assert_called_once_with(0, 0)
        win._dispatcher.post.call_args.args[0]()
        win._node.send.assert_called_once_with("progress.query", dst="indexer", db="db2")


    def test_reload_database_without_ipc_still_reloads(self):
        win = self._make_win()
        win._node = None
        win.reload_database("db2")
        assert win.database_name == "db2"
        win._reload_db_async.assert_called_once_with("db2", None)
        win._dispatcher.post.assert_not_called()

    def test_no_query_without_a_database_name(self):
        win = self._make_win()
        win.database_name = None
        win.query_progress()
        win._dispatcher.post.assert_not_called()

    def test_a_superseded_query_sends_nothing(self):
        win = self._make_win()
        win._node.wait_registered.return_value = True
        win.query_progress()
        first = win._dispatcher.post.call_args.args[0]
        win.database_name = "db2"
        win.query_progress()
        first()
        win._node.send.assert_not_called()
        win._dispatcher.post.call_args.args[0]()
        win._node.send.assert_called_once_with("progress.query", dst="indexer", db="db2")


def make_callout_host(qtbot, folders=()):
    from types import SimpleNamespace

    from PySide6 import QtWidgets

    from wafer.app.viewer.mainwindow import MainWindow

    class CalloutHost(QtWidgets.QMainWindow):
        changeEvent = MainWindow.changeEvent
        _check_folder_callout = MainWindow._check_folder_callout
        _show_folder_callout = MainWindow._show_folder_callout
        _dismiss_folder_callout = MainWindow._dismiss_folder_callout
        _forget_folder_callout = MainWindow._forget_folder_callout
        _on_folder_callout_destroyed = MainWindow._on_folder_callout_destroyed
        _recheck_folder_callout = MainWindow._recheck_folder_callout

    host = CalloutHost()
    qtbot.addWidget(host)
    shell = QtWidgets.QWidget()
    qtbot.addWidget(shell)
    host._closed = False
    host._folder_callout = None
    host._add_folder_btn = QtWidgets.QPushButton("Add", shell)
    host.setting_db = MagicMock()
    host.setting_db.get_all_parent_folders.return_value = list(folders)
    host.folder_view = SimpleNamespace(roots=tuple(folders))
    host.show()
    shell.show()
    qtbot.waitExposed(shell)
    return host, shell


def show_callout(qtbot, host):
    with patch("wafer.app.viewer.mainwindow.t", lambda text: text):
        host._check_folder_callout([])
    callout = host._folder_callout
    qtbot.waitUntil(lambda: callout.isVisible(), timeout=2000)
    return callout


def rebuild_shell(qtbot, host, shell):
    from PySide6 import QtWidgets

    new_shell = QtWidgets.QWidget()
    qtbot.addWidget(new_shell)
    host._add_folder_btn.setParent(new_shell)
    host._add_folder_btn.show()
    new_shell.show()
    shell.deleteLater()
    return new_shell


class TestFolderCallout:
    def test_the_callout_stays_when_the_window_is_deactivated_or_minimized(self, qtbot):
        from PySide6 import QtCore, QtWidgets

        host, shell = make_callout_host(qtbot)
        callout = show_callout(qtbot, host)
        qtbot.waitUntil(lambda: callout.windowOpacity() == 1.0, timeout=2000)

        QtWidgets.QApplication.sendEvent(host, QtCore.QEvent(QtCore.QEvent.ActivationChange))
        QtWidgets.QApplication.sendEvent(host, QtCore.QEvent(QtCore.QEvent.WindowStateChange))

        assert callout.isVisible()
        assert callout.track_timer.isActive()
        assert callout.fade.endValue() == 1.0
        assert host._folder_callout is callout

    def test_a_callout_lost_with_its_window_comes_back_on_the_new_window(self, qtbot):
        host, shell = make_callout_host(qtbot)
        old = show_callout(qtbot, host)

        with patch("wafer.app.viewer.mainwindow.t", lambda text: text):
            new_shell = rebuild_shell(qtbot, host, shell)
            qtbot.waitUntil(lambda: host._folder_callout not in (None, old) and host._folder_callout.isVisible(), timeout=3000)

        assert host._folder_callout.parent() is new_shell

    def test_a_callout_lost_with_its_window_stays_gone_once_folders_exist(self, qtbot):
        host, shell = make_callout_host(qtbot)
        show_callout(qtbot, host)
        host.setting_db.get_all_parent_folders.return_value = ["/root"]
        host.folder_view.roots = ("/root",)
        checks = []
        host._check_folder_callout = lambda roots: checks.append(roots)

        rebuild_shell(qtbot, host, shell)

        qtbot.waitUntil(lambda: bool(checks), timeout=2000)
        assert checks == [("/root",)]
        assert host._folder_callout is None

    def test_a_dismissed_callout_is_forgotten_and_not_brought_back(self, qtbot):
        from PySide6 import QtWidgets

        host, shell = make_callout_host(qtbot)
        callout = show_callout(qtbot, host)
        callout.fade.setDuration(20)
        destroyed = []
        callout.destroyed.connect(lambda: destroyed.append(True))

        with qtbot.waitSignal(callout.dismissed, timeout=2000):
            host._add_folder_btn.pressed.emit()
        qtbot.waitUntil(lambda: bool(destroyed), timeout=2000)
        QtWidgets.QApplication.processEvents()

        assert host._folder_callout is None


class TestReloadFolderList:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.setting_db = MagicMock()
            win.setting_db.get_all_folder_settings.return_value = (["/root"], ["/ignored"], [])
            win.folder_view = MagicMock()
            win._dismiss_folder_callout = MagicMock()
            return win, MainWindow

    def test_reload_reads_settings_off_the_main_thread_and_hands_them_to_the_tree(self):
        win, MainWindow = self._make_win()

        MainWindow._reload_folderlist_now(win)

        win.setting_db.get_all_folder_settings.assert_not_called()
        load_settings = win.folder_view.reload_folders_async.call_args.args[0]
        assert load_settings() == (["/root"], ["/ignored"], None)
        on_complete = win.folder_view.reload_folders_async.call_args.kwargs["on_complete"]
        on_complete(["/root"])
        win._dismiss_folder_callout.assert_called_once()

    def test_the_callout_stays_while_there_are_no_roots(self):
        win, MainWindow = self._make_win()

        MainWindow._reload_folderlist_now(win)
        win.folder_view.reload_folders_async.call_args.kwargs["on_complete"]([])

        win._dismiss_folder_callout.assert_not_called()

    def test_without_a_setting_db_the_tree_reloads_itself(self):
        win, MainWindow = self._make_win()
        win.setting_db = None

        MainWindow._reload_folderlist_now(win)

        win.folder_view.reload_tree.assert_called_once_with()
        win.folder_view.reload_folders_async.assert_not_called()


class TestPanelLayoutReset:
    def test_reset_floating_positions_saves_slot_when_repositioned(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win._layout_manager = MagicMock()
            win._layout_manager.reset_floating_positions.return_value = 2
            win.save_slot = MagicMock()

            result = win.reset_floating_positions()

        assert result == 2
        win._layout_manager.reset_floating_positions.assert_called_once_with()
        win.save_slot.assert_called_once_with()

    def test_reset_floating_positions_skips_save_when_none(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win._layout_manager = MagicMock()
            win._layout_manager.reset_floating_positions.return_value = 0
            win.save_slot = MagicMock()

            result = win.reset_floating_positions()

        assert result == 0
        win._layout_manager.reset_floating_positions.assert_called_once_with()
        win.save_slot.assert_not_called()


class TestFilesChanged:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.database_name = "mine"
            win.grid_view = MagicMock()
            win.file_viewer = MagicMock()
            return win

    def test_changes_of_this_database_reload_the_shown_files(self):
        win = self._make_win()
        win._on_files_changed("mine", {"modified": ["C:/a.png"], "removed": ["C:/b.png"]})
        win.grid_view.image_cache.discard_paths.assert_called_once_with(["C:/a.png", "C:/b.png"])
        win.grid_view.reload_paths.assert_called_once_with(["C:/a.png"])
        win.file_viewer.reload_paths.assert_called_once_with(["C:/a.png"])

    def test_changes_of_another_database_are_ignored(self):
        win = self._make_win()
        win._on_files_changed("other", {"modified": ["C:/a.png"], "removed": []})
        win.grid_view.image_cache.discard_paths.assert_not_called()
        win.grid_view.reload_paths.assert_not_called()


class TestToggleShow:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.isMinimized = MagicMock(return_value=False)
            win.isVisible = MagicMock(return_value=True)
            win.window_state = MagicMock()
            win.database_name = "testdb"
            return win

    def test_show_true_restores_window(self):
        win = self._make_win()
        win.toggle_show("testdb", True)
        win.window_state.restore_or_activate.assert_called_once()

    def test_show_false_minimizes_window(self):
        win = self._make_win()
        win.toggle_show("testdb", False)
        win.window_state.minimize.assert_called_once()

    def test_ignores_other_db(self):
        win = self._make_win()
        win.toggle_show("other_db", True)
        win.window_state.restore_or_activate.assert_not_called()


class TestPanelPluginStartup:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            return MainWindow.__new__(MainWindow), MainWindow

    def test_runs_all_panel_plugin_startups(self):
        win, MainWindow = self._make_win()
        from wafer.plugin.panel.base import BasePanelPlugin

        class ViewerPlugin(BasePanelPlugin):
            NAME = "viewer_panel"
            SCOPE = "viewer"

            def __init__(self):
                self.calls = 0

            def startup(self):
                self.calls += 1

            def create_widget(self):
                return MagicMock()

        class GlobalPlugin(BasePanelPlugin):
            NAME = "global_panel"
            SCOPE = "*"

            def __init__(self):
                self.calls = 0

            def startup(self):
                self.calls += 1

            def create_widget(self):
                return MagicMock()

        class TrayPlugin(BasePanelPlugin):
            NAME = "tray_panel"
            SCOPE = "tray"

            def __init__(self):
                self.calls = 0

            def startup(self):
                self.calls += 1

            def create_widget(self):
                return MagicMock()

        viewer_plugin = ViewerPlugin()
        global_plugin = GlobalPlugin()
        tray_plugin = TrayPlugin()

        registry = MagicMock()
        registry.list_all.return_value = [
            ViewerPlugin,
            GlobalPlugin,
            TrayPlugin,
        ]
        registry.instance.side_effect = lambda name: {
            "viewer_panel": viewer_plugin,
            "global_panel": global_plugin,
            "tray_panel": tray_plugin,
        }[name]

        with patch("wafer.plugin.panel.handler.panel_registry", registry):
            MainWindow._run_panel_plugin_startups(win)

        assert viewer_plugin.calls == 1
        assert global_plugin.calls == 1
        assert tray_plugin.calls == 1

    def test_logs_and_continues_when_panel_plugin_startup_fails(self):
        win, MainWindow = self._make_win()
        from wafer.plugin.panel.base import BasePanelPlugin

        class FailingPlugin(BasePanelPlugin):
            NAME = "broken_panel"
            SCOPE = "viewer"

            def startup(self):
                raise RuntimeError("boom")

            def create_widget(self):
                return MagicMock()

        class HealthyPlugin(BasePanelPlugin):
            NAME = "healthy_panel"
            SCOPE = "viewer"

            def __init__(self):
                self.calls = 0

            def startup(self):
                self.calls += 1

            def create_widget(self):
                return MagicMock()

        failing_plugin = FailingPlugin()
        healthy_plugin = HealthyPlugin()

        registry = MagicMock()
        registry.list_all.return_value = [
            FailingPlugin,
            HealthyPlugin,
        ]
        registry.instance.side_effect = lambda name: {
            "broken_panel": failing_plugin,
            "healthy_panel": healthy_plugin,
        }[name]

        with patch("wafer.plugin.panel.handler.panel_registry", registry), patch("wafer.app.viewer.mainwindow.AppLogger.warning") as warning:
            MainWindow._run_panel_plugin_startups(win)

        assert healthy_plugin.calls == 1
        warning.assert_called_once()


class TestWorkspaceLock:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win._workspace_lock = MagicMock()
            return win

    def test_close_by_restart_releases_lock_before_spawning(self):
        from wafer.app.lifecycle import CloseReason

        win = self._make_win()
        order = MagicMock()
        win.slot_id = "s1"
        win.save_slot = order.save_slot
        win._workspace_lock = order.workspace_lock
        win.close = MagicMock()

        with patch("wafer.core.platform.process.AppProcess.new_main", order.new_main):
            win.close_by_restart()

        assert order.mock_calls == [
            call.save_slot(wait=True),
            call.workspace_lock.release(),
            call.new_main("--viewer", "--slot", "s1"),
        ]
        assert win._close_reason == CloseReason.RESTART
        win.close.assert_called_once_with()

    def test_release_workspace_releases_the_lock(self):
        win = self._make_win()
        win.release_workspace()
        win._workspace_lock.release.assert_called_once_with()

    def test_a_window_needs_its_workspace_lock(self):
        import inspect

        from wafer.app.viewer.mainwindow import MainWindow

        parameter = inspect.signature(MainWindow.__init__).parameters["workspace_lock"]
        assert parameter.default is inspect.Parameter.empty
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY

    @pytest.mark.parametrize("stored", [True, False])
    def test_the_locked_workspace_is_loaded_without_writing(self, stored):
        from wafer.core.store.workspace import WindowSlot

        win = self._make_win()
        win.slot_id = "s1"
        entry = WindowSlot(slot_id="s1", name="Work")
        win._workspace_store = MagicMock()
        win._workspace_store.get_slot.return_value = entry if stored else None
        win._dispatcher = MagicMock()
        win._dispatcher.post.side_effect = lambda task, priority: task()
        win._dispatcher.invoke.side_effect = lambda callback: callback()
        win._on_slot_loaded = MagicMock()

        win._load_slot_async()

        win._workspace_store.get_slot.assert_called_once_with("s1")
        loaded = win._on_slot_loaded.call_args.args[0]
        assert (loaded.slot_id, loaded.name) == ("s1", "Work" if stored else "")
        assert not [c for c in win._workspace_store.mock_calls if c[0].startswith(("save", "update", "create"))]

    def test_on_close_releases_lock_after_stopping_ipc(self):
        from wafer.app.lifecycle import CloseReason

        win = self._make_win()
        order = MagicMock()
        win._closed = False
        win._folder_callout = None
        win._close_reason = CloseReason.SHUTDOWN
        win.save_slot = MagicMock()
        win._layout_manager = MagicMock()
        win._bridge = order.bridge
        win._workspace_lock = order.workspace_lock

        with patch("wafer.app.viewer.mainwindow.app_settings"), patch("wafer.app.viewer.mainwindow.t"):
            win.on_close()

        assert order.mock_calls == [call.bridge.stop(), call.workspace_lock.release()]

    def test_the_window_does_not_handle_events_in_python(self):
        from wafer.app.viewer.mainwindow import MainWindow

        assert "event" not in vars(MainWindow)

    def test_a_loaded_slot_always_restores_from_the_slot(self):
        from wafer.core.store.workspace import WindowSlot

        win = self._make_win()
        win.slot_id = "s1"
        win.start_ipc_listener = MagicMock()
        win._update_title = MagicMock()
        win.workspace_toolbar_widget = MagicMock()
        win._restore_from_slot = MagicMock()
        win.reload_database = MagicMock()
        win._run_panel_plugin_startups = MagicMock()
        entry = WindowSlot(slot_id="s1")
        prompt = MagicMock()

        with patch("wafer.app.startup.StartupTasks") as tasks:
            tasks.return_value.run.side_effect = lambda on_ready: on_ready(prompt)
            win._on_slot_loaded(entry)

        win._restore_from_slot.assert_called_once_with(entry, on_complete=ANY)
        win.reload_database.assert_not_called()


class TestOpenRequest:
    def _make_win(self, database_name="a", open_request=None, slot_restored=True):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.database_name = database_name
            win._open_request = open_request
            win._slot_restored = slot_restored
            win.reload_database = MagicMock()
            win.refresh_search = MagicMock()
            return win

    def _load_slot(self, win, prompt):
        from wafer.core.store.workspace import WindowSlot

        win.slot_id = "s1"
        win._workspace_lock = MagicMock()
        win.start_ipc_listener = MagicMock()
        win._update_title = MagicMock()
        win.workspace_toolbar_widget = MagicMock()
        win._run_panel_plugin_startups = MagicMock()
        restored = []
        win._restore_from_slot = lambda entry, on_complete: restored.append(on_complete)
        with patch("wafer.app.startup.StartupTasks") as tasks:
            tasks.return_value.run.side_effect = lambda on_ready: on_ready(prompt)
            win._on_slot_loaded(WindowSlot(slot_id="s1"))
        return restored

    def test_open_path_request_switches_database_first(self):
        win = self._make_win(database_name="a")
        with patch("wafer.app.viewer.mainwindow.Command") as command:
            win.open_path_request("C:/x.png", "b")
            win.reload_database.assert_called_once_with("b", on_complete=ANY)
            command.invoke.assert_not_called()
            win.reload_database.call_args.kwargs["on_complete"]()
        win.refresh_search.assert_called_once_with()
        command.invoke.assert_called_once_with("file.open_path", path="C:/x.png")

    def test_open_path_request_in_current_database_opens_now(self):
        for database_name in ("a", ""):
            win = self._make_win(database_name="a")
            with patch("wafer.app.viewer.mainwindow.Command") as command:
                win.open_path_request("C:/x.png", database_name)
            win.reload_database.assert_not_called()
            command.invoke.assert_called_once_with("file.open_path", path="C:/x.png")

    def test_open_path_request_waits_for_the_slot_restore(self):
        from wafer.app.viewer.workspace_launch import OpenRequest

        win = self._make_win(slot_restored=False, open_request=OpenRequest("C:/old.png", ""))
        with patch("wafer.app.viewer.mainwindow.Command") as command:
            win.open_path_request("C:/x.png", "b")
        command.invoke.assert_not_called()
        win.reload_database.assert_not_called()
        assert win._open_request == OpenRequest("C:/x.png", "b")

    def test_open_request_runs_once_after_the_slot_restore(self):
        from wafer.app.viewer.workspace_launch import OpenRequest

        win = self._make_win(slot_restored=False, open_request=OpenRequest("C:/x.png", "b"))
        order = MagicMock()
        win.open_path_request = order.open_path_request
        restored = self._load_slot(win, order.prompt)
        order.open_path_request.assert_not_called()

        restored[0]()
        restored[0]()

        assert order.mock_calls == [call.open_path_request("C:/x.png", "b"), call.prompt(), call.prompt()]
        assert win._open_request is None
        assert win._slot_restored is True

    def test_slot_restore_without_open_request_only_prompts(self):
        win = self._make_win(slot_restored=False)
        win.open_path_request = MagicMock()
        prompt = MagicMock()
        restored = self._load_slot(win, prompt)
        restored[0]()
        win.open_path_request.assert_not_called()
        prompt.assert_called_once_with()


class TestPanelPluginRegistration:
    def test_plugin_panels_pass_whether_they_show_notices(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
        from wafer.plugin.panel.base import BasePanelPlugin

        class BarPanel(BasePanelPlugin):
            NAME = "bar_panel"
            SHOWS_NOTICES = False

            def create_widget(self):
                return MagicMock()

        class ListPanel(BasePanelPlugin):
            NAME = "list_panel"

            def create_widget(self):
                return MagicMock()

        plugins = {"bar_panel": BarPanel(), "list_panel": ListPanel()}
        registry = MagicMock()
        registry.list_all.return_value = [BarPanel, ListPanel]
        registry.instance.side_effect = plugins.get
        win._layout_manager = MagicMock()

        with patch("wafer.plugin.panel.handler.panel_registry", registry):
            MainWindow._register_panel_plugins(win)

        shows = {c.args[0]: c.kwargs["shows_notices"] for c in win._layout_manager.register.call_args_list}
        assert shows == {"bar_panel": False, "list_panel": True}


class TestGridState:
    def _make_win(self):
        with patch("wafer.app.viewer.mainwindow.MainWindow.__init__", lambda self, *a, **kw: None):
            from wafer.app.viewer.mainwindow import MainWindow

            win = MainWindow.__new__(MainWindow)
            win.grid_view = MagicMock()
            win.grid_view.keep_mode = "selection"
            return win

    def test_save_grid_writes_keep_mode(self):
        state = self._make_win()._save_grid()
        assert state["keep_mode"] == "selection"
        assert "follow_selection_on_update" not in state

    def test_restore_grid_reads_keep_mode(self):
        win = self._make_win()
        win._restore_grid({"keep_mode": "center_path"})
        win.grid_view.set_keep_mode.assert_called_once_with("center_path")

    def test_restore_grid_ignores_the_old_key(self):
        win = self._make_win()
        win._restore_grid({"follow_selection_on_update": True})
        win.grid_view.set_keep_mode.assert_not_called()

    def test_save_grid_writes_the_zoom_as_a_ratio_of_the_width(self):
        win = self._make_win()
        win.grid_view.zoom_ratio = 0.25
        state = win._save_grid()
        assert state["zoom_ratio"] == 0.25
        assert "zoom" not in state

    def test_restore_grid_reads_the_zoom_ratio(self):
        win = self._make_win()
        win._restore_grid({"zoom_ratio": 0.25})
        assert win.grid_view.zoom_ratio == 0.25

    def test_restore_grid_ignores_the_old_pixel_zoom(self):
        win = self._make_win()
        win.grid_view.zoom_ratio = None
        win._restore_grid({"zoom": 256})
        assert win.grid_view.zoom_ratio is None
