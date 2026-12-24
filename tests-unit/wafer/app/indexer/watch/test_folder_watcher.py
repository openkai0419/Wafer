import queue
import time
from unittest.mock import MagicMock, patch

import pytest


class _Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))


class _FakeFsEvent:
    def __init__(self, src_path, is_directory):
        self.src_path = src_path
        self.is_directory = is_directory


def test_deleted_event_marks_folder_dirty_even_when_not_directory():
    from wafer.app.indexer.watch.folder_watcher import _FileEventHandler

    inbox = queue.Queue()
    handler = _FileEventHandler(inbox)

    handler.on_deleted(_FakeFsEvent("C:/watched/child", False))

    assert inbox.get_nowait() == ("folder", "C:/watched/child")
    assert inbox.get_nowait() == ("deleted", "C:/watched/child")
    assert inbox.empty()


def test_deleted_folder_under_dotted_parent_marks_folder_dirty():
    from wafer.app.indexer.watch.folder_watcher import _FileEventHandler

    inbox = queue.Queue()
    handler = _FileEventHandler(inbox)

    handler.on_deleted(_FakeFsEvent("D:/Photos/2024.01/child", False))
    handler.on_deleted(_FakeFsEvent("D:/Photos/2024.01/a.png", False))

    assert inbox.get_nowait() == ("folder", "D:/Photos/2024.01/child")
    assert inbox.get_nowait() == ("deleted", "D:/Photos/2024.01/child")
    assert inbox.get_nowait() == ("deleted", "D:/Photos/2024.01/a.png")
    assert inbox.empty()


def _make_watcher():
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher
    from wafer.app.indexer.watch.path_scope import normalize_prefixes

    scheduler = MagicMock()
    writer = MagicMock()
    writer.rename_paths.return_value = []
    scanner = MagicMock()
    progress = MagicMock()
    wf = FolderWatcher(scheduler, writer, scanner, progress)
    wf.stop()
    wf._folders = normalize_prefixes(["."])
    return wf, scheduler, writer, scanner, progress


def _set_scope(wf, roots, ignores=()):
    from wafer.app.indexer.watch.path_scope import normalize_prefixes

    wf._folders = normalize_prefixes([str(p) for p in roots])
    wf._ignore_paths = normalize_prefixes([str(p) for p in ignores])


def _collect_exec_calls(scheduler, scanner):
    rename_names = []
    delete_names = []
    update_paths = []
    for c in scheduler.submit.call_args_list:
        task = c[0][0]
        if task.name == "rename_paths":
            rename_names.append(task.name)
        elif task.name == "delete_sources":
            delete_names.append(task.name)
    for c in scanner.request_update.call_args_list:
        update_paths.append(sorted(c[0][0]))
    return rename_names, update_paths, delete_names


def _expire_pending_deletes(wf):
    from wafer.app.indexer.watch.folder_watcher import _MOVE_INFER_WINDOW

    if not wf._pending_deletes:
        return
    expired = time.monotonic() - _MOVE_INFER_WINDOW - 0.1
    for norm, (path, _) in list(wf._pending_deletes.items()):
        wf._pending_deletes[norm] = (path, expired)
    wf._flush(set(), set(), {}, created=set())


def test_flush_basic_rename():
    wf, scheduler, writer, scanner, _ = _make_watcher()
    wf._flush(set(), set(), {"A": "B"})
    assert scheduler.submit.called
    task = scheduler.submit.call_args[0][0]
    assert task.name == "rename_paths"


def test_flush_recreated_source_updates_in_place_instead_of_renaming(tmp_path):
    src = tmp_path / "a.png"
    dst = tmp_path / "a.png.bak"
    src.write_bytes(b"new")
    dst.write_bytes(b"old")
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [tmp_path])

    wf._flush({str(src)}, set(), {str(src): str(dst)})

    rename_names, update_paths, _ = _collect_exec_calls(scheduler, scanner)
    assert rename_names == []
    assert update_paths == [sorted([str(src), str(dst)])]


def test_flush_stale_change_on_moved_source_still_renames(tmp_path):
    src = tmp_path / "a.png"
    dst = tmp_path / "b.png"
    dst.write_bytes(b"moved")
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [tmp_path])

    wf._flush({str(src)}, set(), {str(src): str(dst)})

    rename_names, update_paths, _ = _collect_exec_calls(scheduler, scanner)
    assert rename_names == ["rename_paths"]
    assert update_paths == []


def _renamed_pairs(scheduler, writer):
    for c in scheduler.submit.call_args_list:
        task = c[0][0]
        if task.name == "rename_paths":
            task.run()
    return [pair for c in writer.rename_paths.call_args_list for pair in c[0][0]]


def test_flush_renumbering_renames_every_file(tmp_path):
    from wafer.core.common.paths import normalize_path

    for i in (2, 3, 4):
        (tmp_path / f"{i}.png").write_bytes(b"x")
    p = {i: str(tmp_path / f"{i}.png") for i in (1, 2, 3, 4)}
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [tmp_path])

    wf._flush({p[2], p[3], p[4]}, set(), {p[3]: p[4], p[2]: p[3], p[1]: p[2]})

    assert _renamed_pairs(scheduler, writer) == [(normalize_path(p[i]), normalize_path(p[i + 1])) for i in (3, 2, 1)]


