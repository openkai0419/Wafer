import logging
import os
import threading
from unittest.mock import patch, MagicMock

import pytest

from wafer.core.logs import AppLogger


@pytest.fixture(autouse=True)
def _debug_enabled(monkeypatch):
    monkeypatch.setattr(AppLogger, "debug_enabled", True)


@pytest.fixture(autouse=True)
def _clear_signals():
    signals = [
        AppLogger.on_critical,
        AppLogger.on_uncaught_exception,
        AppLogger.on_error,
        AppLogger.on_warning,
        AppLogger.on_info,
        AppLogger.on_debug,
    ]
    saved = [list(s._callbacks) for s in signals]
    for s in signals:
        s._callbacks.clear()
    AppLogger._node = None
    AppLogger._role = ""
    AppLogger._db = ""
    yield
    for s, cb in zip(signals, saved):
        s._callbacks = cb


class TestAppLogger:
    def test_each_level_emits_its_signal(self):
        levels = ["error", "warning", "info", "debug"]
        received = {level: [] for level in levels}
        for level in levels:
            getattr(AppLogger, f"on_{level}").connect(received[level].append)
        for level in levels:
            getattr(AppLogger, level)(f"test {level}")
        assert received == {level: [f"test {level}"] for level in levels}

    def test_debug_is_silent_when_disabled(self, monkeypatch):
        from wafer.core.logs import debug_non_recursive

        monkeypatch.setattr(AppLogger, "debug_enabled", False)
        node = MagicMock()
        AppLogger.set_node(node, role="r")
        received = []
        AppLogger.on_debug.connect(received.append)
        with patch("wafer.core.logs._logger") as logger:
            AppLogger.debug("hidden")
            debug_non_recursive("hidden too")
        assert received == []
        node.send.assert_not_called()
        logger.debug.assert_not_called()

    def test_error_with_exc(self):
        exc = ValueError("original")
        with patch("wafer.core.logs._logger") as mock_logger:
            AppLogger.error("wrapped", exc=exc)
            mock_logger.error.assert_called_once_with("wrapped", exc_info=exc)

    @pytest.mark.parametrize("level", ["error", "warning"])
    def test_exception_type_and_message_reach_the_signal(self, level):
        received = []
        getattr(AppLogger, f"on_{level}").connect(received.append)
        try:
            raise ValueError("boom")
        except ValueError as e:
            getattr(AppLogger, level)("caught", exc=e)
        assert "caught" in received[-1]
        assert "ValueError" in received[-1]
        assert "boom" in received[-1]

    def test_error_without_exception_has_no_traceback(self):
        received = []
        AppLogger.on_error.connect(received.append)
        AppLogger.error("plain error")
        assert received == ["plain error"]

    def test_set_node_forwards_log(self):
        node = MagicMock()
        AppLogger.set_node(node, role="test")
        AppLogger.warning("hello")
        assert node.send.call_count == 2
        args = node.send.call_args_list[0]
        assert args[0][0] == "dev.log"
        payload = args[0][1]
        assert payload["level"] == "warning"
        assert payload["text"] == "hello"
        dsts = {c.kwargs["dst"] for c in node.send.call_args_list}
        assert dsts == {"viewer", "webui"}

    def test_forward_all_levels_always(self):
        node = MagicMock()
        AppLogger.set_node(node, role="r")
        AppLogger.debug("d")
        AppLogger.info("i")
        AppLogger.warning("w")
        AppLogger.error("e")
        assert node.send.call_count == 8
        levels = [c[0][1]["level"] for c in node.send.call_args_list[::2]]
        assert levels == ["debug", "info", "warning", "error"]

    def test_forward_skips_own_sink_role(self):
        node = MagicMock()
        AppLogger.set_node(node, role="viewer")
        AppLogger.info("from viewer")
        assert node.send.call_count == 1
        assert node.send.call_args.kwargs["dst"] == "webui"

    def test_forward_exception_suppressed(self):
        node = MagicMock()
        node.send.side_effect = RuntimeError("zmq fail")
        AppLogger.set_node(node, role="r")
        AppLogger.warning("should not raise")

    def test_set_node_without_role_keeps_role(self):
        with patch("wafer.core.logs._LoggerFactory.get"):
            AppLogger.set_role("viewer")
        node = MagicMock()
        AppLogger.set_node(node)
        AppLogger.info("hello")
        assert {c.kwargs["dst"] for c in node.send.call_args_list} == {"webui"}

    def test_forward_skips_when_node_not_registered(self):
        node = MagicMock()
        node.is_registered = False
        AppLogger.set_node(node, role="test")
        AppLogger.info("should not forward")
        node.send.assert_not_called()

    def test_debug_non_recursive_suppresses_logger_failure(self):
        from wafer.core.logs import debug_non_recursive

        with patch("wafer.core.logs._logger") as logger:
            logger.debug.side_effect = RuntimeError("logging failed")
            debug_non_recursive("still safe")

    def test_uncaught_exception_notifies_then_exits(self):
        from wafer.core.logs import _create_exception_hook

        notified = []
        AppLogger.on_uncaught_exception.connect(lambda: notified.append(True))
        with patch("wafer.core.logs._logger"), pytest.raises(SystemExit):
            _create_exception_hook()(ValueError, ValueError("boom"), None)
        assert notified == [True]

    def test_uncaught_exception_exits_even_when_the_notice_fails(self):
        from wafer.core.logs import _create_exception_hook

        def fail():
            raise RuntimeError("no dialog")

        AppLogger.on_uncaught_exception.connect(fail)
        with patch("wafer.core.logs._logger"), pytest.raises(SystemExit):
            _create_exception_hook()(ValueError, ValueError("boom"), None)

    def test_uncaught_exception_in_a_worker_is_logged_without_the_dialog_or_the_exit(self):
        """Qt's pool threads report through sys.excepthook too, and a dialog there crashes Qt."""
        from wafer.core.logs import _create_exception_hook

        notified, critical, returned = [], [], []
        AppLogger.on_uncaught_exception.connect(lambda: notified.append(True))
        AppLogger.on_critical.connect(critical.append)

        def fail():
            _create_exception_hook()(MemoryError, MemoryError(), None)
            returned.append(True)

        with patch("wafer.core.logs._logger"):
            worker = threading.Thread(target=fail, name="pool-1")
            worker.start()
            worker.join()
        assert returned == [True]
        assert notified == []
        assert critical == ["Uncaught exception in thread pool-1\nMemoryError"]
        assert AppLogger.problems[-1].text == critical[0]

    def test_uncaught_exception_reaches_the_log_panel_of_other_processes(self, monkeypatch):
        from wafer.core.logs import _create_threading_exception_hook

        node = MagicMock()
        monkeypatch.setattr(AppLogger, "_node", node)
        monkeypatch.setattr(AppLogger, "_role", "indexer")
        with patch("wafer.core.logs._logger"):
            _create_threading_exception_hook()(MagicMock(exc_type=ValueError, exc_value=ValueError("boom"), exc_traceback=None))
        sent = [call.args[1] for call in node.send.call_args_list]
        assert sent and all(payload["level"] == "critical" and "ValueError: boom" in payload["text"] for payload in sent)


