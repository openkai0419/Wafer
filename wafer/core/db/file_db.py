from __future__ import annotations
import json
import os
import shutil
import sqlite3
import threading
import time
from bisect import bisect_right
from collections import Counter
from itertools import chain
from pathlib import Path
from collections.abc import Callable, Iterable, Mapping, Sequence

from .db_utils import apply_read_pragmas, apply_write_pragmas, chunked, connect_with_retry, escape_like, placeholders
from .key_value import SCOPE_ALL, SCOPE_META_INFO, SCOPE_TAG, conversion_spec, normalize_data_scope, scope_spec
from .migrate_ids import UNREFERENCED_SQL, complete_id_migration
from .query import path_prefix_bounds, path_prefix_condition
from .schema import COLLECTOR_ID, FILE_ID, HASH_ID, KEY_ID, SOURCE_ID, ensure_schema
from ...constants import VIRTUAL_PATH_SEPARATOR
from ..common.paths import child_prefix
from ..common.virtual_paths import display_name
from ..profiling import profiler
from ..logs import AppLogger

PeerFinder = Callable[[sqlite3.Cursor, list[str]], dict[str, set[str]]]
PEER_CHUNK = 900

OPEN_BUSY_TIMEOUT_SECONDS = 120.0
WRITE_BUSY_TIMEOUT_SECONDS = 3.0

SOURCE_TRIGGER_KEYS = ("file_hash", "size", "modified", "created", "collected")


def _split_trigger_keys(trigger_keys: Sequence[str]) -> tuple[list[str], list[str]]:
    source_columns = [key for key in SOURCE_TRIGGER_KEYS if key in trigger_keys]
    return source_columns, [key for key in trigger_keys if key not in SOURCE_TRIGGER_KEYS]


def source_tree_condition(prefix: str) -> tuple[str, list[str]]:
    clause, args = path_prefix_condition("source", child_prefix(prefix))
    return f"(source = ? OR {clause})", [prefix, *args]


def outermost_trees(prefixes: Iterable[str]) -> list[str]:
    kept: list[str] = []
    for prefix in sorted(prefixes, key=child_prefix):
        if not kept or not child_prefix(prefix).startswith(child_prefix(kept[-1])):
            kept.append(prefix)
    return kept


def in_any_tree(trees: Sequence[str]) -> Callable[[str], bool]:
    bounds = [path_prefix_bounds(child_prefix(tree)) for tree in outermost_trees(trees)]
    lowers = [lower for lower, _ in bounds]

    def contains(source: str) -> bool:
        index = bisect_right(lowers, source) - 1
        return index >= 0 and source < bounds[index][1]

    return contains


def iter_source_stats(conn: sqlite3.Connection) -> Iterable[tuple[str, float, int]]:
    cur = conn.cursor()
    try:
        yield from cur.execute("SELECT source, modified, size FROM sources")
    finally:
        cur.close()


def count_pending_sources(conn: sqlite3.Connection, collector: str) -> int:
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT COUNT(*) FROM collection_status WHERE collector_id = {COLLECTOR_ID} AND status = 'pending'", (collector,))
        return cur.fetchone()[0]
    finally:
        cur.close()


def read_pending_sources(conn: sqlite3.Connection, collector: str, limit: int) -> list[tuple[str, float, int, str]]:
    cur = conn.cursor()
    try:
        cur.execute(
            f"""SELECT s.source, s.modified, s.size, h.file_hash
            FROM collection_status cs
            JOIN sources s ON s.id = cs.source_id
            JOIN hashes h ON h.id = s.hash_id
            WHERE cs.collector_id = {COLLECTOR_ID} AND cs.status = 'pending'
            LIMIT ?""",
            (collector, limit),
        )
        return cur.fetchall()
    finally:
        cur.close()


_SQL_REGISTER = {
    "hashes": "INSERT OR IGNORE INTO hashes (file_hash) VALUES (?)",
    "keys": "INSERT OR IGNORE INTO keys (key) VALUES (?)",
    "collectors": "INSERT OR IGNORE INTO collectors (name) VALUES (?)",
}

_SQL_INSERT_PENDING = f"""INSERT INTO collection_status (source_id, collector_id, status, collected_at)
    SELECT id, {COLLECTOR_ID}, 'pending', NULL FROM sources WHERE source = ?
    ON CONFLICT(source_id, collector_id) DO UPDATE SET
        status       = 'pending',
        collected_at = NULL
    WHERE collection_status.status != 'pending'"""

_SQL_UPSERT_SOURCES = f"""INSERT INTO sources (source, hash_id, size, modified, created, collected)
    VALUES (?, {HASH_ID}, ?, ?, ?, ?)
    ON CONFLICT(source) DO UPDATE SET
        hash_id   = excluded.hash_id,
        size      = excluded.size,
        modified  = excluded.modified,
        created   = excluded.created,
        collected = COALESCE(sources.collected, excluded.collected)"""

_SQL_UPSERT_FILES_COALESCE = f"""INSERT INTO files (path, source_id, name, aspect_ratio, source_extension)
    VALUES (?, {SOURCE_ID}, ?, ?, ?)
    ON CONFLICT(path) DO UPDATE SET
        source_id    = excluded.source_id,
        name         = COALESCE(excluded.name, files.name),
        aspect_ratio = COALESCE(excluded.aspect_ratio, files.aspect_ratio),
        source_extension = excluded.source_extension"""

_SQL_UPSERT_META = f"""INSERT INTO meta_info (file_id, key_id, value, value_num)
    VALUES ({FILE_ID}, {KEY_ID}, ?, ?)
    ON CONFLICT(file_id, key_id) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num
    WHERE meta_info.locked = 0"""

_SQL_UPSERT_SOURCE_TAGS = f"""INSERT INTO tags (hash_id, key_id, value, value_num)
    SELECT hash_id, {KEY_ID}, ?, ? FROM sources WHERE source = ?
    ON CONFLICT(hash_id, key_id) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num
    WHERE tags.locked = 0"""

_SQL_UPSERT_USER_KV = {
    SCOPE_TAG: f"""INSERT INTO tags (hash_id, key_id, value, value_num, locked)
    VALUES (?, {KEY_ID}, ?, ?, ?)
    ON CONFLICT(hash_id, key_id) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num,
        locked    = excluded.locked""",
    SCOPE_META_INFO: f"""INSERT INTO meta_info (file_id, key_id, value, value_num, locked)
    VALUES (?, {KEY_ID}, ?, ?, ?)
    ON CONFLICT(file_id, key_id) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num,
        locked    = excluded.locked""",
}

