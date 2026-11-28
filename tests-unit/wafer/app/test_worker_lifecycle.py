import concurrent.futures
from unittest.mock import MagicMock

from wafer.app.worker_lifecycle import PluginWorkerLifecycle


def _make_lifecycle(get_plugin, registry=None, executor=None):
    return PluginWorkerLifecycle(
        get_plugin,
        registry or MagicMock(),
        "test_plugin",
        executor or MagicMock(spec=concurrent.futures.ThreadPoolExecutor),
        "Test",
    )


def test_shutdown_plugin_calls_plugin_shutdown_once():
    plugin = MagicMock()
    lifecycle = _make_lifecycle(lambda: plugin)

    lifecycle.shutdown_plugin()
    lifecycle.shutdown_plugin()

    plugin.shutdown.assert_called_once()


def test_shutdown_plugin_discards_registry_instance():
    plugin = MagicMock()
    registry = MagicMock()
    lifecycle = _make_lifecycle(lambda: plugin, registry=registry)

    lifecycle.shutdown_plugin()

    registry.discard_instance.assert_called_once_with("test_plugin")


def test_shutdown_plugin_swallows_exception_and_still_discards():
    plugin = MagicMock()
    plugin.shutdown.side_effect = RuntimeError("boom")
    registry = MagicMock()
    lifecycle = _make_lifecycle(lambda: plugin, registry=registry)

    lifecycle.shutdown_plugin()

    registry.discard_instance.assert_called_once_with("test_plugin")


def test_shutdown_plugin_resolves_plugin_lazily():
    holder = {"plugin": MagicMock()}
    lifecycle = _make_lifecycle(lambda: holder["plugin"])

    replaced = MagicMock()
    holder["plugin"] = replaced
    lifecycle.shutdown_plugin()

    replaced.shutdown.assert_called_once()


def test_stop_shuts_down_plugin_before_executor():
    plugin = MagicMock()
    executor = MagicMock(spec=concurrent.futures.ThreadPoolExecutor)
    events = []
    plugin.shutdown.side_effect = lambda: events.append("plugin")
    executor.shutdown.side_effect = lambda **kw: events.append("executor")
    lifecycle = _make_lifecycle(lambda: plugin, executor=executor)

    lifecycle.stop()

    assert events == ["plugin", "executor"]
    executor.shutdown.assert_called_once_with(wait=True, cancel_futures=True)


def _make_worker(recorded):
    import queue
    import threading

    from wafer.app.worker_lifecycle import PluginWorker
    from wafer.core.logs import AppLogger

    class FakeWorker(PluginWorker):
        KIND = "collector"
        RESULT_TOPIC = "collector.result"

        def process_path(self, path, file_info, metadata):
            recorded.append(AppLogger.current_db())
            return [{"source": path, "status": True}]

    worker = object.__new__(FakeWorker)
    worker.db_name = ""
    worker.plugin_name = "fake"
    worker.status_name = "fake"
    worker.label = "Collector"
    worker._plugin = MagicMock()
    worker._plugin.retries.is_paused.return_value = False
    worker._batched = False
    worker._stop = threading.Event()
    worker._batch_timeout = 5
    worker._executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    worker._node = MagicMock()
    worker._batch_queue = queue.Queue()
    return worker


def test_singleton_plugin_logs_see_each_batch_db(monkeypatch):
    from wafer.core.logs import AppLogger

    monkeypatch.setattr(AppLogger, "_db", "")
    recorded = []
    worker = _make_worker(recorded)
    try:
        worker._process_batch(["p1"], {}, {}, "a")
        worker._process_batch(["p2"], {}, {}, "b")
        after = worker._executor.submit(AppLogger.current_db).result()
    finally:
        worker._executor.shutdown(wait=True)
    assert recorded == ["a", "b"]
    assert after == ""
    assert AppLogger.current_db() == ""
