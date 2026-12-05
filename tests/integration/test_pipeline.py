import os
from pathlib import Path

from PIL import Image

from wafer.core.common.paths import normalize_path
from wafer.core.common.hashes import fast_signature_hash
from wafer.core.db.file_db import FileDB, iter_source_stats, read_pending_sources
from wafer.plugin.collector.handler import collector_resolver
from wafer.plugin.collector.base import CollectorResult
from wafer.app.indexer.receivers.collector_receiver import _parse_batch
from test_support.scan_harness import ScanHarness


def source_stats(conn):
    return {source: (modified, size) for source, modified, size in iter_source_stats(conn)}


def _get_exif_plugin():
    return collector_resolver.registry.get("exiftool")


def _create_test_image(path, width=100, height=80, fmt="JPEG"):
    img = Image.new("RGB", (width, height), color=(255, 0, 0))
    img.save(str(path), format=fmt)


def _create_test_file(path, content=b"dummy"):
    Path(path).write_bytes(content)


def _get_file_info(path):
    norm = normalize_path(str(path))
    st = os.stat(str(path))
    return norm, (st.st_mtime, st.st_size)


def _run_collector_for_pending(db, plugin, collector_name):
    pending = read_pending_sources(db.read_conn, collector_name, 5000)
    if not pending:
        return []
    paths = [row[0] for row in pending]
    file_info_map = {row[0]: (row[1], row[2]) for row in pending}
    db.mark_dispatched(paths, collector_name)
    results = []
    for p in paths:
        info = file_info_map.get(p, (0.0, 0))
        result = plugin.process(p, info).to_dict()
        result["collector"] = collector_name
        results.append(result)
    return results


def _write_results_sync(writer, results, collector_name):
    for r in results:
        r.setdefault("collector", collector_name)
    data = _parse_batch(results)
    writer.upsert_results(
        data["image_entries"],
        data["meta_info_entries"],
        data["tag_entries"],
        data["collector_status"],
    )


