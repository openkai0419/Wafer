import os
import queue
import threading
import time
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from watchdog.events import FileSystemEventHandler
from ....core.logs import AppLogger
from ....core.common.hashes import FULL_HASH_LENGTH, HASH_FAILED, fast_signature_hash, full_hash
from ....core.common.paths import child_prefix, is_staging_file, normalize_path
from ....core.profiling import profiler
from ....core.db.file_db import FileDB
from ....core.db.path_scope import compile_ignore_patterns
from .observer import Observer
from .path_scope import contains_path_prefix, normalize_prefixes
from ..runtime.progress_aggregator import ProgressAggregator
from ..scanner import DirectoryScanner
from ..runtime.scheduler import TaskScheduler
from ..runtime.task import Task, TaskPriority

DISABLE_MODIFY_EVENT = False
_BATCH_TIMEOUT = 0.5
_STABLE_THRESHOLD = 2.0
_MOVE_INFER_WINDOW = 1.0
_FOLDER_NOTICE_INTERVAL = 0.5


Signature = tuple[str, int | None]


@profiler.profile
def infer_moved_sources(db: FileDB, deleted_paths: Iterable[str], candidate_paths: Iterable[str]) -> list[tuple[str, str]]:
    old_paths = [normalize_path(path) for path in deleted_paths if path]
    new_paths = [normalize_path(path) for path in candidate_paths if path]
    if not old_paths or not new_paths:
        return []
    old_signatures = db.load_source_signatures(old_paths)
    if not old_signatures:
        return []

    old_by_signature: dict[Signature, list[str]] = defaultdict(list)
    full_hash_by_size: dict[int | None, set[bool]] = defaultdict(set)
    for path, (file_hash, size) in old_signatures.items():
        if file_hash and file_hash != HASH_FAILED:
            old_by_signature[(file_hash, size)].append(path)
            full_hash_by_size[size].add(len(file_hash) == FULL_HASH_LENGTH)

    new_by_signature: dict[Signature, list[str]] = defaultdict(list)
    for path in new_paths:
        try:
            stat_result = os.stat(path)
        except OSError:
            continue
        if not os.path.isfile(path):
            continue
        for use_full_hash in full_hash_by_size.get(stat_result.st_size, ()):
            file_hash = full_hash(path) if use_full_hash else fast_signature_hash(path, stat_result.st_size, 256)
            if file_hash and file_hash != HASH_FAILED:
                new_by_signature[(file_hash, stat_result.st_size)].append(path)

    pairs = pair_sources_by_signature(old_by_signature, new_by_signature)
    if pairs:
        AppLogger.debug(f"watcher inferred move: {len(pairs)} files")
    return pairs