_SQL_INSERT_MISSING_PENDING = f"""INSERT INTO collection_status (source_id, collector_id, status, collected_at)
    SELECT id, {COLLECTOR_ID}, 'pending', NULL FROM sources WHERE source = ?
    ON CONFLICT(source_id, collector_id) DO NOTHING"""

_SQL_UPSERT_COLLECTION_STATUS = f"""INSERT INTO collection_status (source_id, collector_id, status, collected_at)
    VALUES ({SOURCE_ID}, {COLLECTOR_ID}, ?, ?)
    ON CONFLICT(source_id, collector_id) DO UPDATE SET
        status       = excluded.status,
        collected_at = excluded.collected_at
    WHERE collection_status.status != 'pending'"""

_SQL_REQUEUED_SOURCES = """SELECT s.source, c.name FROM json_each(?) AS j
    JOIN sources AS s ON s.source = json_extract(j.value, '$[0]')
    JOIN collectors AS c ON c.name = json_extract(j.value, '$[1]')
    JOIN collection_status AS cs ON cs.source_id = s.id AND cs.collector_id = c.id
    WHERE cs.status = 'pending'"""

_SQL_QUEUE_PEERS = f"""INSERT INTO collection_status (source_id, collector_id, status, collected_at)
    SELECT id, {COLLECTOR_ID}, 'pending', NULL FROM sources WHERE source IN (SELECT value FROM json_each(?))
    ON CONFLICT(source_id, collector_id) DO UPDATE SET
        status       = 'pending',
        collected_at = NULL
    WHERE collection_status.status != 'pending'"""

_SQL_MIGRATE_TAGS = f"""INSERT INTO tags (hash_id, key_id, value, value_num, locked)
    SELECT {HASH_ID}, key_id, value, value_num, locked FROM tags WHERE hash_id = {HASH_ID}
    ON CONFLICT(hash_id, key_id) DO NOTHING"""

_SQL_SOURCE_HASHES = "SELECT s.source, h.file_hash FROM sources AS s JOIN hashes AS h ON h.id = s.hash_id"


def _keys_in(keys: Sequence[str]) -> str:
    return f"key_id IN (SELECT id FROM keys WHERE key IN ({placeholders(keys)}))"


def _source_ids(source_filter: str) -> str:
    return f"SELECT id FROM sources WHERE {source_filter}"


def _user_kv_summary(results: Mapping[str, tuple[str, list[str], list[str]]]) -> str:
    applied = {key for _, keys, _ in results.values() for key in keys}
    deleted = {key for _, _, keys in results.values() for key in keys}
    return f"{len(results)} files, +{len(applied)} -{len(deleted)}"


