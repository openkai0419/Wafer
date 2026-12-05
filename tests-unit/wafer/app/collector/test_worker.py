import time

import pytest

from wafer.app.collector.worker import CollectorWorker
from wafer.app.worker_lifecycle import _SHUTDOWN_WAIT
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


def test_process_batch_partial_failure(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()

    original_process = worker._plugin.process
    call_count = 0

    def partial_fail(path, info):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("second file fails")
        return CollectorResult(source=path, status=True)

    worker._plugin.process = partial_fail
    paths = ["/test/a.jpg", "/test/b.jpg", "/test/c.jpg"]
    file_info = {p: [0.0, 0] for p in paths}
    worker._process_batch(paths, file_info, {}, "test_db")

    assert worker._node.send_reliable.called
    payload = worker._node.send_reliable.call_args[0][1]
    statuses = {r["source"]: r["status"] for r in payload["results"]}
    assert statuses == {"/test/a.jpg": True, "/test/c.jpg": True}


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


def test_on_notify_calls_plugin(make_worker):
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    worker._plugin.on_notify = MagicMock()

    mock_msg = MagicMock()
    result = worker._on_notify(mock_msg)

    assert result is True
    assert wait_for(lambda: worker._plugin.on_notify.called)
    worker._plugin.on_notify.assert_called_once()


def test_worker_shutdown_message_sets_stop(make_worker):
    from unittest.mock import MagicMock

    worker = make_worker()
    msg = MagicMock()
    result = worker._on_shutdown(msg)
    assert result is True
    assert worker._stop.is_set()


def test_stop_shuts_down_executor_before_join(make_worker):
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    worker._plugin.shutdown = MagicMock()
    events = []

    worker._executor.shutdown = lambda **kwargs: events.append(("executor.shutdown", kwargs))
    worker._batch_thread.is_alive = lambda: True
    worker._batch_thread.join = lambda timeout=None: events.append(("batch.join", timeout))

    worker.stop()

    assert events[:2] == [
        ("executor.shutdown", {"wait": True, "cancel_futures": True}),
        ("batch.join", _SHUTDOWN_WAIT),
    ]


def test_stop_continues_when_plugin_shutdown_fails(make_worker):
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    worker._plugin.shutdown = MagicMock(side_effect=RuntimeError("boom"))

    worker.stop()

    assert worker._stop.is_set()
    worker._node.stop.assert_called()


def test_handle_batch_rejects_when_stopped(make_worker):
    from unittest.mock import MagicMock
    from wafer.core.ipc.message import Message

    worker = make_worker()
    worker._node = MagicMock()
    worker._stop.set()
    msg = Message.build(
        "collect.batch",
        {"paths": ["/test/a.jpg"], "file_info": {}},
        src="test",
        dst="collector",
        db="test_db",
    )
    result = worker._handle_batch(msg)
    assert result is True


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


def test_process_batch_passes_source_key_unchanged(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()
    received = []

    def record(path, info):
        received.append(path)
        return CollectorResult(source=path, status=True)

    worker._plugin.process = record
    key = "b:/Data/./Archive.zip"
    worker._process_batch([key], {key: [0.0, 0]}, {}, "test_db")

    assert received == [key]
    assert worker._node.send_reliable.call_args[0][1]["results"][0]["source"] == key


def test_empty_result_and_timeout_are_retried_and_exception_is_retried(make_worker, monkeypatch):
    import threading
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    monkeypatch.setattr(collector_resolver, "max_workers", lambda name: 5)
    worker = make_worker()
    worker._node = MagicMock()
    worker._batch_timeout = 0.2
    release = threading.Event()

    def process(path, info):
        if path == "/test/slow.jpg":
            release.wait(5)
        if path == "/test/empty.jpg":
            return []
        if path == "/test/none.jpg":
            return None
        if path == "/test/raise.jpg":
            raise RuntimeError("boom")
        return CollectorResult(source=path, status=True)

    worker._plugin.process = process
    paths = ["/test/ok.jpg", "/test/slow.jpg", "/test/empty.jpg", "/test/none.jpg", "/test/raise.jpg"]
    try:
        worker._process_batch(paths, {}, {}, "test_db")
    finally:
        release.set()

    statuses = {r["source"]: r["status"] for r in worker._node.send_reliable.call_args[0][1]["results"]}
    assert statuses == {"/test/ok.jpg": True}


def test_timed_out_batch_leaves_started_and_queued_paths_dispatched(make_worker, monkeypatch):
    import threading
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    monkeypatch.setattr(collector_resolver, "max_workers", lambda name: 1)
    worker = make_worker()
    worker._node = MagicMock()
    worker._batch_timeout = 0.2
    release = threading.Event()
    started = []

    def process(path, info):
        started.append(path)
        release.wait(5)
        return CollectorResult(source=path, status=True)

    worker._plugin.process = process
    paths = ["/test/slow.jpg", "/test/queued1.jpg", "/test/queued2.jpg"]
    try:
        worker._process_batch(paths, {}, {}, "test_db")
    finally:
        release.set()

    assert started == ["/test/slow.jpg"]
    assert worker._node.send_reliable.call_args[0][1]["results"] == []


def run_batched_collector(reply, paths, timeout=None):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import BaseCollectorPlugin

    class _Batched(BaseCollectorPlugin):
        NAME = "_test_worker_batched_semantics"
        DEFAULT_ENABLED = True

        def process(self, path, file_info):
            raise AssertionError("process must not be called for a batched collector")

        def process_batch(self, paths, file_info):
            return reply(paths)

    collector_resolver.registry.register(_Batched)
    worker = CollectorWorker("test_db", _Batched.NAME)
    worker._node = MagicMock()
    if timeout:
        worker._batch_timeout = timeout
    try:
        worker._process_batch(paths, {}, {}, "test_db")
    finally:
        worker._stop.set()
        worker._executor.shutdown(wait=True, cancel_futures=True)
        collector_resolver.registry._plugins.pop(_Batched.NAME, None)
        collector_resolver.registry._instances.pop(_Batched.NAME, None)
    return {r["source"]: r["status"] for r in worker._node.send_reliable.call_args[0][1]["results"]}


def test_batched_collector_paths_without_a_result_are_not_sent():
    from wafer.plugin.collector.base import CollectorResult

    replied = run_batched_collector(lambda paths: [CollectorResult(source="/a.png", status=True), None], ["/a.png", "/b.png"])

    assert replied == {"/a.png": True}


def test_batched_collector_timeout_sends_nothing():
    import threading

    release = threading.Event()
    try:
        replied = run_batched_collector(lambda paths: release.wait(10) and [], ["/a.png", "/b.png"], timeout=0.2)
    finally:
        release.set()

    assert replied == {}


def test_batched_collector_returning_none_sends_an_empty_message():
    assert run_batched_collector(lambda paths: None, ["/a.png", "/b.png"]) == {}


def test_batched_collector_error_retries_every_path():
    def boom(paths):
        raise RuntimeError("boom")

    assert run_batched_collector(boom, ["/a.png", "/b.png"]) == {}


def test_stop_ends_a_batch_with_queued_paths_at_once_and_sends_finished_results(make_worker, monkeypatch):
    import threading
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    monkeypatch.setattr(collector_resolver, "max_workers", lambda name: 1)
    worker = make_worker()
    worker._node = MagicMock()
    worker._batch_timeout = 20
    busy = threading.Event()
    interrupted = threading.Event()

    def process(path, info):
        if path == "/test/busy.png":
            busy.set()
            if interrupted.wait(10):
                raise RuntimeError("tool killed by shutdown")
        return CollectorResult(source=path, status=True)

    worker._plugin.process = process
    worker._plugin.shutdown = interrupted.set
    batch = threading.Thread(target=worker._process_batch, args=(["/test/ok.png", "/test/busy.png", "/test/queued.png"], {}, {}, "test_db"))
    batch.start()
    assert busy.wait(5)
    started = time.monotonic()
    worker.stop()
    batch.join(5)
    stopped_in = time.monotonic() - started

    assert not batch.is_alive()
    assert stopped_in < 2
    statuses = {r["source"]: r["status"] for r in worker._node.send_reliable.call_args[0][1]["results"]}
    assert statuses == {"/test/ok.png": True}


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


def test_failing_on_error_is_retried(make_worker):
    from unittest.mock import MagicMock
    from wafer.plugin.collector.base import CollectorResult

    worker = make_worker()
    worker._node = MagicMock()

    def process(path, info):
        if path == "/bad.zip":
            raise RuntimeError("boom")
        return CollectorResult(source=path, status=True)

    def on_error(path, error):
        raise ValueError("on_error broke")

    worker._plugin.process = process
    worker._plugin.on_error = on_error
    worker._process_batch(["/bad.zip", "/ok.zip"], {}, {}, "test_db")

    results = worker._node.send_reliable.call_args[0][1]["results"]
    assert {r["source"]: r["status"] for r in results} == {"/ok.zip": True}


def test_error_after_timeout_is_not_counted(make_worker):
    import threading
    from unittest.mock import MagicMock

    worker = make_worker()
    worker._node = MagicMock()
    worker._batch_timeout = 0.2
    release = threading.Event()
    finished = threading.Event()
    worker._plugin.on_error = MagicMock()

    def process(path, info):
        try:
            release.wait(5)
            raise RuntimeError("late failure")
        finally:
            finished.set()

    worker._plugin.process = process
    try:
        worker._process_batch(["/slow.jpg"], {}, {}, "test_db")
    finally:
        release.set()
    assert finished.wait(5)
    worker._executor.shutdown(wait=True)

    worker._plugin.on_error.assert_not_called()
