import time

import pytest

from wafer.app.collector.worker import CollectorWorker
from wafer.plugin.collector.handler import collector_resolver


@pytest.fixture
def make_worker():
    workers = []

    def factory(db_name="test_db", plugin_name=None):
        name = plugin_name or next(iter(collector_resolver.names()))
        worker = CollectorWorker(db_name, name)
        workers.append(worker)
        return worker

    yield factory

    for worker in reversed(workers):
        worker._stop.set()
        worker._batch_queue.put(None)
        worker._executor.shutdown(wait=True, cancel_futures=True)
        worker._notify_executor.shutdown(wait=True, cancel_futures=True)
        worker._request_executor.shutdown(wait=True, cancel_futures=True)


def service_request(action="preview", rid="r1"):
    from wafer.core.ipc.message import Message

    return Message.build("service.request", {"action": action, "path": "/a.png"}, src="viewer-1", dst="collector-x", rid=rid)


def wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def sent_replies(node):
    return [request.reply(payload) for request, payload in (c.args for c in node.reply.call_args_list)]


def test_service_request_runs_off_the_io_thread(make_worker):
    import threading
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    started = threading.Event()
    release = threading.Event()
    ran_on = []

    def on_request(action, payload, msg):
        ran_on.append(threading.current_thread())
        started.set()
        release.wait(5)
        return {"action": action}

    worker._plugin.on_request = on_request
    try:
        assert worker._on_service_request(service_request()) is True
        assert started.wait(5)
        assert not worker._node.reply.called
    finally:
        release.set()

    assert wait_for(lambda: worker._node.reply.called)
    assert ran_on[0] is not threading.current_thread()
    assert ran_on[0].name.startswith("collector-request")
    reply = sent_replies(worker._node)[0]
    assert reply.request_id == "r1"
    assert reply.payload == {"action": "preview"}


def test_service_request_error_is_replied(make_worker):
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()

    def on_request(action, payload, msg):
        raise RuntimeError("model missing")

    worker._plugin.on_request = on_request
    worker._on_service_request(service_request())

    assert wait_for(lambda: worker._node.reply.called)
    assert sent_replies(worker._node)[0].payload == {"error": "model missing"}


def test_service_requests_run_one_at_a_time(make_worker):
    import threading
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    lock = threading.Lock()
    running = []
    overlapped = []
    first_started = threading.Event()
    release = threading.Event()

    def on_request(action, payload, msg):
        with lock:
            running.append(msg.request_id)
            overlapped.append(len(running) > 1)
        if msg.request_id == "r1":
            first_started.set()
            release.wait(5)
        with lock:
            running.remove(msg.request_id)
        return {"rid": msg.request_id}

    worker._plugin.on_request = on_request
    try:
        worker._on_service_request(service_request(rid="r1"))
        assert first_started.wait(5)
        worker._on_service_request(service_request(rid="r2"))
    finally:
        release.set()

    assert wait_for(lambda: worker._node.reply.call_count == 2)
    assert overlapped == [False, False]
    assert [r.request_id for r in sent_replies(worker._node)] == ["r1", "r2"]


def test_stop_waits_for_inflight_request(make_worker):
    import threading
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    started = threading.Event()
    stopping = threading.Event()
    order = []

    def on_request(action, payload, msg):
        started.set()
        interrupted = stopping.wait(10)
        order.append("request done" if interrupted else "request ran to the end")
        return {"error": "stopping"}

    def shutdown():
        order.append("plugin shutdown")
        stopping.set()

    worker._plugin.on_request = on_request
    worker._plugin.shutdown = shutdown
    worker._on_service_request(service_request())
    assert started.wait(5)

    stopper = threading.Thread(target=worker.stop)
    begin = time.monotonic()
    stopper.start()
    stopper.join(5)

    assert not stopper.is_alive()
    assert time.monotonic() - begin < 5
    assert order == ["plugin shutdown", "request done"]
    calls = [c[0] for c in worker._node.mock_calls]
    assert calls.index("reply") < calls.index("stop")
    assert sent_replies(worker._node)[0].payload == {"error": "stopping"}