class TestImagePipeline:
    def test_full_image_pipeline(self, tmp_path):
        img_dir = tmp_path / "photos"
        img_dir.mkdir()
        jpg_path = img_dir / "test.jpg"
        _create_test_image(jpg_path, width=200, height=100)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"
        norm = normalize_path(str(jpg_path))

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=1)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 1)

            prev = source_stats(h.db.read_conn)
            assert norm in prev

            file_row = h.db.read_conn.execute("SELECT aspect_ratio FROM files WHERE path=?", (norm,)).fetchone()
            assert file_row is not None

            pending = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            assert len(pending) == 1
            assert pending[0][0] == norm

            plugin = _get_exif_plugin()()
            results = _run_collector_for_pending(h.db, plugin, "exiftool")
            assert len(results) == 1
            assert results[0]["status"] is True
            assert results[0]["source"] == norm
            assert results[0]["aspect"] == 2.0

            dispatched = h.db.read_conn.execute(
                "SELECT status FROM collection_status WHERE source=? AND collector='exiftool'",
                (norm,),
            ).fetchone()
            assert dispatched[0] == "dispatched"

            writer = FileDB(str(db_path))
            writer.start()
            _write_results_sync(writer, results, "exiftool")
            writer.close()

            db = FileDB(db_path)
            db.start()
            try:
                src_row = db.read_conn.execute("SELECT source FROM sources WHERE source=?", (norm,)).fetchone()
                assert src_row is not None

                file_row = db.read_conn.execute("SELECT aspect_ratio FROM files WHERE path=?", (norm,)).fetchone()
                assert file_row[0] == 2.0

                meta = db.read_conn.execute("SELECT key, value FROM meta_info WHERE path=?", (norm,)).fetchall()
                assert len(meta) > 0

                cs = db.read_conn.execute(
                    "SELECT status FROM collection_status WHERE source=? AND collector='exiftool'",
                    (norm,),
                ).fetchone()
                assert cs[0] == "ok"

                no_pending = read_pending_sources(db.read_conn, "exiftool", 5000)
                assert len(no_pending) == 0
            finally:
                db.close()

    def test_non_image_skips_collector(self, tmp_path):
        file_dir = tmp_path / "docs"
        file_dir.mkdir()
        txt_path = file_dir / "readme.txt"
        _create_test_file(txt_path, b"hello world")

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"
        norm = normalize_path(str(txt_path))

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(file_dir, expected=1)

            prev = source_stats(h.db.read_conn)
            assert norm in prev

            name_row = h.db.read_conn.execute("SELECT name FROM files WHERE path=?", (norm,)).fetchone()
            assert name_row[0] == "readme.txt"

            pending = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            assert len(pending) == 0

    def test_mixed_files_extension_filter(self, tmp_path):
        mix_dir = tmp_path / "mixed"
        mix_dir.mkdir()
        jpg_path = mix_dir / "photo.jpg"
        png_path = mix_dir / "icon.png"
        txt_path = mix_dir / "notes.txt"
        bin_path = mix_dir / "data.bin"
        _create_test_image(jpg_path, 160, 90, "JPEG")
        _create_test_image(png_path, 64, 64, "PNG")
        _create_test_file(txt_path, b"text content")
        _create_test_file(bin_path, b"\x00" * 256)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(mix_dir, expected=4)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 2)

            all_files = h.db.read_conn.execute("SELECT path FROM files").fetchall()
            assert len(all_files) == 4

            pending = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            pending_paths = {r[0] for r in pending}
            assert normalize_path(str(jpg_path)) in pending_paths
            assert normalize_path(str(png_path)) in pending_paths
            assert normalize_path(str(txt_path)) not in pending_paths
            assert normalize_path(str(bin_path)) not in pending_paths

            plugin = _get_exif_plugin()()
            results = _run_collector_for_pending(h.db, plugin, "exiftool")
            assert len(results) == 2
            ok_results = [r for r in results if r["status"] is True]
            assert len(ok_results) == 2

            writer = FileDB(str(db_path))
            writer.start()
            _write_results_sync(writer, results, "exiftool")
            writer.close()

            db = FileDB(db_path)
            db.start()
            try:
                for img_p in [jpg_path, png_path]:
                    norm = normalize_path(str(img_p))
                    cs = db.read_conn.execute(
                        "SELECT status FROM collection_status WHERE source=? AND collector='exiftool'",
                        (norm,),
                    ).fetchone()
                    assert cs[0] == "ok"
                    src = db.read_conn.execute("SELECT source FROM sources WHERE source=?", (norm,)).fetchone()
                    assert src is not None

                txt_norm = normalize_path(str(txt_path))
                txt_src = db.read_conn.execute("SELECT source FROM sources WHERE source=?", (txt_norm,)).fetchone()
                assert txt_src is not None

                txt_cs = db.read_conn.execute(
                    "SELECT count(*) FROM collection_status WHERE source=? AND collector='exiftool'",
                    (txt_norm,),
                ).fetchone()
                assert txt_cs[0] == 0
            finally:
                db.close()

    def test_file_deletion_reflected(self, tmp_path):
        file_dir = tmp_path / "volatile"
        file_dir.mkdir()
        f1 = file_dir / "keep.jpg"
        f2 = file_dir / "remove.jpg"
        _create_test_image(f1, 50, 50)
        _create_test_image(f2, 50, 50)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(file_dir, expected=2)

            all_sources = h.db.read_conn.execute("SELECT source FROM sources").fetchall()
            assert len(all_sources) == 2

        f2.unlink()

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(file_dir, expected=1)

            remaining = h.db.read_conn.execute("SELECT source FROM sources").fetchall()
            assert len(remaining) == 1
            assert remaining[0][0] == normalize_path(str(f1))

            files = h.db.read_conn.execute("SELECT path FROM files").fetchall()
            assert len(files) == 1

            cs_sources = h.db.read_conn.execute("SELECT DISTINCT source FROM collection_status").fetchall()
            assert cs_sources == [(normalize_path(str(f1)),)]

    def test_modified_file_re_registered(self, tmp_path):
        file_dir = tmp_path / "mutable"
        file_dir.mkdir()
        img_path = file_dir / "evolving.jpg"
        _create_test_image(img_path, 80, 60)
        norm = normalize_path(str(img_path))

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(file_dir, expected=1)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 1)

            plugin = _get_exif_plugin()()
            results = _run_collector_for_pending(h.db, plugin, "exiftool")

            writer = FileDB(str(db_path))
            writer.start()
            _write_results_sync(writer, results, "exiftool")
            writer.close()

        db_check = FileDB(db_path)
        db_check.start()
        cs_before = db_check.read_conn.execute(
            "SELECT status FROM collection_status WHERE source=? AND collector='exiftool'",
            (norm,),
        ).fetchone()
        assert cs_before[0] == "ok"
        old_mtime = db_check.read_conn.execute("SELECT modified FROM sources WHERE source=?", (norm,)).fetchone()[0]
        db_check.close()

        _create_test_image(img_path, 200, 100)
        os.utime(img_path, (old_mtime + 2, old_mtime + 2))
        new_st = os.stat(str(img_path))
        assert new_st.st_mtime != old_mtime

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan(file_dir)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 1)

            pending = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            assert len(pending) == 1
            assert pending[0][0] == norm


