from __future__ import annotations

import os
import re
import stat
import threading
import time
from pathlib import Path
from collections.abc import Callable, Iterable, Sequence

from ...core.db.db_utils import build_basic_entries, chunked, escape_like, open_readonly, placeholders
from ...core.db.file_db import SOURCE_TRIGGER_KEYS, FileDB, iter_source_stats
from ...core.db.schema import COLLECTOR_ID
from ...core.logs import AppLogger
from ...core.common.folder_scan import JunctionFilter
from ...core.common.paths import child_prefix, is_staging_file, normalize_path
from ...core.profiling import profiler
from ...core.db.path_scope import compile_ignore_patterns
from .watch.path_scope import contains_path_prefix, normalize_prefixes
from .runtime.progress_aggregator import ProgressAggregator, ProgressTicket
from .runtime.scheduler import TaskScheduler
from .runtime.task import CancelToken, Task, TaskPriority

_CHUNK = 400
REGISTER_MAX_ROWS = 5000
REGISTER_INTERVAL = 2.0
_LIKE_SUFFIX = "s.source LIKE ? ESCAPE '\\'"


class DirectoryScanner:
    def __init__(
        self,
        db_path: str | Path,
        scheduler: TaskScheduler,
        writer: FileDB,
        progress: ProgressAggregator,
        collectors: list[tuple[str, list[str]]] | None = None,
    ):
        self._db_path = Path(db_path)
        self._scheduler = scheduler
        self._writer = writer
        self._progress = progress
        self._collectors = collectors or []
        self._parsers: list[tuple[str, tuple[str, ...]]] = []
        self._exclude_paths: list[str] = []
        self._ignore_patterns: list[str] = []
        self._ignore_pattern_re = None
        self._roots: list[str] = []
        self._read_conn = None
        self._stop = threading.Event()
        self._request_queue: list[tuple[str, object]] = []
        self._request_lock = threading.Lock()
        self._request_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._current_token = CancelToken()
        self._removal_token = CancelToken()

    def start(self):
        self._read_conn = open_readonly(self._db_path)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._request_event.set()
        if self._thread:
            self._thread.join(timeout=10.0)
        if self._read_conn:
            self._read_conn.close()
            self._read_conn = None

    def request_scan(self, folders: list[str], *, partial: bool = False):
        """A full scan replaces the running one; a partial scan only queues behind it (cancelling would drop other folders)."""
        if not partial:
            self._cancel_current()
        with self._request_lock:
            self._request_queue.append(("rescan", (folders, partial)))
        self._request_event.set()

    def request_update(self, paths: list[str]):
        with self._request_lock:
            self._request_queue.append(("update", paths))
        self._request_event.set()

    def set_exclusions(self, exclude_paths: list[str], ignore_patterns: list[str]):
        """Set exclude paths and ignore patterns together, submitting a single removal scan. Files let in again come back only
        by a scan, so dropping an exclusion rescans the roots (a rescan asked with the change, as Save in the Database
        Manager does, may have run before the change arrived)."""
        paths = normalize_prefixes(exclude_paths)
        let_in = bool(set(self._exclude_paths) - set(paths) or set(self._ignore_patterns) - set(ignore_patterns))
        self._exclude_paths = paths
        self._ignore_patterns = list(ignore_patterns)
        self._ignore_pattern_re = compile_ignore_patterns(ignore_patterns)
        AppLogger.info(f"[Scanner] Exclusions: {len(self._exclude_paths)} folders, {len(self._ignore_patterns)} patterns")
        self._submit_remove_excluded()
        if let_in and self._roots:
            self.request_scan(self._roots)

    def set_parsers(self, parsers: list[tuple[str, tuple[str, ...]]]):
        self._parsers = parsers

    def backfill_pending(self, warn_if_missing: bool = False):
        with self._request_lock:
            self._request_queue.append(("backfill", warn_if_missing))
        self._request_event.set()

    def _cancel_current(self):
        self._current_token.cancel()
        self._current_token = CancelToken()

    def _loop(self):
        while not self._stop.is_set():
            self._request_event.wait(timeout=2.0)
            self._request_event.clear()
            if self._stop.is_set():
                break
            with self._request_lock:
                batch = list(self._request_queue)
                self._request_queue.clear()
            for kind, data in batch:
                if self._stop.is_set():
                    break
                try:
                    if kind == "rescan":
                        self._do_full_scan(*data)
                    elif kind == "update":
                        self._do_update_files(data)
                    elif kind == "backfill":
                        self._do_backfill(data)
                except Exception as e:
                    AppLogger.error(f"[Scanner] request failed ({kind}): {e}", exc=e)

    def _is_excluded(self, path: str) -> bool:
        return is_excluded(path, self._exclude_paths, self._ignore_pattern_re)

    @profiler.profile
    def _do_full_scan(self, root_paths: Sequence[str], partial: bool = False):
        started = time.monotonic()
        token = self._current_token
        file_info: dict[str, tuple] = {}
        unreadable: list[str] = []
        if not partial:
            self._roots = [normalize_path(p) for p in root_paths]
        junctions = self._junctions(root_paths)
        with self._progress.open("scan:apply") as apply:
            with self._progress.open("scan") as walk:
                for path in root_paths:
                    if token.is_cancelled:
                        return
                    file_info.update(scan_directory(path, self._is_excluded, walk, unreadable, junctions))

            if token.is_cancelled:
                return

            modified, removed, unseen = self._compare_with_db(file_info, _under_any(normalize_path(p) for p in root_paths) if partial else None)
            changed = set(modified)
            added_or_modified = [p for p in file_info if p in unseen or p in changed]
            if unreadable and removed:
                in_unreadable = _under_any(unreadable)
                kept = [p for p in removed if in_unreadable(p)]
                if kept:
                    removed = [p for p in removed if not in_unreadable(p)]
                    AppLogger.warning(
                        f"[Scanner] Kept {len(kept)} files under {len(unreadable)} unreadable folders (e.g. {unreadable[0]}); reconnect the drive or remove the folder from the database to update them"
                    )
            apply.add(len(added_or_modified) + len(removed))
            skipped = f", skipped {junctions.skipped} junctions" if junctions.skipped else ""
            AppLogger.info(
                f"[Scanner] {'Partial' if partial else 'Full'} scan of {len(root_paths)} folders: {len(added_or_modified)} added/modified, {len(removed)} removed{skipped} ({time.monotonic() - started:.1f}s)"
            )
            self._progress.send_files_changed(modified=modified, removed=removed)

            if removed:
                chunks = list(chunked(removed, _CHUNK))
                for index, chunk in enumerate(chunks):
                    if token.is_cancelled:
                        return
                    self._scheduler.submit(
                        Task.create(
                            "delete_sources",
                            priority=TaskPriority.SCAN,
                            run=lambda c=chunk: self._writer.delete_sources(c),
                            cancel_token=token,
                            ticket=apply.split(len(chunk)),
                            on_complete=(lambda: self._progress.send_event("files.updated")) if index == len(chunks) - 1 else None,
                        )
                    )

            if added_or_modified:
                self._register_and_submit(added_or_modified, file_info, token, apply)

    def _compare_with_db(self, file_info: dict[str, tuple], in_scope: Callable[[str], bool] | None) -> tuple[list[str], list[str], set[str]]:
        unseen = set(file_info)
        modified: list[str] = []
        removed: list[str] = []
        try:
            for source, mtime, size in iter_source_stats(self._read_conn):
                if in_scope is not None and not in_scope(source):
                    continue
                info = file_info.get(source)
                if info is None:
                    removed.append(source)
                    continue
                unseen.discard(source)
                if info[:2] != (mtime, size):
                    modified.append(source)
        except Exception as e:
            AppLogger.warning(f"[Scanner] Failed to load existing sources: {e}", exc=e)
            return [], [], set(file_info)
        return modified, removed, unseen

    @profiler.profile
    def _do_update_files(self, file_paths: list[str]):
        normalized = [normalize_path(p) for p in file_paths]
        normalized = [p for p in normalized if not self._is_excluded(p)]
        stat_info: dict[str, tuple] = {}
        for path in normalized:
            try:
                st = os.stat(path, follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode):
                    continue
                stat_info[path] = _get_stat(st)
            except FileNotFoundError:
                pass
            except OSError as exc:
                AppLogger.warning(f"[Scanner] Skipping update target: {path} ({exc})", exc=exc)
        if not stat_info:
            AppLogger.debug("[Scanner] No valid files to update.")
            return

        previous: dict[str, tuple] = {}
        cur = self._read_conn.cursor()
        try:
            for chunk in chunked(stat_info):
                previous.update((source, (mtime, size)) for source, mtime, size in cur.execute(f"SELECT source, modified, size FROM sources WHERE source IN ({placeholders(chunk)})", chunk))
        finally:
            cur.close()

        to_update = [p for p, (mt, sz, ct) in stat_info.items() if p not in previous or (mt, sz) != previous[p]]
        self._progress.send_files_changed(modified=[p for p in to_update if p in previous])
        if to_update:
            new = sum(p not in previous for p in to_update)
            AppLogger.info(f"[Scanner] Updated {len(to_update)} files (new {new}, modified {len(to_update) - new}), e.g. {to_update[0]}")
            token = self._current_token
            with self._progress.open("update", len(to_update)) as ticket:
                self._register_and_submit(to_update, stat_info, token, ticket)
        else:
            AppLogger.debug("[Scanner] No updates needed.")

    @profiler.profile
    def _register_and_submit(self, paths: list[str], file_info: dict, token: CancelToken, ticket: ProgressTicket):
        from ...core.platform.thumbnails import FileThumbnailer

        now = time.time()
        source_entries: list[tuple] = []
        file_entries: list[tuple] = []
        last_write = float("-inf")
        for chunk in chunked(paths, _CHUNK):
            if token.is_cancelled:
                return
            sources, files = build_basic_entries(chunk, file_info, FileThumbnailer.get_aspect_ratios(chunk), now)
            source_entries += sources
            file_entries += files
            if len(source_entries) >= REGISTER_MAX_ROWS or time.monotonic() - last_write >= REGISTER_INTERVAL:
                self._submit_upsert(source_entries, file_entries, token, ticket)
                source_entries, file_entries = [], []
                last_write = time.monotonic()
        if source_entries:
            self._submit_upsert(source_entries, file_entries, token, ticket)

    def _submit_upsert(self, source_entries: list[tuple], file_entries: list[tuple], token: CancelToken, ticket: ProgressTicket):
        pending = self._pending_rows([entry[0] for entry in source_entries])
        self._scheduler.submit(
            Task.create(
                "upsert_sources",
                priority=TaskPriority.SCAN,
                run=lambda: self._writer.upsert_sources(source_entries, file_entries, pending=pending),
                cancel_token=token,
                ticket=ticket.split(len(source_entries)),
                on_complete=lambda: self._progress.send_event("files.updated"),
            )
        )

    def _pending_rows(self, paths: list[str]) -> dict[str, list[str]]:
        pending = self._collector_pending_rows(paths)
        for name, trigger_keys in self._parsers:
            if any(key in SOURCE_TRIGGER_KEYS for key in trigger_keys):
                pending[name] = paths
        return pending

    def pending_after_rename(self, pairs: Sequence[tuple[str, str]]) -> dict[str, list[str]]:
        return self._collector_pending_rows([new for old, new in pairs if _extension(old) != _extension(new)])

    def _collector_pending_rows(self, paths: list[str]) -> dict[str, list[str]]:
        pending: dict[str, list[str]] = {}
        if paths and self._collectors:
            extensions_of = [_extension(p) for p in paths]
            for name, extensions in self._collectors:
                matched = [p for p, ext in zip(paths, extensions_of) if not extensions or ext in extensions]
                if matched:
                    pending[name] = matched
        return pending

    def _submit_remove_excluded(self):
        self._removal_token.cancel()
        self._removal_token = CancelToken()
        if not self._exclude_paths and not self._ignore_patterns:
            return
        if not self._read_conn:
            return
        cur = self._read_conn.cursor()
        cur.execute("SELECT source FROM sources")
        all_paths = [row[0] for row in cur.fetchall()]
        cur.close()
        to_remove = [p for p in all_paths if self._is_excluded(p)]
        if not to_remove:
            return
        token = self._removal_token
        chunks = list(chunked(to_remove, _CHUNK))
        last_idx = len(chunks) - 1
        with self._progress.open("remove_excluded", len(to_remove)) as ticket:
            for idx, chunk in enumerate(chunks):
                self._scheduler.submit(
                    Task.create(
                        "delete_sources",
                        priority=TaskPriority.SCAN,
                        run=lambda c=chunk: self._writer.delete_sources(c),
                        cancel_token=token,
                        ticket=ticket.split(len(chunk)),
                        on_complete=lambda last=idx == last_idx: self._progress.send_event("files.updated") if last else None,
                    )
                )
        AppLogger.info(f"[Scanner] Submitted removal of {len(to_remove)} excluded entries")

    def _do_backfill(self, warn_if_missing: bool = False):
        collectors = self._backfill_collectors()
        parsers = self._backfill_parsers()
        queued = collectors | parsers
        if warn_if_missing and collectors:
            AppLogger.warning(f"[Scanner] Backfill added pending rows that were missing: {_counts(collectors)}. This points to a bug; please report it")
            queued = parsers
        if queued:
            AppLogger.info(f"[Scanner] Backfill queued: {_counts(queued)}")

    def _backfill_collectors(self) -> dict[str, int]:
        missing: dict[str, int] = {}
        if not self._collectors:
            return missing
        cur = self._read_conn.cursor()
        try:
            for name, extensions in self._collectors:
                extension_filter = f" AND ({' OR '.join([_LIKE_SUFFIX] * len(extensions))})" if extensions else ""
                cur.execute(
                    f"""SELECT s.source FROM sources s
                    WHERE NOT EXISTS (
                        SELECT 1 FROM collection_status cs
                        WHERE cs.source_id = s.id AND cs.collector_id = {COLLECTOR_ID}
                    ){extension_filter}""",
                    (name, *(f"%{escape_like(ext)}" for ext in extensions)),
                )
                sources = [row[0] for row in cur.fetchall() if not extensions or _extension(row[0]) in extensions]
                if sources:
                    self._submit_backfill(name, sources, "backfill:pending")
                    missing[name] = len(sources)
        finally:
            cur.close()
        return missing

    def _backfill_parsers(self) -> dict[str, int]:
        missing: dict[str, int] = {}
        for status_name, trigger_keys in self._parsers:
            sources = self._writer.find_sources_with_trigger_keys(trigger_keys, status_name) if trigger_keys else []
            if sources:
                self._submit_backfill(status_name, sources, "backfill:parsers")
                missing[status_name] = len(sources)
        return missing

    def _submit_backfill(self, name: str, sources: list[str], ticket_name: str):
        for chunk in chunked(sources, _CHUNK):
            self._scheduler.submit(
                Task.create(
                    "insert_pending",
                    priority=TaskPriority.SCAN,
                    run=lambda c=chunk: self._writer.insert_pending(c, [name]),
                    ticket=self._progress.open(ticket_name),
                )
            )

    def _scan_directory(self, root_path: str, unreadable: list[str] | None = None):
        return scan_directory(root_path, self._is_excluded, None, unreadable, self._junctions([root_path]))

    def _junctions(self, root_paths: Sequence[str]) -> JunctionFilter:
        return JunctionFilter(self._roots or [normalize_path(p) for p in root_paths])


