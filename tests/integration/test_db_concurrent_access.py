import threading
import time

from PIL import Image

from wafer.core.common.paths import normalize_path
from wafer.core.db.file_db import FileDB, read_pending_sources
from wafer.core.db.query import FileSearchEngine
from wafer.builtins.sorts import NoSort
from wafer.plugin.query.composer import SearchComposer
from wafer.plugin.query.handler import sort_registry
from wafer.plugin.collector.handler import collector_resolver
from wafer.app.indexer.receivers.collector_receiver import _parse_batch
from test_support.scan_harness import ScanHarness


def _create_test_image(path, width=100, height=80, fmt="JPEG"):
    Image.new("RGB", (width, height), color=(200, 100, 50)).save(str(path), format=fmt)


def _run_collector(db, collector_name):
    pending = read_pending_sources(db.read_conn, collector_name, 5000)
    if not pending:
        return []
    paths = [row[0] for row in pending]
    file_info_map = {row[0]: (row[1], row[2]) for row in pending}
    db.mark_dispatched(paths, collector_name)
    plugin = collector_resolver.registry.get("exiftool")()
    results = []
    for p in paths:
        info = file_info_map.get(p, (0.0, 0))
        r = plugin.process(p, info).to_dict()
        r["collector"] = collector_name
        results.append(r)
    return results


def _write_results(db, results):
    data = _parse_batch(results)
    db.upsert_results(
        data["image_entries"],
        data["meta_info_entries"],
        data["tag_entries"],
        data["collector_status"],
    )


class TestSearchDuringIndexing:
    def test_search_while_indexing_does_not_crash(self, tmp_path):
        img_dir = tmp_path / "photos"
        img_dir.mkdir()
        for i in range(20):
            _create_test_image(img_dir / f"img_{i:03d}.jpg", 100 + i, 80 + i)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=20)

        search_results = []
        search_errors = []

        def search_thread():
            try:
                engine = FileSearchEngine(str(db_path))
                paths, _, _ = SearchComposer().execute(engine, [], NoSort, True)
                search_results.append(len(paths))
            except Exception as e:
                search_errors.append(e)

        threads = [threading.Thread(target=search_thread) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        assert len(search_errors) == 0
        assert all(count == 20 for count in search_results)

    def test_concurrent_search_with_write(self, tmp_path):
        img_dir = tmp_path / "photos"
        img_dir.mkdir()
        for i in range(10):
            _create_test_image(img_dir / f"img_{i:02d}.jpg", 100, 80)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=10)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 10)
            results = _run_collector(h.db, "exiftool")

        write_done = threading.Event()
        search_results = []
        errors = []

        def writer():
            try:
                db = FileDB(db_path)
                db.start()
                data = _parse_batch(results)
                db.upsert_results(
                    data["image_entries"],
                    data["meta_info_entries"],
                    data["tag_entries"],
                    data["collector_status"],
                )
                db.close()
                write_done.set()
            except Exception as e:
                errors.append(e)
                write_done.set()

        def searcher():
            try:
                engine = FileSearchEngine(str(db_path))
                paths, _, _ = SearchComposer().execute(engine, [], NoSort, True)
                search_results.append(len(paths))
            except Exception as e:
                errors.append(e)

        wt = threading.Thread(target=writer)
        st = threading.Thread(target=searcher)
        wt.start()
        st.start()
        wt.join(timeout=10)
        st.join(timeout=10)

        assert len(errors) == 0
        assert len(search_results) == 1
        assert search_results[0] == 10


class TestMultipleReadersNoCrash:
    def test_many_concurrent_searches(self, tmp_path):
        img_dir = tmp_path / "photos"
        img_dir.mkdir()
        for i in range(15):
            _create_test_image(img_dir / f"img_{i:02d}.png", 100, 80, "PNG")

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=15)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 15)
            results = _run_collector(h.db, "exiftool")
            _write_results(h.db, results)

        errors = []
        counts = []

        def reader(sort_by):
            try:
                engine = FileSearchEngine(str(db_path))
                paths, _, _ = SearchComposer().execute(engine, [], sort_registry.get(sort_by), True)
                counts.append(len(paths))
            except Exception as e:
                errors.append(e)

        sorts = ["name", "modified", "size", "name", "created", "name", "modified", "size", "name", "created"]
        threads = [threading.Thread(target=reader, args=(s,)) for s in sorts]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        assert len(errors) == 0
        assert all(c == 15 for c in counts)


class TestDBConsistencyAfterConcurrentWrites:
    def test_sequential_index_and_collect(self, tmp_path):
        img_dir_a = tmp_path / "a"
        img_dir_b = tmp_path / "b"
        img_dir_a.mkdir()
        img_dir_b.mkdir()

        for i in range(5):
            _create_test_image(img_dir_a / f"a_{i}.jpg", 100, 80)
        for i in range(5):
            _create_test_image(img_dir_b / f"b_{i}.jpg", 100, 80)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait([str(img_dir_a), str(img_dir_b)], expected=10)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 10)

            results = _run_collector(h.db, "exiftool")
            assert len(results) == 10
            _write_results(h.db, results)

        engine = FileSearchEngine(str(db_path))
        paths, _, _ = SearchComposer().execute(engine, [], NoSort, True)
        assert len(paths) == 10

        db = FileDB(db_path)
        db.start()
        ok_count = db.read_conn.execute("SELECT COUNT(*) FROM collection_status WHERE collector='exiftool' AND status='ok'").fetchone()[0]
        db.close()
        assert ok_count == 10