def test_flush_swap_through_a_temp_name_renames_every_file(tmp_path):
    from wafer.core.common.paths import normalize_path

    a, b, t = str(tmp_path / "a.png"), str(tmp_path / "b.png"), str(tmp_path / "t.png")
    (tmp_path / "a.png").write_bytes(b"b")
    (tmp_path / "b.png").write_bytes(b"a")
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [tmp_path])

    wf._flush({a, b}, set(), {a: t, b: a, t: b})

    assert _renamed_pairs(scheduler, writer) == [(normalize_path(x), normalize_path(y)) for x, y in ((a, t), (b, a), (t, b))]


def test_flush_replacement_moved_over_a_moved_aside_original_keeps_the_original(tmp_path):
    target = tmp_path / "a.png"
    backup = tmp_path / "a.png~RF1.TMP"
    temp = tmp_path / "a.tmp"
    target.write_bytes(b"saved")
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [tmp_path])

    wf._flush({str(target)}, set(), {str(target): str(backup), str(temp): str(target)})

    rename_names, update_paths, delete_names = _collect_exec_calls(scheduler, scanner)
    assert rename_names == []
    assert update_paths == [[str(target)]]
    assert delete_names == ["delete_sources"]


def test_rename_fallback_scans_destination_when_source_missing():
    wf, scheduler, writer, scanner, _ = _make_watcher()
    writer.rename_paths.return_value = ["B"]
    wf._flush(set(), set(), {"A": "B"})
    task = scheduler.submit.call_args[0][0]
    assert task.name == "rename_paths"
    task.run()
    scanner.request_update.assert_called_once_with(["B"])


def test_rename_no_fallback_when_source_present():
    wf, scheduler, writer, scanner, _ = _make_watcher()
    writer.rename_paths.return_value = []
    wf._flush(set(), set(), {"A": "B"})
    task = scheduler.submit.call_args[0][0]
    task.run()
    assert not scanner.request_update.called


def test_flush_rename_then_delete(tmp_path):
    wf, scheduler, writer, scanner, _ = _make_watcher()
    wf._flush(set(), {"B"}, {"A": "B"})
    rename_names, _, delete_names = _collect_exec_calls(scheduler, scanner)
    assert len(rename_names) == 1


def test_flush_only_changed():
    wf, scheduler, writer, scanner, _ = _make_watcher()
    wf._flush({"A", "B"}, set(), {})
    assert scanner.request_update.called
    assert not scheduler.submit.called


def test_flush_only_deleted():
    wf, scheduler, writer, scanner, _ = _make_watcher()
    wf._flush(set(), {"/nonexistent/file.png"}, {})
    assert scheduler.submit.called
    task = scheduler.submit.call_args[0][0]
    assert task.name == "delete_sources"
    task.run()
    writer.delete_source_trees.assert_called_once()


def _deleted_trees(scheduler, writer):
    for call in scheduler.submit.call_args_list:
        call.args[0].run()
    return sorted(path for call in writer.delete_source_trees.call_args_list for path in call.args[0])


def test_files_of_an_unreachable_watched_folder_are_kept_while_other_deletes_apply(tmp_path):
    from wafer.core.common.paths import normalize_path

    reachable, lost = tmp_path / "reachable", tmp_path / "lost"
    reachable.mkdir()
    wf, scheduler, writer, *_ = _make_watcher()
    _set_scope(wf, [reachable, lost])

    wf._flush(set(), {str(lost), str(lost / "a.png"), str(reachable / "b.png")}, {})

    assert _deleted_trees(scheduler, writer) == [normalize_path(str(reachable / "b.png"))]


def test_files_of_a_missing_watched_folder_are_kept_when_only_their_deletions_arrive(tmp_path):
    root = tmp_path / "watched"
    wf, scheduler, writer, *_ = _make_watcher()
    _set_scope(wf, [root])

    wf._flush(set(), {str(root / "a.png"), str(root / "sub" / "b.png")}, {})

    assert _deleted_trees(scheduler, writer) == []


def test_files_of_a_present_watched_folder_are_removed_when_their_deletions_arrive(tmp_path):
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    root.mkdir()
    wf, scheduler, writer, *_ = _make_watcher()
    _set_scope(wf, [root])

    wf._flush(set(), {str(root / "a.png"), str(root / "sub" / "b.png")}, {})

    assert _deleted_trees(scheduler, writer) == sorted(normalize_path(str(p)) for p in (root / "a.png", root / "sub" / "b.png"))


def test_the_deletion_of_a_watched_folder_itself_keeps_its_files_even_once_it_is_back(tmp_path, monkeypatch):
    from wafer.app.indexer.watch import folder_watcher

    root = tmp_path / "watched"
    wf, scheduler, writer, *_ = _make_watcher()
    _set_scope(wf, [root])
    answers = iter([False])
    monkeypatch.setattr(folder_watcher.os.path, "exists", lambda path: next(answers, True))

    wf._flush(set(), {str(root)}, {})

    assert _deleted_trees(scheduler, writer) == []