class FileDB:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.backup_path = self.db_path.with_suffix(".bak")
        self.conn: sqlite3.Connection | None = None
        self.read_conn: sqlite3.Connection | None = None
        self._write_lock = threading.Lock()
        self.peer_finder: PeerFinder | None = None
        self.on_pending_added: Callable[[dict[str, int]], None] | None = None

    @profiler.profile
    def start(self):
        opening = time.perf_counter()
        self.conn = connect_with_retry(self.db_path, timeout=OPEN_BUSY_TIMEOUT_SECONDS, check_same_thread=False)
        apply_write_pragmas(self.conn)
        self.conn.execute(f"PRAGMA busy_timeout={int(WRITE_BUSY_TIMEOUT_SECONDS * 1000)}")
        waited = time.perf_counter() - opening
        if waited > WRITE_BUSY_TIMEOUT_SECONDS:
            AppLogger.info(f"waited {waited:.1f}s for {self.db_path.name} to be free before opening it")
        uri = Path(self.db_path).resolve().as_uri()
        self.read_conn = connect_with_retry(f"{uri}?mode=ro", timeout=1.0, uri=True, check_same_thread=False)
        apply_read_pragmas(self.read_conn)

    @profiler.profile
    def close(self):
        self.checkpoint()
        if self.conn:
            self.conn.close()
            self.conn = None
        if self.read_conn:
            self.read_conn.close()
            self.read_conn = None

    def checkpoint(self, mode: str = "TRUNCATE"):
        try:
            with self._write_lock:
                conn = self.conn or self.read_conn
                if conn is None:
                    return
                conn.execute(f"PRAGMA wal_checkpoint({mode})").close()
        except Exception as e:
            AppLogger.warning(f"[DB] wal_checkpoint({mode}) failed: {e}", exc=e)

    @profiler.profile
    def initialize_database(self) -> bool:
        try:
            if not self._integrity_check():
                raise sqlite3.DatabaseError("Integrity check failed.")
        except sqlite3.DatabaseError as e:
            AppLogger.warning(f"DB corrupted: {e}", exc=e)
            self._backup_and_recreate()
        migrated = complete_id_migration(self.conn, self.db_path)
        ensure_schema(self.conn)
        return migrated

    @profiler.profile
    def _integrity_check(self) -> bool:
        try:
            result = self.conn.execute("PRAGMA quick_check").fetchone()
            return result[0] == "ok"
        except Exception as e:
            AppLogger.warning(f"integrity_check failed: {e}", exc=e)
            return False

    @profiler.profile
    def _backup_and_recreate(self):
        if self.read_conn:
            try:
                self.read_conn.close()
            except Exception as e:
                AppLogger.debug(f"read_conn.close() failed: {e}")
            self.read_conn = None
        if self.conn:
            try:
                self.conn.close()
            except Exception as e:
                AppLogger.debug(f"conn.close() failed: {e}")
            self.conn = None
        try:
            if self.backup_path.exists():
                os.remove(self.backup_path)
            tmp = sqlite3.connect(str(self.db_path), check_same_thread=False)
            try:
                tmp.execute("PRAGMA journal_mode=WAL")
                tmp.execute("VACUUM INTO ?", (str(self.backup_path),))
            finally:
                tmp.close()
            for suf in ("", "-wal", "-shm"):
                try:
                    os.remove(str(self.db_path) + suf)
                except (FileNotFoundError, PermissionError) as e:
                    if isinstance(e, PermissionError):
                        AppLogger.warning(f"Cannot remove {self.db_path}{suf}: {e}", exc=e)
        except Exception as e:
            AppLogger.warning(f"VACUUM INTO backup failed: {e}", exc=e)
            if self.db_path.exists():
                try:
                    if self.backup_path.exists():
                        os.remove(self.backup_path)
                    shutil.copy(self.db_path, self.backup_path)
                except Exception as copy_err:
                    AppLogger.warning(f"Backup copy also failed: {copy_err}", exc=copy_err)
                for suf in ("", "-wal", "-shm"):
                    try:
                        os.remove(str(self.db_path) + suf)
                    except (FileNotFoundError, PermissionError) as rm_err:
                        if isinstance(rm_err, PermissionError):
                            AppLogger.warning(f"Cannot remove {self.db_path}{suf}: {rm_err}", exc=rm_err)
        try:
            self.start()
        except Exception as e:
            AppLogger.error(f"Failed to recreate DB at {self.db_path}: {e}", exc=e)
            raise
        AppLogger.warning(f"New DB created at: {self.db_path}")

    @staticmethod
    def _register(cur, table: str, names: Iterable[str]):
        cur.executemany(_SQL_REGISTER[table], [(name,) for name in dict.fromkeys(names)])

    def _collect_peers(self, cur, sources: Iterable[str], found: dict[str, set[str]], deleted: Callable[[str], bool] | None = None):
        if self.peer_finder is None:
            return
        for chunk in chunked(sources, PEER_CHUNK):
            for name, peers in self.peer_finder(cur, chunk).items():
                found.setdefault(name, set()).update(peers if deleted is None else (peer for peer in peers if not deleted(peer)))

    def _tree_sources(self, trees: Iterable[str]):
        reader = self.conn.cursor()
        try:
            for prefix in trees:
                condition, args = source_tree_condition(prefix)
                yield from (source for (source,) in reader.execute(f"SELECT source FROM sources WHERE {condition}", args))
        finally:
            reader.close()

    @staticmethod
    def _queue_peers(cur, found: dict[str, set[str]]) -> dict[str, int]:
        counts = {}
        FileDB._register(cur, "collectors", found)
        for name, sources in found.items():
            cur.execute(_SQL_QUEUE_PEERS, (name, json.dumps(list(sources))))
            if cur.rowcount > 0:
                counts[name] = cur.rowcount
        if counts:
            AppLogger.debug(f"[DB] Re-queued peers: {', '.join(f'{name}={count}' for name, count in counts.items())}")
        return counts

    def _report_pending(self, counts: dict[str, int]):
        if counts and self.on_pending_added is not None:
            self.on_pending_added(counts)

    @profiler.profile
    def delete_sources(self, paths: Sequence[str]) -> None:
        if not paths:
            return
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                found: dict[str, set[str]] = {}
                if self.peer_finder is not None:
                    doomed = set(paths)
                    self._collect_peers(cur, doomed, found, doomed.__contains__)
                cur.executemany("DELETE FROM sources WHERE source = ?", [(p,) for p in paths])
                queued = self._queue_peers(cur, found)
            finally:
                cur.close()
        self._report_pending(queued)

    @profiler.profile
    def delete_source_trees(self, paths: Sequence[str]) -> None:
        prefixes = tuple(dict.fromkeys(p for p in paths if p))
        if not prefixes:
            return
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                existing = self._existing_values(cur, "sources", "source", prefixes)
                trees = [prefix for prefix in prefixes if prefix not in existing]
                found: dict[str, set[str]] = {}
                if self.peer_finder is not None:
                    in_trees = in_any_tree(trees)

                    def deleted(source: str) -> bool:
                        return source in existing or in_trees(source)

                    self._collect_peers(cur, chain(existing, self._tree_sources(outermost_trees(trees))), found, deleted)
                cur.executemany("DELETE FROM sources WHERE source = ?", [(path,) for path in existing])
                for prefix in trees:
                    condition, args = source_tree_condition(prefix)
                    cur.execute(f"DELETE FROM sources WHERE {condition}", args)
                queued = self._queue_peers(cur, found)
            finally:
                cur.close()
        self._report_pending(queued)

    @profiler.profile
    def rename_paths(self, pairs: Sequence[tuple[str, str]], *, pending: Mapping[str, Sequence[str]] | None = None) -> list[str]:
        if not pairs:
            return []
        missing: list[str] = []
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                found: dict[str, set[str]] = {}
                new_paths = list(dict.fromkeys(new for _, new in pairs))
                if self.peer_finder is not None:
                    overwritten = self._existing_values(cur, "sources", "source", new_paths)
                    self._collect_peers(cur, dict.fromkeys([old for old, _ in pairs] + [new for new in new_paths if new in overwritten]), found)
                cur.execute("PRAGMA foreign_keys=ON")
                for old, new in pairs:
                    if old != new:
                        cur.execute("DELETE FROM sources WHERE source = ? AND EXISTS (SELECT 1 FROM sources WHERE source = ?)", (new, old))
                    path_map = self._renamed_file_paths(cur, old, new)
                    cur.execute("UPDATE sources SET source = ? WHERE source = ?", (new, old))
                    if cur.rowcount == 0:
                        missing.append(new)
                        continue
                    cur.executemany(
                        "UPDATE files SET path = ?, name = ? WHERE path = ?",
                        [(new_path, display_name(new_path), old_path) for old_path, new_path in path_map.items()],
                    )
                self._collect_peers(cur, new_paths, found)
                renamed = set(new_paths).difference(missing)
                pending = {name: [path for path in paths if path in renamed] for name, paths in (pending or {}).items()}
                queued = self._insert_pending_by_name(cur, pending, missing_only=True) + Counter(self._queue_peers(cur, found))
            finally:
                cur.close()
        self._report_pending(queued)
        return missing

    def load_source_signatures(self, paths: Sequence[str]) -> dict[str, tuple[str, int | None]]:
        if not paths:
            return {}
        result: dict[str, tuple[str, int | None]] = {}
        cur = self.read_conn.cursor()
        try:
            for chunk in chunked(dict.fromkeys(str(path) for path in paths if path)):
                for source, file_hash, size in cur.execute(
                    f"SELECT s.source, h.file_hash, s.size FROM sources AS s JOIN hashes AS h ON h.id = s.hash_id WHERE s.source IN ({placeholders(chunk)})",
                    chunk,
                ):
                    result[source] = (file_hash, size)
        finally:
            cur.close()
        return result

    @staticmethod
    def _renamed_file_paths(cur, old: str, new: str) -> dict[str, str]:
        prefix = old + VIRTUAL_PATH_SEPARATOR
        rows = cur.execute(
            f"SELECT path FROM files WHERE source_id = {SOURCE_ID} AND (path = ? OR path LIKE ? ESCAPE '\\')",
            (old, old, f"{escape_like(prefix)}%"),
        ).fetchall()
        paths: dict[str, str] = {}
        for (path,) in rows:
            if path == old:
                paths[path] = new
            elif path.startswith(prefix):
                paths[path] = new + VIRTUAL_PATH_SEPARATOR + path[len(prefix) :]
        return paths

    @staticmethod
    def _register_hashes(cur, source_entries):
        FileDB._register(cur, "hashes", (file_hash for _, file_hash, *_ in source_entries if file_hash))

    @staticmethod
    def _hash_changes(cur, source_entries) -> list[tuple[str, str, str]]:
        new_hash_by_path = {e[0]: e[1] for e in source_entries if e[0] and e[1]}
        old_hash_by_path: dict[str, str] = {}
        for chunk in chunked(new_hash_by_path):
            for src, fh in cur.execute(f"{_SQL_SOURCE_HASHES} WHERE s.source IN ({placeholders(chunk)})", chunk).fetchall():
                if fh:
                    old_hash_by_path[src] = fh
        return [(p, new_hash_by_path[p], old) for p, old in old_hash_by_path.items() if new_hash_by_path[p] != old]

    @staticmethod
    def _migrate_tags(cur, migrations: list[tuple[str, str, str]]):
        if not migrations:
            return
        cur.executemany(_SQL_MIGRATE_TAGS, [(new_hash, old_hash) for _, new_hash, old_hash in migrations])
        AppLogger.debug(f"[DB] Migrated tags for {len(migrations)} sources with content change")

    @staticmethod
    def _normalize_file_entries(image_entries):
        entries = []
        for entry in image_entries or []:
            path, source, name, aspect, source_extension = entry
            if not name:
                name = display_name(path) if path else None
            entries.append((path, source, name, aspect, source_extension or None))
        return entries

    @profiler.profile
    def update_source_hashes(self, hash_updates: Sequence[tuple[str, str, str, str | None]], file_hash_parsers: Sequence[str] = ()) -> list[str]:
        entries = [entry for entry in hash_updates or () if entry[0] and entry[1]]
        if not entries:
            return []
        base_hashes = {source: base_hash for source, _, _, base_hash in entries}
        writers = {source: parser for source, _, parser, _ in entries}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                requeued = set(cur.execute(_SQL_REQUEUED_SOURCES, (json.dumps([(source, parser) for source, _, parser, _ in entries]),)))
                migrations = self._hash_changes(cur, [entry for entry in entries if (entry[0], entry[2]) not in requeued])
                stale = {path for path, _, current in migrations if current != base_hashes[path]}
                if stale:
                    AppLogger.debug(f"[DB] Skipped file_hash updates of {len(stale)} sources changed while they were hashed")
                    migrations = [m for m in migrations if m[0] not in stale]
                if not migrations:
                    return []
                changed = [path for path, _, _ in migrations]
                found: dict[str, set[str]] = {}
                self._collect_peers(cur, changed, found)
                self._register_hashes(cur, migrations)
                self._migrate_tags(cur, migrations)
                cur.executemany(
                    f"UPDATE sources SET hash_id = {HASH_ID} WHERE source = ?",
                    [(new_hash, path) for path, new_hash, _ in migrations],
                )
                self._collect_peers(cur, changed, found)
                requeue = {name: [path for path in changed if writers[path] != name] for name in file_hash_parsers}
                queued = self._insert_pending_by_name(cur, requeue) + Counter(self._queue_peers(cur, found))
            finally:
                cur.close()
        self._report_pending(queued)
        AppLogger.debug(f"[DB] Updated file_hash for {len(changed)} sources")
        return changed

    def _upsert_meta(self, cur, meta_info_entries):
        if meta_info_entries:
            self._register(cur, "keys", (key for _, key, *_ in meta_info_entries))
            cur.executemany(_SQL_UPSERT_META, meta_info_entries)

    @profiler.profile
    def upsert_sources(self, source_entries, image_entries, meta_info_entries=(), *, pending: Mapping[str, Sequence[str]] | None = None):
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                sources = [entry[0] for entry in source_entries]
                found: dict[str, set[str]] = {}
                self._collect_peers(cur, sources, found)
                self._register_hashes(cur, source_entries)
                self._migrate_tags(cur, self._hash_changes(cur, source_entries))
                cur.executemany(_SQL_UPSERT_SOURCES, source_entries)
                image_entries = self._normalize_file_entries(image_entries)
                if image_entries:
                    cur.executemany(_SQL_UPSERT_FILES_COALESCE, image_entries)
                self._upsert_meta(cur, meta_info_entries)
                self._collect_peers(cur, sources, found)
                queued = self._insert_pending_by_name(cur, pending) + Counter(self._queue_peers(cur, found))
            finally:
                cur.close()
        self._report_pending(queued)

    @profiler.profile
    def upsert_results(self, image_entries, meta_info_entries, tag_entries, collector_status_entries, deletes=(), *, cleanup: bool = True, pending: Mapping[str, Sequence[str]] | None = None) -> int:
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                image_entries, meta_info_entries, tag_entries, collector_status_entries = self._drop_unregistered_results(
                    cur,
                    self._normalize_file_entries(image_entries),
                    meta_info_entries or [],
                    tag_entries or [],
                    collector_status_entries or [],
                )
                if image_entries:
                    cur.executemany(_SQL_UPSERT_FILES_COALESCE, image_entries)
                self._upsert_meta(cur, meta_info_entries)
                if tag_entries:
                    self._register(cur, "keys", (key for _, key, *_ in tag_entries))
                    cur.executemany(_SQL_UPSERT_SOURCE_TAGS, [(key, value, num, source) for source, key, value, num in tag_entries])
                if collector_status_entries:
                    self._register(cur, "collectors", (collector for _, collector, *_ in collector_status_entries))
                    cur.executemany(_SQL_UPSERT_COLLECTION_STATUS, collector_status_entries)
                self._delete_result_keys(cur, deletes)
                removed_children = self._delete_missing_source_extension_children(cur, image_entries, collector_status_entries) if cleanup else 0
                added = self._insert_pending_by_name(cur, pending)
            finally:
                cur.close()
        self._report_pending(added)
        return removed_children

    @staticmethod
    def _delete_result_keys(cur, deletes: Iterable[tuple[str, str | None, Sequence[str], Sequence[str]]]):
        for path, source, meta_keys, tag_keys in deletes:
            if meta_keys:
                cur.execute(f"DELETE FROM meta_info WHERE file_id = {FILE_ID} AND {_keys_in(meta_keys)} AND locked = 0", [path, *meta_keys])
            if source and tag_keys:
                cur.execute(
                    f"DELETE FROM tags WHERE hash_id = (SELECT hash_id FROM sources WHERE source = ?) AND {_keys_in(tag_keys)} AND locked = 0",
                    [source, *tag_keys],
                )

    def _delete_missing_source_extension_children(self, cur, image_entries, collector_status_entries) -> int:
        ok_pairs = {(src, collector) for src, collector, status, *_ in (collector_status_entries or []) if src and collector and status == "ok"}
        if not ok_pairs:
            return 0
        keep_by_pair: dict[tuple[str, str], set[str]] = {pair: set() for pair in ok_pairs}
        for path, source, _name, _aspect, source_extension in image_entries or []:
            if not source_extension or path == source:
                continue
            pair = (source, source_extension)
            if pair in keep_by_pair:
                keep_by_pair[pair].add(path)
        deleted = 0
        for (source, extension), keep in keep_by_pair.items():
            rows = cur.execute(
                f"SELECT path FROM files WHERE source_id = {SOURCE_ID} AND source_extension = ?",
                (source, extension),
            ).fetchall()
            stale = [(row[0],) for row in rows if row[0] not in keep]
            if stale:
                cur.executemany("DELETE FROM files WHERE path = ?", stale)
                deleted += len(stale)
        if deleted:
            AppLogger.debug(f"[DB] Deleted stale source extension child rows: {deleted}")
        return deleted

    def _drop_unregistered_results(self, cur, image_entries, meta_info_entries, tag_entries, collector_status_entries):
        sources = {e[1] for e in image_entries} | {e[0] for e in tag_entries} | {e[0] for e in collector_status_entries}
        registered = self._existing_values(cur, "sources", "source", sources)
        if len(registered) < len(sources):
            image_entries = [e for e in image_entries if e[1] in registered]
            tag_entries = [e for e in tag_entries if e[0] in registered]
            collector_status_entries = [e for e in collector_status_entries if e[0] in registered]
        meta_paths = {e[0] for e in meta_info_entries}
        file_paths = {e[0] for e in image_entries}
        file_paths |= self._existing_values(cur, "files", "path", meta_paths - file_paths)
        missing_paths = meta_paths - file_paths
        if missing_paths:
            meta_info_entries = [e for e in meta_info_entries if e[0] in file_paths]
        missing_sources = sources - registered
        if missing_sources or missing_paths:
            sample = next(iter(missing_sources or missing_paths))
            AppLogger.info(f"[DB] Skipped results not in the database (deleted or moved while processing): {len(missing_sources)} sources, {len(missing_paths)} paths, e.g. {sample}")
        return image_entries, meta_info_entries, tag_entries, collector_status_entries

    @staticmethod
    def _existing_values(cur, table, column, values):
        found = set()
        for chunk in chunked(values):
            found.update(row[0] for row in cur.execute(f"SELECT {column} FROM {table} WHERE {column} IN ({placeholders(chunk)})", chunk))
        return found

    @profiler.profile
    def insert_pending(self, sources, collectors) -> dict[str, int]:
        if not sources or not collectors:
            return {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                counts = self._insert_pending_cur(cur, sources, collectors)
            finally:
                cur.close()
        self._report_pending(counts)
        return counts

    @staticmethod
    def _insert_pending_cur(cur, sources, collectors, *, missing_only: bool = False) -> dict[str, int]:
        sql = _SQL_INSERT_MISSING_PENDING if missing_only else _SQL_INSERT_PENDING
        counts: dict[str, int] = {}
        FileDB._register(cur, "collectors", collectors)
        for collector in collectors:
            cur.executemany(sql, [(collector, source) for source in sources])
            if cur.rowcount > 0:
                counts[collector] = cur.rowcount
        return counts

    def _insert_pending_by_name(self, cur, pending: Mapping[str, Sequence[str]] | None, *, missing_only: bool = False) -> Counter[str]:
        counts: Counter[str] = Counter()
        for name, sources in (pending or {}).items():
            if sources:
                counts.update(self._insert_pending_cur(cur, sources, [name], missing_only=missing_only))
        return counts

    @profiler.profile
    def mark_dispatched(self, sources, collector):
        self._move_status(sources, collector, "pending", "dispatched")

    @profiler.profile
    def unmark_dispatched(self, sources, collector):
        self._move_status(sources, collector, "dispatched", "pending")

    def _move_status(self, sources, collector, current, new):
        if not sources:
            return
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                cur.executemany(
                    f"UPDATE collection_status SET status = ? WHERE source_id = {SOURCE_ID} AND collector_id = {COLLECTOR_ID} AND status = ?",
                    [(new, s, collector, current) for s in sources],
                )
            finally:
                cur.close()

    @profiler.profile
    def mark_collected(self, sources, collector):
        if not sources:
            return
        now = time.time()
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                cur.executemany(
                    f"""UPDATE collection_status SET status = 'ok', collected_at = ?
                    WHERE source_id = {SOURCE_ID} AND collector_id = {COLLECTOR_ID} AND status IN ('pending', 'dispatched')""",
                    [(now, s, collector) for s in sources],
                )
            finally:
                cur.close()

    @profiler.profile
    def reset_stale(self, collectors, keep=None) -> dict[str, list[str]]:
        keep = keep or {}
        reset = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                for c in collectors:
                    rows = cur.execute(
                        f"""UPDATE collection_status SET status = 'pending'
                        WHERE collector_id = {COLLECTOR_ID} AND status = 'dispatched'
                        AND source_id NOT IN (SELECT s.id FROM json_each(?) AS j JOIN sources AS s ON s.source = j.value)
                        RETURNING (SELECT source FROM sources WHERE id = source_id)""",
                        (c, json.dumps(sorted(keep.get(c, ())))),
                    ).fetchall()
                    if rows:
                        reset[c] = [row[0] for row in rows]
            finally:
                cur.close()
        changed = sum(len(sources) for sources in reset.values())
        if changed:
            AppLogger.info(f"[DB] Reset {changed} stale dispatched entries")
        return reset

    @profiler.profile
    def delete_orphans(self) -> bool:
        AppLogger.debug("CLEANING UP DATABASE")
        try:
            with self._write_lock:
                cur = self.conn.cursor()
                try:
                    cur.execute("DELETE FROM collection_status WHERE source_id NOT IN (SELECT id FROM sources)")
                    cur.execute("DELETE FROM meta_info WHERE file_id NOT IN (SELECT id FROM files)")
                    cur.execute("DELETE FROM tags WHERE hash_id NOT IN (SELECT hash_id FROM sources)")
                    for sql in UNREFERENCED_SQL:
                        cur.execute(sql)

                    self.conn.commit()

                    AppLogger.debug("RUNNING VACUUM")
                    cur.execute("VACUUM")
                    AppLogger.debug("RUNNING ANALYZE")
                    cur.execute("ANALYZE")
                    self.conn.commit()
                finally:
                    cur.close()
        except Exception as e:
            AppLogger.warning(f"DATABASE CLEANUP FAILED: {e}", exc=e)
            return False
        self.checkpoint()
        return True

    @staticmethod
    def _source_scopes(sources: Sequence[str] | None, prefixes: Sequence[str] | None):
        if sources:
            for chunk in chunked(dict.fromkeys(s for s in sources if s)):
                yield f"source IN ({placeholders(chunk)})", chunk
        elif prefixes:
            for prefix in dict.fromkeys(p for p in prefixes if p):
                yield source_tree_condition(prefix)

    def _delete_keys_cur(self, cur, keys: list[str]) -> tuple[int, int]:
        meta_deleted = tags_deleted = 0
        for chunk in chunked(keys):
            cur.execute(f"DELETE FROM meta_info WHERE {_keys_in(chunk)} AND locked = 0", chunk)
            meta_deleted += cur.execute("SELECT changes()").fetchone()[0]
            cur.execute(f"DELETE FROM tags WHERE {_keys_in(chunk)} AND locked = 0", chunk)
            tags_deleted += cur.execute("SELECT changes()").fetchone()[0]
        return meta_deleted, tags_deleted

    def _delete_collection_cur(self, cur, collector: str | None, sources: Sequence[str] | None, prefixes: Sequence[str] | None, *, drop_status: bool) -> tuple[int, int, int]:
        key_clause = scoped_key_clause = ""
        key_arg = []
        if collector:
            collector_keys = "key_id IN (SELECT id FROM keys WHERE key LIKE ? ESCAPE '\\')"
            key_clause, scoped_key_clause, key_arg = f" AND {collector_keys}", f" AND +{collector_keys}", [f"{escape_like(collector)}.%"]
        child_clause = "source_extension = ?" if collector else "source_extension IS NOT NULL"
        child_arg = [collector] if collector else []
        cs_clause = f" AND collector_id = {COLLECTOR_ID}" if collector else ""
        cs_arg = [collector] if collector else []
        meta_deleted = tags_deleted = child_deleted = 0
        scopes = list(self._source_scopes(sources, prefixes))
        if scopes:
            for source_filter, filter_args in scopes:
                scoped_sources = _source_ids(source_filter)
                cur.execute(f"DELETE FROM meta_info WHERE locked = 0{scoped_key_clause} AND file_id IN (SELECT id FROM files WHERE source_id IN ({scoped_sources}))", key_arg + filter_args)
                meta_deleted += cur.execute("SELECT changes()").fetchone()[0]
                cur.execute(f"DELETE FROM tags WHERE locked = 0{scoped_key_clause} AND hash_id IN (SELECT hash_id FROM sources WHERE {source_filter})", key_arg + filter_args)
                tags_deleted += cur.execute("SELECT changes()").fetchone()[0]
                cur.execute(f"DELETE FROM files WHERE {child_clause} AND source_id IN ({scoped_sources})", child_arg + filter_args)
                child_deleted += cur.execute("SELECT changes()").fetchone()[0]
                if drop_status:
                    cur.execute(f"DELETE FROM collection_status WHERE source_id IN ({scoped_sources}){cs_clause}", filter_args + cs_arg)
        else:
            cur.execute(f"DELETE FROM meta_info WHERE locked = 0{key_clause}", key_arg)
            meta_deleted = cur.execute("SELECT changes()").fetchone()[0]
            cur.execute(f"DELETE FROM tags WHERE locked = 0{key_clause}", key_arg)
            tags_deleted = cur.execute("SELECT changes()").fetchone()[0]
            cur.execute(f"DELETE FROM files WHERE {child_clause}", child_arg)
            child_deleted = cur.execute("SELECT changes()").fetchone()[0]
            if drop_status:
                cur.execute(f"DELETE FROM collection_status WHERE 1{cs_clause}", cs_arg)
        return meta_deleted, tags_deleted, child_deleted

    def _mark_pending_cur(self, cur, collector: str | None, sources: Sequence[str] | None, prefixes: Sequence[str] | None) -> dict[str, int]:
        collector_clause = f" AND collector_id = {COLLECTOR_ID}" if collector else ""
        collector_args = [collector] if collector else []
        scopes = [(f" AND source_id IN ({_source_ids(source_filter)})", list(filter_args)) for source_filter, filter_args in self._source_scopes(sources, prefixes)] or [("", [])]
        counts: Counter[str] = Counter()
        for scope_clause, scope_args in scopes:
            where = f"status != 'pending'{scope_clause}{collector_clause}"
            args = scope_args + collector_args
            counts.update(dict(cur.execute(f"SELECT c.name, COUNT(*) FROM collection_status JOIN collectors AS c ON c.id = collector_id WHERE {where} GROUP BY c.name", args).fetchall()))
            cur.execute(f"UPDATE collection_status SET status = 'pending', collected_at = NULL WHERE {where}", args)
        return dict(counts)

    @staticmethod
    def _scope_label(sources: Sequence[str] | None, prefixes: Sequence[str] | None) -> str:
        if sources:
            return f"{len(sources)} sources"
        if prefixes:
            return f"{len(prefixes)} folders"
        return "all sources"

    def reset_collection(
        self,
        collector: str | None = None,
        sources: Sequence[str] | None = None,
        prefixes: Sequence[str] | None = None,
        keys: Sequence[str] | None = None,
        *,
        delete: bool = False,
        re_collect: bool = True,
    ) -> tuple[int, int, int, dict[str, int]]:
        sources = [s for s in sources if s] or None if sources else None
        prefixes = [p for p in prefixes if p] or None if prefixes else None
        if delete and collector is None and not sources and not prefixes:
            AppLogger.warning("[DB] reset_collection: refusing whole-DB delete without a collector or source scope; use forget to wipe a database. Deleting skipped.")
            delete = False
        meta_deleted = tags_deleted = child_deleted = 0
        pending: dict[str, int] = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                if keys:
                    km, kt = self._delete_keys_cur(cur, list(keys))
                    meta_deleted += km
                    tags_deleted += kt
                if delete:
                    dm, dt, child_deleted = self._delete_collection_cur(cur, collector, sources, prefixes, drop_status=not re_collect)
                    meta_deleted += dm
                    tags_deleted += dt
                if re_collect:
                    pending = self._mark_pending_cur(cur, collector, sources, prefixes)
            finally:
                cur.close()
        AppLogger.info(
            f"[DB] Reset collection: collector={collector or '*'}, {self._scope_label(sources, prefixes)}, keys={len(keys) if keys else 0}, delete={delete}, re_collect={re_collect}, children={child_deleted}, meta={meta_deleted}, tags={tags_deleted}, pending={sum(pending.values())}"
        )
        self._report_pending(pending)
        return meta_deleted, tags_deleted, child_deleted, pending

    def delete_all_sources(self) -> int:
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                cur.execute("DELETE FROM sources")
                affected = cur.execute("SELECT changes()").fetchone()[0]
            finally:
                cur.close()
        AppLogger.debug(f"[DB] Deleted all sources (forget whole DB): {affected}")
        return affected

    def apply_user_kv(
        self,
        paths: Sequence[str],
        upserts: list[tuple[str, str, float | None, int]],
        deletes: list[str],
        *,
        scope: str = "tag",
        lock_only: bool = False,
        renames: list[tuple[str, str, str, float | None, int]] | None = None,
    ) -> dict[str, tuple[str, list[str], list[str]]]:
        renames = list(renames or [])
        if not paths or (not upserts and not deletes and not renames):
            return {}
        scope = normalize_data_scope(scope, allow_all=True)
        if scope == SCOPE_ALL:
            if upserts or renames or lock_only:
                raise ValueError("scope='*' only supports key deletion")
            return self._delete_user_kv_all_scopes(paths, deletes)
        spec = scope_spec(scope)
        table = spec.table
        target_col = spec.target_column
        upsert_sql = _SQL_UPSERT_USER_KV[scope]
        valid_renames = [rename for rename in renames if rename[0] and rename[1] and rename[0] != rename[1]]
        results: dict[str, tuple[str, list[str], list[str]]] = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                target_by_path = self._resolve_user_kv_targets(cur, scope, paths)
                paths_list = list(paths)
                missing = [p for p in paths_list if p not in target_by_path]
                if missing:
                    reason = "file_hash" if scope == SCOPE_TAG else "path"
                    AppLogger.warning(f"[DB] apply_user_kv: {len(missing)} paths have no {reason} (skipped)")
                upsert_keys = [k for (k, _v, _vn, _lk) in upserts]
                if target_by_path:
                    self._register(cur, "keys", chain((new_key for _, new_key, *_ in valid_renames), () if lock_only else upsert_keys))
                for path, (target, target_id) in target_by_path.items():
                    applied: list[str] = []
                    deleted: list[str] = []
                    for old_key, new_key, value, value_num, locked in valid_renames:
                        exists = cur.execute(
                            f"SELECT 1 FROM {table} WHERE {target_col} = ? AND key_id = {KEY_ID}",
                            (target_id, new_key),
                        ).fetchone()
                        if exists:
                            AppLogger.warning(f"[DB] apply_user_kv: rename collision skipped {old_key}->{new_key}")
                            continue
                        cur.execute(
                            f"UPDATE {table} SET key_id = {KEY_ID}, value = ?, value_num = ?, locked = ? WHERE {target_col} = ? AND key_id = {KEY_ID}",
                            (new_key, value, value_num, locked, target_id, old_key),
                        )
                        if cur.execute("SELECT changes()").fetchone()[0] > 0:
                            applied.append(new_key)
                            deleted.append(old_key)
                    if upserts:
                        if lock_only:
                            for k, _v, _vn, lk in upserts:
                                cur.execute(
                                    f"UPDATE {table} SET locked = ? WHERE {target_col} = ? AND key_id = {KEY_ID}",
                                    (lk, target_id, k),
                                )
                                if cur.execute("SELECT changes()").fetchone()[0] > 0:
                                    applied.append(k)
                        else:
                            cur.executemany(upsert_sql, [(target_id, k, v, vn, lk) for (k, v, vn, lk) in upserts])
                            applied.extend(upsert_keys)
                    if deletes:
                        deleted.extend(self._delete_target_keys(cur, table, target_col, target_id, deletes))
                    results[path] = (target, applied, deleted)
            finally:
                cur.close()
        label = "Tags" if scope == SCOPE_TAG else "Meta info"
        AppLogger.info(f"[DB] {label} {'locks ' if lock_only else ''}updated: {_user_kv_summary(results)}")
        return results

    @staticmethod
    def _delete_target_keys(cur, table: str, target_col: str, target_id: int, keys: list[str]) -> list[str]:
        cur.execute(f"DELETE FROM {table} WHERE {target_col} = ? AND {_keys_in(keys)} AND locked = 0", [target_id, *keys])
        if cur.execute("SELECT changes()").fetchone()[0] == 0:
            return []
        return [key for key in keys if key not in FileDB._kept_target_keys(cur, table, target_col, target_id, keys)]

    @staticmethod
    def _kept_target_keys(cur, table: str, target_col: str, target_id: int, keys: list[str]) -> set[str]:
        rows = cur.execute(
            f"SELECT k.key FROM {table} AS t JOIN keys AS k ON k.id = t.key_id WHERE t.{target_col} = ? AND k.key IN ({placeholders(keys)})",
            [target_id, *keys],
        )
        return {key for (key,) in rows}

    def _delete_user_kv_all_scopes(self, paths: Sequence[str], deletes: list[str]) -> dict[str, tuple[str, list[str], list[str]]]:
        deletes = [str(key).strip() for key in deletes if str(key).strip()]
        if not paths or not deletes:
            return {}
        paths_list = list(paths)
        results: dict[str, tuple[str, list[str], list[str]]] = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                targets = {scope: self._resolve_user_kv_targets(cur, scope, paths_list) for scope in (SCOPE_TAG, SCOPE_META_INFO)}
                for path in paths_list:
                    remaining_any: set[str] = set()
                    found = [(scope, targets[scope][path]) for scope in (SCOPE_TAG, SCOPE_META_INFO) if path in targets[scope]]
                    for scope, (_, target_id) in found:
                        spec = scope_spec(scope)
                        cur.execute(f"DELETE FROM {spec.table} WHERE {spec.target_column} = ? AND {_keys_in(deletes)} AND locked = 0", [target_id, *deletes])
                        remaining_any |= self._kept_target_keys(cur, spec.table, spec.target_column, target_id, deletes)
                    if found:
                        deleted = [key for key in deletes if key not in remaining_any]
                        results[path] = (found[0][1][0], [], sorted(deleted))
            finally:
                cur.close()
        AppLogger.info(f"[DB] Tags and meta info updated: {_user_kv_summary(results)}")
        return results

    def convert_key_scope(self, key: str, to_scope: str) -> dict[str, int | str | list[str] | dict[str, str]]:
        key = str(key or "").strip()
        if not key:
            raise ValueError("key must not be empty")
        to_scope = normalize_data_scope(to_scope)
        conversion = conversion_spec(to_scope)
        from_scope = conversion.from_scope
        affected_rows: list[tuple[str, str | None]] = []
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                affected_rows = [(str(path), str(target_id) if target_id else None) for path, target_id in cur.execute(conversion.affected_rows_sql, (key,)).fetchall()]
                cur.execute(conversion.insert_sql, (key,))
                upserted = cur.execute("SELECT changes()").fetchone()[0]
                cur.execute(conversion.delete_sql, (key,))
                source_deleted = cur.execute("SELECT changes()").fetchone()[0]
            finally:
                cur.close()
        affected_paths: list[str] = []
        targets: dict[str, str] = {}
        seen_paths: set[str] = set()
        for path, file_hash in affected_rows:
            if not path or path in seen_paths:
                continue
            seen_paths.add(path)
            affected_paths.append(path)
            if file_hash:
                targets[path] = file_hash
        AppLogger.info(f"[DB] Key scope converted: {key} {from_scope} -> {to_scope}, {len(affected_paths)} files")
        return {
            "key": key,
            "from_scope": from_scope,
            "to_scope": to_scope,
            "upserted": int(upserted),
            "source_deleted": int(source_deleted),
            "paths": affected_paths,
            "targets": targets,
        }

    @staticmethod
    def _resolve_user_kv_targets(cur, scope: str, paths: Sequence[str]) -> dict[str, tuple[str, int]]:
        result: dict[str, tuple[str, int]] = {}
        for chunk in chunked(paths):
            ph = placeholders(chunk)
            if scope == SCOPE_TAG:
                rows = cur.execute(
                    f"""SELECT f.path, h.file_hash, s.hash_id
                    FROM files AS f
                    JOIN sources AS s ON s.id = f.source_id
                    JOIN hashes AS h ON h.id = s.hash_id
                    WHERE f.path IN ({ph})""",
                    chunk,
                ).fetchall()
            else:
                rows = cur.execute(f"SELECT path, path, id FROM files WHERE path IN ({ph})", chunk).fetchall()
            for path, target, target_id in rows:
                if target:
                    result[path] = (target, target_id)
        return result

    def find_sources_with_trigger_keys(self, trigger_keys: tuple[str, ...], parser_status_name: str) -> list[str]:
        if not trigger_keys:
            return []
        source_columns, meta_keys = _split_trigger_keys(trigger_keys)
        found: list[str] = []
        unprocessed = f"NOT IN (SELECT source_id FROM collection_status WHERE collector_id = {COLLECTOR_ID})"
        cur = self.read_conn.cursor()
        try:
            if meta_keys:
                cur.execute(
                    f"""SELECT s.source FROM meta_info mi
                    JOIN files f ON f.id = mi.file_id
                    JOIN sources s ON s.id = f.source_id
                    WHERE mi.{_keys_in(meta_keys)}
                    AND s.id {unprocessed}
                    UNION
                    SELECT s.source FROM tags t
                    JOIN sources s ON s.hash_id = t.hash_id
                    WHERE t.{_keys_in(meta_keys)}
                    AND s.id {unprocessed}""",
                    meta_keys + [parser_status_name] + meta_keys + [parser_status_name],
                )
                found.extend(row[0] for row in cur.fetchall())
            if source_columns:
                cur.execute(f"SELECT s.source FROM sources s WHERE s.id {unprocessed}", (parser_status_name,))
                found.extend(row[0] for row in cur.fetchall())
        finally:
            cur.close()
        return list(dict.fromkeys(found))

    def get_trigger_metadata(self, sources: list[str], trigger_keys: tuple[str, ...]) -> dict[str, dict[str, str]]:
        if not sources or not trigger_keys:
            return {}
        source_columns, meta_keys = _split_trigger_keys(trigger_keys)
        result: dict[str, dict[str, str]] = {}
        column_sql = ", ".join("h.file_hash" if column == "file_hash" else f"s.{column}" for column in source_columns)
        cur = self.read_conn.cursor()
        try:
            for chunk in chunked(sources):
                src_ph = placeholders(chunk)
                if meta_keys:
                    cur.execute(
                        f"""SELECT f.path, k.key, mi.value FROM files f
                        CROSS JOIN meta_info mi ON mi.file_id = f.id
                        JOIN keys k ON k.id = mi.key_id
                        WHERE f.path IN ({src_ph}) AND mi.{_keys_in(meta_keys)}""",
                        chunk + meta_keys,
                    )
                    for path, key, value in cur.fetchall():
                        result.setdefault(path, {})[key] = value
                    cur.execute(
                        f"""SELECT f.path, k.key, t.value FROM files f
                        CROSS JOIN sources s ON s.id = f.source_id
                        CROSS JOIN tags t ON t.hash_id = s.hash_id
                        JOIN keys k ON k.id = t.key_id
                        WHERE f.path IN ({src_ph}) AND t.{_keys_in(meta_keys)}""",
                        chunk + meta_keys,
                    )
                    for path, key, value in cur.fetchall():
                        result.setdefault(path, {})[key] = value
                if source_columns:
                    cur.execute(f"SELECT s.source, {column_sql} FROM sources s JOIN hashes h ON h.id = s.hash_id WHERE s.source IN ({src_ph})", chunk)
                    for row in cur.fetchall():
                        values = result.setdefault(row[0], {})
                        for index, column in enumerate(source_columns, start=1):
                            if row[index] is not None:
                                values[column] = str(row[index])
        finally:
            cur.close()
        return result