class TestDbTag:
    def test_file_line_and_payload_carry_db(self):
        node = MagicMock()
        received = []
        AppLogger.on_info.connect(received.append)
        with patch("wafer.core.logs._LoggerFactory.get"):
            AppLogger.set_node(node, role="indexer", db="nai")
        with patch("wafer.core.logs._logger") as logger:
            AppLogger.info("[Scanner] Full scan")
        logger.info.assert_called_once_with("[nai] [Scanner] Full scan")
        assert received == ["[Scanner] Full scan"]
        assert node.send.call_args_list[0][0][1]["db"] == "nai"

    def test_no_prefix_without_db(self):
        with patch("wafer.core.logs._logger") as logger:
            AppLogger.info("plain")
        logger.info.assert_called_once_with("plain")

    def test_db_scope_overrides_and_restores(self):
        with patch("wafer.core.logs._LoggerFactory.get"):
            AppLogger.set_role("collector-wd14", db="")
        with AppLogger.db_scope("a"):
            assert AppLogger.current_db() == "a"
        assert AppLogger.current_db() == ""

    def test_db_scope_does_not_leak_to_other_threads(self):
        import threading

        entered = threading.Event()
        release = threading.Event()

        def hold():
            with AppLogger.db_scope("a"):
                entered.set()
                release.wait(5)

        t = threading.Thread(target=hold)
        t.start()
        try:
            assert entered.wait(5)
            assert AppLogger.current_db() == ""
        finally:
            release.set()
            t.join()

    def test_log_id_includes_db(self):
        from wafer.core.logs import _make_log_id

        assert _make_log_id("indexer", "nai") == f"indexer-nai_{os.getpid()}"
        assert _make_log_id("indexer") == f"indexer_{os.getpid()}"

    def test_cleanup_reads_pid_after_db_with_digits(self, tmp_path):
        from wafer.core.logs import _cleanup_old_logs

        (tmp_path / "indexer-nai_2024_1234.log").write_text("x")
        with patch("wafer.core.logs._is_pid_active", side_effect=lambda pid: pid == 1234):
            _cleanup_old_logs(log_dir=str(tmp_path), keep_latest=0)
        assert (tmp_path / "indexer-nai_2024_1234.log").exists()

    @staticmethod
    def _run_cleanup(tmp_path, monkeypatch, failing_call, error):
        from wafer.core.logs import _cleanup_old_logs

        for i in range(1, 5):
            (tmp_path / f"viewer_{i}.log").write_text("x")
        target = str(tmp_path / "viewer_2.log")

        def raising(original):
            def wrapper(path, *args, **kwargs):
                if os.fspath(path) == target:
                    raise error(path)
                return original(path, *args, **kwargs)

            return wrapper

        if failing_call == "getmtime":
            monkeypatch.setattr(os.path, "getmtime", raising(os.path.getmtime))
        else:
            monkeypatch.setattr(os, "remove", raising(os.remove))
        warnings = []
        monkeypatch.setattr(AppLogger, "warning", lambda msg, *a, **k: warnings.append(msg))
        monkeypatch.setattr(AppLogger, "error", lambda msg, *a, **k: warnings.append(msg))
        with patch("wafer.core.logs._is_pid_active", return_value=False):
            _cleanup_old_logs(log_dir=str(tmp_path), keep_latest=0)
        return warnings

    @pytest.mark.parametrize("failing_call", ["getmtime", "remove"])
    def test_cleanup_skips_files_removed_by_another_process(self, tmp_path, monkeypatch, failing_call):
        warnings = self._run_cleanup(tmp_path, monkeypatch, failing_call, FileNotFoundError)
        assert sorted(p.name for p in tmp_path.iterdir()) in (["viewer_2.log"], [])
        assert not any((tmp_path / n).exists() for n in ("viewer_1.log", "viewer_3.log", "viewer_4.log"))
        assert warnings == []

    def test_cleanup_warns_once_when_remove_is_denied(self, tmp_path, monkeypatch):
        warnings = self._run_cleanup(tmp_path, monkeypatch, "remove", PermissionError)
        assert len(warnings) == 1
        assert "viewer_2.log" in warnings[0]
        assert (tmp_path / "viewer_2.log").exists()