def test_losing_a_watched_folder_is_reported_with_its_path(tmp_path, monkeypatch):
    from wafer.app.indexer.watch import folder_watcher
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    wf, *_ = _make_watcher()
    _set_scope(wf, [root])
    warnings = []
    monkeypatch.setattr(folder_watcher.AppLogger, "warning", staticmethod(lambda message, exc=None: warnings.append(message)))

    wf._flush(set(), {str(root), str(root / "a.png")}, {})

    assert len(warnings) == 1
    assert normalize_path(str(root)) in warnings[0]


def test_flush_infers_move_from_delete_create(tmp_path, monkeypatch):
    from wafer.app.indexer.watch import folder_watcher
    from wafer.app.indexer.watch.folder_watcher import _MOVE_INFER_WINDOW
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    root.mkdir()
    old_path = root / "a.jpg"
    new_path = root / "sub" / "a.jpg"
    new_path.parent.mkdir()
    new_path.write_bytes(b"same")
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])
    monkeypatch.setattr(folder_watcher, "infer_moved_sources", lambda db, old, new: [(normalize_path(str(old_path)), normalize_path(str(new_path)))])

    wf._flush({str(new_path)}, {str(old_path)}, {}, created={str(new_path)})

    task = scheduler.submit.call_args[0][0]
    assert task.name == "rename_paths"
    task.run()
    pairs = [(normalize_path(str(old_path)), normalize_path(str(new_path)))]
    scanner.pending_after_rename.assert_called_once_with(pairs)
    writer.rename_paths.assert_called_once_with(pairs, pending=scanner.pending_after_rename.return_value)
    assert not scanner.request_update.called
    assert normalize_path(str(old_path)) not in wf._pending_deletes
    assert _MOVE_INFER_WINDOW > 0
    assert all("created" not in c.kwargs for c in wf._progress.send_files_changed.call_args_list)


def test_flush_reports_new_files_in_scope_as_created(tmp_path):
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    ignored = root / "ignored"
    ignored.mkdir(parents=True)
    new, edited, hidden = root / "new.png", root / "edited.png", ignored / "hidden.png"
    for path in (new, edited, hidden):
        path.write_bytes(b"x")
    wf, scheduler, writer, scanner, progress = _make_watcher()
    _set_scope(wf, [root], ignores=[ignored])

    wf._flush({str(new), str(edited), str(hidden)}, set(), {}, created={str(new), str(hidden)})

    progress.send_files_changed.assert_called_once_with(created=[normalize_path(str(new))])
    assert sorted(scanner.request_update.call_args[0][0]) == sorted([str(new), str(edited), str(hidden)])


def _run_watch_loop(monkeypatch, roots):
    from wafer.app.indexer.watch import folder_watcher as folder_watcher_module
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher

    monkeypatch.setattr(folder_watcher_module, "_BATCH_TIMEOUT", 0.05)
    monkeypatch.setattr(folder_watcher_module, "_FOLDER_NOTICE_INTERVAL", 60.0)
    progress = MagicMock()
    wf = FolderWatcher(MagicMock(), MagicMock(), MagicMock(), progress)
    _set_scope(wf, roots)
    return wf, progress


def _noticed_folders(progress):
    return [list(c.args[0]) for c in progress.send_folders_changed.call_args_list]


def test_folder_events_send_their_paths_and_merge_the_ones_held_back(tmp_path, monkeypatch):
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    wf, progress = _run_watch_loop(monkeypatch, [root])
    try:
        wf._q.put(("folder", str(root / "new")))
        _wait(lambda: len(progress.send_folders_changed.call_args_list) == 1)
        wf._q.put(("folder", str(root / "deleted")))
        wf._q.put(("folder_moved", (str(root / "a" / "moved"), str(root / "b" / "moved"))))
        _wait(lambda: len(progress.send_folders_changed.call_args_list) == 2)
    finally:
        wf.stop()

    first, second = _noticed_folders(progress)
    assert first == [normalize_path(str(root / "new"))]
    assert sorted(second) == sorted(normalize_path(str(path)) for path in (root / "deleted", root / "a" / "moved", root / "b" / "moved"))


def test_folder_events_outside_the_scope_send_nothing(tmp_path, monkeypatch):
    root = tmp_path / "watched"
    wf, progress = _run_watch_loop(monkeypatch, [root])
    try:
        wf._q.put(("folder", str(tmp_path / "elsewhere")))
        wf._q.put(("changed", str(root / "a.png")))
        _wait(lambda: wf._scanner.request_update.called)
    finally:
        wf.stop()

    assert not progress.send_folders_changed.called


def _wait(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_flush_buffers_delete_until_move_window_expires(tmp_path):
    from wafer.app.indexer.watch.folder_watcher import _MOVE_INFER_WINDOW
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    root.mkdir()
    old_path = root / "a.jpg"
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])

    wf._flush(set(), {str(old_path)}, {}, created=set())

    assert not scheduler.submit.called
    assert normalize_path(str(old_path)) in wf._pending_deletes

    wf._pending_deletes[normalize_path(str(old_path))] = (str(old_path), time.monotonic() - _MOVE_INFER_WINDOW - 0.1)
    wf._flush(set(), set(), {}, created=set())

    task = scheduler.submit.call_args[0][0]
    assert task.name == "delete_sources"
    task.run()
    writer.delete_source_trees.assert_called_once()


