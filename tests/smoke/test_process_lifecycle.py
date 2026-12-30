import os
import subprocess
import sys
import time

import psutil
import pytest

from wafer.core.platform.process import AppProcess
from wafer.plugin.retry import RetryLater


def _poll_until(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.02)
    return predicate()


class TestCollectorWorkerLifecycle:
    def test_worker_starts_and_stops_cleanly(self):
        from wafer.core.ipc.broker import Broker
        from wafer.app.collector.worker import CollectorWorker

        broker = Broker()
        broker.start()
        try:
            worker = CollectorWorker("testdb", "exiftool")
            worker.start()
            try:
                assert worker._node.wait_registered(timeout=5.0)
            finally:
                worker.stop()
            worker.stop()
            assert worker._stop.is_set()
        finally:
            broker.stop()


class TestParserWorkerLifecycle:
    def test_worker_starts_and_stops_cleanly(self):
        from wafer.core.ipc.broker import Broker
        from wafer.app.parser.worker import ParserWorker
        from wafer.plugin.parser.handler import parser_resolver

        names = parser_resolver.names()
        if not names:
            pytest.skip("No parser plugins available")

        broker = Broker()
        broker.start()
        try:
            worker = ParserWorker("testdb", names[0])
            worker.start()
            try:
                assert worker._node.wait_registered(timeout=5.0)
            finally:
                worker.stop()
            assert worker._stop.is_set()
        finally:
            broker.stop()


class _RecordingPlugin(RetryLater):
    NAME = "_test_recording"

    def __init__(self):
        self.paths = []

    def process(self, path, *_args):
        self.paths.append(path)
        return []

    def shutdown(self):
        pass


class TestBatchDelivery:
    @pytest.fixture(autouse=True)
    def _isolated_outbox(self, tmp_path, monkeypatch):
        outbox_dir = tmp_path / "outbox"
        outbox_dir.mkdir()
        monkeypatch.setattr("wafer.core.ipc.outbox._OUTBOX_DIR", str(outbox_dir))

    def _deliver_before_the_worker_starts(self, worker, topic):
        from wafer.core.ipc.broker import Broker
        from wafer.core.ipc.node import Node

        plugin = _RecordingPlugin()
        worker._plugin = plugin
        role = worker._node.role
        broker = Broker()
        broker.start()
        indexer = Node("indexer", db="testdb")
        try:
            indexer.start(broker.port)
            assert indexer.wait_registered(timeout=5.0)
            indexer.send_reliable(topic, {"paths": ["/fake/a.jpg"], "file_info": {}}, dst=role, db="testdb")
            worker.start()
            try:
                assert _poll_until(lambda: not indexer.nudge_undelivered(topic, dst=role, db="testdb"), timeout=10.0)
                assert _poll_until(lambda: plugin.paths == ["/fake/a.jpg"], timeout=5.0)
            finally:
                worker.stop()
        finally:
            indexer.stop()
            broker.stop()

    def test_rescan_from_the_tray_resumes_paused_paths(self):
        from wafer.app.collector.worker import CollectorWorker
        from wafer.core.ipc.broker import Broker
        from wafer.core.ipc.message import Message

        worker = CollectorWorker("testdb", "exiftool")
        worker._plugin = _RecordingPlugin()
        worker._plugin.retries.count_failure("/fake/a.jpg", pause_after=1)
        broker = Broker()
        broker.start()
        try:
            worker.start()
            try:
                assert worker._node.wait_registered(timeout=5.0)
                broker.dispatch(Message.build("rescan"))
                assert _poll_until(lambda: not worker._plugin.retries.is_paused("/fake/a.jpg"), timeout=5.0)
            finally:
                worker.stop()
        finally:
            broker.stop()

    def test_collector_receives_a_batch_sent_before_it_started(self):
        from wafer.app.collector.worker import CollectorWorker

        self._deliver_before_the_worker_starts(CollectorWorker("testdb", "exiftool"), "collect.batch")

    def test_parser_receives_a_batch_sent_before_it_started(self):
        from wafer.app.parser.worker import ParserWorker
        from wafer.plugin.parser.base import BaseParserPlugin, ParserResult
        from wafer.plugin.parser.handler import parser_resolver

        class _StubParser(BaseParserPlugin):
            NAME = "_test_batch_delivery"

            def process(self, path, file_info, metadata):
                return ParserResult(source=path, status=True)

        parser_resolver.registry.register(_StubParser)
        try:
            self._deliver_before_the_worker_starts(ParserWorker("testdb", _StubParser.NAME), "parse.batch")
        finally:
            parser_resolver.registry._plugins.pop(_StubParser.NAME, None)
            parser_resolver.registry._instances.pop(_StubParser.NAME, None)


class TestTerminateAndWait:
    def test_terminate_and_wait_kills_process(self):
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ps_proc = psutil.Process(proc.pid)
        assert ps_proc.is_running()

        AppProcess.terminate_and_wait([ps_proc], timeout=3, kill_timeout=2)
        assert not ps_proc.is_running()

    def test_force_kill_on_unkillable_process(self):
        code = "import signal,time;signal.signal(signal.SIGTERM,signal.SIG_IGN);time.sleep(60)"
        proc = subprocess.Popen(
            [sys.executable, "-c", code],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ps_proc = psutil.Process(proc.pid)
        assert ps_proc.is_running()

        AppProcess.terminate_and_wait([ps_proc], timeout=2, kill_timeout=2)
        assert not ps_proc.is_running()


@pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows only")
class TestKillWithParent:
    SCRIPT = (
        "import subprocess, sys, time;"
        "from wafer.core.platform.process import kill_with_parent;"
        "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
        "assert kill_with_parent(c.pid);"
        "print(c.pid, flush=True);"
        "time.sleep(60)"
    )

    def test_grandchild_dies_when_parent_is_force_killed(self):
        parent = subprocess.Popen(
            [sys.executable, "-c", self.SCRIPT],
            cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            stdout=subprocess.PIPE,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            grandchild_pid = int(parent.stdout.readline().strip())
            assert psutil.pid_exists(grandchild_pid)
            parent.kill()
            parent.wait(timeout=10)
            assert _poll_until(lambda: not psutil.pid_exists(grandchild_pid), timeout=10.0)
        finally:
            if parent.poll() is None:
                parent.kill()
