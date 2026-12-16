import os
import shutil
import time
from pathlib import Path

import pytest
from PIL import Image

from wafer.app.indexer.watch import folder_watcher as folder_watcher_module
from wafer.core.common.paths import is_staging_file, normalize_path
from wafer.core.db.query import FileSearchEngine
from wafer.builtins.filters import TextFilter
from wafer.builtins.sorts import NoSort
from wafer.plugin.query.composer import SearchComposer
from wafer.builtins.mark.filter import MarkFilter
from wafer.plugin.collector.handler import collector_resolver
from wafer.core.db.file_db import FileDB
from wafer.app.indexer.scanner import DirectoryScanner
from wafer.app.indexer.runtime.scheduler import TaskScheduler
from wafer.app.indexer.watch.folder_watcher import FolderWatcher
from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
from test_support.db_rows import filter_paths, meta_rows, status_rows
from test_support.scan_harness import scheduler_drained, track_full_scans


@pytest.fixture(autouse=True)
def fast_watch_timing(monkeypatch):
    monkeypatch.setattr(folder_watcher_module, "_BATCH_TIMEOUT", 0.1)
    monkeypatch.setattr(folder_watcher_module, "_MOVE_INFER_WINDOW", 0.3)


class _StubNode:
    def __init__(self):
        self.sent = []

    def send(self, *a, coalesce=False, **kw):
        self.sent.append(("send_coalesced" if coalesce else "send", a, kw))


def _create_test_image(path, width=100, height=80, fmt="JPEG"):
    img = Image.new("RGB", (width, height), color=(255, 0, 0))
    img.save(str(path), format=fmt)


def _wait_for_condition(predicate, timeout=15.0, interval=0.02):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def _source_count(db):
    return db.read_conn.execute("SELECT count(*) FROM sources").fetchone()[0]


def _sources(db):
    rows = db.read_conn.execute("SELECT source FROM sources ORDER BY source").fetchall()
    return [row[0] for row in rows]


def _record_registered(monkeypatch, writer):
    registered = []
    upsert_sources = writer.upsert_sources

    def recording_upsert_sources(source_entries, *args, **kwargs):
        source_entries = list(source_entries)
        registered.extend(entry[0] for entry in source_entries)
        return upsert_sources(source_entries, *args, **kwargs)

    monkeypatch.setattr(writer, "upsert_sources", recording_upsert_sources)
    return registered


def _announced(node, kind):
    return {path for method, args, kw in node.sent if args[0] == "files.changed" for path in args[1][kind]}


def _paste(src, dst):
    from wafer.core.platform.file_operations import FileExecutor, PastePlanItem

    plan = PastePlanItem(index=0, src=src, is_dir=src.is_dir(), action="copy", dst_default=dst)
    return FileExecutor().execute_one(plan, None)


def _build_watcher_stack(tmp_path, collectors=None):
    db_path = tmp_path / "test.db"
    collectors = collector_resolver.summary() if collectors is None else collectors
    node = _StubNode()
    progress = ProgressAggregator("test", node)
    writer = FileDB(db_path)
    writer.start()
    writer.initialize_database()
    scheduler = TaskScheduler()
    scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)
    watcher = FolderWatcher(scheduler, writer, scanner, progress)
    return db_path, writer, scheduler, scanner, watcher