def test_flush_updates_unmatched_create_while_delete_is_buffered(tmp_path, monkeypatch):
    from wafer.app.indexer.watch import folder_watcher

    root = tmp_path / "watched"
    root.mkdir()
    old_path = root / "a.jpg"
    new_path = root / "b.jpg"
    new_path.write_bytes(b"new")
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])
    monkeypatch.setattr(folder_watcher, "infer_moved_sources", lambda db, old, new: [])

    wf._flush({str(new_path)}, {str(old_path)}, {}, created={str(new_path)})

    assert not scheduler.submit.called
    scanner.request_update.assert_called_once_with([str(new_path)])


def test_flush_move_outside_scope_deletes_source(tmp_path):
    root = tmp_path / "watched"
    root.mkdir()
    outside = tmp_path / "outside"
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])

    wf._flush(set(), set(), {str(root / "a.jpg"): str(outside / "a.jpg")})

    assert scheduler.submit.called
    task = scheduler.submit.call_args[0][0]
    assert task.name == "delete_sources"
    task.run()
    writer.delete_source_trees.assert_called_once()
    assert not scanner.request_update.called


def test_flush_move_into_ignored_deletes_source(tmp_path):
    root = tmp_path / "watched"
    root.mkdir()
    ignored = root / "ignored"
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root], [ignored])

    wf._flush(set(), set(), {str(root / "a.jpg"): str(ignored / "a.jpg")})

    task = scheduler.submit.call_args[0][0]
    assert task.name == "delete_sources"
    task.run()
    writer.delete_source_trees.assert_called_once()


def test_flush_folder_move_into_ignored_deletes_tree(tmp_path):
    root = tmp_path / "watched"
    root.mkdir()
    ignored = root / "ignored"
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root], [ignored])

    wf._flush(set(), set(), {}, {str(root / "dir"): str(ignored / "dir")})

    task = scheduler.submit.call_args[0][0]
    assert task.name == "delete_sources"
    task.run()
    writer.delete_source_trees.assert_called_once()


def test_flush_folder_rename_inside_scope_skips_prefix_delete(tmp_path):
    root = tmp_path / "watched"
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])

    wf._flush(set(), set(), {}, {str(root / "old"): str(root / "new")})

    assert not scheduler.submit.called


def test_flush_empty():
    wf, scheduler, writer, scanner, _ = _make_watcher()
    wf._flush(set(), set(), {})
    assert not scheduler.submit.called
    assert not scanner.request_update.called


def test_set_ignore_sets_both_and_forwards_to_scanner_once(tmp_path):
    root = tmp_path / "watched"
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])
    wf.set_ignore([str(root / "ignored")], ["*cache*"])
    assert wf._is_in_scope(str(root / "photo.jpg"))
    assert not wf._is_in_scope(str(root / "ignored" / "photo.jpg"))
    assert not wf._is_in_scope(str(root / "my_cache_dir" / "photo.jpg"))
    scanner.set_exclusions.assert_called_once_with([str(root / "ignored")], ["*cache*"])


@patch("wafer.app.indexer.watch.folder_watcher.Observer")
def test_start_and_refresh_watch_the_existing_roots_and_rescan_all(mock_observer_cls, tmp_path):
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher

    existing = tmp_path / "watched"
    existing.mkdir()
    scanner = MagicMock()
    wf = FolderWatcher(MagicMock(), MagicMock(), scanner, MagicMock())
    try:
        wf.start([str(existing), str(tmp_path / "missing")])
        _wait(lambda: scanner.request_scan.call_count == 1)
        wf.refresh_watch()
        _wait(lambda: scanner.request_scan.call_count == 2)
    finally:
        wf.stop()

    assert mock_observer_cls.call_count == 2
    assert [c.args[1] for c in mock_observer_cls.return_value.schedule.call_args_list] == [str(existing)] * 2
    first, second = (c.args[0] for c in scanner.request_scan.call_args_list)
    assert first == second and len(first) == 2


@patch("wafer.app.indexer.watch.folder_watcher.Observer")
def test_dropping_an_exclusion_with_a_removed_folder_rescans_only_the_new_folders(_mock_observer_cls, tmp_path):
    from wafer.app.indexer.scanner import DirectoryScanner
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher
    from wafer.core.common.paths import normalize_path

    kept, removed = tmp_path / "kept", tmp_path / "removed"
    scanner = DirectoryScanner(tmp_path / "test.db", MagicMock(), MagicMock(), MagicMock())
    scanner.request_scan = MagicMock()
    wf = FolderWatcher(MagicMock(), MagicMock(), scanner, MagicMock())
    try:
        wf.set_ignore([str(kept / "skip")], [])
        wf.start([str(kept), str(removed)])
        _wait(lambda: scanner.request_scan.call_count == 1)
        scanner._roots = [normalize_path(str(kept)), normalize_path(str(removed))]
        wf.start([str(kept)])
        _wait(lambda: scanner.request_scan.call_count == 2)
        wf.set_ignore([], [])
        _wait(lambda: scanner.request_scan.call_count == 3)
    finally:
        wf.stop()

    assert [c.args[0] for c in scanner.request_scan.call_args_list[1:]] == [[normalize_path(str(kept))]] * 2