def pair_sources_by_signature(old_by_signature: dict[Signature, list[str]], new_by_signature: dict[Signature, list[str]]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for signature, old_group in old_by_signature.items():
        new_group = new_by_signature.get(signature, [])
        if not new_group:
            continue
        pairs.extend(pair_unique_by_name(old_group, new_group))
        used_old = {old for old, _ in pairs}
        used_new = {new for _, new in pairs}
        remaining_old = [path for path in old_group if path not in used_old]
        remaining_new = [path for path in new_group if path not in used_new]
        if len(remaining_old) == 1 and len(remaining_new) == 1:
            pairs.append((remaining_old[0], remaining_new[0]))
    return pairs


def pair_unique_by_name(old_group: list[str], new_group: list[str]) -> list[tuple[str, str]]:
    old_by_name: dict[str, list[str]] = defaultdict(list)
    new_by_name: dict[str, list[str]] = defaultdict(list)
    for path in old_group:
        old_by_name[Path(path).name].append(path)
    for path in new_group:
        new_by_name[Path(path).name].append(path)
    pairs: list[tuple[str, str]] = []
    for name, old_paths in old_by_name.items():
        new_paths = new_by_name.get(name, [])
        if len(old_paths) == 1 and len(new_paths) == 1:
            pairs.append((old_paths[0], new_paths[0]))
    return pairs


def _stat_signature(path):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _extract_stable(pending):
    now = time.monotonic()
    stable = set()
    for p, (ts, prev_sig) in list(pending.items()):
        age = now - ts
        if age < _STABLE_THRESHOLD:
            continue
        cur_sig = _stat_signature(p)
        if cur_sig is None:
            stable.add(p)
        elif cur_sig != prev_sig:
            pending[p] = (now, cur_sig)
        else:
            stable.add(p)
    for p in stable:
        del pending[p]
    if stable:
        AppLogger.debug(f"[stabilize] {len(stable)} files stabilized, {len(pending)} still pending")
    return stable


def _drain_queue(q, first_item):
    batch = [first_item]
    while True:
        try:
            batch.append(q.get_nowait())
        except queue.Empty:
            return batch


class _FileEventHandler(FileSystemEventHandler):
    def __init__(self, inbox):
        self._inbox = inbox

    def on_created(self, event):
        if event.is_directory:
            self._inbox.put(("folder", event.src_path))
        else:
            self._inbox.put(("created", event.src_path))

    def on_modified(self, event):
        if DISABLE_MODIFY_EVENT or event.is_directory:
            return
        self._inbox.put(("changed", event.src_path))

    def on_deleted(self, event):
        if event.is_directory or not os.path.splitext(os.path.basename(event.src_path))[1]:
            self._inbox.put(("folder", event.src_path))
        self._inbox.put(("deleted", event.src_path))

    def on_moved(self, event):
        if event.is_directory:
            self._inbox.put(("folder_moved", (event.src_path, event.dest_path)))
            return
        self._inbox.put(("moved", (event.src_path, event.dest_path)))


class _EventAccumulator:
    def __init__(self):
        self._pending = {}
        self._notified = set()
        self._ready = set()
        self._new = set()
        self._deleted = set()
        self._moved = {}
        self._folder_moved = {}
        self._changed_folders = set()

    def on_created(self, path):
        self._pending.pop(path, None)
        self._notified.discard(path)
        self._ready.add(path)
        self._new.add(path)

    def on_changed(self, path, now):
        if path in self._ready:
            return
        if path not in self._notified and path not in self._pending:
            self._ready.add(path)
            self._notified.add(path)
        else:
            self._pending[path] = (now, _stat_signature(path))

    def on_deleted(self, path):
        self._pending.pop(path, None)
        self._notified.discard(path)
        self._ready.discard(path)
        self._new.discard(path)
        self._deleted.add(path)

    def on_moved(self, src, dst):
        self._pending.pop(src, None)
        self._notified.discard(src)
        was_new = src in self._new or is_staging_file(src)
        self._ready.discard(src)
        self._new.discard(src)
        if was_new:
            self.on_created(dst)
        else:
            self._moved[src] = dst

    def on_folder_moved(self, src, dst):
        self._changed_folders.update((src, dst))
        self._folder_moved[src] = dst

    def on_folder(self, path):
        self._changed_folders.add(path)

    def take_changed_folders(self):
        folders, self._changed_folders = self._changed_folders, set()
        return folders

    def drain(self):
        stable = _extract_stable(self._pending)
        stable.update(self._ready)
        created = set(self._new)
        self._ready.clear()
        self._new.clear()
        deleted = set(self._deleted)
        moved = dict(self._moved)
        folder_moved = dict(self._folder_moved)
        self._deleted.clear()
        self._moved.clear()
        self._folder_moved.clear()
        if stable or deleted or moved or folder_moved:
            AppLogger.debug(
                f"[acc] drain: stable={len(stable)}, created={len(created)}, deleted={len(deleted)}, moved={len(moved)}, folder_moved={len(folder_moved)}, still_pending={len(self._pending)}"
            )
        return stable, deleted, moved, folder_moved, created

    def drain_all(self):
        AppLogger.debug(f"[acc] drain_all: ready={len(self._ready)}, pending={len(self._pending)}")
        self._ready.update(self._pending)
        self._pending.clear()
        self._notified.clear()
        return self.drain()


class FolderWatcher:
    def __init__(
        self,
        scheduler: TaskScheduler,
        writer: FileDB,
        scanner: DirectoryScanner,
        progress: ProgressAggregator,
    ):
        self._scheduler = scheduler
        self._writer = writer
        self._scanner = scanner
        self._progress = progress
        self._q = queue.Queue()
        self._emitter = _FileEventHandler(self._q)
        self._observer = None
        self._watch_roots = []
        self._folders = []
        self._ignore_paths = []
        self._ignore_pattern_re = None
        self._pending_deletes: dict[str, tuple[str, float]] = {}
        self._held_folders: set[str] = set()
        self._folders_noticed_at = 0.0
        self._stop = threading.Event()
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def start(self, folders):
        folder_list = list(folders)
        self._watch_roots = folder_list
        self._folders = normalize_prefixes(folder_list)
        self._start_observer()
        AppLogger.info(f"[Watcher] Watching {len(folder_list)} folders")
        self.rescan_all()

    def rescan_all(self):
        self._q.put(("rescan", None))

    def refresh_watch(self):
        self._q.put(("refresh", None))

    def set_ignore(self, paths, patterns):
        self._ignore_paths = normalize_prefixes(paths)
        self._ignore_pattern_re = compile_ignore_patterns(patterns)
        files_let_in_again = self._scanner.set_exclusions(paths, patterns)
        if files_let_in_again and self._folders:
            self.rescan_all()

    def request_cleanup(self):
        self._q.put(("cleanup", None))

    def stop(self):
        self._stop.set()
        self._q.put(("__stop__", None))
        self._stop_observer()
        self._worker.join(timeout=5.0)

    def _start_observer(self):
        self._stop_observer()
        self._observer = Observer()
        for path in self._watch_roots:
            if os.path.exists(path):
                self._observer.schedule(self._emitter, path, recursive=True)
        self._observer.start()

    def _stop_observer(self):
        if self._observer:
            try:
                self._observer.stop()
                self._observer.join()
            except Exception as e:
                AppLogger.warning("[Watcher] Observer stop failed", exc=e)
            self._observer = None

    def _loop(self):
        acc = _EventAccumulator()
        while not self._stop.is_set():
            try:
                item = self._q.get(timeout=_BATCH_TIMEOUT)
            except queue.Empty:
                self._flush(*acc.drain())
                self._notice_folders(acc, force=True)
                continue
            now = time.monotonic()
            for kind, data in _drain_queue(self._q, item):
                if kind == "created":
                    acc.on_created(data)
                elif kind == "changed":
                    acc.on_changed(data, now)
                elif kind == "deleted":
                    acc.on_deleted(data)
                elif kind == "moved":
                    acc.on_moved(*data)
                elif kind == "folder":
                    acc.on_folder(data)
                elif kind == "folder_moved":
                    acc.on_folder_moved(*data)
                elif kind in ("rescan", "cleanup", "refresh"):
                    self._flush(*acc.drain_all())
                    if kind == "refresh":
                        self._start_observer()
                        AppLogger.debug(f"watch refreshed: {len(self._watch_roots)} folders")
                        kind = "rescan"
                    self._exec(kind, self._folders if kind == "rescan" else None)
                elif kind == "__stop__":
                    return
            self._notice_folders(acc)

    def _notice_folders(self, acc, force=False):
        self._held_folders.update(normalize_path(path) for path in acc.take_changed_folders() if self._is_in_scope(path))
        now = time.monotonic()
        if not self._held_folders or (not force and now - self._folders_noticed_at < _FOLDER_NOTICE_INTERVAL):
            return
        folders, self._held_folders = sorted(self._held_folders), set()
        self._folders_noticed_at = now
        AppLogger.debug(f"[watch] folders changed: {len(folders)}")
        self._progress.send_folders_changed(folders)

    def _flush(self, changed, deleted, moved, folder_moved=None, created=None):
        folder_moved = folder_moved or {}
        infer_moves = created is not None
        created = set(created or ())
        if infer_moves:
            self._infer_moves_from_delete_create(changed, deleted, moved, created)
        if not changed and not deleted and not moved and not folder_moved:
            return
        AppLogger.debug(f"[flush] changed={len(changed)}, deleted={len(deleted)}, moved={len(moved)}, folder_moved={len(folder_moved)}")
        for src, dst in folder_moved.items():
            if self._is_in_scope(src) and not self._is_in_scope(dst):
                deleted.add(src)
        if moved:
            rename_pairs = []
            recreated = self._recreated_sources(changed, moved)
            for src, dst in moved.items():
                self._pending_deletes.pop(normalize_path(src), None)
                if src in recreated:
                    if self._is_in_scope(dst) and os.path.exists(dst):
                        changed.add(dst)
                    continue
                changed.discard(src)
                if dst in recreated:
                    deleted.add(src)
                elif self._is_in_scope(dst):
                    rename_pairs.append((src, dst))
                else:
                    deleted.add(src)
            if recreated:
                AppLogger.debug(f"watcher replace: {len(recreated)} files were moved aside and recreated; updating them in place")
            if rename_pairs:
                self._exec("rename", rename_pairs)
        if deleted:
            self._exec("remove", list(deleted))
        if changed:
            new_files = [normalize_path(path) for path in created if path in changed and self._is_in_scope(path)]
            if new_files:
                self._progress.send_files_changed(created=new_files)
            self._exec("update", list(changed))

    @staticmethod
    def _recreated_sources(changed: set[str], moved: dict[str, str]) -> set[str]:
        destinations = set(moved.values())

        def moved_aside(dst: str) -> bool:
            return dst not in moved and not os.path.exists(dst)

        return {src for src, dst in moved.items() if src in changed and os.path.exists(src) and (src not in destinations or moved_aside(dst))}

    def _infer_moves_from_delete_create(self, changed: set[str], deleted: set[str], moved: dict[str, str], created: set[str]) -> None:
        now = time.monotonic()
        buffered = set()
        for path in deleted:
            if self._is_in_scope(path):
                self._pending_deletes[normalize_path(path)] = (path, now)
                buffered.add(path)
        deleted.difference_update(buffered)

        candidate_by_norm = {normalize_path(path): path for path in created if self._is_in_scope(path)}
        active_deleted = {norm: original for norm, (original, timestamp) in self._pending_deletes.items() if now - timestamp <= _MOVE_INFER_WINDOW}
        if active_deleted and candidate_by_norm:
            inferred = infer_moved_sources(self._writer, active_deleted.keys(), candidate_by_norm.keys())
            for old_norm, new_norm in inferred:
                old_path = active_deleted.get(old_norm)
                new_path = candidate_by_norm.get(new_norm)
                if old_path is None or new_path is None:
                    continue
                self._pending_deletes.pop(old_norm, None)
                changed.discard(new_path)
                created.discard(new_path)
                moved[old_path] = new_path

        for norm, (path, timestamp) in list(self._pending_deletes.items()):
            if now - timestamp > _MOVE_INFER_WINDOW:
                deleted.add(path)
                self._pending_deletes.pop(norm, None)

    def _is_in_scope(self, path: str) -> bool:
        if is_staging_file(path) or not contains_path_prefix(self._folders, path) or contains_path_prefix(self._ignore_paths, path):
            return False
        if self._ignore_pattern_re is None:
            return True
        return self._ignore_pattern_re.match(normalize_path(path)) is None

    def _without_lost_roots(self, missing: list[str]) -> list[str]:
        for root in self._folders:
            inside = child_prefix(root)
            kept = {path for path in missing if path == root or path.startswith(inside)}
            if root not in kept and (not kept or os.path.exists(root)):
                continue
            AppLogger.warning(f"[Watcher] Lost {root}; its files stay in the database. Reconnect it, or remove the folder from the database")
            missing = [path for path in missing if path not in kept]
        return missing

    def _cleanup(self):
        if self._writer.delete_orphans():
            AppLogger.info("[Watcher] Cleanup and optimize finished")

    def _rename_with_fallback(self, pairs):
        missing = self._writer.rename_paths(pairs, pending=self._scanner.pending_after_rename(pairs))
        if missing:
            AppLogger.debug(f"watcher rename fallback scan: {len(missing)} files had no source row")
            self._scanner.request_update(missing)

    @profiler.profile
    def _exec(self, cmd, data=None):
        if cmd == "rename":
            pairs = [(normalize_path(old), normalize_path(new)) for old, new in data if normalize_path(old) != normalize_path(new)]
            if pairs:
                example = f", e.g. {pairs[0][0]} -> {pairs[0][1]}" if len(pairs) <= 3 else ""
                AppLogger.info(f"watcher rename: {len(pairs)} files{example}")
                self._progress.send_files_changed(modified=[new for _, new in pairs], removed=[old for old, _ in pairs])
                self._scheduler.submit(
                    Task.create(
                        "rename_paths",
                        priority=TaskPriority.REALTIME,
                        run=lambda p=pairs: self._rename_with_fallback(p),
                        ticket=self._progress.open("watch:rename", len(pairs)),
                        on_complete=lambda: self._progress.send_event("files.updated"),
                    )
                )
        elif cmd == "update":
            AppLogger.debug(f"watcher update: {len(data)} files")
            self._scanner.request_update(data)
        elif cmd == "remove":
            paths = self._without_lost_roots([normalize_path(p) for p in data if not os.path.exists(p)])
            if paths:
                AppLogger.info(f"watcher remove: {len(paths)} files")
                self._progress.send_files_changed(removed=paths)
                self._scheduler.submit(
                    Task.create(
                        "delete_sources",
                        priority=TaskPriority.REALTIME,
                        run=lambda p=paths: self._writer.delete_source_trees(p),
                        ticket=self._progress.open("watch:remove", len(paths)),
                        on_complete=lambda: self._progress.send_event("files.updated"),
                    )
                )
        elif cmd == "rescan":
            AppLogger.debug(f"watcher rescan: {len(data)} folders")
            self._scanner.request_scan(data)
        elif cmd == "cleanup":
            self._scheduler.submit(
                Task.create(
                    "delete_orphans",
                    priority=TaskPriority.MAINTENANCE,
                    run=self._cleanup,
                    ticket=self._progress.open("watch:cleanup", 1),
                    on_complete=lambda: self._progress.send_event("files.updated"),
                )
            )