def _counts(missing: dict[str, int]) -> str:
    return ", ".join(f"{name} {count}" for name, count in missing.items())


def _extension(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def _get_stat(stat_result):
    ctime = stat_result.st_birthtime if hasattr(stat_result, "st_birthtime") else stat_result.st_ctime
    return (stat_result.st_mtime, stat_result.st_size, ctime)


def _under_any(folders: Iterable[str]) -> Callable[[str], bool]:
    roots = set(folders)
    children = tuple(child_prefix(root) for root in roots)
    return lambda path: path in roots or path.startswith(children)


def _ignore(n):
    return None


def is_excluded(path: str, exclude_prefixes: Sequence[str], ignore_pattern_re: re.Pattern[str] | None) -> bool:
    if is_staging_file(path) or contains_path_prefix(exclude_prefixes, path):
        return True
    return ignore_pattern_re is not None and ignore_pattern_re.match(path) is not None


def scan_directory(root_path: str, excluded: Callable[[str], bool], ticket: ProgressTicket | None = None, unreadable: list[str] | None = None, junctions: JunctionFilter | None = None):
    junctions = junctions or JunctionFilter([root_path])
    add, advance = (ticket.add, ticket.advance) if ticket is not None else (_ignore, _ignore)
    stack = [str(root_path)]
    while stack:
        current = stack.pop()
        add(1)
        full_path = normalize_path(current)
        if excluded(full_path):
            advance(1)
            continue
        try:
            with os.scandir(current) as it:
                for entry in it:
                    if entry.is_file(follow_symlinks=False):
                        file_path = normalize_path(entry.path)
                        if excluded(file_path):
                            continue
                        yield (file_path, _get_stat(entry.stat()))
                    elif entry.is_dir(follow_symlinks=False) and not junctions.skips(entry):
                        stack.append(entry.path)
            advance(1)
        except OSError as e:
            AppLogger.warning(f"[Scanner] Cannot read folder: {full_path}", exc=e)
            if unreadable is not None:
                unreadable.append(full_path)
            advance(1)


def files_in_scope(roots: Sequence[str], exclude_paths: Sequence[str], ignore_patterns: Sequence[str]) -> set[str]:
    exclude_prefixes = normalize_prefixes(exclude_paths)
    ignore_pattern_re = compile_ignore_patterns(ignore_patterns)

    def excluded(path: str) -> bool:
        return is_excluded(path, exclude_prefixes, ignore_pattern_re)

    prefixes = normalize_prefixes(roots)
    junctions = JunctionFilter(prefixes)
    return {path for root in prefixes for path, _ in scan_directory(root, excluded, junctions=junctions)}