def test_an_exclusion_set_before_start_asks_for_no_rescan():
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher

    scanner = MagicMock()
    scanner.set_exclusions.return_value = True
    wf = FolderWatcher(MagicMock(), MagicMock(), scanner, MagicMock())
    wf.stop()
    wf.set_ignore([], [])

    assert "rescan" not in [wf._q.get_nowait()[0] for _ in range(wf._q.qsize())]


def test_request_cleanup_deletes_orphans_in_the_background():
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher

    scheduler, writer = MagicMock(), MagicMock()
    wf = FolderWatcher(scheduler, writer, MagicMock(), MagicMock())
    try:
        wf.request_cleanup()
        _wait(lambda: scheduler.submit.called)
    finally:
        wf.stop()

    scheduler.submit.call_args.args[0].run()
    writer.delete_orphans.assert_called_once_with()


def _record_infos(monkeypatch):
    from wafer.app.indexer.watch import folder_watcher

    infos = []
    monkeypatch.setattr(folder_watcher.AppLogger, "info", staticmethod(infos.append))
    return infos


@pytest.mark.parametrize(("succeeded", "lines"), [(True, 1), (False, 0)])
def test_a_manual_cleanup_logs_one_line_only_when_it_succeeds(monkeypatch, succeeded, lines):
    wf, scheduler, writer, *_ = _make_watcher()
    writer.delete_orphans.return_value = succeeded
    infos = _record_infos(monkeypatch)

    wf._exec("cleanup")
    scheduler.submit.call_args.args[0].run()

    assert len(infos) == lines


@pytest.mark.parametrize(("count", "names_an_example"), [(3, True), (4, False)])
def test_a_rename_line_names_an_example_only_for_a_few_files(monkeypatch, count, names_an_example):
    wf, *_ = _make_watcher()
    infos = _record_infos(monkeypatch)

    wf._exec("rename", [(f"C:/w/{i}.png", f"C:/w/r{i}.png") for i in range(count)])

    assert len(infos) == 1
    assert ("c:/w/r0.png" in infos[0].lower()) is names_an_example


def test_is_in_scope_respects_ignore_pattern(tmp_path):
    root = tmp_path / "watched"
    wf, *_ = _make_watcher()
    _set_scope(wf, [root])
    wf.set_ignore([], ["*cache*"])

    assert wf._is_in_scope(str(root / "photo.jpg"))
    assert not wf._is_in_scope(str(root / "my_cache_dir" / "file.jpg"))


def test_an_unfinished_copy_is_not_announced_and_its_replace_updates_the_target(tmp_path):
    from wafer.core.common.atomic_file import staging_path
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    root.mkdir()
    target = root / "a.png"
    staged = staging_path(target)
    staged.write_bytes(b"new")
    wf, scheduler, writer, scanner, progress = _make_watcher()
    _set_scope(wf, [root])
    writer.rename_paths.return_value = [normalize_path(str(target))]

    assert not wf._is_in_scope(str(staged))
    wf._flush({str(staged)}, set(), {}, created={str(staged)})
    assert all("created" not in c.kwargs for c in progress.send_files_changed.call_args_list)

    staged.replace(target)
    wf._flush(set(), set(), {str(staged): str(target)}, created=set())
    for task in [c[0][0] for c in scheduler.submit.call_args_list]:
        task.run()
    assert scanner.request_update.call_args_list[-1][0][0] == [normalize_path(str(target))]


def test_a_copy_published_after_its_staging_file_was_flushed_is_a_new_file(tmp_path):
    from wafer.app.indexer.watch.folder_watcher import _EventAccumulator
    from wafer.core.common.atomic_file import staging_path
    from wafer.core.common.paths import normalize_path

    root = tmp_path / "watched"
    root.mkdir()
    target = root / "a.png"
    staged = staging_path(target)
    staged.write_bytes(b"new")
    wf, scheduler, writer, scanner, progress = _make_watcher()
    _set_scope(wf, [root])
    acc = _EventAccumulator()

    acc.on_created(str(staged))
    wf._flush(*acc.drain())
    staged.rename(target)
    acc.on_moved(str(staged), str(target))
    changed, deleted, moved, folder_moved, created = acc.drain()
    wf._flush(changed, deleted, moved, folder_moved, created)

    assert (changed, moved, created) == ({str(target)}, {}, {str(target)})
    assert not scheduler.submit.called
    progress.send_files_changed.assert_called_once_with(created=[normalize_path(str(target))])
    assert scanner.request_update.call_args_list[-1][0][0] == [str(target)]