class TestFsWatchToDb:
    def test_new_file_detected_and_indexed(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        _create_test_image(img_dir / "initial.jpg", 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 1)

            _create_test_image(img_dir / "new_file.jpg", 200, 100)
            assert _wait_for_condition(lambda: _source_count(writer) >= 2, timeout=20.0)

            norm = normalize_path(str(img_dir / "new_file.jpg"))
            row = writer.read_conn.execute("SELECT source FROM sources WHERE source=?", (norm,)).fetchone()
            assert row is not None
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_a_pasted_folder_is_indexed_under_the_final_names_only(self, tmp_path, monkeypatch):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        _create_test_image(img_dir / "initial.jpg")
        src = tmp_path / "album"
        (src / "sub").mkdir(parents=True)
        names = [f"p{i}.jpg" for i in range(10)] + [f"sub/q{i}.jpg" for i in range(10)]
        for name in names:
            _create_test_image(src / name, 400, 300)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        registered = _record_registered(monkeypatch, writer)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 1)

            res = _paste(src, img_dir / "album")

            assert res.status == "ok"
            expected = sorted([normalize_path(str(img_dir / "initial.jpg"))] + [normalize_path(str(img_dir / "album" / n)) for n in names])
            assert _wait_for_condition(lambda: _sources(writer) == expected, timeout=20.0), _sources(writer)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))
            assert not [path for path in registered if is_staging_file(path)]
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_a_file_whose_copy_outlasts_a_watcher_batch_is_announced_as_created(self, tmp_path, monkeypatch):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        _create_test_image(img_dir / "initial.jpg")
        src = tmp_path / "slow.jpg"
        _create_test_image(src, 400, 300)
        target = img_dir / "slow.jpg"

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        node = scanner._progress._node
        registered = _record_registered(monkeypatch, writer)
        flushed = set()
        flush = watcher._flush

        def recording_flush(changed, *args, **kwargs):
            flushed.update(normalize_path(path) for path in changed)
            return flush(changed, *args, **kwargs)

        staging_flushed_before_publish = []
        copy2 = shutil.copy2

        def copy2_outlasting_a_batch(copy_src, copy_dst, *args, **kwargs):
            copied = copy2(copy_src, copy_dst, *args, **kwargs)
            staging_flushed_before_publish.append(_wait_for_condition(lambda: normalize_path(str(copy_dst)) in flushed))
            return copied

        monkeypatch.setattr(watcher, "_flush", recording_flush)
        monkeypatch.setattr(shutil, "copy2", copy2_outlasting_a_batch)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 1)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))

            res = _paste(src, target)

            assert res.status == "ok"
            assert staging_flushed_before_publish == [True]
            target_norm = normalize_path(str(target))
            assert _wait_for_condition(lambda: target_norm in _announced(node, "created"), timeout=20.0), node.sent
            assert _wait_for_condition(lambda: _sources(writer) == sorted([normalize_path(str(img_dir / "initial.jpg")), target_norm]), timeout=20.0), _sources(writer)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))
            assert _announced(node, "removed") == set()
            assert not [path for path in registered if is_staging_file(path)]
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_file_deletion_detected(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        keep = img_dir / "keep.jpg"
        remove = img_dir / "remove.jpg"
        _create_test_image(keep, 100, 80)
        _create_test_image(remove, 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 2)

            remove.unlink()
            assert _wait_for_condition(lambda: _source_count(writer) == 1, timeout=20.0)

            engine = FileSearchEngine(str(db_path))
            paths, _, _ = SearchComposer().execute(engine, [], NoSort, True)
            assert len(paths) == 1
            assert paths[0] == normalize_path(str(keep))
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_file_rename_tracked(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        old_path = img_dir / "old_name.jpg"
        new_path = img_dir / "new_name.jpg"
        _create_test_image(old_path, 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 1)

            old_path.rename(new_path)
            old_norm = normalize_path(str(old_path))
            new_norm = normalize_path(str(new_path))

            def rename_reflected():
                row = writer.read_conn.execute("SELECT source FROM sources WHERE source=?", (new_norm,)).fetchone()
                return row is not None

            assert _wait_for_condition(rename_reflected, timeout=20.0)

            engine = FileSearchEngine(str(db_path))
            paths, _, _ = SearchComposer().execute(engine, [(TextFilter, {"keys": ["path"], "keywords": "new_name"}, "OR")], NoSort, True)
            assert len(paths) >= 1
            assert any("new_name" in p for p in paths)
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_a_rename_to_another_extension_keeps_the_mark_and_queues_the_new_collectors(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        old_path = img_dir / "a.txt"
        new_path = img_dir / "a.png"
        _create_test_image(old_path, fmt="PNG")

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path, collectors=[("image", [".png"])])
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            old_norm = normalize_path(str(old_path))
            new_norm = normalize_path(str(new_path))
            assert _wait_for_condition(lambda: _sources(writer) == [old_norm])
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))
            writer.apply_user_kv([old_norm], [("mark.1", "1", None, 1)], [], scope="meta_info")
            updates = []
            scanner.request_update = updates.extend

            old_path.rename(new_path)

            def statuses():
                return [(source, collector, status) for source, collector, status, _ in status_rows(writer.read_conn)]

            assert _wait_for_condition(lambda: statuses() == [(new_norm, "image", "pending")], timeout=20.0), statuses()
            assert _sources(writer) == [new_norm]
            assert [path for path, key, *_ in meta_rows(writer.read_conn) if key == "mark.1"] == [new_norm]
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_file_move_to_subfolder_preserves_meta_mark(self, tmp_path):
        img_dir = tmp_path / "watched"
        sub_dir = img_dir / "sub"
        img_dir.mkdir()
        sub_dir.mkdir()
        old_path = img_dir / "marked.jpg"
        new_path = sub_dir / "marked.jpg"
        _create_test_image(old_path, 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            old_norm = normalize_path(str(old_path))
            new_norm = normalize_path(str(new_path))
            assert _wait_for_condition(lambda: writer.read_conn.execute("SELECT source FROM sources WHERE source=?", (old_norm,)).fetchone() is not None)
            writer.apply_user_kv([old_norm], [("mark.1", "1", None, 1)], [], scope="meta_info")

            shutil.move(str(old_path), str(new_path))
            assert _wait_for_condition(lambda: writer.read_conn.execute("SELECT source FROM sources WHERE source=?", (new_norm,)).fetchone() is not None, timeout=20.0)

            assert meta_rows(writer.read_conn, old_norm) == []
            assert [(value, locked) for _, key, value, _, locked in meta_rows(writer.read_conn, new_norm) if key == "mark.1"] == [("1", 1)]

            engine = FileSearchEngine(str(db_path))
            try:
                overlay = engine.get_kv_keys_by_prefix("*", "mark.")
                assert overlay == {new_norm: ["1"]}
                engine._connect_if_needed()
                assert filter_paths(engine.conn, MarkFilter, {"mark_ids": ["1"], "mode": "OR"}) == {new_norm}
            finally:
                engine.close()
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    @pytest.mark.skipif(os.name != "nt", reason="ReplaceFileW is Windows only")
    def test_safe_save_with_replacefile_keeps_file_and_mark(self, tmp_path):
        import ctypes

        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        target = img_dir / "edited.png"
        temp = img_dir / "edited.tmp"
        _create_test_image(target, 100, 80, fmt="PNG")

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            norm = normalize_path(str(target))
            size_of = lambda: writer.read_conn.execute("SELECT size FROM sources WHERE source=?", (norm,)).fetchone()
            assert _wait_for_condition(lambda: size_of() is not None)
            writer.apply_user_kv([norm], [("mark.1", "1", None, 1)], [], scope="meta_info")

            _create_test_image(temp, 300, 200, fmt="PNG")
            assert ctypes.windll.kernel32.ReplaceFileW(str(target), str(temp), None, 0, None, None)
            new_size = os.path.getsize(target)

            assert _wait_for_condition(lambda: size_of() == (new_size,), timeout=20.0)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))
            assert _sources(writer) == [norm]
            assert [value for _, key, value, _, _ in meta_rows(writer.read_conn, norm) if key == "mark.1"] == ["1"]
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_renumbering_files_keeps_rows_and_marks_with_them(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        for i, width in ((1, 100), (2, 200), (3, 300)):
            _create_test_image(img_dir / f"{i}.png", width, 80, fmt="PNG")

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: len(_sources(writer)) == 3)
            first = normalize_path(str(img_dir / "1.png"))
            writer.apply_user_kv([first], [("mark.1", "1", None, 1)], [], scope="meta_info")

            for i in (3, 2, 1):
                os.rename(img_dir / f"{i}.png", img_dir / f"{i + 1}.png")

            expected = [normalize_path(str(img_dir / f"{i}.png")) for i in (2, 3, 4)]
            assert _wait_for_condition(lambda: _sources(writer) == expected, timeout=20.0)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))
            marked = [path for path, key, *_ in meta_rows(writer.read_conn) if key == "mark.1"]
            assert marked == [expected[0]]
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_directory_rename_inside_watched_root_tracked(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        src_dir = img_dir / "old_dir"
        dst_dir = img_dir / "new_dir"
        (src_dir / "nested").mkdir(parents=True)
        _create_test_image(src_dir / "one.jpg", 100, 80)
        _create_test_image(src_dir / "nested" / "two.jpg", 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 2)

            shutil.move(str(src_dir), str(dst_dir))
            expected = {
                normalize_path(str(dst_dir / "one.jpg")),
                normalize_path(str(dst_dir / "nested" / "two.jpg")),
            }
            assert _wait_for_condition(lambda: set(_sources(writer)) == expected, timeout=20.0)
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_directory_moved_outside_watched_root_removed(self, tmp_path):
        img_dir = tmp_path / "watched"
        outside = tmp_path / "outside"
        img_dir.mkdir()
        outside.mkdir()
        src_dir = img_dir / "dir"
        (src_dir / "nested").mkdir(parents=True)
        _create_test_image(src_dir / "one.jpg", 100, 80)
        _create_test_image(src_dir / "nested" / "two.jpg", 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 2)

            shutil.move(str(src_dir), str(outside / "dir"))
            assert _wait_for_condition(lambda: _source_count(writer) == 0, timeout=20.0)
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_a_watched_folder_that_goes_away_keeps_its_files_and_is_watched_again_when_back(self, tmp_path):
        img_dir = tmp_path / "watched"
        backup = tmp_path / "backup"
        unplugged = tmp_path / "unplugged"
        img_dir.mkdir()
        _create_test_image(img_dir / "one.jpg", 100, 80)
        _create_test_image(img_dir / "two.jpg", 100, 80)
        shutil.copytree(img_dir, backup)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 2)
            before = _sources(writer)
            (emitter,) = watcher._observer.emitters

            img_dir.rename(unplugged)
            shutil.rmtree(unplugged)
            assert _wait_for_condition(lambda: not emitter.is_alive())
            _wait_for_condition(lambda: _source_count(writer) == 0, timeout=2.0)
            assert _sources(writer) == before

            backup.rename(img_dir)
            watcher.refresh_watch()
            assert _wait_for_condition(lambda: watcher._observer is not None and any(e.is_alive() and e is not emitter for e in watcher._observer.emitters))
            _create_test_image(img_dir / "three.jpg", 120, 80)
            expected = sorted([*before, normalize_path(str(img_dir / "three.jpg"))])
            assert _wait_for_condition(lambda: _sources(writer) == expected)
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_directory_moved_into_ignored_folder_removed(self, tmp_path):
        img_dir = tmp_path / "watched"
        ignored = img_dir / "ignored"
        img_dir.mkdir()
        ignored.mkdir()
        src_dir = img_dir / "dir"
        (src_dir / "nested").mkdir(parents=True)
        _create_test_image(src_dir / "one.jpg", 100, 80)
        _create_test_image(src_dir / "nested" / "two.jpg", 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.set_ignore([str(ignored)], [])
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 2)

            shutil.move(str(src_dir), str(ignored / "dir"))
            assert _wait_for_condition(lambda: _source_count(writer) == 0, timeout=20.0)
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_file_modification_triggers_reindex(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        img_path = img_dir / "mutable.jpg"
        _create_test_image(img_path, 100, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 1)

            norm = normalize_path(str(img_path))
            row_before = writer.read_conn.execute("SELECT modified, size FROM sources WHERE source=?", (norm,)).fetchone()
            old_mtime = row_before[0]
            old_size = row_before[1]

            _create_test_image(img_path, 300, 200)
            assert os.path.getsize(img_path) != old_size

            def modification_detected():
                row = writer.read_conn.execute("SELECT modified, size FROM sources WHERE source=?", (norm,)).fetchone()
                if row is None:
                    return False
                return row[0] != old_mtime or row[1] != old_size

            assert _wait_for_condition(modification_detected, timeout=20.0)
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_viewers_are_told_which_files_changed(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        edited, deleted, renamed = img_dir / "edited.png", img_dir / "deleted.png", img_dir / "old.png"
        for path in (edited, deleted, renamed):
            _create_test_image(path, 100, 80, fmt="PNG")

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        node = scanner._progress._node
        scheduler.start()
        scanner.start()

        def changes():
            merged = {"modified": set(), "removed": set()}
            for method, args, _kw in node.sent:
                if method == "send" and args[0] == "files.changed":
                    for kind in merged:
                        merged[kind].update(args[1][kind])
            return merged

        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) == 3)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))

            _create_test_image(edited, 300, 200, fmt="PNG")
            deleted.unlink()
            renamed.rename(img_dir / "new.png")

            expected = {
                "modified": {normalize_path(str(edited)), normalize_path(str(img_dir / "new.png"))},
                "removed": {normalize_path(str(deleted)), normalize_path(str(renamed))},
            }
            assert _wait_for_condition(lambda: all(expected[k] <= changes()[k] for k in expected), timeout=20.0), changes()
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_viewers_and_the_tray_are_told_which_folders_and_new_files_changed(self, tmp_path):
        img_dir = tmp_path / "watched"
        for folder in ("old", "a/moving", "b"):
            (img_dir / folder).mkdir(parents=True)
        _create_test_image(img_dir / "keep.png", 100, 80, fmt="PNG")

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        node = scanner._progress._node
        scheduler.start()
        scanner.start()

        def folders():
            return {path for method, args, kw in node.sent if args[0] == "folderchanged" and isinstance(args[1], dict) for path in args[1]["paths"]}

        def created(role):
            return {path for method, args, kw in node.sent if args[0] == "files.changed" and kw["dst"] == role for path in args[1]["created"]}

        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) == 1)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))

            (img_dir / "new").mkdir()
            shutil.rmtree(img_dir / "old")
            (img_dir / "a" / "moving").rename(img_dir / "b" / "moving")
            _create_test_image(img_dir / "fresh.png", 100, 80, fmt="PNG")

            expected = {normalize_path(str(img_dir / name)) for name in ("new", "old", "a/moving", "b/moving")}
            fresh = normalize_path(str(img_dir / "fresh.png"))
            assert _wait_for_condition(lambda: expected <= folders() and all(fresh in created(role) for role in ("viewer", "tray")), timeout=20.0), node.sent
            assert all(method == "send" for method, args, _kw in node.sent if args[0] == "folderchanged")
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()

    def test_rescan_recovers_full_state(self, tmp_path):
        img_dir = tmp_path / "watched"
        img_dir.mkdir()
        for i in range(3):
            _create_test_image(img_dir / f"img_{i}.jpg", 100 + i, 80)

        db_path, writer, scheduler, scanner, watcher = _build_watcher_stack(tmp_path)
        full_scans = track_full_scans(scanner)
        scheduler.start()
        scanner.start()
        try:
            watcher.start([str(img_dir)])
            assert _wait_for_condition(lambda: _source_count(writer) >= 3 and len(full_scans) >= 1)

            watcher.rescan_all()
            assert _wait_for_condition(lambda: len(full_scans) >= 2)
            assert _wait_for_condition(lambda: scheduler_drained(scheduler))

            count = _source_count(writer)
            assert count == 3
        finally:
            watcher.stop()
            scanner.stop()
            scheduler.stop()
            writer.close()