class TestLoggerFactory:
    @pytest.fixture(autouse=True)
    def _reset_factory(self):
        from wafer.core.logs import _LoggerFactory

        saved = (_LoggerFactory._instance, _LoggerFactory._file_handler, _LoggerFactory._log_id)
        yield
        if _LoggerFactory._instance is not None and _LoggerFactory._instance is not saved[0]:
            for h in list(_LoggerFactory._instance.handlers):
                _LoggerFactory._instance.removeHandler(h)
                h.close()
        _LoggerFactory._instance = saved[0]
        _LoggerFactory._file_handler = saved[1]
        _LoggerFactory._log_id = saved[2]

    @staticmethod
    def _fresh_logger(role):
        from wafer.core.logs import _LoggerFactory

        _LoggerFactory._instance = None
        _LoggerFactory._file_handler = None
        _LoggerFactory._log_id = None
        cached_logger = logging.getLogger(f"AppLog-{os.getpid()}")
        for h in list(cached_logger.handlers):
            cached_logger.removeHandler(h)
        with patch("sys.stderr", None):
            return _LoggerFactory.get(role)

    @staticmethod
    def _close(logger):
        for h in list(logger.handlers):
            logger.removeHandler(h)
            h.close()

    def test_set_role_renames_the_log_file(self, tmp_path):
        from wafer.core.logs import _LoggerFactory

        pid = os.getpid()
        with patch("wafer.core.logs._LOG_PATH", str(tmp_path)):
            logger = self._fresh_logger("")
            logger.info("before")
            _LoggerFactory.get("viewer").info("after")
        self._close(logger)
        assert [p.name for p in tmp_path.iterdir()] == [f"viewer_{pid}.log"]
        text = (tmp_path / f"viewer_{pid}.log").read_text(encoding="utf-8")
        assert "before" in text and "after" in text

    @pytest.mark.parametrize("enabled", [False, True])
    def test_debug_lines_reach_the_file_only_when_enabled(self, tmp_path, monkeypatch, enabled):
        monkeypatch.setattr(AppLogger, "debug_enabled", enabled)
        with patch("wafer.core.logs._LOG_PATH", str(tmp_path)):
            logger = self._fresh_logger("")
            logger.debug("detail")
            logger.info("summary")
        self._close(logger)
        text = (tmp_path / f"{os.getpid()}.log").read_text(encoding="utf-8")
        assert "summary" in text
        assert ("detail" in text) is enabled