def test_a_cut_that_overwrites_never_renames_through_its_staging_name(tmp_path):
    from wafer.app.indexer.watch.folder_watcher import _EventAccumulator
    from wafer.core.common.atomic_file import staging_path

    root = tmp_path / "watched"
    (root / "from").mkdir(parents=True)
    (root / "to").mkdir()
    src = root / "from" / "a.png"
    dst = root / "to" / "a.png"
    src.write_bytes(b"new")
    dst.write_bytes(b"old")
    staged = staging_path(dst)
    wf, scheduler, writer, scanner, _ = _make_watcher()
    _set_scope(wf, [root])
    acc = _EventAccumulator()

    src.rename(staged)
    acc.on_moved(str(src), str(staged))
    staged.replace(dst)
    acc.on_moved(str(staged), str(dst))
    wf._flush(*acc.drain())
    for task in [c[0][0] for c in scheduler.submit.call_args_list]:
        task.run()

    assert not writer.rename_paths.called
    assert not scanner.pending_after_rename.called
    assert scanner.request_update.call_args_list[-1][0][0] == [str(dst)]


def test_is_in_scope_skips_normalize_when_no_ignore_pattern(monkeypatch):
    import wafer.app.indexer.watch.folder_watcher as folder_watcher_module

    wf, *_ = _make_watcher()
    _set_scope(wf, ["."])
    calls = []
    original = folder_watcher_module.normalize_path

    def _spy(p):
        calls.append(p)
        return original(p)

    monkeypatch.setattr(folder_watcher_module, "normalize_path", _spy)

    wf._is_in_scope("./photo.jpg")

    assert calls == []


class TestExtractStable:
    def test_all_stable(self, tmp_path):
        from wafer.app.indexer.watch.folder_watcher import _extract_stable, _stat_signature, _STABLE_THRESHOLD

        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("x")
        f2.write_text("y")
        sig = _stat_signature(str(f1))
        sig2 = _stat_signature(str(f2))
        old = time.monotonic() - _STABLE_THRESHOLD - 1
        pending = {str(f1): (old, sig), str(f2): (old, sig2)}
        stable = _extract_stable(pending)
        assert stable == {str(f1), str(f2)}
        assert pending == {}

    def test_none_stable(self, tmp_path):
        from wafer.app.indexer.watch.folder_watcher import _extract_stable, _stat_signature

        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("x")
        f2.write_text("y")
        now = time.monotonic()
        sig = _stat_signature(str(f1))
        sig2 = _stat_signature(str(f2))
        pending = {str(f1): (now, sig), str(f2): (now, sig2)}
        stable = _extract_stable(pending)
        assert stable == set()
        assert len(pending) == 2

    def test_partial_stable(self, tmp_path):
        from wafer.app.indexer.watch.folder_watcher import _extract_stable, _stat_signature, _STABLE_THRESHOLD

        f_old = tmp_path / "old.txt"
        f_new = tmp_path / "new.txt"
        f_old.write_text("x")
        f_new.write_text("y")
        now = time.monotonic()
        old_ts = now - _STABLE_THRESHOLD - 1
        pending = {
            str(f_old): (old_ts, _stat_signature(str(f_old))),
            str(f_new): (now, _stat_signature(str(f_new))),
        }
        stable = _extract_stable(pending)
        assert stable == {str(f_old)}
        assert str(f_new) in pending

    def test_file_changed_since_pending_resets_timer(self, tmp_path):
        from wafer.app.indexer.watch.folder_watcher import _extract_stable, _stat_signature, _STABLE_THRESHOLD

        f = tmp_path / "dl.bin"
        f.write_bytes(b"part1")
        old_sig = _stat_signature(str(f))
        old_ts = time.monotonic() - _STABLE_THRESHOLD - 1
        f.write_bytes(b"part1part2")
        pending = {str(f): (old_ts, old_sig)}
        stable = _extract_stable(pending)
        assert stable == set()
        assert str(f) in pending
        _, new_sig = pending[str(f)]
        assert new_sig != old_sig

    def test_deleted_file_stabilizes(self):
        from wafer.app.indexer.watch.folder_watcher import _extract_stable, _STABLE_THRESHOLD

        old_ts = time.monotonic() - _STABLE_THRESHOLD - 1
        pending = {"/nonexistent/file.tmp": (old_ts, (12345, 100))}
        stable = _extract_stable(pending)
        assert stable == {"/nonexistent/file.tmp"}


