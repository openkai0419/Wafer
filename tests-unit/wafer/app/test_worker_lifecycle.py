import concurrent.futures
import threading
import time
from unittest.mock import MagicMock

import pytest

from wafer.app.collector.worker import CollectorWorker
from wafer.app.parser.worker import ParserWorker
from wafer.app.worker_lifecycle import PluginWorkerLifecycle
from wafer.core.ipc.message import Message
from wafer.core.logs import AppLogger
from wafer.plugin.collector.base import BaseCollectorPlugin, BaseSingletonCollector
from wafer.plugin.parser.base import BaseParserPlugin, BaseSingletonParser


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


WORKERS = {
    "collector": (CollectorWorker, BaseCollectorPlugin, BaseSingletonCollector),
    "parser": (ParserWorker, BaseParserPlugin, BaseSingletonParser),
}


class RecordingNode:
    def __init__(self):
        self.sent = []
        self.stopped = False

    def send_reliable(self, topic, payload, **kwargs):
        self.sent.append(payload)

    def stop(self):
        self.stopped = True

    def statuses(self):
        return {r["source"]: r["status"] for r in self.sent[-1]["results"]}


def stub_plugin_class(base, name, batched, max_workers, timeout):
    class Stub(base):
        NAME = name
        DEFAULT_ENABLED = True
        MAX_WORKERS = max_workers
        MAX_TIMEOUT = timeout

        def reply(self, path):
            return self.RESULT_TYPE(source=path, status=True)

        def process(self, path, *args):
            return self.reply(path)

    class BatchedStub(Stub):
        def reply(self, paths):
            return [self.RESULT_TYPE(source=p, status=True) for p in paths]

        def process_batch(self, paths, *args):
            return self.reply(paths)

    return BatchedStub if batched else Stub


@pytest.fixture(params=sorted(WORKERS))
def make_worker(request):
    worker_cls, per_indexer_base, singleton_base = WORKERS[request.param]
    registry = worker_cls.resolver.registry
    created = []

    def factory(batched=False, singleton=False, max_workers=4, timeout=20):
        base = singleton_base if singleton else per_indexer_base
        name = f"_test_lifecycle_{request.param}_{len(created)}"
        registry.register(stub_plugin_class(base, name, batched, max_workers, timeout))
        worker = worker_cls("test_db", name)
        node = RecordingNode()
        worker._node = node
        created.append((name, worker))
        return worker, registry.instance(name), node

    yield factory

    for name, worker in created:
        worker.stop()
        registry._plugins.pop(name, None)
        registry.discard_instance(name)


def test_shutdown_message_ends_wait_and_drops_later_batches(make_worker):
    worker, plugin, node = make_worker()

    worker._on_shutdown(Message.build("worker.shutdown", {}, src="indexer", dst="worker"))
    worker._handle_batch(Message.build(worker.BATCH_TOPIC, {"paths": ["/a.png"]}, src="indexer", dst="worker", db="test_db"))
    waiter = threading.Thread(target=worker.wait, daemon=True)
    waiter.start()
    waiter.join(5)

    assert not waiter.is_alive()
    assert worker._batch_queue.get_nowait() is None
    assert worker._batch_queue.empty()


def test_stop_continues_when_plugin_shutdown_fails(make_worker):
    worker, plugin, node = make_worker()

    def shutdown():
        raise RuntimeError("boom")

    plugin.shutdown = shutdown
    worker.stop()

    assert node.stopped


def test_process_batch_passes_source_key_unchanged(make_worker):
    worker, plugin, node = make_worker()
    received = []

    def reply(path):
        received.append(path)
        return plugin.RESULT_TYPE(source=path, status=True)

    plugin.reply = reply
    key = "b:/Data/./Archive.zip"
    worker._process_batch([key], {key: [0.0, 0]}, {}, "test_db")

    assert received == [key]
    assert node.sent[-1]["results"][0]["source"] == key


def test_raised_and_none_results_are_collected_again_later(make_worker):
    worker, plugin, node = make_worker()

    def reply(path):
        if path == "/raise.png":
            raise RuntimeError("boom")
        if path == "/none.png":
            return None
        return plugin.RESULT_TYPE(source=path, status=True)

    plugin.reply = reply
    worker._process_batch(["/ok.png", "/raise.png", "/none.png"], {}, {}, "test_db")

    assert node.statuses() == {"/ok.png": True}


def test_timed_out_batch_leaves_started_and_queued_paths_dispatched(make_worker):
    worker, plugin, node = make_worker(max_workers=1, timeout=0.2)
    release = threading.Event()
    started = []

    def reply(path):
        started.append(path)
        release.wait(5)
        return plugin.RESULT_TYPE(source=path, status=True)

    plugin.reply = reply
    try:
        worker._process_batch(["/slow.png", "/queued1.png", "/queued2.png"], {}, {}, "test_db")
    finally:
        release.set()

    assert started == ["/slow.png"]
    assert node.statuses() == {}


