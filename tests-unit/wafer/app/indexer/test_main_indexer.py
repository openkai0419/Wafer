import threading
from unittest.mock import MagicMock, patch

from types import SimpleNamespace

import pytest

from wafer.app.indexer.main_indexer import IndexerProcess, saved_parser_names
from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
from wafer.app.indexer.runtime.task import TaskPriority
from wafer.core.ipc.node import Node
from wafer.core.ipc.outbox import OutboxStore, scan_all_outbox


class TestOnDeleteRequested:
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_without_scheduler_calls_delete_directly(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = None
        proc.delete = MagicMock()
        proc._on_delete_requested()
        proc.delete.assert_called_once()

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_with_scheduler_cancels_and_submits(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc._on_delete_requested()
        proc.scheduler.cancel_all.assert_called_once()
        proc.scheduler.submit.assert_called_once()
        task = proc.scheduler.submit.call_args[0][0]
        assert task.priority == TaskPriority.SHUTDOWN
        assert task.name == "db_delete"


class TestDelete:
    @patch("wafer.app.indexer.main_indexer.remove_orphan_databases")
    @patch("wafer.app.indexer.main_indexer.delete_database_files")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_delete_sends_db_deleted_and_sets_stop_event(self, mock_node_cls, mock_del_files, mock_orphan):
        node = MagicMock()
        mock_node_cls.return_value = node
        stop = threading.Event()
        proc = IndexerProcess("test", stop_event=stop)
        proc.setting_db = MagicMock()
        proc.setting_db.db_name = "test_setting.db"
        proc.delete()
        node.send.assert_called_with("db.deleted", "test", dst="ALL")
        assert stop.is_set()

    @patch("wafer.app.indexer.main_indexer.remove_orphan_databases")
    @patch("wafer.app.indexer.main_indexer.delete_database_files")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_stop_after_delete_does_nothing(self, mock_node_cls, mock_del_files, mock_orphan):
        node = MagicMock()
        mock_node_cls.return_value = node
        proc = IndexerProcess("test", stop_event=threading.Event())
        proc.dispatcher = MagicMock()
        proc.delete()
        proc.stop()
        proc.dispatcher.stop.assert_called_once()
        node.stop.assert_called_once()

    @patch("wafer.app.indexer.main_indexer.remove_orphan_databases")
    @patch("wafer.app.indexer.main_indexer.delete_database_files")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_delete_announces_db_deleting_before_removing_files(self, mock_node_cls, mock_del_files, mock_orphan):
        node = MagicMock()
        mock_node_cls.return_value = node
        order = []
        node.send.side_effect = lambda topic, *a, **kw: topic != "dev.log" and order.append((topic, kw.get("dst")))
        mock_del_files.side_effect = lambda *a, **kw: order.append(("delete_files", None))
        proc = IndexerProcess("test")
        proc.setting_db = None
        proc.delete()
        assert order[:2] == [("db.deleting", "ALL"), ("delete_files", None)]

    @patch("wafer.app.indexer.main_indexer.remove_orphan_databases")
    @patch("wafer.app.indexer.main_indexer.delete_database_files")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_delete_with_setting_db_none(self, mock_node_cls, mock_del_files, mock_orphan):
        node = MagicMock()
        mock_node_cls.return_value = node
        proc = IndexerProcess("test")
        proc.setting_db = None
        proc.delete()
        mock_del_files.assert_called_once()
        node.send.assert_called_with("db.deleted", "test", dst="ALL")


class TestPeriodicBackfill:
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_request_backfill_without_scanner(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scanner = None
        proc._request_backfill()

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_request_idle_rescan_without_watcher(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.folder_watcher = None
        proc._request_idle_rescan()


class TestProgressWiring:
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_progress_query_reports_the_current_values(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc._progress = MagicMock()
        assert proc._on_progress_query(SimpleNamespace(payload=None)) is True
        proc._progress.report.assert_called_once_with()

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_progress_query_is_subscribed(self, mock_node_cls):
        node = MagicMock()
        mock_node_cls.return_value = node
        proc = IndexerProcess("test")
        node.subscribe.assert_any_call("progress.query", proc._on_progress_query)

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_progress_query_before_start_watch_does_nothing(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        assert proc._on_progress_query(SimpleNamespace(payload=None)) is True

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_progress_checks_are_not_scheduler_tasks(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc._register_periodic_tasks()
        tasks = {call.args[0].name for call in proc.scheduler.add_periodic_task.call_args_list}
        assert not tasks & {"idle_progress_reset", "progress_stall_check"}

    @patch("wafer.app.indexer.main_indexer.CollectorReceiver")
    @patch("wafer.app.indexer.main_indexer.CollectorDispatcher")
    @patch("wafer.app.indexer.main_indexer.FolderWatcher")
    @patch("wafer.app.indexer.main_indexer.SettingWatcher")
    @patch("wafer.app.indexer.main_indexer.DirectoryScanner")
    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    @patch("wafer.app.indexer.main_indexer.collector_resolver")
    @patch("wafer.app.indexer.main_indexer.FileDB")
    @patch("wafer.app.indexer.main_indexer.SettingDB")
    @patch("wafer.app.indexer.main_indexer.data_db_path", return_value="test.db")
    @patch("wafer.app.indexer.main_indexer.setting_db_path", return_value="test_setting.db")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_stall_warning_comes_while_the_background_lane_is_stuck(
        self, mock_node_cls, _sp, _dp, mock_setting_db, _writer, mock_collectors, mock_parsers, _scanner, _sw, _fw, _dispatcher, _recv, monkeypatch
    ):
        from wafer.app.indexer.runtime import progress_aggregator
        from wafer.app.indexer.runtime.task import Task

        monkeypatch.setattr(progress_aggregator, "STALL_SECONDS", 0.05)
        monkeypatch.setattr(progress_aggregator, "STALL_CHECK_INTERVAL", 0.01)
        warned = threading.Event()
        monkeypatch.setattr(progress_aggregator.AppLogger, "warning", lambda msg, *a, **k: "[progress stalled]" in msg and warned.set())
        mock_node_cls.return_value = MagicMock()
        mock_collectors.summary.return_value = []
        mock_parsers.names.return_value = []
        mock_setting_db.return_value.get_enabled_collectors.return_value = []
        mock_setting_db.return_value.get_all_folder_settings.return_value = ([], [], [])
        proc = IndexerProcess("test")
        proc.start_watch()
        stuck, release = threading.Event(), threading.Event()
        try:
            proc.scheduler.submit(Task.create("stuck", priority=TaskPriority.MAINTENANCE, run=lambda: stuck.set() or release.wait(10.0)))
            assert stuck.wait(5.0)
            proc._progress.open("scan", 1)

            assert warned.wait(5.0)
        finally:
            release.set()
            proc._stop_components()
        assert proc._progress._stall_watch is None

    @patch("wafer.app.indexer.main_indexer.CollectorReceiver")
    @patch("wafer.app.indexer.main_indexer.CollectorDispatcher")
    @patch("wafer.app.indexer.main_indexer.FolderWatcher")
    @patch("wafer.app.indexer.main_indexer.SettingWatcher")
    @patch("wafer.app.indexer.main_indexer.DirectoryScanner")
    @patch("wafer.app.indexer.main_indexer.TaskScheduler")
    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    @patch("wafer.app.indexer.main_indexer.collector_resolver")
    @patch("wafer.app.indexer.main_indexer.FileDB")
    @patch("wafer.app.indexer.main_indexer.SettingDB")
    @patch("wafer.app.indexer.main_indexer.data_db_path", return_value="test.db")
    @patch("wafer.app.indexer.main_indexer.setting_db_path", return_value="test_setting.db")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_writer_pending_counts_reach_the_progress(
        self, mock_node_cls, _sp, _dp, mock_setting_db, mock_writer_cls, mock_collectors, mock_parsers, _sched, mock_scanner_cls, _sw, _fw, mock_dispatcher_cls, _recv
    ):
        mock_node_cls.return_value = MagicMock()
        mock_collectors.summary.return_value = []
        mock_parsers.names.return_value = []
        mock_setting_db.return_value.get_enabled_collectors.return_value = []
        mock_setting_db.return_value.get_all_folder_settings.return_value = ([], [], [])
        listeners = []
        writer = mock_writer_cls.return_value
        scanner = MagicMock()
        scanner.start.side_effect = lambda: listeners.append(writer.on_pending_added)
        mock_scanner_cls.return_value = scanner
        mock_dispatcher_cls.side_effect = lambda *a, **k: listeners.append(writer.on_pending_added) or MagicMock()
        proc = IndexerProcess("test")
        proc.start_watch()
        assert listeners == [proc._progress.add_pending] * 2

    @pytest.mark.parametrize("migrated, announced", [(True, 1), (False, 0)])
    @patch("wafer.app.indexer.main_indexer.ProgressAggregator")
    @patch("wafer.app.indexer.main_indexer.CollectorReceiver")
    @patch("wafer.app.indexer.main_indexer.CollectorDispatcher")
    @patch("wafer.app.indexer.main_indexer.FolderWatcher")
    @patch("wafer.app.indexer.main_indexer.SettingWatcher")
    @patch("wafer.app.indexer.main_indexer.DirectoryScanner")
    @patch("wafer.app.indexer.main_indexer.TaskScheduler")
    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    @patch("wafer.app.indexer.main_indexer.collector_resolver")
    @patch("wafer.app.indexer.main_indexer.FileDB")
    @patch("wafer.app.indexer.main_indexer.SettingDB")
    @patch("wafer.app.indexer.main_indexer.data_db_path", return_value="test.db")
    @patch("wafer.app.indexer.main_indexer.setting_db_path", return_value="test_setting.db")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_start_watch_announces_update_after_migration(
        self, mock_node_cls, _sp, _dp, mock_setting_db, mock_writer_cls, mock_collectors, mock_parsers, _sched, _scanner, _sw, _fw, _dispatcher, _recv, mock_progress_cls, migrated, announced
    ):
        mock_node_cls.return_value = MagicMock()
        mock_collectors.summary.return_value = []
        mock_parsers.names.return_value = []
        mock_setting_db.return_value.get_enabled_collectors.return_value = []
        mock_setting_db.return_value.get_all_folder_settings.return_value = ([], [], [])
        mock_writer_cls.return_value.initialize_database.return_value = migrated
        proc = IndexerProcess("test")
        proc.start_watch()
        sent = [c.args[0] for c in mock_progress_cls.return_value.send_event.call_args_list]
        assert sent.count("files.updated") == announced
        assert sent.count("db.migrated") == announced

    def test_real_writer_insert_pending_counts_tracked_names(self, tmp_path):
        from wafer.core.db.file_db import FileDB

        writer = FileDB(tmp_path / "test.db")
        writer.start()
        writer.initialize_database()
        try:
            progress = ProgressAggregator("test", MagicMock())
            progress.track_pending(["exif"])
            writer.on_pending_added = progress.add_pending
            sources = ["a.png", "b.png"]
            writer.upsert_sources([(p, f"hash-{p}", 1, 1.0, None, None) for p in sources], [])
            writer.insert_pending(sources, ["exif"])
            assert progress.total == 2
        finally:
            writer.close()


class TestPeriodicTaskConfig:
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_idle_rescan_is_retry_priority(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc._register_periodic_tasks()
        tasks = {call.args[0].name: call.args[0] for call in proc.scheduler.add_periodic_task.call_args_list}
        task = tasks["idle_rescan"].create_task()
        assert task.priority == TaskPriority.RETRY

    @patch("wafer.app.indexer.main_indexer.parser_resolver.batch_timeout", return_value=900.0)
    @patch("wafer.app.indexer.main_indexer.collector_resolver.batch_timeout", return_value=1200.0)
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_idle_base_delay_uses_child_batch_timeout(self, mock_node_cls, _collector_timeout, _parser_timeout):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc._register_periodic_tasks(["florence"], ["novelai"])
        tasks = {call.args[0].name: call.args[0] for call in proc.scheduler.add_periodic_task.call_args_list}
        proc.scheduler.set_idle_base_delay.assert_called_once_with(1260.0)
        assert tasks["retry_stale_dispatched"].idle_delay == 60.0
        assert tasks["backfill_pending"].idle_delay == 120.0
        assert tasks["idle_rescan"].idle_delay == 300.0
        assert tasks["cleanup_optimize"].idle_delay == 1800.0

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_hourly_backfill_reports_the_rows_it_finds_missing(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc.scanner = MagicMock()
        proc._register_periodic_tasks()
        backfill = {call.args[0].name: call.args[0] for call in proc.scheduler.add_periodic_task.call_args_list}["backfill_pending"]

        task = backfill.create_task()
        task.run()

        assert (backfill.interval, backfill.once_per_idle, task.priority) == (3600.0, False, TaskPriority.RETRY)
        proc.scanner.backfill_pending.assert_called_once_with(warn_if_missing=True)

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_stale_reset_goes_through_both_dispatchers(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc.dispatcher = MagicMock()
        proc.parser_dispatcher = MagicMock()
        proc.writer = MagicMock()
        proc._register_periodic_tasks()
        tasks = {call.args[0].name: call.args[0] for call in proc.scheduler.add_periodic_task.call_args_list}
        tasks["retry_stale_dispatched"].create_task().run()
        proc.dispatcher.retry_stale.assert_called_once_with()
        proc.parser_dispatcher.retry_stale.assert_called_once_with()
        proc.writer.reset_stale.assert_not_called()

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_idle_base_delay_uses_grace_without_children(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scheduler = MagicMock()
        proc._register_periodic_tasks()
        proc.scheduler.set_idle_base_delay.assert_called_once_with(60.0)


@patch("wafer.app.indexer.main_indexer.Node")
def test_rescan_resumes_paused_rows_in_both_dispatchers(mock_node_cls):
    node = MagicMock()
    mock_node_cls.return_value = node
    proc = IndexerProcess("test")
    proc.dispatcher = MagicMock()
    proc.parser_dispatcher = MagicMock()
    proc.folder_watcher = MagicMock()
    handlers = {call.args[0]: call.args[1] for call in node.subscribe.call_args_list}

    assert handlers["rescan"](MagicMock()) is True

    proc.dispatcher.resume_paused.assert_called_once_with()
    proc.parser_dispatcher.resume_paused.assert_called_once_with()
    proc.folder_watcher.rescan_all.assert_called_once_with()


class TestIdleTasksWhileRowsAreCollectedAgain:
    SIX_HOURS = 6 * 60 * 60
    RESULT_DELAY = 5

    @pytest.fixture
    def indexer(self, tmp_path, monkeypatch):
        from wafer.core.db.file_db import FileDB
        from wafer.app.indexer.dispatch import plugin_dispatcher
        from wafer.app.indexer.dispatch.collector_dispatcher import CollectorDispatcher
        from wafer.app.indexer.runtime import scheduler as scheduler_module
        from wafer.app.indexer.runtime.scheduler import TaskScheduler
        from wafer.core.db.db_utils import open_readonly

        now = [10_000.0]
        fake_time = SimpleNamespace(monotonic=lambda: now[0])
        monkeypatch.setattr(scheduler_module, "time", fake_time)
        monkeypatch.setattr(plugin_dispatcher, "time", fake_time)

        writer = FileDB(tmp_path / "test.db")
        writer.start()
        writer.initialize_database()
        with patch("wafer.app.indexer.main_indexer.Node"):
            proc = IndexerProcess("test")
        proc.scheduler = TaskScheduler()
        proc.writer = writer
        proc.scanner = MagicMock()
        proc.folder_watcher = MagicMock()
        proc._progress = MagicMock(maximum=0)
        proc.dispatcher = CollectorDispatcher("test", tmp_path / "test.db", proc.scheduler, writer, proc._progress, plugins=["exif"])
        proc.dispatcher._node = MagicMock()
        proc.dispatcher._node.nudge_undelivered.return_value = False
        proc.dispatcher._read_conn = open_readonly(tmp_path / "test.db")
        proc._register_periodic_tasks(["exif"])
        yield proc, now
        proc.dispatcher._read_conn.close()
        writer.close()

    def _run(self, proc, now, sources, paused=()):
        proc.writer.upsert_sources([(s, f"hash-{s}", 1, 1.0, None, None) for s in sources], [])
        proc.writer.insert_pending(sources, ["exif"])
        scheduler = proc.scheduler
        node = proc.dispatcher._node
        replies = []
        start = now[0]
        while now[0] - start < self.SIX_HOURS:
            scheduler._check_periodic_tasks()
            while not scheduler._background_queue.empty():
                task = scheduler._background_queue.get_nowait()
                task.run()
                if task.priority <= TaskPriority.DISPATCH:
                    scheduler.note_activity()
            if int(now[0]) % 2 == 0:
                sent_before = node.send_reliable.call_count
                proc.dispatcher._dispatch_pending()
                for call in node.send_reliable.call_args_list[sent_before:]:
                    batch_paused = [p for p in call.args[1]["paths"] if p in paused]
                    replies.append((now[0] + self.RESULT_DELAY, call.args[1]["batch"], batch_paused))
            for reply in [r for r in replies if r[0] <= now[0]]:
                replies.remove(reply)
                proc.dispatcher.batch_done("exif", reply[1], reply[2])
            now[0] += 1
        return [p for call in node.send_reliable.call_args_list for p in call.args[1]["paths"]]

    def test_baseline_without_rows_collected_again(self, indexer):
        proc, now = indexer
        self._run(proc, now, [])
        assert proc.folder_watcher.refresh_watch.call_count >= 10

    def test_a_row_that_returns_nothing_does_not_hold_off_the_idle_tasks(self, indexer):
        proc, now = indexer
        sent = self._run(proc, now, ["none.png"])
        assert sent.count("none.png") >= 30
        assert proc.folder_watcher.refresh_watch.call_count >= 10

    def test_a_paused_row_is_not_sent_again_and_does_not_hold_off_the_idle_tasks(self, indexer):
        proc, now = indexer
        sent = self._run(proc, now, ["paused.png"], paused={"paused.png"})
        assert sent.count("paused.png") == 1
        assert proc.folder_watcher.refresh_watch.call_count >= 10


class TestOnRecollect:
    def _proc(self):
        proc = IndexerProcess("test")
        proc.writer = MagicMock()
        proc.writer.reset_collection.return_value = (0, 0, 0, {})
        proc.scheduler = MagicMock()
        proc.scanner = MagicMock()
        proc._progress = MagicMock()
        return proc

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_invalid_payload_returns_true(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        msg = MagicMock()
        msg.payload = "not_a_dict"
        assert proc._on_recollect(msg) is True

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_keeps_the_request_before_start_watch(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        msg = MagicMock()
        msg.payload = {"mode": "reset"}
        assert proc._on_recollect(msg) is False

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_with_sources(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "reset", "collector": "exif", "sources": ["/a"], "prefixes": None}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        assert task.name == "recollect_reset"
        assert task.priority == TaskPriority.USER_REQUEST
        task.run()
        proc.writer.reset_collection.assert_called_once_with("exif", ["/a"], None, None, delete=False, re_collect=True)
        task.on_complete()
        assert [c.args[0] for c in proc._progress.send_event.call_args_list] == ["meta.updated"]

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_that_removes_archive_children_is_also_a_file_update(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        proc.writer.reset_collection.return_value = (0, 0, 3, {})
        msg = MagicMock()
        msg.payload = {"mode": "reset", "collector": "zip", "sources": ["/z.zip"], "delete": True, "re_collect": True}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        task.run()
        task.on_complete()
        assert [c.args[0] for c in proc._progress.send_event.call_args_list] == ["files.updated", "meta.updated"]

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_all(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "reset"}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        task.run()
        proc.writer.reset_collection.assert_called_once_with(None, None, None, None, delete=False, re_collect=True)

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_forget_sources(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "forget", "sources": ["/a", "/b"]}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        assert task.name == "recollect_forget"
        task.run()
        proc.writer.delete_sources.assert_called_once_with(["/a", "/b"])
        task.on_complete()
        proc.scanner.request_update.assert_called_once_with(["/a", "/b"])
        proc._progress.send_event.assert_called_with("files.updated")

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_forget_prefixes(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "forget", "prefixes": ["/dir"]}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        task.run()
        proc.writer.delete_source_trees.assert_called_once_with(["/dir"])
        task.on_complete()
        proc.scanner.request_scan.assert_called_once_with(["/dir"], partial=True)
        proc._progress.send_event.assert_called_with("files.updated")

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_forget_all(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        proc.rescan = MagicMock()
        msg = MagicMock()
        msg.payload = {"mode": "forget", "all": True}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        task.run()
        proc.writer.delete_all_sources.assert_called_once_with()
        task.on_complete()
        proc.rescan.assert_called_once_with()
        proc._progress.send_event.assert_called_with("files.updated")

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_delete_collector(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "reset", "collector": "color", "sources": ["/a"], "delete": True, "re_collect": True}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        assert task.name == "recollect_reset"
        task.run()
        proc.writer.reset_collection.assert_called_once_with("color", ["/a"], None, None, delete=True, re_collect=True)

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_delete_no_recollect(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "reset", "collector": "color", "delete": True, "re_collect": False}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        task.run()
        proc.writer.reset_collection.assert_called_once_with("color", None, None, None, delete=True, re_collect=False)

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_keys_only(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "reset", "collector": "exif", "keys": ["exif.w"], "delete": False, "re_collect": True}
        proc._on_recollect(msg)
        task = proc.scheduler.submit.call_args[0][0]
        task.run()
        proc.writer.reset_collection.assert_called_once_with("exif", None, None, ["exif.w"], delete=False, re_collect=True)

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_reset_noop(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = self._proc()
        msg = MagicMock()
        msg.payload = {"mode": "reset", "collector": "", "keys": [], "delete": False, "re_collect": False}
        proc._on_recollect(msg)
        proc.scheduler.submit.assert_not_called()


class TestRecollectDispatch:
    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_rereads_trigger_keys_before_backfill(self, mock_node_cls, mock_resolver):
        mock_node_cls.return_value = MagicMock()
        mock_resolver.trigger_keys.side_effect = lambda n: (f"{n}.k",)
        order = MagicMock()
        order.attach_mock(mock_resolver.refresh_trigger_keys, "refresh")
        proc = IndexerProcess("test")
        proc.scanner = MagicMock()
        proc.writer = MagicMock()
        proc._progress = MagicMock()
        proc.parser_names = ["p1", "p2"]
        order.attach_mock(mock_resolver.peer_finder, "peer_finder")
        order.attach_mock(proc.scanner.set_parsers, "set_parsers")
        order.attach_mock(proc.scanner.backfill_pending, "backfill")
        proc._recollect_dispatch()
        assert [c[0] for c in order.mock_calls] == ["peer_finder", "refresh", "set_parsers", "backfill"]
        mock_resolver.peer_finder.assert_called_once_with(["p1", "p2"])
        assert proc.writer.peer_finder is mock_resolver.peer_finder.return_value
        proc.scanner.set_parsers.assert_called_once_with([("p1", ("p1.k",)), ("p2", ("p2.k",))])
        proc._progress.send_event.assert_called_with("meta.updated")

    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_without_parsers_only_backfills(self, mock_node_cls, mock_resolver):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.scanner = MagicMock()
        proc.writer = MagicMock()
        proc._progress = MagicMock()
        proc._recollect_dispatch()
        mock_resolver.peer_finder.assert_called_once_with([])
        mock_resolver.refresh_trigger_keys.assert_not_called()
        proc.scanner.set_parsers.assert_not_called()
        proc.scanner.backfill_pending.assert_called_once_with(warn_if_missing=False)


class TestOnKvConvertScope:
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_invalid_payload_returns_true(self, mock_node_cls):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        msg = MagicMock()
        msg.payload = "bad"
        assert proc._on_kv_convert_scope(msg) is True

    @patch("wafer.app.indexer.main_indexer.Node")
    def test_submits_convert_task(self, mock_node_cls):
        node = MagicMock()
        mock_node_cls.return_value = node
        proc = IndexerProcess("test")
        proc.writer = MagicMock()
        proc.writer.convert_key_scope.return_value = {
            "key": "mark.1",
            "from_scope": "meta_info",
            "to_scope": "tag",
            "upserted": 2,
            "source_deleted": 1,
            "paths": ["/a.png"],
            "targets": {"/a.png": "h1"},
        }
        proc.scheduler = MagicMock()
        msg = MagicMock()
        msg.payload = {"key": "mark.1", "to_scope": "tag", "request_id": "rid"}
        assert proc._on_kv_convert_scope(msg) is True
        task = proc.scheduler.submit.call_args[0][0]
        assert task.name == "convert_key_scope"
        assert task.priority == TaskPriority.USER_REQUEST
        task.run()
        proc.writer.convert_key_scope.assert_called_once_with("mark.1", "tag")
        task.on_complete()
        node.send.assert_called_with(
            "tags.updated",
            {
                "paths": ["/a.png"],
                "scope": "*",
                "applied": {},
                "deleted": {},
                "targets": {"/a.png": "h1"},
                "request_id": "rid",
                "db": "test",
                "key": "mark.1",
                "from_scope": "meta_info",
                "to_scope": "tag",
                "upserted": 2,
                "source_deleted": 1,
            },
            dst="ALL",
        )


class TestRequestsWhileTheDatabaseMigrates:
    REQUESTS = {
        "recollect": {"mode": "reset", "collector": "exif", "sources": ["/a.png"]},
        "tags.update": {"paths": ["/a.png"], "upserts": [{"key": "mark.1", "value": "1"}]},
        "kv.convert_scope": {"key": "mark.1", "to_scope": "tag", "request_id": "rid"},
    }

    @pytest.fixture
    def outbox(self, tmp_path):
        with patch("wafer.core.ipc.outbox._OUTBOX_DIR", str(tmp_path)):
            yield tmp_path

    @pytest.mark.parametrize("topic", list(REQUESTS))
    @patch("wafer.app.indexer.main_indexer.Node")
    def test_a_reliable_request_waits_in_the_outbox_until_the_scheduler_runs(self, mock_node_cls, topic, outbox):
        mock_node_cls.return_value = MagicMock()
        proc = IndexerProcess("test")
        proc.writer = MagicMock()
        proc._progress = MagicMock()
        consumer = Node("indexer", db="test", consumer=True)
        consumer.subscribe("recollect", proc._on_recollect)
        consumer.subscribe("tags.update", proc._on_tags_update)
        consumer.subscribe("kv.convert_scope", proc._on_kv_convert_scope)
        sender = OutboxStore("tray-1")
        try:
            sender.push(topic, self.REQUESTS[topic], dst="indexer", db="test")

            consumer._process_outbox()
            assert [r.topic for r in scan_all_outbox()] == [topic]

            proc.scheduler = MagicMock()
            consumer._process_outbox()
            assert scan_all_outbox() == []
            proc.scheduler.submit.assert_called_once()
        finally:
            sender.close()
            consumer.stop()


class TestSavedParserNames:
    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    def test_unknown_parser_follows_per_db_default(self, mock_resolver):
        registry = {
            "plain": SimpleNamespace(DEFAULT_ENABLED=True, DEFAULT_ENABLED_PER_DB=None),
            "off_per_db": SimpleNamespace(DEFAULT_ENABLED=True, DEFAULT_ENABLED_PER_DB=False),
            "on_per_db": SimpleNamespace(DEFAULT_ENABLED=False, DEFAULT_ENABLED_PER_DB=True),
            "off": SimpleNamespace(DEFAULT_ENABLED=False, DEFAULT_ENABLED_PER_DB=None),
        }
        mock_resolver.registry = registry
        assert saved_parser_names(list(registry), {"collector_a"}, ["collector_a"]) == ["plain", "on_per_db"]

    @patch("wafer.app.indexer.main_indexer.parser_resolver")
    def test_saved_or_known_parsers_are_not_auto_enabled(self, mock_resolver):
        registry = {
            "saved": SimpleNamespace(DEFAULT_ENABLED=False, DEFAULT_ENABLED_PER_DB=None),
            "known": SimpleNamespace(DEFAULT_ENABLED=True, DEFAULT_ENABLED_PER_DB=None),
            "off_per_db": SimpleNamespace(DEFAULT_ENABLED=True, DEFAULT_ENABLED_PER_DB=False),
        }
        mock_resolver.registry = registry
        assert saved_parser_names(list(registry), {"known"}, ["saved"]) == ["saved"]
        assert saved_parser_names(list(registry), {"known"}, ["saved", "off_per_db"]) == ["saved", "off_per_db"]