class TestEventAccumulator:
    def _make_accumulator(self):
        from wafer.app.indexer.watch.folder_watcher import _EventAccumulator

        return _EventAccumulator()

    def _run_and_flush(self, events):
        from wafer.app.indexer.watch.folder_watcher import _EventAccumulator

        acc = _EventAccumulator()
        wf, scheduler, writer, scanner, _ = _make_watcher()
        now = time.monotonic()
        for ev in events:
            kind, data = ev[0], ev[1]
            if kind == "created":
                acc.on_created(data)
            elif kind == "changed":
                acc.on_changed(data, now)
            elif kind == "deleted":
                acc.on_deleted(data)
            elif kind == "moved":
                acc.on_moved(*data)
        wf._flush(*acc.drain())
        _expire_pending_deletes(wf)
        return scheduler, scanner

    def test_changed_then_deleted(self):
        scheduler, scanner = self._run_and_flush(
            [
                ("changed", "a.png"),
                ("deleted", "a.png"),
            ]
        )
        ops = [c[0][0].name for c in scheduler.submit.call_args_list]
        assert "delete_sources" in ops
        assert not scanner.request_update.called

    def test_changed_then_moved(self):
        scheduler, scanner = self._run_and_flush(
            [
                ("changed", "a.png"),
                ("moved", ("a.png", "b.png")),
            ]
        )
        ops = [c[0][0].name for c in scheduler.submit.call_args_list]
        assert "rename_paths" in ops

    def test_first_modified_is_immediate(self):
        scheduler, scanner = self._run_and_flush(
            [
                ("changed", "new.png"),
            ]
        )
        assert scanner.request_update.called

    def test_created_is_immediate(self):
        scheduler, scanner = self._run_and_flush(
            [
                ("created", "new.png"),
            ]
        )
        assert scanner.request_update.called

    def test_modified_does_not_override_ready(self):
        sequences = (
            [("changed", "x.png"), ("changed", "x.png")],
            [("created", "x.png"), ("changed", "x.png")],
            [("created", "x.png"), ("changed", "x.png"), ("changed", "x.png")],
        )
        for events in sequences:
            _, scanner = self._run_and_flush(events)
            assert scanner.request_update.called, events

    def test_created_then_deleted(self):
        scheduler, scanner = self._run_and_flush(
            [
                ("created", "tmp.png"),
                ("deleted", "tmp.png"),
            ]
        )
        ops = [c[0][0].name for c in scheduler.submit.call_args_list]
        assert "delete_sources" in ops
        assert not scanner.request_update.called

    def test_changed_folders_are_merged_until_taken(self):
        acc = self._make_accumulator()
        assert acc.take_changed_folders() == set()
        acc.on_folder("C:/w/new")
        acc.on_folder_moved("C:/w/a", "C:/w/b/a")
        acc.on_folder("C:/w/new")
        assert acc.take_changed_folders() == {"C:/w/new", "C:/w/a", "C:/w/b/a"}
        assert acc.take_changed_folders() == set()

    def test_drain_all_includes_pending(self):
        acc = self._make_accumulator()
        now = time.monotonic()
        acc.on_changed("a.png", now)
        acc.drain()
        acc.on_changed("a.png", now)
        changed, *_ = acc.drain_all()
        assert "a.png" in changed

    def test_created_then_moved_triggers_update(self):
        scheduler, scanner = self._run_and_flush(
            [
                ("created", "a.tmp"),
                ("changed", "a.tmp"),
                ("moved", ("a.tmp", "a.png")),
            ]
        )
        ops = [c[0][0].name for c in scheduler.submit.call_args_list]
        assert "rename_paths" not in ops
        paths = scanner.request_update.call_args[0][0]
        assert any("a.png" in p for p in paths)

    def test_save_through_backup_swap_keeps_original(self, tmp_path):
        target = tmp_path / "a.png"
        backup = tmp_path / "a.png~"
        temp = tmp_path / "a.tmp"
        target.write_bytes(b"saved")
        scheduler, scanner = self._run_and_flush(
            [
                ("created", str(temp)),
                ("changed", str(temp)),
                ("moved", (str(target), str(backup))),
                ("moved", (str(temp), str(target))),
                ("deleted", str(backup)),
            ]
        )
        ops = [c[0][0].name for c in scheduler.submit.call_args_list]
        assert "rename_paths" not in ops
        updated = [p for c in scanner.request_update.call_args_list for p in c[0][0]]
        assert str(target) in updated


class TestZipWatchScenarios:
    """zip解凍・zip圧縮のWatchFolder検出テスト"""

    def _run_and_flush(self, events):
        from wafer.app.indexer.watch.folder_watcher import _EventAccumulator

        acc = _EventAccumulator()
        wf, scheduler, writer, scanner, _ = _make_watcher()
        now = time.monotonic()
        for ev in events:
            kind, data = ev[0], ev[1]
            if kind == "created":
                acc.on_created(data)
            elif kind == "changed":
                acc.on_changed(data, now)
            elif kind == "deleted":
                acc.on_deleted(data)
            elif kind == "moved":
                acc.on_moved(*data)
            elif kind == "folder":
                acc.on_folder()
        wf._flush(*acc.drain())
        _expire_pending_deletes(wf)
        return scheduler, scanner

    def test_compression_scenario_files_deleted_zip_appears(self):
        """zip圧縮シナリオ: 複数ファイルが削除され、新しいzipが作成される場合
        期待: zipのupdate + 元ファイルのdelete"""
        scheduler, scanner = self._run_and_flush(
            [
                ("created", "archive.zip"),
                ("created", "image3.jpg"),
                ("deleted", "/nonexistent/image1.jpg"),
                ("deleted", "/nonexistent/image2.jpg"),
            ]
        )
        ops = [c[0][0].name for c in scheduler.submit.call_args_list]
        assert "delete_sources" in ops
        all_updated = [p for c in scanner.request_update.call_args_list for p in c[0][0]]
        assert "archive.zip" in all_updated
        assert "image3.jpg" in all_updated

    def test_zip_replaced_triggers_update(self):
        """既存zipが新しい内容に置き換えられるシナリオ(再圧縮)
        期待: request_updateが呼ばれる"""
        scheduler, scanner = self._run_and_flush(
            [
                ("deleted", "/nonexistent/archive.zip"),
                ("created", "archive.zip"),
            ]
        )
        assert scanner.request_update.called
        paths = scanner.request_update.call_args[0][0]
        assert "archive.zip" in paths


