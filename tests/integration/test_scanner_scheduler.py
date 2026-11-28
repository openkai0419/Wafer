import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from wafer.core.common.paths import normalize_path
from wafer.core.db.file_db import FileDB
from wafer.core.db.query import FileSearchEngine
from wafer.builtins.filters import TextFilter
from wafer.builtins.sorts import NoSort
from wafer.plugin.query.composer import SearchComposer
from wafer.plugin.collector.handler import collector_resolver
from wafer.app.indexer.db_writer import DatabaseWriter
from wafer.app.indexer.scanner import DirectoryScanner
from wafer.app.indexer.runtime.scheduler import TaskScheduler
from wafer.app.indexer.runtime.task import Task, TaskPriority
from wafer.app.indexer.runtime import progress_aggregator
from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
from wafer.app.indexer.dispatch.collector_dispatcher import CollectorDispatcher
from wafer.app.indexer.receivers import collector_receiver
from wafer.app.indexer.receivers.collector_receiver import CollectorReceiver
from wafer.core.db.db_utils import open_readonly
from test_support.scan_harness import scheduler_drained, track_full_scans


class _StubNode:
    def __init__(self):
        self.sent = []

    def send(self, *a, **kw):
        self.sent.append(("send", a, kw))

    def send_coalesced(self, *a, **kw):
        self.sent.append(("send_coalesced", a, kw))


def _create_test_image(path, width=100, height=80, fmt="JPEG"):
    img = Image.new("RGB", (width, height), color=(255, 0, 0))
    img.save(str(path), format=fmt)


def _create_test_file(path, content=b"dummy"):
    Path(path).write_bytes(content)


def _wait_for_condition(predicate, timeout=10.0, interval=0.02):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