class TestDispatcherSimulation:
    def test_pending_to_dispatched_to_ok(self, tmp_path):
        img_dir = tmp_path / "batch"
        img_dir.mkdir()
        paths = []
        for i in range(5):
            p = img_dir / f"img_{i}.png"
            _create_test_image(p, 100 + i * 10, 80 + i * 5, "PNG")
            paths.append(p)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=5)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 5)

            pending = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            assert len(pending) == 5

            pending_paths = [r[0] for r in pending]
            file_info_map = {r[0]: (r[1], r[2]) for r in pending}
            h.db.mark_dispatched(pending_paths, "exiftool")

            dispatched_count = h.db.read_conn.execute("SELECT count(*) FROM collection_status WHERE collector='exiftool' AND status='dispatched'").fetchone()[0]
            assert dispatched_count == 5

            plugin = _get_exif_plugin()()
            results = []
            for p in pending_paths:
                info = file_info_map[p]
                r = plugin.process(p, info).to_dict()
                r["collector"] = "exiftool"
                results.append(r)

            writer = FileDB(str(db_path))
            writer.start()
            _write_results_sync(writer, results, "exiftool")
            writer.close()

            db = FileDB(db_path)
            db.start()
            try:
                ok_count = db.read_conn.execute("SELECT count(*) FROM collection_status WHERE collector='exiftool' AND status='ok'").fetchone()[0]
                assert ok_count == 5

                pending_after = read_pending_sources(db.read_conn, "exiftool", 5000)
                assert len(pending_after) == 0

                for p in paths:
                    norm = normalize_path(str(p))
                    row = db.read_conn.execute("SELECT source FROM sources WHERE source=?", (norm,)).fetchone()
                    assert row is not None
            finally:
                db.close()

    def test_reset_stale_dispatched(self, tmp_path):
        img_dir = tmp_path / "stale"
        img_dir.mkdir()
        img = img_dir / "orphan.jpg"
        _create_test_image(img, 50, 50)

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=1)
            assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 1)

            pending = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            paths = [r[0] for r in pending]
            h.db.mark_dispatched(paths, "exiftool")

            dispatched = h.db.read_conn.execute("SELECT count(*) FROM collection_status WHERE status='dispatched'").fetchone()[0]
            assert dispatched == 1

            h.db.reset_stale(["exiftool"])

            restored = read_pending_sources(h.db.read_conn, "exiftool", 5000)
            assert len(restored) == 1


class TestWriterCollectorField:
    def test_collector_name_from_payload(self, tmp_path):
        db_path = tmp_path / "test.db"
        db = FileDB(db_path)
        db.start()
        db.initialize_database()

        db.conn.execute("INSERT INTO hash_index (file_hash) VALUES ('h1')")
        db.conn.execute("INSERT INTO sources (source, file_hash, size, modified) VALUES ('src1', 'h1', 100, 1.0)")
        db.conn.execute("INSERT INTO files (path, source, aspect_ratio) VALUES ('src1', 'src1', 1.0)")
        db.conn.commit()
        db.close()

        writer = FileDB(str(db_path))
        writer.start()

        results = [
            {
                "source": "src1",
                "path": "src1",
                "name": "result.png",
                "aspect": 1.5,
                "file_hash": "h1",
                "meta_info": {"width": "100"},
                "tags": {},
                "status": True,
            }
        ]
        _write_results_sync(writer, results, "custom_plugin")
        writer.close()

        db2 = FileDB(db_path)
        db2.start()
        cs = db2.read_conn.execute("SELECT collector, status FROM collection_status WHERE source='src1'").fetchone()
        assert cs[0] == "custom_plugin"
        assert cs[1] == "ok"
        db2.close()
