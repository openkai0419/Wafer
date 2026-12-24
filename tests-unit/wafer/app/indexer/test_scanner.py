import sys
from unittest.mock import MagicMock

import pytest

from wafer.app.indexer.scanner import DirectoryScanner
from wafer.core.common.paths import normalize_path


def _make_scanner(tmp_path, collectors=None):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.close()
    scheduler = MagicMock()
    writer = MagicMock()
    progress = MagicMock()
    scanner = DirectoryScanner(db_path, scheduler, writer, progress, collectors)
    return scanner, scheduler, writer, progress


def test_set_exclusions_sets_both_in_one_call(tmp_path):
    scanner, scheduler, _, _ = _make_scanner(tmp_path)
    scanner.start()
    scanner.set_exclusions(["/a/b"], ["*cache*"])
    assert len(scanner._exclude_paths) == 1
    assert scanner._ignore_patterns == ["*cache*"]
    assert scanner._is_excluded(scanner._exclude_paths[0])
    assert scanner._is_excluded("/x/my_cache_dir/file.png")
    scanner.stop()


def test_dropping_an_exclusion_rescans_the_roots(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    scanner._roots = ["/a"]
    scanner.request_scan = MagicMock()
    scanner.set_exclusions(["/a/b"], ["*cache*"])
    scanner.set_exclusions(["/a/b", "/a/c"], ["*cache*"])
    scanner.request_scan.assert_not_called()
    scanner.set_exclusions(["/a/c"], ["*cache*"])
    scanner.request_scan.assert_called_once_with(["/a"])
    scanner.set_exclusions(["/a/c"], [])
    assert scanner.request_scan.call_count == 2


def test_removing_newly_excluded_files_survives_the_rescan_of_a_dropped_exclusion(tmp_path):
    import sqlite3

    scanner, scheduler, _, _ = _make_scanner(tmp_path)
    with sqlite3.connect(tmp_path / "test.db") as conn:
        conn.execute("INSERT INTO sources (source, hash_id) VALUES (?, 0)", (normalize_path("/a/c/x.png"),))
    scanner.start()
    scanner._roots = ["/a"]
    scanner.set_exclusions(["/a/b"], [])
    scanner.set_exclusions(["/a/c"], [])
    removal = scheduler.submit.call_args.args[0]
    assert removal.name == "delete_sources"
    assert not removal.cancel_token.is_cancelled
    scanner.set_exclusions([], [])
    assert removal.cancel_token.is_cancelled
    scanner.stop()


def test_scan_directory_skips_files_matching_ignore_pattern(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    (scan_dir / "keep.txt").write_text("x")
    (scan_dir / "thumbs.cache").write_text("y")
    scanner.set_exclusions([], ["*cache*"])
    results = dict(scanner._scan_directory(str(scan_dir)))
    assert normalize_path(str(scan_dir / "keep.txt")) in results
    assert normalize_path(str(scan_dir / "thumbs.cache")) not in results


def test_unfinished_copies_are_never_registered(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    (scan_dir / "a.png").write_bytes(b"x")
    (scan_dir / "a.png.wafer-partial").write_bytes(b"y")
    (scan_dir / "b.png (2).WAFER-PARTIAL").write_bytes(b"z")

    results = dict(scanner._scan_directory(str(scan_dir)))

    assert list(results) == [normalize_path(str(scan_dir / "a.png"))]
    assert scanner._is_excluded(normalize_path(str(scan_dir / "a.png.wafer-partial")))


def test_scan_directory_skips_subdirectories_matching_ignore_pattern(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    scan_dir = tmp_path / "data"
    (scan_dir / "my_cache_dir").mkdir(parents=True)
    (scan_dir / "my_cache_dir" / "inside.txt").write_text("y")
    (scan_dir / "keep.txt").write_text("x")
    scanner.set_exclusions([], ["*cache*"])
    results = dict(scanner._scan_directory(str(scan_dir)))
    assert normalize_path(str(scan_dir / "keep.txt")) in results
    assert normalize_path(str(scan_dir / "my_cache_dir" / "inside.txt")) not in results


def test_files_in_scope_matches_a_full_scan(tmp_path):
    from wafer.app.indexer.scanner import files_in_scope

    first = tmp_path / "first"
    second = tmp_path / "second"
    for folder in (first / "keep", first / "skip", first / "my_cache_dir", second):
        folder.mkdir(parents=True)
    for path in (first / "a.png", first / "keep" / "b.png", first / "skip" / "c.png", first / "my_cache_dir" / "d.png", first / "e.cache", second / "f.png"):
        path.write_text("x")
    exclude_paths = [str(first / "skip")]
    patterns = ["*cache*"]
    scanner, *_ = _make_scanner(tmp_path)
    scanner.set_exclusions(exclude_paths, patterns)
    scanned = {path for root in (first, second) for path, _ in scanner._scan_directory(str(root))}

    found = files_in_scope([str(first), str(second), str(first / "keep")], exclude_paths, patterns)

    assert found == scanned
    assert found == {normalize_path(str(p)) for p in (first / "a.png", first / "keep" / "b.png", second / "f.png")}


def test_files_in_scope_never_walks_excluded_folders(tmp_path, monkeypatch):
    import wafer.app.indexer.scanner as scanner_module
    from wafer.app.indexer.scanner import files_in_scope

    (tmp_path / "skip" / "deep").mkdir(parents=True)
    (tmp_path / "skip" / "deep" / "x.png").write_text("x")
    walked = []
    real_scandir = scanner_module.os.scandir

    def recording_scandir(path):
        walked.append(normalize_path(path))
        return real_scandir(path)

    monkeypatch.setattr(scanner_module.os, "scandir", recording_scandir)
    assert files_in_scope([str(tmp_path)], [str(tmp_path / "skip")], []) == set()
    assert walked == [normalize_path(str(tmp_path))]


def test_compare_with_empty_db_treats_every_file_as_new(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    scanner.start()
    assert scanner._compare_with_db({"/a.jpg": (1.0, 1, 1.0)}, None) == ([], [], {"/a.jpg"})
    scanner.stop()


def test_compare_with_db_streams_rows_and_limits_a_partial_scan_to_its_folders(tmp_path):
    scanner, *_ = _scanner_with_sources(tmp_path, ["c:/in/same.jpg", "c:/in/edited.jpg", "c:/in/gone.jpg", "c:/out/kept.jpg"])
    file_info = {"c:/in/same.jpg": (0.0, 1, 0.0), "c:/in/edited.jpg": (5.0, 1, 0.0), "c:/in/new.jpg": (0.0, 1, 0.0)}
    scanner.start()
    try:
        modified, removed, unseen = scanner._compare_with_db(file_info, lambda path: path.startswith("c:/in/"))
    finally:
        scanner.stop()
    assert (modified, removed, unseen) == (["c:/in/edited.jpg"], ["c:/in/gone.jpg"], {"c:/in/new.jpg"})


def test_full_scan_with_files(tmp_path):
    scanner, scheduler, _, progress = _make_scanner(tmp_path)
    scanner.start()
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    (scan_dir / "a.txt").write_text("x")
    (scan_dir / "b.txt").write_text("y")
    scanner._do_full_scan([str(scan_dir)])
    assert scheduler.submit.called
    ops = [c[0][0].name for c in scheduler.submit.call_args_list]
    assert "upsert_sources" in ops
    scanner.stop()


def test_full_scan_empty_dir(tmp_path):
    scanner, scheduler, _, progress = _make_scanner(tmp_path)
    scanner.start()
    scan_dir = tmp_path / "empty"
    scan_dir.mkdir()
    scanner._do_full_scan([str(scan_dir)])
    ops = [c[0][0].name for c in scheduler.submit.call_args_list]
    assert "upsert_sources" not in ops
    scanner.stop()


def test_update_files_skips_directory(tmp_path):
    scanner, scheduler, _, _ = _make_scanner(tmp_path)
    scanner.start()
    scan_dir = tmp_path / "folder_only"
    scan_dir.mkdir()

    scanner._do_update_files([str(scan_dir)])

    ops = [c[0][0].name for c in scheduler.submit.call_args_list]
    assert "upsert_sources" not in ops
    scanner.stop()


def test_update_files_skips_oserror_and_processes_remaining(tmp_path, monkeypatch):
    scanner, scheduler, _, _ = _make_scanner(tmp_path)
    scanner.start()
    blocked = tmp_path / "blocked.txt"
    ok_file = tmp_path / "ok.txt"
    blocked.write_text("blocked")
    ok_file.write_text("ok")
    blocked_norm = normalize_path(str(blocked))
    warning_calls = []
    real_stat = __import__("os").stat

    def fake_stat(path, follow_symlinks=False):
        if path == blocked_norm:
            raise PermissionError("denied")
        return real_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr("wafer.app.indexer.scanner.os.stat", fake_stat)
    monkeypatch.setattr(
        "wafer.app.indexer.scanner.AppLogger.warning",
        lambda message, exc=None: warning_calls.append((message, exc)),
    )

    scanner._do_update_files([str(blocked), str(ok_file)])

    ops = [c[0][0].name for c in scheduler.submit.call_args_list]
    assert "upsert_sources" in ops
    assert len(warning_calls) == 1
    assert blocked_norm in warning_calls[0][0]
    scanner.stop()


def test_update_files_oserror_only_logs_and_returns(tmp_path, monkeypatch):
    scanner, scheduler, _, _ = _make_scanner(tmp_path)
    scanner.start()
    missing_access = tmp_path / "denied.txt"
    missing_access.write_text("x")
    warning_calls = []

    def failing_stat(path, follow_symlinks=False):
        raise OSError("busy")

    monkeypatch.setattr("wafer.app.indexer.scanner.os.stat", failing_stat)
    monkeypatch.setattr(
        "wafer.app.indexer.scanner.AppLogger.warning",
        lambda message, exc=None: warning_calls.append((message, exc)),
    )

    scanner._do_update_files([str(missing_access)])

    assert not scheduler.submit.called
    assert len(warning_calls) == 1
    scanner.stop()


def _register(tmp_path, monkeypatch, paths, collectors=None, parsers=()):
    from wafer.app.indexer.runtime.task import CancelToken
    from wafer.core.platform.thumbnails import FileThumbnailer

    monkeypatch.setattr(FileThumbnailer, "get_aspect_ratios", staticmethod(lambda paths: {}))
    scanner, scheduler, writer, _ = _make_scanner(tmp_path, collectors)
    scanner.set_parsers(list(parsers))
    token = CancelToken()
    scanner._register_and_submit(paths, {p: (1.0, 1, 1.0) for p in paths}, token, MagicMock())
    tasks = [c.args[0] for c in scheduler.submit.call_args_list]
    for task in tasks:
        task.run()
    return tasks, token, [c.kwargs["pending"] for c in writer.upsert_sources.call_args_list]


def test_registration_writes_the_pending_rows_of_collectors_in_the_same_task(tmp_path, monkeypatch):
    paths = ["/a.jpg", "/b.png", "/c.txt", "/d.JPG"]
    tasks, token, pending = _register(tmp_path, monkeypatch, paths, collectors=[("exif", [".jpg", ".png"]), ("any", [])])

    assert [(t.name, t.cancel_token) for t in tasks] == [("upsert_sources", token)]
    assert pending == [{"exif": ["/a.jpg", "/b.png", "/d.JPG"], "any": paths}]


def test_registration_writes_the_pending_rows_of_source_key_parsers_in_the_same_task(tmp_path, monkeypatch):
    paths = ["/a.jpg", "/b.jpg"]
    _, _, pending = _register(tmp_path, monkeypatch, paths, parsers=[("full_hash", ("file_hash",)), ("nai", ("exif.comment",)), ("empty", ())])

    assert pending == [{"full_hash": paths}]


def test_a_rename_queues_the_collectors_of_a_new_extension_only(tmp_path):
    scanner, *_ = _make_scanner(tmp_path, [("exif", [".png", ".jpg"]), ("text", [".txt"]), ("any", [])])
    scanner.set_parsers([("full_hash", ("file_hash",))])

    pending = scanner.pending_after_rename([("/a.txt", "/a.png"), ("/b.png", "/c.png"), ("/d.PNG", "/d.jpg"), ("/e.png", "/e.TXT")])

    assert pending == {"exif": ["/a.png", "/d.jpg"], "text": ["/e.TXT"], "any": ["/a.png", "/d.jpg", "/e.TXT"]}


def test_a_rename_that_keeps_every_extension_queues_nothing(tmp_path):
    scanner, *_ = _make_scanner(tmp_path, [("exif", [".png"]), ("any", [])])

    assert scanner.pending_after_rename([("/a.png", "/b.PNG"), ("/x/c.txt", "/y/c.txt")]) == {}


def test_registration_without_collectors_or_parsers_adds_no_pending_rows(tmp_path, monkeypatch):
    tasks, _, pending = _register(tmp_path, monkeypatch, ["/a.jpg"], collectors=[("exif", [".png"])])

    assert [t.name for t in tasks] == ["upsert_sources"]
    assert pending == [{}]


def test_backfill_tasks_not_cancellable(tmp_path):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([("/a.jpg", "h1", 100, 1.0, None, None)], [])
    db.close()
    scheduler = MagicMock()
    writer = MagicMock()
    progress = MagicMock()
    scanner = DirectoryScanner(db_path, scheduler, writer, progress, [("image", [".jpg"])])
    scanner.start()
    scanner._do_backfill()
    assert scheduler.submit.called
    for call in scheduler.submit.call_args_list:
        task = call[0][0]
        assert task.cancel_token is None
    scanner.stop()


@pytest.mark.parametrize(("partial", "cancelled"), [(True, False), (False, True)], ids=["folder scan keeps it", "full scan replaces it"])
def test_a_scan_request_and_the_writes_of_a_running_full_scan(tmp_path, partial, cancelled):
    scanner, scheduler, _, _ = _make_scanner(tmp_path)
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    (scan_dir / "a.png").write_bytes(b"x")
    scanner.start()
    scanner._do_full_scan([str(scan_dir)])
    writes = [c.args[0] for c in scheduler.submit.call_args_list]
    assert writes

    scanner.request_scan([str(scan_dir)], partial=partial)

    assert [t.cancel_token.is_cancelled for t in writes] == [cancelled] * len(writes)
    scanner.stop()


def test_loop_survives_exception(tmp_path):
    import time

    scanner, scheduler, _, progress = _make_scanner(tmp_path)
    scanner.start()

    original_full_scan = scanner._do_full_scan
    call_count = 0

    def failing_scan(data, partial=False):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("simulated scan error")
        original_full_scan(data, partial)

    scanner._do_full_scan = failing_scan
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    (scan_dir / "a.txt").write_text("x")

    def wait_for_calls(n):
        deadline = time.monotonic() + 5.0
        while call_count < n and time.monotonic() < deadline:
            time.sleep(0.01)

    scanner.request_scan([str(scan_dir)])
    wait_for_calls(1)
    scanner.request_scan([str(scan_dir)])
    wait_for_calls(2)

    assert scanner._thread.is_alive()
    assert call_count >= 2
    scanner.stop()


def test_backfill_parsers_inserts_pending(tmp_path):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([("/a.jpg", "h1", 100, 1.0, None, None)], [("/a.jpg", "/a.jpg", None, 1.0, None)], [("/a.jpg", "exif.comment", "{}", None)])

    scheduler = MagicMock()
    writer = MagicMock()
    writer.find_sources_with_trigger_keys = db.find_sources_with_trigger_keys
    progress = MagicMock()
    scanner = DirectoryScanner(db_path, scheduler, writer, progress, [])
    scanner.set_parsers([("nai", ("exif.comment",))])
    scanner.start()
    scanner._do_backfill()
    found_pending = False
    for call in scheduler.submit.call_args_list:
        task = call[0][0]
        if task.name == "insert_pending":
            found_pending = True
    assert found_pending
    scanner.stop()
    db.close()


def test_backfill_parsers_skips_existing_status(tmp_path):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([("/a.jpg", "h1", 100, 1.0, None, None)], [("/a.jpg", "/a.jpg", None, 1.0, None)], [("/a.jpg", "exif.comment", "{}", None)])
    db.upsert_results([], [], [], [("/a.jpg", "nai", "ok", 1.0)])

    scheduler = MagicMock()
    writer = MagicMock()
    writer.find_sources_with_trigger_keys = db.find_sources_with_trigger_keys
    progress = MagicMock()
    scanner = DirectoryScanner(db_path, scheduler, writer, progress, [])
    scanner.set_parsers([("nai", ("exif.comment",))])
    scanner.start()
    scanner._do_backfill()
    found_pending = False
    for call in scheduler.submit.call_args_list:
        task = call[0][0]
        if task.name == "insert_pending":
            found_pending = True
    assert not found_pending
    scanner.stop()
    db.close()


def test_backfill_parsers_empty_trigger_keys(tmp_path):
    scanner, scheduler, *_ = _make_scanner(tmp_path)
    scanner.start()
    scanner._do_backfill()
    assert not scheduler.submit.called
    scanner.set_parsers([("empty", ())])
    scanner._do_backfill()
    assert not scheduler.submit.called
    scanner.stop()


def test_backfill_parsers_covers_source_key_parsers(tmp_path):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([("/a.jpg", "h1", 100, 1.0, None, None)], [("/a.jpg", "/a.jpg", None, 1.0, None)])

    scheduler = MagicMock()
    writer = MagicMock()
    writer.find_sources_with_trigger_keys = db.find_sources_with_trigger_keys
    scanner = DirectoryScanner(db_path, scheduler, writer, MagicMock(), [])
    scanner.set_parsers([("full_hash", ("file_hash",))])
    scanner.start()
    scanner._do_backfill()
    pending = [c[0][0] for c in scheduler.submit.call_args_list if c[0][0].name == "insert_pending"]
    assert pending
    pending[0].run()
    writer.insert_pending.assert_called_once_with(["/a.jpg"], ["full_hash"])
    scanner.stop()
    db.close()


def test_full_scan_reports_changed_and_removed_files_but_not_new_ones(tmp_path, monkeypatch):
    from wafer.app.indexer import scanner as scanner_module

    scanner, _, _, progress = _make_scanner(tmp_path)
    scanner.start()
    scan_dir = tmp_path / "data"
    scan_dir.mkdir()
    for name in ("same.txt", "edited.txt", "new.txt"):
        (scan_dir / name).write_text(name)
    same, edited, new = (normalize_path(str(scan_dir / n)) for n in ("same.txt", "edited.txt", "new.txt"))
    gone = normalize_path(str(scan_dir / "gone.txt"))
    current = {p: info[:2] for p, info in scanner._scan_directory(str(scan_dir))}
    monkeypatch.setattr(scanner_module, "iter_source_stats", lambda conn: iter([(same, *current[same]), (edited, 0.0, 1), (gone, 0.0, 1)]))

    scanner._do_full_scan([str(scan_dir)])

    progress.send_files_changed.assert_called_once_with(modified=[edited], removed=[gone])
    assert new not in progress.send_files_changed.call_args.kwargs["modified"]
    scanner.stop()


def _scanner_with_sources(tmp_path, sources, collectors=None):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([(s, f"h{i}", 1, 0.0, None, None) for i, s in enumerate(sources)], [(s, s, None, 1.0, None) for s in sources])
    db.close()
    progress = MagicMock()
    scanner = DirectoryScanner(db_path, MagicMock(), MagicMock(), progress, collectors)
    scanner.start()
    return scanner, progress


def _removed(progress):
    return set(progress.send_files_changed.call_args.kwargs["removed"])


def test_partial_scan_removes_only_missing_files_under_scanned_roots(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    (a / "sub").mkdir(parents=True)
    b.mkdir()
    kept = normalize_path(str(a / "sub" / "a.png"))
    (a / "sub" / "a.png").write_text("x")
    gone = normalize_path(str(a / "sub" / "gone.png"))
    sibling = normalize_path(str(a / "x.png"))
    other_root = normalize_path(str(b / "b.png"))
    scanner, progress = _scanner_with_sources(tmp_path, [kept, gone, sibling, other_root])

    scanner._do_full_scan([str(a / "sub")], partial=True)

    assert _removed(progress) == {gone}
    scanner.stop()


def test_full_scan_still_removes_sources_outside_registered_roots(tmp_path):
    a = tmp_path / "A"
    a.mkdir()
    outside = normalize_path(str(tmp_path / "unregistered" / "c.png"))
    scanner, progress = _scanner_with_sources(tmp_path, [outside])

    scanner._do_full_scan([str(a)])

    assert _removed(progress) == {outside}
    scanner.stop()


def test_full_scan_keeps_sources_under_unreadable_roots(tmp_path, monkeypatch):
    a = tmp_path / "A"
    a.mkdir()
    gone = normalize_path(str(a / "gone.png"))
    offline = normalize_path(str(tmp_path / "offline" / "b.png"))
    scanner, progress = _scanner_with_sources(tmp_path, [gone, offline])
    warnings = []
    monkeypatch.setattr("wafer.app.indexer.scanner.AppLogger.warning", lambda message, exc=None: warnings.append(message))

    scanner._do_full_scan([str(a), str(tmp_path / "offline")])

    assert _removed(progress) == {gone}
    assert any("offline" in w for w in warnings)
    scanner.stop()


def test_full_scan_keeps_sources_under_unreadable_subfolder(tmp_path, monkeypatch):
    import os

    a = tmp_path / "A"
    (a / "locked").mkdir(parents=True)
    locked_file = normalize_path(str(a / "locked" / "c.png"))
    scanner, progress = _scanner_with_sources(tmp_path, [locked_file])
    real_scandir = os.scandir

    def fake_scandir(path):
        if normalize_path(path) == normalize_path(str(a / "locked")):
            raise PermissionError("denied")
        return real_scandir(path)

    monkeypatch.setattr("wafer.app.indexer.scanner.os.scandir", fake_scandir)

    scanner._do_full_scan([str(a)])

    assert _removed(progress) == set()
    scanner.stop()


windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows junctions")


def _junction(link, target):
    import _winapi

    _winapi.CreateJunction(str(target), str(link))


def _write(*paths):
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")


def _capture_registered(scanner):
    registered = []
    scanner._register_and_submit = lambda paths, _info, _token, _ticket: registered.extend(paths)
    return registered


@windows_only
def test_scan_directory_does_not_follow_a_junction_loop(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    root = tmp_path / "data"
    _write(root / "f.png")
    _junction(root / "loop", root)
    _junction(root / "up", tmp_path)

    results = dict(scanner._scan_directory(str(root)))

    assert list(results) == [normalize_path(str(root / "f.png"))]


@windows_only
def test_scan_directory_follows_a_junction_to_a_folder_outside_the_roots(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    root, outside = tmp_path / "Library", tmp_path / "OtherDrive" / "pics"
    _write(root / "own.png", outside / "a.png", outside / "sub" / "b.png")
    _junction(root / "linked", outside)

    results = dict(scanner._scan_directory(str(root)))

    assert sorted(results) == sorted(normalize_path(str(root / p)) for p in ("own.png", "linked/a.png", "linked/sub/b.png"))


@windows_only
def test_scan_directory_stops_junctions_that_point_at_each_other(tmp_path):
    scanner, *_ = _make_scanner(tmp_path)
    root, x, z = tmp_path / "root", tmp_path / "x", tmp_path / "z"
    _write(x / "a.png", z / "b.png")
    root.mkdir()
    _junction(root / "j", x)
    _junction(x / "to_z", z)
    _junction(z / "to_x", x)

    results = dict(scanner._scan_directory(str(root)))

    assert sorted(results) == sorted(normalize_path(str(root / p)) for p in ("j/a.png", "j/to_z/b.png"))


@windows_only
def test_full_scan_skips_a_junction_into_another_root(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first / "a.png", second / "inner" / "b.png")
    _junction(first / "to_second", second / "inner")
    scanner, _ = _scanner_with_sources(tmp_path, [])
    registered = _capture_registered(scanner)

    scanner._do_full_scan([str(first), str(second)])

    assert set(registered) == {normalize_path(str(first / "a.png")), normalize_path(str(second / "inner" / "b.png"))}
    scanner.stop()


@windows_only
def test_full_scan_keeps_sources_under_a_followed_junction(tmp_path):
    root, outside = tmp_path / "Library", tmp_path / "OtherDrive" / "pics"
    _write(root / "own.png", outside / "a.png")
    _junction(root / "linked", outside)
    via_junction = normalize_path(str(root / "linked" / "a.png"))
    scanner, progress = _scanner_with_sources(tmp_path, [via_junction, normalize_path(str(root / "own.png"))])

    scanner._do_full_scan([str(root)])

    assert _removed(progress) == set()
    scanner.stop()


@windows_only
def test_partial_scan_skips_a_junction_into_a_root_it_was_not_asked_to_scan(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first / "sub" / "a.png", second / "b.png")
    _junction(first / "sub" / "to_second", second)
    scanner, _ = _scanner_with_sources(tmp_path, [])
    scanner._do_full_scan([str(first), str(second)])
    registered = _capture_registered(scanner)

    scanner._do_full_scan([str(first / "sub")], partial=True)

    assert set(registered) == {normalize_path(str(first / "sub" / "a.png"))}
    scanner.stop()


def test_backfill_selects_only_matching_extensions_in_sql(tmp_path):
    sources = ["/a.jpg", "/b.txt", "/c.JPG", "/d_jpg", "/e.jpgx"]
    scanner, _ = _scanner_with_sources(tmp_path, sources, collectors=[("image", [".jpg"])])

    scanner._do_backfill()

    tasks = [c[0][0] for c in scanner._scheduler.submit.call_args_list if c[0][0].name == "insert_pending"]
    tasks[0].run()
    scanner._writer.insert_pending.assert_called_once_with(["/a.jpg", "/c.JPG"], ["image"])
    scanner.stop()


def test_backfill_skips_sources_the_collector_already_has_a_status_for(tmp_path):
    from wafer.core.db.file_db import FileDB

    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([(s, f"h{i}", 1, 0.0, None, None) for i, s in enumerate(["/a.jpg", "/b.jpg", "/c.jpg"])], [])
    db.upsert_results([], [], [], [("/a.jpg", "image", "ok", 1.0), ("/b.jpg", "other", "ok", 1.0)])
    db.close()
    scheduler = MagicMock()
    writer = MagicMock()
    scanner = DirectoryScanner(db_path, scheduler, writer, MagicMock(), [("image", []), ("unseen", [])])
    scanner.start()

    scanner._do_backfill()

    for call in scheduler.submit.call_args_list:
        call[0][0].run()
    assert [(sorted(sources), names) for sources, names in (c.args for c in writer.insert_pending.call_args_list)] == [
        (["/b.jpg", "/c.jpg"], ["image"]),
        (["/a.jpg", "/b.jpg", "/c.jpg"], ["unseen"]),
    ]
    scanner.stop()


def _real_progress(monkeypatch):
    from wafer.app.indexer.runtime import progress_aggregator
    from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator

    monkeypatch.setattr(progress_aggregator, "FINISH_DELAY", 0.05)
    node = MagicMock()
    return ProgressAggregator("db", node), node


def _progress_values(node):
    return [c.args[1] for c in node.send.call_args_list if c.args[0] == "progress"]


def _wait_until(condition, timeout=5.0):
    import time

    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert condition()


def _finished(node):
    return lambda: any(v["total"] > 0 and v["done"] == v["total"] for v in _progress_values(node))


def _scanner_with_real_progress(tmp_path, monkeypatch):
    from wafer.app.indexer.runtime.scheduler import TaskScheduler

    scanner, _, writer, _ = _make_scanner(tmp_path)
    progress, node = _real_progress(monkeypatch)
    scheduler = TaskScheduler()
    scanner._progress = progress
    scanner._scheduler = scheduler
    return scanner, scheduler, progress, node


def _cancel_on_first_exclusion_check(scanner):
    original = scanner._is_excluded

    def cancelling(path):
        scanner._cancel_current()
        return original(path)

    scanner._is_excluded = cancelling


def test_cancelling_a_walk_closes_its_ticket(tmp_path, monkeypatch):
    scanner, _, progress, node = _scanner_with_real_progress(tmp_path, monkeypatch)
    first, second = tmp_path / "a", tmp_path / "b"
    _write(first / "x.txt", second / "y.txt")
    _cancel_on_first_exclusion_check(scanner)

    scanner._do_full_scan([str(first), str(second)])

    _wait_until(_finished(node))
    _wait_until(lambda: progress.total == 0)


def test_cancelling_after_the_diff_finishes_without_a_reset(tmp_path, monkeypatch):
    scanner, scheduler, progress, node = _scanner_with_real_progress(tmp_path, monkeypatch)
    root = tmp_path / "data"
    _write(root / "a.txt", root / "b.txt")

    scanner._do_full_scan([str(root)])
    scanner._cancel_current()
    scheduler.cancel_all()

    _wait_until(_finished(node))
    _wait_until(lambda: progress.total == 0)


def test_cancelling_a_scan_keeps_other_tickets(tmp_path, monkeypatch):
    scanner, _, progress, node = _scanner_with_real_progress(tmp_path, monkeypatch)
    pending = progress.open("pending:exif", 5)
    first, second = tmp_path / "a", tmp_path / "b"
    _write(first / "x.txt", second / "y.txt")
    _cancel_on_first_exclusion_check(scanner)

    scanner._do_full_scan([str(first), str(second)])

    assert progress.total >= 5
    assert not pending.closed
    assert progress.done < progress.total
    pending.close()


def test_progress_run_does_not_finish_between_the_walk_and_the_diff(tmp_path, monkeypatch):
    scanner, _, progress, node = _scanner_with_real_progress(tmp_path, monkeypatch)
    root = tmp_path / "data"
    _write(root / "a.txt")
    original = scanner._compare_with_db
    seen = {}

    def recording_compare(*args):
        seen["timer"] = progress._timer
        seen["total"] = progress.total
        return original(*args)

    scanner._compare_with_db = recording_compare
    scanner.start()

    scanner._do_full_scan([str(root)])

    assert seen["timer"] is None
    assert seen["total"] > 0
    scanner.stop()


def test_progress_run_does_not_finish_between_registration_and_pending(tmp_path, monkeypatch):
    from wafer.app.indexer.runtime.scheduler import _run_task

    scanner, _, writer, _ = _make_scanner(tmp_path, collectors=[("image", [".txt"])])
    progress, node = _real_progress(monkeypatch)
    submitted = []
    scanner._progress = progress
    scanner._scheduler = MagicMock(submit=submitted.append)
    seen = {}
    scanner.start()

    def upsert_sources(source_entries, file_entries, *, pending):
        seen["timer"] = progress._timer
        seen["pending"] = pending

    scanner._writer = MagicMock(upsert_sources=upsert_sources)
    root = tmp_path / "data"
    _write(root / "a.txt")

    scanner._do_full_scan([str(root)])
    for task in submitted:
        _run_task(task, "test")

    assert seen == {"timer": None, "pending": {"image": [normalize_path(str(root / "a.txt"))]}}
    scanner.stop()


@pytest.mark.parametrize(("max_rows", "interval", "sizes"), [(500, 3600.0, [400, 800]), (5000, 0.0, [400, 400, 400]), (5000, 3600.0, [400, 800])])
def test_registration_batches_writes_by_rows_and_time(tmp_path, monkeypatch, max_rows, interval, sizes):
    from wafer.app.indexer import scanner as scanner_module
    from wafer.app.indexer.runtime.task import CancelToken
    from wafer.core.platform.thumbnails import FileThumbnailer

    monkeypatch.setattr(scanner_module, "REGISTER_MAX_ROWS", max_rows)
    monkeypatch.setattr(scanner_module, "REGISTER_INTERVAL", interval)
    monkeypatch.setattr(FileThumbnailer, "get_aspect_ratios", staticmethod(lambda paths: {}))
    scanner, scheduler, writer, _ = _make_scanner(tmp_path, collectors=[("image", [".jpg"])])
    paths = [f"c:/{i}.jpg" for i in range(1200)]
    ticket = MagicMock()

    scanner._register_and_submit(paths, {p: (1.0, 1, 1.0) for p in paths}, CancelToken(), ticket)

    for task in [c.args[0] for c in scheduler.submit.call_args_list if c.args[0].name == "upsert_sources"]:
        task.run()
    calls = writer.upsert_sources.call_args_list
    assert [len(c.args[0]) for c in calls] == sizes
    assert [c.args[0] for c in ticket.split.call_args_list] == sizes
    assert [e[0] for c in calls for e in c.args[0]] == paths
    assert [c.kwargs["pending"] for c in calls] == [{"image": [e[0] for e in c.args[0]]} for c in calls]


def _sources_without(harness, name):
    return [row[0] for row in harness.db.read_conn.execute("SELECT source FROM sources WHERE id NOT IN (SELECT cs.source_id FROM collection_status AS cs JOIN collectors AS c ON c.id = cs.collector_id WHERE c.name = ?)", (name,))]


def _source_count(harness):
    return harness.db.read_conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]


@pytest.fixture
def harness(tmp_path, monkeypatch):
    from test_support.scan_harness import ScanHarness
    from wafer.core.platform.thumbnails import FileThumbnailer

    monkeypatch.setattr(FileThumbnailer, "get_aspect_ratios", staticmethod(lambda paths: {}))
    with ScanHarness(tmp_path / "test.db", collectors=[("image", [".png"])]) as running:
        running.scanner.set_parsers([("full_hash", ("file_hash",)), ("nai", ("exif.comment",))])
        yield running


def test_a_scan_cancelled_after_its_first_write_leaves_no_source_without_pending_rows(tmp_path, monkeypatch, harness):
    from wafer.app.indexer import scanner as scanner_module

    monkeypatch.setattr(scanner_module, "_CHUNK", 2)
    monkeypatch.setattr(scanner_module, "REGISTER_MAX_ROWS", 1)
    monkeypatch.setattr(scanner_module, "REGISTER_INTERVAL", 3600.0)
    root = tmp_path / "data"
    _write(*(root / f"{i}.png" for i in range(6)))
    scanner = harness.scanner
    submit_upsert = scanner._submit_upsert

    def cancel_after_the_first_write(*args):
        submit_upsert(*args)
        assert harness.wait_for(lambda: _source_count(harness) > 0)
        scanner._submit_upsert = submit_upsert
        scanner._cancel_current()

    scanner._submit_upsert = cancel_after_the_first_write
    harness.scan(root)
    assert harness.wait_for(lambda: scanner._submit_upsert is submit_upsert)
    assert harness.wait_for_idle()

    assert _source_count(harness) == 2
    assert (_sources_without(harness, "image"), _sources_without(harness, "full_hash")) == ([], [])

    harness.scan_and_wait(root, 6)

    assert (_sources_without(harness, "image"), _sources_without(harness, "full_hash")) == ([], [])


def _record_logs(monkeypatch):
    from wafer.core.logs import AppLogger

    logged = []
    for level in ("warning", "info"):
        monkeypatch.setattr(AppLogger, level, staticmethod(lambda message, *args, level=level, **kwargs: logged.append((level, message)) if message.startswith("[Scanner]") else None))
    return logged


def _register_without_pending_rows(harness, sources):
    harness.db.upsert_sources([(s, f"h{i}", 1, 1.0, None, None) for i, s in enumerate(sources)], [(s, s, None, 1.0, None) for s in sources])


def test_periodic_backfill_fills_a_gap_and_reports_it_once(monkeypatch, harness):
    _register_without_pending_rows(harness, ["/a.png", "/b.png", "/c.txt"])
    logged = _record_logs(monkeypatch)

    harness.scanner._do_backfill(warn_if_missing=True)

    assert harness.wait_for(lambda: not _sources_without(harness, "full_hash") and len(_sources_without(harness, "image")) == 1)
    assert [level for level, message in logged if "image" in message] == ["warning"]
    assert [level for level, message in logged if "full_hash 3" in message] == ["info"]
    assert len(logged) == 2


def test_periodic_backfill_fills_a_parser_gap_without_a_warning(monkeypatch, harness):
    _register_without_pending_rows(harness, ["/a.txt"])
    logged = _record_logs(monkeypatch)

    harness.scanner._do_backfill(warn_if_missing=True)

    assert harness.wait_for(lambda: not _sources_without(harness, "full_hash"))
    assert [level for level, _ in logged] == ["info"]


def test_startup_backfill_fills_a_gap_without_a_warning(monkeypatch, harness):
    _register_without_pending_rows(harness, ["/a.png"])
    logged = _record_logs(monkeypatch)

    harness.scanner._do_backfill()

    assert harness.wait_for(lambda: not _sources_without(harness, "image") and not _sources_without(harness, "full_hash"))
    assert len(logged) == 1
    level, message = logged[0]
    assert level == "info" and "image 1" in message and "full_hash 1" in message


def test_periodic_backfill_treats_a_name_that_is_only_an_extension_as_registration_does(monkeypatch, harness):
    _register_without_pending_rows(harness, ["/x/.png", "/x/..png"])
    logged = _record_logs(monkeypatch)

    harness.scanner._do_backfill(warn_if_missing=True)

    assert harness.wait_for(lambda: not _sources_without(harness, "full_hash"))
    assert harness.wait_for_idle()
    assert sorted(_sources_without(harness, "image")) == ["/x/..png", "/x/.png"]
    assert "image" not in harness.scanner._pending_rows(["/x/.png", "/x/..png"])
    assert [level for level, _ in logged] == ["info"]


def test_periodic_backfill_without_a_gap_logs_nothing(tmp_path, monkeypatch, harness):
    root = tmp_path / "data"
    _write(root / "a.png", root / "b.txt")
    harness.scan_and_wait(root, 2)
    logged = _record_logs(monkeypatch)

    harness.scanner._do_backfill(warn_if_missing=True)

    assert harness.wait_for_idle()
    assert logged == []


def _record_infos(monkeypatch):
    from wafer.app.indexer import scanner as scanner_module

    infos = []
    monkeypatch.setattr(scanner_module.AppLogger, "info", staticmethod(lambda message, *args, **kwargs: infos.append(message)))
    return infos


@pytest.mark.parametrize("files", [0, 2])
def test_a_full_scan_logs_one_summary_line_even_without_changes(tmp_path, monkeypatch, files):
    monkeypatch.setattr("wafer.core.platform.thumbnails.FileThumbnailer.get_aspect_ratios", staticmethod(lambda paths: {}))
    scanner, *_ = _make_scanner(tmp_path)
    scanner.start()
    root = tmp_path / "data"
    root.mkdir()
    _write(*(root / f"{i}.png" for i in range(files)))
    infos = _record_infos(monkeypatch)

    scanner._do_full_scan([str(root)])

    assert len(infos) == 1
    assert f"{files} added/modified, 0 removed" in infos[0]
    scanner.stop()


def test_an_update_logs_one_line_with_new_and_modified_counts(tmp_path, monkeypatch):
    from wafer.core.db.file_db import FileDB

    monkeypatch.setattr("wafer.core.platform.thumbnails.FileThumbnailer.get_aspect_ratios", staticmethod(lambda paths: {}))
    root = tmp_path / "data"
    _write(root / "edited.png", root / "new.png", root / "same.png")
    edited, same = (normalize_path(str(root / n)) for n in ("edited.png", "same.png"))
    unchanged = (root / "same.png").stat()
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources([(edited, "h0", 1, 0.0, None, None), (same, "h1", unchanged.st_size, unchanged.st_mtime, None, None)], [])
    db.close()
    scanner = DirectoryScanner(tmp_path / "test.db", MagicMock(), MagicMock(), MagicMock())
    scanner.start()
    infos = _record_infos(monkeypatch)

    scanner._do_update_files([str(root / n) for n in ("edited.png", "new.png", "same.png")])

    assert len(infos) == 1
    assert "Updated 2 files (new 1, modified 1)" in infos[0]
    scanner.stop()


@windows_only
def test_a_full_scan_counts_skipped_junctions_in_its_summary(tmp_path, monkeypatch):
    first, second = tmp_path / "first", tmp_path / "second"
    _write(first / "a.png", second / "inner" / "b.png")
    _junction(first / "to_second", second / "inner")
    scanner, _ = _scanner_with_sources(tmp_path, [])
    _capture_registered(scanner)
    infos = _record_infos(monkeypatch)

    scanner._do_full_scan([str(first), str(second)])

    assert len(infos) == 1 and "skipped 1 junctions" in infos[0]
    scanner.stop()