class TestScannerSchedulerPipeline:
    def test_full_scan_registers_all_files(self, tmp_path):
        img_dir = tmp_path / "images"
        img_dir.mkdir()
        for i in range(5):
            _create_test_image(img_dir / f"img_{i}.jpg", 100 + i, 80)

        db_path = tmp_path / "test.db"
        collectors = collector_resolver.summary()
        node = _StubNode()
        progress = ProgressAggregator("test", node)
        writer = DatabaseWriter(db_path)
        writer.start()
        writer.initialize()
        scheduler = TaskScheduler()
        scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)

        scheduler.start()
        scanner.start()
        try:
            scanner.request_scan([str(img_dir)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0] >= 5,
                timeout=15.0,
            )

            count = writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0]
            assert count == 5

            files_count = writer.db.read_conn.execute("SELECT count(*) FROM files").fetchone()[0]
            assert files_count == 5

            for i in range(5):
                norm = normalize_path(str(img_dir / f"img_{i}.jpg"))
                row = writer.db.read_conn.execute("SELECT source FROM sources WHERE source=?", (norm,)).fetchone()
                assert row is not None
        finally:
            scanner.stop()
            scheduler.stop()

    def test_incremental_scan_detects_changes(self, tmp_path):
        img_dir = tmp_path / "images"
        img_dir.mkdir()
        _create_test_image(img_dir / "original.jpg", 100, 80)

        db_path = tmp_path / "test.db"
        collectors = collector_resolver.summary()
        node = _StubNode()
        progress = ProgressAggregator("test", node)
        writer = DatabaseWriter(db_path)
        writer.start()
        writer.initialize()
        scheduler = TaskScheduler()
        scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)

        scheduler.start()
        scanner.start()
        try:
            scanner.request_scan([str(img_dir)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0] == 1,
                timeout=10.0,
            )

            _create_test_image(img_dir / "added.jpg", 120, 90)
            scanner.request_scan([str(img_dir)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0] == 2,
                timeout=10.0,
            )

            (img_dir / "original.jpg").unlink()
            scanner.request_scan([str(img_dir)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0] == 1,
                timeout=10.0,
            )
            remaining = writer.db.read_conn.execute("SELECT source FROM sources").fetchone()[0]
            assert remaining == normalize_path(str(img_dir / "added.jpg"))
        finally:
            scanner.stop()
            scheduler.stop()

    def test_exclude_paths_skip_scanning(self, tmp_path):
        root = tmp_path / "root"
        keep_dir = root / "keep"
        skip_dir = root / "skip"
        keep_dir.mkdir(parents=True)
        skip_dir.mkdir(parents=True)
        _create_test_image(keep_dir / "a.jpg", 100, 80)
        _create_test_image(skip_dir / "b.jpg", 100, 80)

        db_path = tmp_path / "test.db"
        collectors = collector_resolver.summary()
        node = _StubNode()
        progress = ProgressAggregator("test", node)
        writer = DatabaseWriter(db_path)
        writer.start()
        writer.initialize()
        scheduler = TaskScheduler()
        scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)
        scanner.set_exclude_paths([str(skip_dir)])
        full_scans = track_full_scans(scanner)

        scheduler.start()
        scanner.start()
        try:
            scanner.request_scan([str(root)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0] >= 1,
                timeout=10.0,
            )
            assert _wait_for_condition(lambda: len(full_scans) >= 1)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))

            count = writer.db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0]
            assert count == 1

            row = writer.db.read_conn.execute("SELECT source FROM sources").fetchone()
            norm_skip = normalize_path(str(skip_dir))
            assert "keep" in row[0]
            assert not row[0].startswith(norm_skip)
        finally:
            scanner.stop()
            scheduler.stop()

    def test_backfill_pending_creates_collection_tasks(self, tmp_path):
        img_dir = tmp_path / "images"
        img_dir.mkdir()
        _create_test_image(img_dir / "photo.jpg", 200, 100)

        db_path = tmp_path / "test.db"
        collectors = collector_resolver.summary()
        node = _StubNode()
        progress = ProgressAggregator("test", node)
        writer = DatabaseWriter(db_path)
        writer.start()
        writer.initialize()
        scheduler = TaskScheduler()
        scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)

        scheduler.start()
        scanner.start()
        try:
            scanner.request_scan([str(img_dir)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM collection_status WHERE status='pending'").fetchone()[0] >= 1,
                timeout=10.0,
            )

            writer.db.conn.execute("DELETE FROM collection_status")
            writer.db.conn.commit()

            assert writer.db.read_conn.execute("SELECT count(*) FROM collection_status").fetchone()[0] == 0

            scanner.backfill_pending()
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM collection_status WHERE status='pending'").fetchone()[0] >= 1,
                timeout=10.0,
            )
        finally:
            scanner.stop()
            scheduler.stop()

    def test_task_priority_ordering(self, tmp_path):
        db_path = tmp_path / "test.db"
        writer = DatabaseWriter(db_path)
        writer.start()
        writer.initialize()
        scheduler = TaskScheduler()
        scheduler.start()

        executed_ops = []
        blocker_started = threading.Event()
        barrier = threading.Event()

        scheduler.submit(
            Task.create(
                "blocker",
                priority=TaskPriority.SCAN,
                run=lambda: (blocker_started.set(), barrier.wait(5.0)),
            )
        )
        assert blocker_started.wait(timeout=5.0)

        for _ in range(3):
            scheduler.submit(
                Task.create(
                    "noop_low",
                    priority=TaskPriority.MAINTENANCE,
                    run=lambda: executed_ops.append("low"),
                )
            )
        done = threading.Event()
        scheduler.submit(
            Task.create(
                "noop_high",
                priority=TaskPriority.SCAN,
                run=lambda: executed_ops.append("high"),
                on_complete=done.set,
            )
        )

        barrier.set()
        done.wait(timeout=5.0)
        _wait_for_condition(lambda: len(executed_ops) == 4, timeout=5.0)
        scheduler.stop()
        writer.close()

        assert len(executed_ops) >= 2
        high_idx = executed_ops.index("high")
        low_indices = [i for i, x in enumerate(executed_ops) if x == "low"]
        assert any(high_idx < li for li in low_indices)

    def test_scan_result_searchable(self, tmp_path):
        img_dir = tmp_path / "images"
        img_dir.mkdir()
        _create_test_image(img_dir / "findme.jpg", 100, 80)
        _create_test_image(img_dir / "other.png", 64, 64, "PNG")

        db_path = tmp_path / "test.db"
        collectors = collector_resolver.summary()
        node = _StubNode()
        progress = ProgressAggregator("test", node)
        writer = DatabaseWriter(db_path)
        writer.start()
        writer.initialize()
        scheduler = TaskScheduler()
        scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)

        scheduler.start()
        scanner.start()
        try:
            scanner.request_scan([str(img_dir)])
            assert _wait_for_condition(
                lambda: writer.db.read_conn.execute("SELECT count(*) FROM files").fetchone()[0] >= 2,
                timeout=10.0,
            )
        finally:
            scanner.stop()
            scheduler.stop()

        engine = FileSearchEngine(str(db_path))
        paths, _, _ = SearchComposer().execute(engine, [(TextFilter, {"keys": ["path"], "keywords": "findme"}, "OR")], NoSort, True)
        assert len(paths) == 1
        assert "findme" in paths[0]


