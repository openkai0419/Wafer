import gc
import weakref
from unittest.mock import MagicMock, patch
import time
import pytest
from test_support.file_lock import held_exclusively
from extensions.exiftool.collector import ExifToolCollectorPlugin, _IDLE_TIMEOUT


class TestExifToolCollector:
    def test_process_success(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_proc.alive = True
        mock_proc.query.return_value = {
            "SourceFile": "test.jpg",
            "File:ImageWidth": 4000,
            "File:ImageHeight": 3000,
            "IFD0:Make": "Canon",
        }
        plugin._process = mock_proc
        result = plugin.process("test.jpg", (1000.0, 500))
        assert result.status is True
        assert result.meta_info["IFD0:Make"] == "Canon"
        assert result.aspect == pytest.approx(4000 / 3000)

    def test_process_query_returns_none(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_proc.alive = True
        mock_proc.query.return_value = None
        plugin._process = mock_proc
        assert plugin.process("bad.jpg", (1000.0, 0)) is None

    def test_process_unreadable_file_fails(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_proc.alive = True
        mock_proc.query.return_value = {}
        plugin._process = mock_proc
        result = plugin.process("bad.jpg", (1000.0, 0))
        assert result.status is False

    def test_process_flatten_failure_warns_and_fails(self, monkeypatch):
        from extensions.exiftool import collector as collector_module

        warnings = []
        monkeypatch.setattr(collector_module.AppLogger, "warning", lambda text, *, exc=None: warnings.append((text, exc)))
        monkeypatch.setattr("extensions.exiftool.parser.flatten", lambda data: (_ for _ in ()).throw(ValueError("bad tag")))
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_proc.alive = True
        mock_proc.query.return_value = {"SourceFile": "broken.jpg"}
        plugin._process = mock_proc
        result = plugin.process("broken.jpg", (1000.0, 0))
        plugin._idle_timer.cancel()
        assert (result.source, result.status) == ("broken.jpg", False)
        assert len(warnings) == 1
        assert "broken.jpg" in warnings[0][0] and isinstance(warnings[0][1], ValueError)

    def test_process_file_in_use_is_collected_again(self, tmp_path):
        path = tmp_path / "held.jpg"
        path.write_bytes(b"image")
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_proc.alive = True
        mock_proc.query.return_value = {}
        plugin._process = mock_proc
        with held_exclusively(path):
            assert plugin.process(str(path), (1000.0, 0)) is None

    def test_process_after_shutdown_returns_none(self):
        plugin = ExifToolCollectorPlugin()
        plugin.shutdown()
        with patch.object(plugin, "_resolve_exe", return_value="exiftool.exe") as resolve:
            assert plugin.process("test.jpg", (1000.0, 500)) is None
        resolve.assert_not_called()

    def test_process_without_exiftool_is_collected_again(self):
        plugin = ExifToolCollectorPlugin()
        with patch.object(plugin, "_ensure_process", return_value=None):
            assert plugin.process("test.jpg", (1000.0, 500)) is None

    def test_ensure_process_no_download(self):
        plugin = ExifToolCollectorPlugin()
        with patch("extensions.exiftool._downloader.get_exiftool_path", return_value=None):
            result = plugin._ensure_process()
        assert result is None
        assert plugin._exe_path is None

    def test_shutdown_stops_process_and_timer_once(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_timer = MagicMock()
        plugin._process = mock_proc
        plugin._idle_timer = mock_timer

        plugin.shutdown()
        plugin.shutdown()

        mock_proc.stop.assert_called_once()
        mock_timer.cancel.assert_called_once()
        assert plugin._process is None
        assert plugin._idle_timer is None


class TestExifToolCooldown:
    def test_touch_starts_idle_timer(self):
        plugin = ExifToolCollectorPlugin()
        assert plugin._idle_timer is None
        assert plugin._last_used == 0.0
        plugin._touch()
        assert plugin._last_used > 0.0
        assert plugin._idle_timer is not None
        assert plugin._idle_timer.is_alive()
        plugin._idle_timer.cancel()

    def test_touch_timer_callback_does_not_keep_plugin_alive(self, monkeypatch):
        timers = []

        class FakeTimer:
            def __init__(self, interval, func, args=None, kwargs=None):
                self.interval = interval
                self.func = func
                self.args = args or ()
                self.kwargs = kwargs or {}
                self.cancelled = False
                timers.append(self)

            def start(self):
                return None

            def cancel(self):
                self.cancelled = True

            def is_alive(self):
                return not self.cancelled

        monkeypatch.setattr("extensions.exiftool.collector.threading.Timer", FakeTimer)

        plugin = ExifToolCollectorPlugin()
        plugin._touch()
        timer = plugin._idle_timer
        ref = weakref.ref(plugin)

        del plugin
        gc.collect()

        assert ref() is None
        assert timer is not None
        assert timer.cancelled is True

    def test_touch_replaces_previous_timer(self):
        plugin = ExifToolCollectorPlugin()
        plugin._touch()
        first_timer = plugin._idle_timer
        plugin._touch()
        second_timer = plugin._idle_timer
        assert first_timer is not second_timer
        assert not first_timer.is_alive()
        assert second_timer.is_alive()
        second_timer.cancel()

    def test_check_idle_stops_process_when_expired(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        plugin._process = mock_proc
        plugin._last_used = time.monotonic() - _IDLE_TIMEOUT - 1
        plugin._check_idle()
        mock_proc.stop.assert_called_once()
        assert plugin._process is None

    def test_check_idle_keeps_process_when_recent(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        plugin._process = mock_proc
        plugin._last_used = time.monotonic()
        plugin._check_idle()
        mock_proc.stop.assert_not_called()
        assert plugin._process is mock_proc

    def test_process_calls_touch(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        mock_proc.alive = True
        mock_proc.query.return_value = {
            "SourceFile": "test.jpg",
            "File:ImageWidth": 100,
            "File:ImageHeight": 100,
        }
        plugin._process = mock_proc
        assert plugin._last_used == 0.0
        plugin.process("test.jpg", (1000.0, 500))
        assert plugin._last_used > 0.0
        assert plugin._idle_timer is not None
        plugin._idle_timer.cancel()

    def test_restart_after_idle_shutdown(self):
        plugin = ExifToolCollectorPlugin()
        mock_proc = MagicMock()
        plugin._process = mock_proc
        plugin._last_used = time.monotonic() - _IDLE_TIMEOUT - 1
        plugin._check_idle()
        assert plugin._process is None
        mock_proc.stop.assert_called_once()

        new_proc = MagicMock()
        new_proc.alive = True
        with patch("extensions.exiftool.parser.ExifToolProcess", return_value=new_proc):
            plugin._exe_path = "/fake/exiftool"
            result = plugin._ensure_process()
        assert result is new_proc
        assert plugin._process is new_proc
        new_proc.start.assert_called_once()


def test_shutdown_prevents_further_process_spawn(monkeypatch):
    from extensions.exiftool.collector import ExifToolCollectorPlugin

    resolved = []
    monkeypatch.setattr(ExifToolCollectorPlugin, "_resolve_exe", staticmethod(lambda: resolved.append("resolve") or "exiftool.exe"))

    plugin = ExifToolCollectorPlugin()
    plugin.shutdown()

    assert plugin._ensure_process() is None
    assert resolved == []
    assert plugin.process("photo.jpg", (0.0, 0)) is None
    assert plugin._process is None


def test_resolve_exe_sweeps_orphans_only_for_bundled_binary(monkeypatch):
    from extensions.exiftool import _downloader
    from extensions.exiftool import parser as parser_module
    from extensions.exiftool.collector import ExifToolCollectorPlugin

    swept = []
    monkeypatch.setattr(parser_module, "kill_orphans", lambda exe: swept.append(exe))

    monkeypatch.setattr(_downloader, "get_exiftool_path", lambda: "C:/tools/exiftool.exe")
    monkeypatch.setattr(_downloader, "is_bundled_exiftool", lambda path: False)
    assert ExifToolCollectorPlugin._resolve_exe() == "C:/tools/exiftool.exe"
    assert swept == []

    monkeypatch.setattr(_downloader, "is_bundled_exiftool", lambda path: True)
    assert ExifToolCollectorPlugin._resolve_exe() == "C:/tools/exiftool.exe"
    assert swept == ["C:/tools/exiftool.exe"]


def test_exiftool_collector_finalizer_logs_cleanup_failure(monkeypatch):
    from extensions.exiftool import collector as collector_module

    messages = []
    plugin = ExifToolCollectorPlugin()
    monkeypatch.setattr(plugin, "shutdown", lambda: (_ for _ in ()).throw(RuntimeError("cleanup failed")))
    monkeypatch.setattr(collector_module, "debug_non_recursive", lambda text: messages.append(text))

    plugin.__del__()

    assert messages == ["[ExifToolCollector] Cleanup failed: cleanup failed"]