def test_stop_ends_a_batch_with_queued_paths_at_once_and_sends_finished_results(make_worker):
    worker, plugin, node = make_worker(max_workers=1)
    busy = threading.Event()
    interrupted = threading.Event()

    def reply(path):
        if path == "/busy.png":
            busy.set()
            if interrupted.wait(10):
                raise RuntimeError("tool killed by shutdown")
        return plugin.RESULT_TYPE(source=path, status=True)

    plugin.reply = reply
    plugin.shutdown = interrupted.set
    batch = threading.Thread(target=worker._process_batch, args=(["/ok.png", "/busy.png", "/queued.png"], {}, {}, "test_db"))
    batch.start()
    assert busy.wait(5)
    started = time.monotonic()
    worker.stop()
    batch.join(5)
    stopped_in = time.monotonic() - started

    assert not batch.is_alive()
    assert stopped_in < 2
    assert node.statuses() == {"/ok.png": True}


def test_error_while_stopping_is_not_counted(make_worker):
    worker, plugin, node = make_worker()
    errors = []

    def reply(path):
        worker._stop.set()
        raise RuntimeError("tool killed by shutdown")

    plugin.reply = reply
    plugin.on_error = lambda path, error: errors.append(path)
    worker._process_batch(["/a.png"], {}, {}, "test_db")

    assert errors == []
    assert node.sent[-1]["results"] == []


def test_error_after_timeout_is_not_counted(make_worker):
    worker, plugin, node = make_worker(timeout=0.2)
    release = threading.Event()
    finished = threading.Event()
    errors = []

    def reply(path):
        try:
            release.wait(5)
            raise RuntimeError("late failure")
        finally:
            finished.set()

    plugin.reply = reply
    plugin.on_error = lambda path, error: errors.append(path)
    try:
        worker._process_batch(["/slow.png"], {}, {}, "test_db")
    finally:
        release.set()
    assert finished.wait(5)
    worker.stop()

    assert errors == []


def test_on_error_result_is_sent(make_worker):
    worker, plugin, node = make_worker()

    def reply(path):
        raise RuntimeError("boom")

    plugin.reply = reply
    plugin.on_error = lambda path, error: plugin.RESULT_TYPE(source=path, status=False)
    worker._process_batch(["/a.png"], {}, {}, "test_db")

    assert node.statuses() == {"/a.png": False}


@pytest.mark.parametrize("failure", ["raises", "none"])
def test_failing_on_error_is_collected_again_later(make_worker, failure):
    worker, plugin, node = make_worker()

    def reply(path):
        if path == "/bad.png":
            raise RuntimeError("boom")
        return plugin.RESULT_TYPE(source=path, status=True)

    def on_error(path, error):
        if failure == "raises":
            raise ValueError("on_error broke")

    plugin.reply = reply
    plugin.on_error = on_error
    worker._process_batch(["/bad.png", "/ok.png"], {}, {}, "test_db")

    assert node.statuses() == {"/ok.png": True}


def test_batched_paths_without_a_result_are_not_sent(make_worker):
    worker, plugin, node = make_worker(batched=True)
    plugin.reply = lambda paths: [plugin.RESULT_TYPE(source="/a.png", status=True), None]

    worker._process_batch(["/a.png", "/b.png"], {}, {}, "test_db")

    assert node.statuses() == {"/a.png": True}


def test_batched_timeout_sends_nothing(make_worker):
    worker, plugin, node = make_worker(batched=True, timeout=0.2)
    release = threading.Event()
    plugin.reply = lambda paths: release.wait(10) and []
    try:
        worker._process_batch(["/a.png", "/b.png"], {}, {}, "test_db")
    finally:
        release.set()

    assert node.statuses() == {}


def test_batched_returning_none_sends_an_empty_message(make_worker):
    worker, plugin, node = make_worker(batched=True)
    plugin.reply = lambda paths: None

    worker._process_batch(["/a.png", "/b.png"], {}, {}, "test_db")

    assert node.sent[-1]["results"] == []


def test_batched_error_pauses_every_path_on_the_third_time(make_worker):
    worker, plugin, node = make_worker(batched=True)

    def boom(paths):
        raise RuntimeError("boom")

    plugin.reply = boom
    for _ in range(3):
        worker._process_batch(["/a.png", "/b.png"], {}, {}, "test_db")
        assert node.statuses() == {}

    assert node.sent[-1]["paused"] == ["/a.png", "/b.png"]


def test_singleton_plugin_logs_see_each_batch_db(make_worker, monkeypatch):
    monkeypatch.setattr(AppLogger, "_db", "")
    worker, plugin, node = make_worker(singleton=True, max_workers=1)
    recorded = []

    def reply(path):
        recorded.append(AppLogger.current_db())
        return plugin.RESULT_TYPE(source=path, status=True)

    plugin.reply = reply
    worker._process_batch(["p1"], {}, {}, "a")
    worker._process_batch(["p2"], {}, {}, "b")
    after = worker._executor.submit(AppLogger.current_db).result()

    assert recorded == ["a", "b"]
    assert after == ""
    assert AppLogger.current_db() == ""
