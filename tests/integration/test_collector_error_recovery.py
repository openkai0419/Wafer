import os

from PIL import Image

from wafer.core.common.paths import normalize_path
from wafer.core.db.file_db import read_pending_sources
from wafer.plugin.collector.handler import collector_resolver
from wafer.plugin.collector.base import BaseCollectorPlugin
from wafer.app.indexer.receivers.collector_receiver import _parse_batch
from test_support.db_rows import collector_status
from test_support.scan_harness import ScanHarness


def _create_test_image(path, width=200, height=100, fmt="JPEG"):
    Image.new("RGB", (width, height), color=(128, 64, 200)).save(str(path), format=fmt)


def _file_info(path):
    st = os.stat(str(path))
    return st.st_mtime, st.st_size


def _run_collector(db, plugin_cls, collector_name):
    pending = read_pending_sources(db.read_conn, collector_name, 5000)
    if not pending:
        return []
    paths = [row[0] for row in pending]
    file_info_map = {row[0]: (row[1], row[2]) for row in pending}
    db.mark_dispatched(paths, collector_name)
    plugin = plugin_cls()
    results = []
    for p in paths:
        info = file_info_map.get(p, (0.0, 0))
        r = plugin.process(p, info).to_dict()
        r["collector"] = collector_name
        results.append(r)
    return results


def _write_results(db, results):
    for r in results:
        db.mark_dispatched([r["source"]], r["collector"])
    data = _parse_batch(results)
    db.upsert_results(
        data["image_entries"],
        data["meta_info_entries"],
        data["tag_entries"],
        data["collector_status"],
    )


class _FaultyCollector(BaseCollectorPlugin):
    NAME = "_test_faulty"
    EXTENSIONS = (".jpg", ".jpeg", ".png")
    PRIORITY = 50
    DEFAULT_ENABLED = True

    def process(self, path, file_info):
        raise RuntimeError("Simulated collector failure")


class TestFailedCollectorWrittenToDB:
    def test_fail_status_persisted_in_db(self, tmp_path):
        img_dir = tmp_path / "photos"
        img_dir.mkdir()
        _create_test_image(img_dir / "fail.jpg")
        norm = normalize_path(str(img_dir / "fail.jpg"))

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=1)

            results = [
                {
                    "source": norm,
                    "path": norm,
                    "status": False,
                    "collector": "exiftool",
                }
            ]
            _write_results(h.db, results)

            assert collector_status(h.db.read_conn, norm, "exiftool") == "fail"

    def test_ok_overwrites_previous_fail(self, tmp_path):
        img_dir = tmp_path / "photos"
        img_dir.mkdir()
        _create_test_image(img_dir / "recover.jpg", 400, 200)
        norm = normalize_path(str(img_dir / "recover.jpg"))

        collectors = collector_resolver.summary()
        db_path = tmp_path / "test.db"

        with ScanHarness(db_path, collectors=collectors) as h:
            h.scan_and_wait(img_dir, expected=1)

            fail_results = [{"source": norm, "path": norm, "status": False, "collector": "exiftool"}]
            _write_results(h.db, fail_results)

            assert collector_status(h.db.read_conn, norm, "exiftool") == "fail"

            ok_results = [
                {
                    "source": norm,
                    "path": norm,
                    "status": True,
                    "collector": "exiftool",
                    "aspect": 2.0,
                    "meta_info": {"width": "400"},
                }
            ]
            _write_results(h.db, ok_results)

            assert collector_status(h.db.read_conn, norm, "exiftool") == "ok"