class _RecordingNode:
    def __init__(self):
        self.progress = []
        self.batches = []

    def send(self, *a, **kw):
        pass

    def send_coalesced(self, topic, value, **kw):
        if topic == "progress":
            self.progress.append(dict(value))

    def send_reliable(self, topic, batch, dst=None, db=None):
        self.batches.append((dst.removeprefix("collector-"), batch))

    def nudge_undelivered(self, *a, **kw):
        return False


def test_progress_runs_from_scan_through_collection_to_the_end(tmp_path, monkeypatch):
    monkeypatch.setattr(progress_aggregator, "FINISH_DELAY", 0.05)
    monkeypatch.setattr(collector_receiver, "FLUSH_DELAY", 0.05)
    file_count = 6
    img_dir = tmp_path / "images"
    img_dir.mkdir()
    for i in range(file_count):
        _create_test_image(img_dir / f"img_{i}.jpg", 100 + i, 80)

    collectors = [(name, exts) for name, exts in collector_resolver.summary() if not exts or ".jpg" in [e if e.startswith(".") else f".{e}" for e in exts]]
    names = [name for name, _ in collectors]
    assert names

    db_path = tmp_path / "test.db"
    node = _RecordingNode()
    progress = ProgressAggregator("test", node)
    writer = DatabaseWriter(db_path)
    writer.start()
    writer.initialize()
    writer.watch_pending(progress.add_pending)
    scheduler = TaskScheduler()
    scheduler.start()
    scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)
    dispatcher = CollectorDispatcher("test", db_path, scheduler, writer, progress, plugins=names)
    dispatcher._node = node
    dispatcher._read_conn = open_readonly(db_path)
    receiver = CollectorReceiver(scheduler, writer, progress, on_batch_done=dispatcher.batch_done)
    scanner.start()
    try:
        scanner.request_scan([str(img_dir)])
        collected = 0

        def step():
            nonlocal collected
            dispatcher._dispatch_pending()
            while node.batches:
                name, batch = node.batches.pop(0)
                results = [{"source": p, "status": True, "meta_info": {}} for p in batch["paths"]]
                collected += len(results)
                receiver.handle_result(SimpleNamespace(payload={"collector": name, "results": results, "paused": [], "batch": batch["batch"]}))
            return bool(node.progress) and node.progress[-1]["done"] == node.progress[-1]["total"] and collected >= file_count * len(names) and progress.total == 0

        assert _wait_for_condition(step, timeout=30.0, interval=0.05)
    finally:
        scanner.stop()
        scheduler.stop()
        dispatcher._read_conn.close()
        writer.close()

    totals = [m["total"] for m in node.progress]
    assert totals == sorted(totals)
    dones = [m["done"] for m in node.progress]
    assert dones == sorted(dones)
    assert all(m["done"] < m["total"] for m in node.progress[:-1])
    assert totals[-1] >= file_count * len(names)
    assert node.progress[-1]["done"] == node.progress[-1]["total"]
    assert progress.total == 0