def _write_crash_logs(crash_dir, entries):
    for i, (pid, text) in enumerate(entries):
        p = crash_dir / f"crash_{pid}.log"
        p.write_text(text)
        os.utime(p, (1000 + i, 1000 + i))


class TestCleanupCrashLogs:
    def test_empty_crash_files_deleted(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        _write_crash_logs(tmp_path, [(99990 + i, "") for i in range(3)])
        with patch("wafer.core.logs._is_pid_active", return_value=False):
            deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=20)
        assert deleted == 3
        assert list(tmp_path.glob("crash_*.log")) == []

    def test_non_empty_crash_files_kept_within_limit(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        _write_crash_logs(tmp_path, [(99990 + i, f"segfault trace {i}") for i in range(3)])
        with patch("wafer.core.logs._is_pid_active", return_value=False):
            deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=20)
        assert deleted == 0
        assert len(list(tmp_path.glob("crash_*.log"))) == 3

    def test_non_empty_crash_files_trimmed_by_limit(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        _write_crash_logs(tmp_path, [(99990 + i, f"segfault trace {i}") for i in range(5)])
        with patch("wafer.core.logs._is_pid_active", return_value=False):
            deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=2)
        assert deleted == 3
        remaining = sorted(tmp_path.glob("crash_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        assert len(remaining) == 2
        assert "99994" in remaining[0].name
        assert "99993" in remaining[1].name

    def test_mixed_empty_and_non_empty(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        _write_crash_logs(tmp_path, [(10001, ""), (10002, "real crash"), (10003, "")])
        with patch("wafer.core.logs._is_pid_active", return_value=False):
            deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=20)
        assert deleted == 2
        remaining = list(tmp_path.glob("crash_*.log"))
        assert len(remaining) == 1
        assert "10002" in remaining[0].name

    def test_active_pid_empty_crash_not_deleted(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        (tmp_path / "crash_12345.log").write_text("")

        def mock_active(pid):
            return pid == 12345

        with patch("wafer.core.logs._is_pid_active", side_effect=mock_active):
            deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=20)
        assert deleted == 0
        assert (tmp_path / "crash_12345.log").exists()

    def test_active_pid_non_empty_over_limit_not_deleted(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        _write_crash_logs(tmp_path, [(99990 + i, f"crash data {i}") for i in range(3)])

        def mock_active(pid):
            return pid == 99990

        with patch("wafer.core.logs._is_pid_active", side_effect=mock_active):
            deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=1)
        assert deleted == 1
        remaining_names = {p.name for p in tmp_path.glob("crash_*.log")}
        assert "crash_99990.log" in remaining_names
        assert "crash_99992.log" in remaining_names

    def test_empty_directory(self, tmp_path):
        from wafer.core.logs import _cleanup_crash_logs

        deleted = _cleanup_crash_logs(crash_dir=str(tmp_path), keep_latest=20)
        assert deleted == 0