def test_notify_applies_off_the_io_thread_while_a_request_is_in_flight(make_worker):
    import threading
    from unittest.mock import MagicMock
    from wafer.core.ipc.message import Message

    worker = make_worker()
    worker._node = MagicMock()
    started = threading.Event()
    release = threading.Event()
    notify_entered = threading.Event()
    notify_release = threading.Event()
    settings = {"model": "a"}
    seen_by_request = []
    notified_on = []

    def on_request(action, payload, msg):
        started.set()
        release.wait(5)
        seen_by_request.append(dict(settings))
        return {}

    def on_notify(payload):
        notified_on.append(threading.current_thread())
        notify_entered.set()
        notify_release.wait(5)
        settings.update(payload)

    worker._plugin.on_request = on_request
    worker._plugin.on_notify = on_notify
    worker._on_service_request(service_request())
    assert started.wait(5)
    try:
        assert worker._on_notify(Message.build("plugin.notify", {"model": "b"}, src="viewer-1", dst="collector-x")) is True
        assert notify_entered.wait(5)
        notify_release.set()
        assert wait_for(lambda: settings == {"model": "b"})
        assert seen_by_request == []
    finally:
        notify_release.set()
        release.set()

    assert wait_for(lambda: seen_by_request == [{"model": "b"}])
    assert notified_on[0] is not threading.current_thread()
    assert notified_on[0].name.startswith("collector-notify")


def test_unknown_plugin_raises():
    import pytest

    with pytest.raises(ValueError, match="Unknown collector plugin"):
        CollectorWorker("test_db", "nonexistent_plugin")


def test_all_registered_plugins_constructable(make_worker):
    for name in collector_resolver.names():
        worker = make_worker(plugin_name=name)
        assert worker.plugin_name == name
        assert worker.db_name == "test_db"
        assert worker._max_workers == collector_resolver.max_workers(name)
        assert worker._batch_timeout == collector_resolver.batch_timeout(name)


def test_process_one_error_is_retried_and_paused_on_the_third_time(make_worker):
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    path = "/nonexistent/test.jpg"
    calls = []

    def always_fail(p, info):
        calls.append(p)
        raise RuntimeError("simulated plugin error")

    worker._plugin.process = always_fail
    for _ in range(3):
        worker._process_batch([path], {path: [0.0, 0]}, {}, "test_db")
        assert worker._node.send_reliable.call_args[0][1]["results"] == []
    assert worker._plugin.retries.is_paused(path)

    worker._process_batch([path], {path: [0.0, 0]}, {}, "test_db")
    assert len(calls) == 3