def test_exec_rename_keeps_case_only_rename(tmp_path):
    wf, scheduler, _, _, _ = _make_watcher()
    new_path = tmp_path / "Foo.png"
    new_path.write_bytes(b"")

    wf._exec("rename", [(str(tmp_path / "foo.png"), str(new_path))])

    task = scheduler.submit.call_args[0][0]
    assert task.name == "rename_paths"


def test_watch_rename_and_remove_close_their_tickets(monkeypatch, tmp_path):
    from wafer.app.indexer.runtime import progress_aggregator
    from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
    from wafer.app.indexer.runtime.scheduler import TaskScheduler
    from wafer.app.indexer.watch.folder_watcher import FolderWatcher

    monkeypatch.setattr(progress_aggregator, "FINISH_DELAY", 0.05)
    node = MagicMock()
    progress = ProgressAggregator("db", node)
    scheduler = TaskScheduler()
    writer = MagicMock()
    writer.rename_paths.return_value = []
    wf = FolderWatcher(scheduler, writer, MagicMock(), progress)
    wf.stop()
    scheduler.start()
    try:
        gone = tmp_path / "gone.png"
        wf._exec("rename", [(str(tmp_path / "a.png"), str(tmp_path / "b.png"))])
        wf._exec("remove", [str(gone)])
        wf._exec("cleanup")

        def finished():
            values = [c.args[1] for c in node.send.call_args_list if c.args[0] == "progress"]
            return any(v["total"] == 3 and v["done"] == 3 for v in values) and progress.total == 0

        deadline = time.monotonic() + 5.0
        while not finished() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert finished()
    finally:
        scheduler.stop()


def _registered_db(tmp_path, entries):
    from wafer.core.db.file_db import FileDB

    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(*entries)
    return db


def _stat_entries(paths):
    from wafer.core.common.paths import normalize_path
    from wafer.core.db.db_utils import build_basic_entries

    norms = [normalize_path(str(path)) for path in paths]
    info = {norm: (path.stat().st_mtime, path.stat().st_size, path.stat().st_ctime) for norm, path in zip(norms, paths)}
    return build_basic_entries(norms, info, dict.fromkeys(norms, 1.0), 1.0)


def test_infer_moved_sources_matches_delete_create_by_signature(tmp_path):
    from wafer.app.indexer.watch.folder_watcher import infer_moved_sources
    from wafer.core.common.paths import normalize_path

    old_path = tmp_path / "old.jpg"
    new_path = tmp_path / "sub" / "old.jpg"
    new_path.parent.mkdir()
    old_path.write_bytes(b"same-content" * 128)
    db = _registered_db(tmp_path, _stat_entries([old_path]))
    old_path.rename(new_path)
    try:
        assert infer_moved_sources(db, [str(old_path)], [str(new_path)]) == [(normalize_path(str(old_path)), normalize_path(str(new_path)))]
    finally:
        db.close()


def test_infer_moved_sources_skips_ambiguous_duplicates(tmp_path):
    from wafer.app.indexer.watch.folder_watcher import infer_moved_sources

    olds = [tmp_path / "a.jpg", tmp_path / "b.jpg"]
    news = [tmp_path / "new_a.jpg", tmp_path / "new_b.jpg"]
    for path in olds:
        path.write_bytes(b"same-content" * 128)
    db = _registered_db(tmp_path, _stat_entries(olds))
    for old, new in zip(olds, news):
        old.rename(new)
    try:
        assert infer_moved_sources(db, [str(p) for p in olds], [str(p) for p in news]) == []
    finally:
        db.close()


def test_infer_moved_sources_matches_full_hash_sources(tmp_path):
    from wafer.app.indexer.watch.folder_watcher import infer_moved_sources
    from wafer.core.common.hashes import full_hash
    from wafer.core.common.paths import normalize_path

    old_path = tmp_path / "old.jpg"
    other = tmp_path / "other.jpg"
    new_path = tmp_path / "sub" / "old.jpg"
    new_path.parent.mkdir()
    old_path.write_bytes(b"same-content" * 128)
    other.write_bytes(b"x" * 10)
    old_norm = normalize_path(str(old_path))
    db = _registered_db(tmp_path, ([(old_norm, full_hash(str(old_path)), old_path.stat().st_size, 1.0, None, None)], [(old_norm, old_norm, None, 1.0, None)]))
    old_path.rename(new_path)
    try:
        assert infer_moved_sources(db, [str(old_path)], [str(new_path), str(other)]) == [(old_norm, normalize_path(str(new_path)))]
    finally:
        db.close()