def test_process_batch_uses_db_from_argument(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()

    worker._plugin.process = lambda path, info: CollectorResult(source=path, status=True)
    worker._process_batch(["/test/x.jpg"], {"/test/x.jpg": [0.0, 0]}, {}, "other_db")

    call_kwargs = worker._node.send_reliable.call_args[1]
    assert call_kwargs["db"] == "other_db"


@pytest.mark.parametrize("batch", [{"batch": "b1"}, {}])
def test_result_carries_the_batch_id(make_worker, batch):
    from unittest.mock import MagicMock
    from wafer.core.ipc.message import Message
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()
    worker._plugin.process = lambda path, info: CollectorResult(source=path, status=True)
    msg = Message.build("collect.batch", {"paths": ["/test/x.jpg"], "file_info": {}, **batch}, src="test", dst="collector", db="test_db")

    worker._handle_batch(msg)
    worker._process_batch(*worker._batch_queue.get_nowait())

    assert worker._node.send_reliable.call_args[0][1]["batch"] == batch.get("batch")


def test_batched_collector_receives_the_whole_batch_and_may_return_child_files():
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import BaseCollectorPlugin, CollectorResult

    class _BatchedCollector(BaseCollectorPlugin):
        NAME = "_test_worker_batched_collector"
        DEFAULT_ENABLED = True

        def __init__(self):
            self.calls = []

        def process(self, path, file_info):
            raise AssertionError("process must not be called for a batched collector")

        def process_batch(self, paths, file_info):
            self.calls.append((list(paths), dict(file_info)))
            return [CollectorResult(source=p, status=True) for p in paths] + [CollectorResult(source="/a.zip", path="/a.zip::x.png", status=True)]

    collector_resolver.registry.register(_BatchedCollector)
    worker = None
    try:
        worker = CollectorWorker("test_db", _BatchedCollector.NAME)
        worker._node = MagicMock()
        worker._process_batch(["/a.zip", "/b.png"], {"/a.zip": [1.0, 2]}, {}, "test_db")
        results = worker._node.send_reliable.call_args[0][1]["results"]
    finally:
        if worker:
            worker._stop.set()
            worker._executor.shutdown(wait=True, cancel_futures=True)
        collector_resolver.registry._plugins.pop(_BatchedCollector.NAME, None)
        collector_resolver.registry._instances.pop(_BatchedCollector.NAME, None)

    assert worker._plugin.calls == [(["/a.zip", "/b.png"], {"/a.zip": (1.0, 2), "/b.png": (0.0, 0)})]
    assert [(r["source"], r.get("path")) for r in results] == [("/a.zip", None), ("/b.png", None), ("/a.zip", "/a.zip::x.png")]


def test_non_singleton_node_uses_db_name(make_worker):
    name = next(n for n in collector_resolver.names() if n not in collector_resolver.singleton_names())
    worker = make_worker(db_name="mydb", plugin_name=name)
    assert worker._singleton is False
    assert worker._node.db == "mydb"


def test_result_is_sent_without_file_hash(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()

    worker._plugin.process = lambda path, info: CollectorResult(
        source=path,
        status=True,
        tags={"tags": "1girl, blue_hair"},
    )
    worker._process_batch(["/test/a.jpg"], {"/test/a.jpg": [0.0, 100, "abc123hash"]}, {}, "test_db")

    result = worker._node.send_reliable.call_args[0][1]["results"][0]
    assert "file_hash" not in result
    assert result["tags"] == {"tags": "1girl, blue_hair"}


def test_stop_shuts_plugin_down_before_waiting_for_workers(make_worker):
    import threading
    import time

    worker = make_worker()
    started = threading.Event()
    released = threading.Event()

    class _BlockingPlugin:
        def process(self, path, file_info):
            started.set()
            released.wait(timeout=20)
            return []

        def shutdown(self):
            released.set()

    worker._plugin = _BlockingPlugin()
    worker._executor.submit(worker._plugin.process, "blocking.jpg", (0.0, 0))
    assert started.wait(timeout=5)

    begin = time.monotonic()
    worker.stop()
    elapsed = time.monotonic() - begin

    assert released.is_set()
    assert elapsed < 5, f"stop() waited {elapsed:.1f}s for in-flight work instead of releasing it first"


def test_on_error_list_result_is_sent_with_the_rest_of_the_batch(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()

    def process(path, info):
        if path == "/bad.zip":
            raise RuntimeError("boom")
        return CollectorResult(source=path, status=True)

    worker._plugin.process = process
    worker._plugin.on_error = lambda path, error: [CollectorResult(source=path, status=False)]
    worker._process_batch(["/bad.zip", "/ok.zip"], {}, {}, "test_db")

    results = worker._node.send_reliable.call_args[0][1]["results"]
    assert {r["source"]: r["status"] for r in results} == {"/ok.zip": True, "/bad.zip": False}


def test_empty_list_result_is_collected_again_later(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()
    worker._plugin.process = lambda path, info: [] if path == "/empty.zip" else CollectorResult(source=path, status=True)
    worker._process_batch(["/ok.zip", "/empty.zip"], {}, {}, "test_db")

    results = worker._node.send_reliable.call_args[0][1]["results"]
    assert {r["source"]: r["status"] for r in results} == {"/ok.zip": True}
