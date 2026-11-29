from __future__ import annotations
import json
import os
import shutil
import sqlite3
import threading
import time
from bisect import bisect_right
from collections import Counter
from itertools import chain, islice
from pathlib import Path
from collections.abc import Callable, Iterable, Sequence

from .db_utils import apply_read_pragmas, apply_write_pragmas, connect_with_retry, escape_like
from .key_value import SCOPE_ALL, SCOPE_META_INFO, SCOPE_TAG, conversion_spec, normalize_data_scope, scope_spec
from .query import path_prefix_bounds, path_prefix_condition
from ...constants import VIRTUAL_PATH_SEPARATOR
from ..common.paths import child_prefix
from ..common.virtual_paths import display_name
from ..profiling import profiler
from ..logs import AppLogger

PeerFinder = Callable[[sqlite3.Cursor, list[str]], dict[str, set[str]]]
PEER_CHUNK = 900

OPEN_BUSY_TIMEOUT_SECONDS = 120.0
WRITE_BUSY_TIMEOUT_SECONDS = 3.0

_TABLES = (
    ("hash_index", (), "CREATE TABLE IF NOT EXISTS hash_index (file_hash TEXT PRIMARY KEY)"),
    (
        "sources",
        ("hash_index",),
        """CREATE TABLE IF NOT EXISTS sources (
        source TEXT PRIMARY KEY,
        file_hash TEXT NOT NULL,
        size INTEGER,
        modified REAL,
        created REAL,
        collected REAL,
        FOREIGN KEY(file_hash) REFERENCES hash_index(file_hash) ON DELETE CASCADE
    )""",
    ),
    (
        "files",
        ("sources",),
        """CREATE TABLE IF NOT EXISTS files (
        path TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        name TEXT,
        aspect_ratio REAL,
        source_extension TEXT,
        FOREIGN KEY(source) REFERENCES sources(source) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    ),
    (
        "meta_info",
        ("files",),
        """CREATE TABLE IF NOT EXISTS meta_info (
        path TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT,
        value_num REAL,
        locked INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(path, key),
        FOREIGN KEY(path) REFERENCES files(path) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    ),
    (
        "tags",
        ("hash_index",),
        """CREATE TABLE IF NOT EXISTS tags (
        file_hash TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT,
        value_num REAL,
        locked INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(file_hash, key),
        FOREIGN KEY(file_hash) REFERENCES hash_index(file_hash) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    ),
    (
        "collection_status",
        ("sources",),
        """CREATE TABLE IF NOT EXISTS collection_status (
        source TEXT NOT NULL,
        collector TEXT NOT NULL,
        status TEXT DEFAULT 'pending',
        collected_at REAL,
        PRIMARY KEY(source, collector),
        FOREIGN KEY(source) REFERENCES sources(source) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    ),
)

_VIEWS = (
    (
        "files_full",
        """CREATE VIEW files_full AS
        SELECT i.path, i.name, i.source, i.aspect_ratio, i.source_extension,
               s.file_hash, s.size, s.modified, s.created, s.collected
        FROM files i JOIN sources s ON s.source = i.source""",
    ),
)

_INDEXES_SQL = """
    DROP INDEX IF EXISTS idx_meta_info_key_value;
    DROP INDEX IF EXISTS idx_tags_key_value;
    CREATE INDEX IF NOT EXISTS idx_sources_file_hash ON sources(file_hash);
    CREATE INDEX IF NOT EXISTS idx_files_source ON files(source);
    CREATE INDEX IF NOT EXISTS idx_files_source_extension ON files(source_extension, source);
    CREATE INDEX IF NOT EXISTS idx_files_name ON files(name);
    CREATE INDEX IF NOT EXISTS idx_meta_info_key_fid ON meta_info(key, path);
    CREATE INDEX IF NOT EXISTS idx_meta_info_key_num ON meta_info(key, value_num);
    CREATE INDEX IF NOT EXISTS idx_tags_key_fid ON tags(key, file_hash);
    CREATE INDEX IF NOT EXISTS idx_tags_key_num ON tags(key, value_num);
    CREATE INDEX IF NOT EXISTS idx_sources_modified ON sources(modified);
    CREATE INDEX IF NOT EXISTS idx_sources_created ON sources(created);
    CREATE INDEX IF NOT EXISTS idx_sources_collected ON sources(collected);
    CREATE INDEX IF NOT EXISTS idx_sources_size ON sources(size);
    CREATE INDEX IF NOT EXISTS idx_cs_collector_status ON collection_status(collector, status);
"""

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


def _chunked(values: Iterable, size: int = 900):
    iterator = iter(values)
    while chunk := list(islice(iterator, size)):
        yield chunk


def read_existing_sources(conn: sqlite3.Connection) -> dict[str, tuple[float, int]]:
    cur = conn.cursor()
    try:
        cur.execute("SELECT source, modified, size FROM sources")
        return {source: (mtime, size) for source, mtime, size in cur.fetchall()}
    finally:
        cur.close()


def count_pending_sources(conn: sqlite3.Connection, collector: str) -> int:
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM collection_status WHERE collector = ? AND status = 'pending'", (collector,))
        return cur.fetchone()[0]
    finally:
        cur.close()


_SQL_INSERT_PENDING = """INSERT INTO collection_status (source, collector, status, collected_at)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(source, collector) DO UPDATE SET
        status       = 'pending',
        collected_at = NULL
    WHERE collection_status.status != 'pending'"""


def read_pending_sources(conn: sqlite3.Connection, collector: str, limit: int) -> list[tuple[str, float, int, str]]:
    cur = conn.cursor()
    try:
        cur.execute(
            """SELECT cs.source, s.modified, s.size, s.file_hash
            FROM collection_status cs
            JOIN sources s ON s.source = cs.source
            WHERE cs.collector = ? AND cs.status = 'pending'
            LIMIT ?""",
            (collector, limit),
        )
        return cur.fetchall()
    finally:
        cur.close()


_SQL_UPSERT_SOURCES = """INSERT INTO sources (source, file_hash, size, modified, created, collected)
    VALUES (?, ?, ?, ?, ?, ?)
    ON CONFLICT(source) DO UPDATE SET
        file_hash = excluded.file_hash,
        size      = excluded.size,
        modified  = excluded.modified,
        created   = excluded.created,
        collected = COALESCE(sources.collected, excluded.collected)"""

_SQL_UPSERT_FILES_COALESCE = """INSERT INTO files (path, source, name, aspect_ratio, source_extension)
    VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(path) DO UPDATE SET
        source       = excluded.source,
        name         = COALESCE(excluded.name, files.name),
        aspect_ratio = COALESCE(excluded.aspect_ratio, files.aspect_ratio),
        source_extension = excluded.source_extension"""

_SQL_UPSERT_META = """INSERT INTO meta_info (path, key, value, value_num)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(path, key) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num
    WHERE meta_info.locked = 0"""

_SQL_UPSERT_SOURCE_TAGS = """INSERT INTO tags (file_hash, key, value, value_num)
    SELECT file_hash, ?, ?, ? FROM sources WHERE source = ?
    ON CONFLICT(file_hash, key) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num
    WHERE tags.locked = 0"""

_SQL_UPSERT_USER_TAGS = """INSERT INTO tags (file_hash, key, value, value_num, locked)
    VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(file_hash, key) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num,
        locked    = excluded.locked"""

_SQL_UPSERT_USER_META = """INSERT INTO meta_info (path, key, value, value_num, locked)
    VALUES (?, ?, ?, ?, ?)
    ON CONFLICT(path, key) DO UPDATE SET
        value     = excluded.value,
        value_num = excluded.value_num,
        locked    = excluded.locked"""

_SQL_UPSERT_COLLECTION_STATUS = """INSERT INTO collection_status (source, collector, status, collected_at)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(source, collector) DO UPDATE SET
        status       = excluded.status,
        collected_at = excluded.collected_at
    WHERE collection_status.status != 'pending'"""

_SQL_REQUEUED_SOURCES = """SELECT cs.source, cs.collector FROM json_each(?) AS j
    JOIN collection_status AS cs
        ON cs.source = json_extract(j.value, '$[0]') AND cs.collector = json_extract(j.value, '$[1]')
    WHERE cs.status = 'pending'"""

_SQL_QUEUE_PEERS = """INSERT INTO collection_status (source, collector, status, collected_at)
    SELECT source, ?, 'pending', NULL FROM sources WHERE source IN (SELECT value FROM json_each(?))
    ON CONFLICT(source, collector) DO UPDATE SET
        status       = 'pending',
        collected_at = NULL
    WHERE collection_status.status != 'pending'"""

_EXPECTED_SIGNATURES: dict[str, frozenset] = {}


def _table_signature(conn, name):
    rows = conn.execute(f"PRAGMA table_info('{name}')").fetchall()
    if not rows:
        return None
    return frozenset((r[1], r[2], r[3], r[4], r[5]) for r in rows)


def _expected_table_signature(name, create_sql):
    if name not in _EXPECTED_SIGNATURES:
        tmp = sqlite3.connect(":memory:")
        try:
            tmp.execute(create_sql)
            _EXPECTED_SIGNATURES[name] = _table_signature(tmp, name)
        finally:
            tmp.close()
    return _EXPECTED_SIGNATURES[name]


def schema_columns(name: str) -> frozenset[str]:
    create_sql = next(sql for table, _, sql in _TABLES if table == name)
    return frozenset(column for column, *_ in _expected_table_signature(name, create_sql))


def _table_columns(conn, name):
    return [row[1] for row in conn.execute(f"PRAGMA table_info('{name}')").fetchall()]


def _quote_identifier(name: str) -> str:
    return f'"{name.replace(chr(34), chr(34) * 2)}"'


class FileDB:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.backup_path = self.db_path.with_suffix(".bak")
        self.conn: sqlite3.Connection | None = None
        self.read_conn: sqlite3.Connection | None = None
        self._write_lock = threading.Lock()
        self.peer_finder: PeerFinder | None = None
        self.on_peers_queued: Callable[[dict[str, int]], None] | None = None

    @profiler.profile
    def start(self):
        opening = time.perf_counter()
        self.conn = connect_with_retry(self.db_path, timeout=OPEN_BUSY_TIMEOUT_SECONDS, check_same_thread=False)
        apply_write_pragmas(self.conn)
        self.conn.execute(f"PRAGMA busy_timeout={int(WRITE_BUSY_TIMEOUT_SECONDS * 1000)}")
        waited = time.perf_counter() - opening
        if waited > WRITE_BUSY_TIMEOUT_SECONDS:
            AppLogger.debug(f"waited {waited:.1f}s for {self.db_path.name} to be free before opening it")
        uri = Path(self.db_path).resolve().as_uri()
        self.read_conn = connect_with_retry(f"{uri}?mode=ro", timeout=1.0, uri=True, check_same_thread=False)
        apply_read_pragmas(self.read_conn)

    @profiler.profile
    def close(self):
        self.try_checkpoint()
        if self.conn:
            self.conn.close()
            self.conn = None
        if self.read_conn:
            self.read_conn.close()
            self.read_conn = None

    def get_writer_cursor(self):
        return self.conn.cursor()

    def get_reader_cursor(self):
        return self.read_conn.cursor()

    def try_checkpoint(self, mode: str = "TRUNCATE"):
        try:
            with self._write_lock:
                conn = self.conn or self.read_conn
                conn.execute(f"PRAGMA wal_checkpoint({mode})").close()
        except Exception as e:
            AppLogger.debug(f"wal_checkpoint({mode}) failed: {e}")

    @profiler.profile
    def initialize_database(self):
        try:
            if not self._integrity_check():
                raise sqlite3.DatabaseError("Integrity check failed.")
        except sqlite3.DatabaseError as e:
            AppLogger.warning(f"DB corrupted: {e}", exc=e)
            self._backup_and_recreate()
        self._ensure_schema()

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

    @profiler.profile
    def _ensure_schema(self):
        self._ensure_compatible_schema_migrations()
        changed = self._detect_changed_tables()
        for name, _ in reversed(_VIEWS):
            self.conn.execute(f"DROP VIEW IF EXISTS {name}")
        if changed:
            AppLogger.info(f"[Schema] Recreating tables: {changed}")
            self._recreate_tables(changed)
        self.conn.execute("PRAGMA foreign_keys=ON")
        for _, _, sql in _TABLES:
            self.conn.execute(sql)
        self.conn.commit()
        for _, sql in _VIEWS:
            self.conn.execute(sql)
        self.conn.commit()
        self.conn.executescript(_INDEXES_SQL)

    def _ensure_compatible_schema_migrations(self):
        self._add_missing_column("files", "source_extension", "source_extension TEXT")
        self._add_missing_column("meta_info", "locked", "locked INTEGER NOT NULL DEFAULT 0")
        self._add_missing_column("tags", "locked", "locked INTEGER NOT NULL DEFAULT 0")

    def _add_missing_column(self, table: str, column: str, column_sql: str):
        row = self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        if not row:
            return
        columns = {r[1] for r in self.conn.execute(f"PRAGMA table_info('{table}')").fetchall()}
        if column in columns:
            return
        self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column_sql}")
        self.conn.commit()
        AppLogger.info(f"[Schema] Added {table}.{column}")

    def _detect_changed_tables(self):
        changed = set()
        for name, _, create_sql in _TABLES:
            actual = _table_signature(self.conn, name)
            if actual is None:
                continue
            if actual != _expected_table_signature(name, create_sql):
                changed.add(name)
        for name, deps, _ in _TABLES:
            if name not in changed and any(d in changed for d in deps):
                changed.add(name)
        return changed

    def _recreate_tables(self, tables):
        ordered_tables = [name for name, _, _ in _TABLES if name in tables and _table_signature(self.conn, name) is not None]
        if not ordered_tables:
            return

        backup_names = {name: f"__old__{name}" for name in ordered_tables}
        self.conn.execute("PRAGMA foreign_keys=OFF")
        isolation_level = self.conn.isolation_level
        self.conn.isolation_level = None
        try:
            self.conn.execute("BEGIN")
            try:
                for name in reversed(ordered_tables):
                    backup_name = backup_names[name]
                    self.conn.execute(f"DROP TABLE IF EXISTS {_quote_identifier(backup_name)}")
                    self.conn.execute(f"ALTER TABLE {_quote_identifier(name)} RENAME TO {_quote_identifier(backup_name)}")

                for _, _, sql in _TABLES:
                    self.conn.execute(sql)

                for name in ordered_tables:
                    backup_name = backup_names[name]
                    columns = [column for column in _table_columns(self.conn, backup_name) if column in set(_table_columns(self.conn, name))]
                    if columns:
                        columns_sql = ", ".join(_quote_identifier(column) for column in columns)
                        self.conn.execute(f"INSERT INTO {_quote_identifier(name)} ({columns_sql}) SELECT {columns_sql} FROM {_quote_identifier(backup_name)}")

                for name in reversed(ordered_tables):
                    self.conn.execute(f"DROP TABLE IF EXISTS {_quote_identifier(backup_names[name])}")

                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
        finally:
            self.conn.isolation_level = isolation_level
            self.conn.execute("PRAGMA foreign_keys=ON")

    @profiler.profile
    def load_existing_sources(self) -> dict[str, tuple[float, int]]:
        try:
            return read_existing_sources(self.read_conn)
        except Exception as e:
            AppLogger.warning(f"Failed to load previous data from DB: {e}", exc=e)
            return {}

    def _collect_peers(self, cur, sources: Iterable[str], found: dict[str, set[str]], deleted: Callable[[str], bool] | None = None):
        if self.peer_finder is None:
            return
        for chunk in _chunked(sources, PEER_CHUNK):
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
        for name, sources in found.items():
            cur.execute(_SQL_QUEUE_PEERS, (name, json.dumps(list(sources))))
            if cur.rowcount > 0:
                counts[name] = cur.rowcount
        if counts:
            AppLogger.debug(f"[DB] Re-queued peers: {', '.join(f'{name}={count}' for name, count in counts.items())}")
        return counts

    def _report_queued_peers(self, counts: dict[str, int]):
        if counts and self.on_peers_queued is not None:
            self.on_peers_queued(counts)

    @profiler.profile
    def delete_sources_by_paths(self, paths: Sequence[str]) -> None:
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
        self._report_queued_peers(queued)

    @profiler.profile
    def delete_sources_by_path_prefixes(self, paths: Sequence[str]) -> None:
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
        self._report_queued_peers(queued)

    @profiler.profile
    def rename_paths(self, pairs: Sequence[tuple[str, str]]) -> list[str]:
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
                    for old_path, new_path in path_map.items():
                        if old_path != new_path:
                            cur.execute("UPDATE files SET path = ? WHERE path = ?", (new_path, old_path))
                    cur.executemany(
                        "UPDATE files SET name = ? WHERE path = ?",
                        [(display_name(new_path), new_path) for new_path in path_map.values()],
                    )
                self._collect_peers(cur, new_paths, found)
                queued = self._queue_peers(cur, found)
            finally:
                cur.close()
        self._report_queued_peers(queued)
        return missing

    def load_source_signatures(self, paths: Sequence[str]) -> dict[str, tuple[str, int | None]]:
        if not paths:
            return {}
        result: dict[str, tuple[str, int | None]] = {}
        cur = self.get_reader_cursor()
        try:
            unique_paths = list(dict.fromkeys(str(path) for path in paths if path))
            for start in range(0, len(unique_paths), 900):
                chunk = unique_paths[start : start + 900]
                placeholders = ",".join(["?"] * len(chunk))
                rows = cur.execute(
                    f"SELECT source, file_hash, size FROM sources WHERE source IN ({placeholders})",
                    chunk,
                ).fetchall()
                for source, file_hash, size in rows:
                    result[source] = (file_hash, size)
        finally:
            cur.close()
        return result

    @staticmethod
    def _renamed_file_paths(cur, old: str, new: str) -> dict[str, str]:
        prefix = old + VIRTUAL_PATH_SEPARATOR
        rows = cur.execute(
            "SELECT path FROM files WHERE source = ? AND (path = ? OR path LIKE ? ESCAPE '\\')",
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
    def _ensure_hash_indexes(cur, source_entries):
        file_hashes = {fid for _, fid, *_ in source_entries if fid}
        if file_hashes:
            cur.executemany(
                "INSERT OR IGNORE INTO hash_index (file_hash) VALUES (?)",
                [(h,) for h in file_hashes],
            )

    @staticmethod
    def _hash_changes(cur, source_entries) -> list[tuple[str, str, str]]:
        new_hash_by_path = {e[0]: e[1] for e in source_entries if e[0] and e[1]}
        old_hash_by_path: dict[str, str] = {}
        for chunk in _chunked(new_hash_by_path):
            ph = ",".join(["?"] * len(chunk))
            rows = cur.execute(f"SELECT source, file_hash FROM sources WHERE source IN ({ph})", chunk).fetchall()
            for src, fh in rows:
                if fh:
                    old_hash_by_path[src] = fh
        return [(p, new_hash_by_path[p], old) for p, old in old_hash_by_path.items() if new_hash_by_path[p] != old]

    @staticmethod
    def _migrate_tags(cur, migrations: list[tuple[str, str, str]]):
        if not migrations:
            return
        for _, new_hash, old_hash in migrations:
            cur.execute(
                """INSERT INTO tags (file_hash, key, value, value_num, locked)
                SELECT ?, key, value, value_num, locked FROM tags WHERE file_hash = ?
                ON CONFLICT(file_hash, key) DO NOTHING""",
                (new_hash, old_hash),
            )
        AppLogger.debug(f"[DB] Migrated tags for {len(migrations)} sources with content change")

    @staticmethod
    def _normalize_file_entries(image_entries):
        entries = []
        for entry in image_entries or []:
            n = len(entry)
            if n == 5:
                path, source, name, aspect, source_extension = entry
            elif n == 3:
                path, source, aspect = entry
                name = None
                source_extension = None
            else:
                raise ValueError(f"file entry must be (path, source, aspect) or (path, source, name, aspect, source_extension): got {entry!r}")
            if not name:
                name = display_name(path) if path else None
            entries.append((path, source, name, aspect, source_extension or None))
        return entries

    @staticmethod
    def _normalize_source_entries(source_entries):
        entries = []
        for entry in source_entries or []:
            n = len(entry)
            if n == 6:
                entries.append(tuple(entry))
            elif n == 4:
                src, fh, size, mtime = entry
                entries.append((src, fh, size, mtime, None, None))
            else:
                raise ValueError(f"source entry must be (source, file_hash, size, modified) or include (created, collected): got {entry!r}")
        return entries

    @profiler.profile
    def update_source_hashes(self, hash_updates: Sequence[tuple[str, str, str, str | None]]) -> list[str]:
        entries = [entry for entry in hash_updates or () if entry[0] and entry[1]]
        if not entries:
            return []
        base_hashes = {source: base_hash for source, _, _, base_hash in entries}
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
                self._ensure_hash_indexes(cur, migrations)
                self._migrate_tags(cur, migrations)
                cur.executemany(
                    "UPDATE sources SET file_hash = ? WHERE source = ?",
                    [(new_hash, path) for path, new_hash, _ in migrations],
                )
                self._collect_peers(cur, changed, found)
                queued = self._queue_peers(cur, found)
            finally:
                cur.close()
        self._report_queued_peers(queued)
        AppLogger.debug(f"[DB] Updated file_hash for {len(changed)} sources")
        return changed

    @profiler.profile
    def upsert_basic_sources(self, source_entries, image_entries, meta_info_entries=()):
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                source_entries = self._normalize_source_entries(source_entries)
                sources = [entry[0] for entry in source_entries]
                found: dict[str, set[str]] = {}
                self._collect_peers(cur, sources, found)
                self._ensure_hash_indexes(cur, source_entries)
                self._migrate_tags(cur, self._hash_changes(cur, source_entries))
                cur.executemany(_SQL_UPSERT_SOURCES, source_entries)
                image_entries = self._normalize_file_entries(image_entries)
                if image_entries:
                    cur.executemany(_SQL_UPSERT_FILES_COALESCE, image_entries)
                if meta_info_entries:
                    cur.executemany(_SQL_UPSERT_META, meta_info_entries)
                self._collect_peers(cur, sources, found)
                queued = self._queue_peers(cur, found)
            finally:
                cur.close()
        self._report_queued_peers(queued)

    @profiler.profile
    def upsert_collection_results(self, image_entries, meta_info_entries, tag_entries, collector_status_entries, *, cleanup: bool = True) -> int:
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
                if meta_info_entries:
                    cur.executemany(_SQL_UPSERT_META, meta_info_entries)
                if tag_entries:
                    cur.executemany(_SQL_UPSERT_SOURCE_TAGS, [(key, value, num, source) for source, key, value, num in tag_entries])
                if collector_status_entries:
                    cur.executemany(_SQL_UPSERT_COLLECTION_STATUS, collector_status_entries)
                if cleanup:
                    return self._delete_missing_source_extension_children(cur, image_entries, collector_status_entries)
                return 0
            finally:
                cur.close()

    @profiler.profile
    def cleanup_source_extension_children(self, image_entries, collector_status_entries) -> int:
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                entries = self._normalize_file_entries(image_entries)
                return self._delete_missing_source_extension_children(cur, entries, collector_status_entries)
            finally:
                cur.close()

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
                "SELECT path FROM files WHERE source = ? AND source_extension = ?",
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
            AppLogger.warning(f"[DB] Skipped results not in the database (deleted or moved while processing): {len(missing_sources)} sources, {len(missing_paths)} paths, e.g. {sample}")
        return image_entries, meta_info_entries, tag_entries, collector_status_entries

    @staticmethod
    def _existing_values(cur, table, column, values):
        found = set()
        for chunk in _chunked(values):
            placeholders = ",".join(["?"] * len(chunk))
            found.update(row[0] for row in cur.execute(f"SELECT {column} FROM {table} WHERE {column} IN ({placeholders})", chunk))
        return found

    @profiler.profile
    def insert_pending_collection(self, sources, collectors) -> dict[str, int]:
        counts: dict[str, int] = {}
        if not sources or not collectors:
            return counts
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                existing = None
                for collector in collectors:
                    entries = [(s, collector, "pending", None) for s in sources]
                    cur.execute("SAVEPOINT insert_pending")
                    try:
                        cur.executemany(_SQL_INSERT_PENDING, entries)
                        added = cur.rowcount
                    except sqlite3.IntegrityError:
                        cur.execute("ROLLBACK TO insert_pending")
                        if existing is None:
                            existing = self._existing_values(cur, "sources", "source", sources)
                        entries = [e for e in entries if e[0] in existing]
                        added = 0
                        if entries:
                            cur.executemany(_SQL_INSERT_PENDING, entries)
                            added = cur.rowcount
                    cur.execute("RELEASE insert_pending")
                    if added > 0:
                        counts[collector] = added
            finally:
                cur.close()
        return counts

    @profiler.profile
    def get_pending_sources(self, collector, limit=5000):
        return read_pending_sources(self.read_conn, collector, limit)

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
                for i in range(0, len(sources), 900):
                    chunk = sources[i : i + 900]
                    cur.executemany(
                        "UPDATE collection_status SET status = ? WHERE source = ? AND collector = ? AND status = ?",
                        [(new, s, collector, current) for s in chunk],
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
                for i in range(0, len(sources), 900):
                    chunk = sources[i : i + 900]
                    cur.executemany(
                        """UPDATE collection_status SET status = 'ok', collected_at = ?
                        WHERE source = ? AND collector = ? AND status IN ('pending', 'dispatched') """,
                        [(now, s, collector) for s in chunk],
                    )
            finally:
                cur.close()

    @profiler.profile
    def reset_stale_dispatched(self, collectors, keep=None) -> dict[str, list[str]]:
        keep = keep or {}
        reset = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                for c in collectors:
                    rows = cur.execute(
                        """UPDATE collection_status SET status = 'pending'
                        WHERE collector = ? AND status = 'dispatched'
                        AND source NOT IN (SELECT value FROM json_each(?))
                        RETURNING source""",
                        (c, json.dumps(sorted(keep.get(c, ())))),
                    ).fetchall()
                    if rows:
                        reset[c] = [row[0] for row in rows]
            finally:
                cur.close()
        changed = sum(len(sources) for sources in reset.values())
        if changed:
            AppLogger.debug(f"[DB] Reset {changed} stale dispatched entries to pending")
        return reset

    @profiler.profile
    def delete_orphan_records(self):
        AppLogger.debug("CLEANING UP DATABASE")
        try:
            with self._write_lock:
                cur = self.get_writer_cursor()
                try:
                    cur.execute("""
                        DELETE FROM collection_status
                        WHERE source NOT IN (SELECT source FROM sources)
                    """)
                    cur.execute("""
                        DELETE FROM meta_info
                        WHERE path NOT IN (SELECT path FROM files)
                    """)
                    cur.execute("""
                        DELETE FROM tags
                        WHERE file_hash NOT IN (SELECT file_hash FROM sources);
                    """)
                    cur.execute("""
                        DELETE FROM hash_index
                        WHERE file_hash NOT IN (SELECT file_hash FROM sources)
                        AND file_hash NOT IN (SELECT file_hash FROM tags);
                    """)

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
        else:
            self.try_checkpoint()
            AppLogger.info("[DB] Cleanup and optimize finished")

    @staticmethod
    def _source_scopes(sources: Sequence[str] | None, prefixes: Sequence[str] | None):
        if sources:
            seq = list(dict.fromkeys(s for s in sources if s))
            for i in range(0, len(seq), 900):
                chunk = seq[i : i + 900]
                placeholders = ",".join(["?"] * len(chunk))
                yield f"source IN ({placeholders})", list(chunk)
        elif prefixes:
            for prefix in dict.fromkeys(p for p in prefixes if p):
                yield source_tree_condition(prefix)

    def _delete_keys_cur(self, cur, keys: list[str]) -> tuple[int, int]:
        meta_deleted = tags_deleted = 0
        for i in range(0, len(keys), 900):
            chunk = keys[i : i + 900]
            placeholders = ",".join(["?"] * len(chunk))
            cur.execute(f"DELETE FROM meta_info WHERE key IN ({placeholders}) AND locked = 0", chunk)
            meta_deleted += cur.execute("SELECT changes()").fetchone()[0]
            cur.execute(f"DELETE FROM tags WHERE key IN ({placeholders}) AND locked = 0", chunk)
            tags_deleted += cur.execute("SELECT changes()").fetchone()[0]
        return meta_deleted, tags_deleted

    def _delete_collection_cur(self, cur, collector: str | None, sources: Sequence[str] | None, prefixes: Sequence[str] | None, *, drop_status: bool) -> tuple[int, int, int]:
        key_clause, key_arg = "", []
        if collector:
            key_clause, key_arg = " AND key LIKE ? ESCAPE '\\'", [f"{escape_like(collector)}.%"]
        child_clause = "source_extension = ?" if collector else "source_extension IS NOT NULL"
        child_arg = [collector] if collector else []
        cs_clause = " AND collector = ?" if collector else ""
        cs_arg = [collector] if collector else []
        meta_deleted = tags_deleted = child_deleted = 0
        scopes = list(self._source_scopes(sources, prefixes))
        if scopes:
            for source_filter, filter_args in scopes:
                cur.execute(f"DELETE FROM meta_info WHERE locked = 0{key_clause} AND path IN (SELECT path FROM files WHERE {source_filter})", key_arg + filter_args)
                meta_deleted += cur.execute("SELECT changes()").fetchone()[0]
                cur.execute(f"DELETE FROM tags WHERE locked = 0{key_clause} AND file_hash IN (SELECT file_hash FROM sources WHERE {source_filter})", key_arg + filter_args)
                tags_deleted += cur.execute("SELECT changes()").fetchone()[0]
                cur.execute(f"DELETE FROM files WHERE {child_clause} AND source IN (SELECT source FROM sources WHERE {source_filter})", child_arg + filter_args)
                child_deleted += cur.execute("SELECT changes()").fetchone()[0]
                if drop_status:
                    cur.execute(f"DELETE FROM collection_status WHERE ({source_filter}){cs_clause}", filter_args + cs_arg)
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
        collector_clause = " AND collector = ?" if collector else ""
        collector_args = [collector] if collector else []
        scopes = [(f" AND ({source_filter})", list(filter_args)) for source_filter, filter_args in self._source_scopes(sources, prefixes)] or [("", [])]
        counts: Counter[str] = Counter()
        for scope_clause, scope_args in scopes:
            where = f"status != 'pending'{scope_clause}{collector_clause}"
            args = scope_args + collector_args
            counts.update(dict(cur.execute(f"SELECT collector, COUNT(*) FROM collection_status WHERE {where} GROUP BY collector", args).fetchall()))
            cur.execute(f"UPDATE collection_status SET status = 'pending', collected_at = NULL WHERE {where}", args)
        return dict(counts)

    @staticmethod
    def _scope_label(sources: Sequence[str] | None, prefixes: Sequence[str] | None) -> str:
        if sources:
            return f"{len(sources)} sources"
        if prefixes:
            return f"{len(prefixes)} folders"
        return "all sources"

    def delete_keys(self, keys: list[str]) -> tuple[int, int]:
        if not keys:
            return 0, 0
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                meta_deleted, tags_deleted = self._delete_keys_cur(cur, keys)
            finally:
                cur.close()
        AppLogger.info(f"[DB] Deleted keys ({len(keys)}): meta={meta_deleted}, tags={tags_deleted}")
        return meta_deleted, tags_deleted

    def recollect(self, collector: str | None = None, sources: Sequence[str] | None = None, prefixes: Sequence[str] | None = None) -> int:
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                counts = self._mark_pending_cur(cur, collector, sources, prefixes)
            finally:
                cur.close()
        affected = sum(counts.values())
        AppLogger.info(f"[DB] Recollect reset: collector={collector or '*'}, {self._scope_label(sources, prefixes)}, affected={affected}")
        return affected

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

    def delete_meta_and_tags_by_keys(self, delete_entries: list[tuple[str, str | None, list[str], list[str]]]):
        if not delete_entries:
            return
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                for path, source, meta_keys, tag_keys in delete_entries:
                    if meta_keys:
                        placeholders = ",".join(["?"] * len(meta_keys))
                        cur.execute(
                            f"DELETE FROM meta_info WHERE path = ? AND key IN ({placeholders}) AND locked = 0",
                            [path] + list(meta_keys),
                        )
                    if source and tag_keys:
                        placeholders = ",".join(["?"] * len(tag_keys))
                        cur.execute(
                            f"""DELETE FROM tags WHERE file_hash = (SELECT file_hash FROM sources WHERE source = ?)
                            AND key IN ({placeholders}) AND locked = 0""",
                            [source] + list(tag_keys),
                        )
            finally:
                cur.close()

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
        upsert_sql = _SQL_UPSERT_USER_TAGS if scope == SCOPE_TAG else _SQL_UPSERT_USER_META
        results: dict[str, tuple[str, list[str], list[str]]] = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                target_by_path = self._resolve_user_kv_targets(cur, scope, paths)
                paths_list = list(paths)
                missing = [p for p in paths_list if p not in target_by_path]
                if missing:
                    reason = "file_hash" if target_col == "file_hash" else "path"
                    AppLogger.warning(f"[DB] apply_user_kv: {len(missing)} paths have no {reason} (skipped)")
                upsert_keys = [k for (k, _v, _vn, _lk) in upserts]
                for path, target_id in target_by_path.items():
                    applied: list[str] = []
                    deleted: list[str] = []
                    for old_key, new_key, value, value_num, locked in renames:
                        if not old_key or not new_key or old_key == new_key:
                            continue
                        exists = cur.execute(
                            f"SELECT 1 FROM {table} WHERE {target_col} = ? AND key = ?",
                            (target_id, new_key),
                        ).fetchone()
                        if exists:
                            AppLogger.warning(f"[DB] apply_user_kv: rename collision skipped {old_key}->{new_key}")
                            continue
                        cur.execute(
                            f"UPDATE {table} SET key = ?, value = ?, value_num = ?, locked = ? WHERE {target_col} = ? AND key = ?",
                            (new_key, value, value_num, locked, target_id, old_key),
                        )
                        if cur.execute("SELECT changes()").fetchone()[0] > 0:
                            applied.append(new_key)
                            deleted.append(old_key)
                    if upserts:
                        if lock_only:
                            for k, _v, _vn, lk in upserts:
                                cur.execute(
                                    f"UPDATE {table} SET locked = ? WHERE {target_col} = ? AND key = ?",
                                    (lk, target_id, k),
                                )
                                if cur.execute("SELECT changes()").fetchone()[0] > 0:
                                    applied.append(k)
                        else:
                            entries = [(target_id, k, v, vn, lk) for (k, v, vn, lk) in upserts]
                            cur.executemany(upsert_sql, entries)
                            applied.extend(upsert_keys)
                    if deletes:
                        placeholders = ",".join(["?"] * len(deletes))
                        cur.execute(
                            f"DELETE FROM {table} WHERE {target_col} = ? AND key IN ({placeholders}) AND locked = 0",
                            [target_id] + list(deletes),
                        )
                        if cur.execute("SELECT changes()").fetchone()[0] > 0:
                            rows = cur.execute(
                                f"SELECT key FROM {table} WHERE {target_col} = ? AND key IN ({placeholders})",
                                [target_id] + list(deletes),
                            ).fetchall()
                            remaining = {r[0] for r in rows}
                            deleted.extend(k for k in deletes if k not in remaining)
                    results[path] = (target_id, applied, deleted)
            finally:
                cur.close()
        AppLogger.info(f"[DB] apply_user_kv scope={scope} paths={len(paths_list)} resolved={len(results)} renames={len(renames)} upserts={len(upserts)} deletes={len(deletes)}")
        return results

    def _delete_user_kv_all_scopes(self, paths: Sequence[str], deletes: list[str]) -> dict[str, tuple[str, list[str], list[str]]]:
        deletes = [str(key).strip() for key in deletes if str(key).strip()]
        if not paths or not deletes:
            return {}
        paths_list = list(paths)
        results: dict[str, tuple[str, list[str], list[str]]] = {}
        with self._write_lock, self.conn:
            cur = self.conn.cursor()
            try:
                tag_targets = self._resolve_user_kv_targets(cur, SCOPE_TAG, paths_list)
                meta_targets = self._resolve_user_kv_targets(cur, SCOPE_META_INFO, paths_list)
                placeholders = ",".join(["?"] * len(deletes))
                for path in paths_list:
                    remaining_any: set[str] = set()
                    tag_target = tag_targets.get(path)
                    if tag_target:
                        cur.execute(
                            f"DELETE FROM tags WHERE file_hash = ? AND key IN ({placeholders}) AND locked = 0",
                            [tag_target] + deletes,
                        )
                        rows = cur.execute(
                            f"SELECT key FROM tags WHERE file_hash = ? AND key IN ({placeholders})",
                            [tag_target] + deletes,
                        ).fetchall()
                        remaining_any.update(row[0] for row in rows)
                    meta_target = meta_targets.get(path)
                    if meta_target:
                        cur.execute(
                            f"DELETE FROM meta_info WHERE path = ? AND key IN ({placeholders}) AND locked = 0",
                            [meta_target] + deletes,
                        )
                        rows = cur.execute(
                            f"SELECT key FROM meta_info WHERE path = ? AND key IN ({placeholders})",
                            [meta_target] + deletes,
                        ).fetchall()
                        remaining_any.update(row[0] for row in rows)
                    if tag_target or meta_target:
                        deleted = [key for key in deletes if key not in remaining_any]
                        results[path] = (tag_target or meta_target or path, [], sorted(deleted))
            finally:
                cur.close()
        AppLogger.info(f"[DB] apply_user_kv scope=* paths={len(paths_list)} resolved={len(results)} deletes={len(deletes)}")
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
        AppLogger.info(f"[DB] convert_key_scope key={key} {from_scope}->{to_scope} upserted={upserted} source_deleted={source_deleted}")
        return {
            "key": key,
            "from_scope": from_scope,
            "to_scope": to_scope,
            "upserted": int(upserted),
            "source_deleted": int(source_deleted),
            "paths": affected_paths,
            "targets": targets,
        }

    def apply_user_meta_info(
        self,
        paths: Sequence[str],
        upserts: list[tuple[str, str, float | None, int]],
        deletes: list[str],
        *,
        lock_only: bool = False,
        renames: list[tuple[str, str, str, float | None, int]] | None = None,
    ) -> dict[str, tuple[str, list[str], list[str]]]:
        return self.apply_user_kv(
            paths,
            upserts,
            deletes,
            scope="meta_info",
            lock_only=lock_only,
            renames=renames,
        )

    @staticmethod
    def _resolve_user_kv_targets(cur, scope: str, paths: Sequence[str]) -> dict[str, str]:
        result: dict[str, str] = {}
        paths_list = list(paths)
        for i in range(0, len(paths_list), 900):
            chunk = paths_list[i : i + 900]
            ph = ",".join(["?"] * len(chunk))
            if scope == SCOPE_TAG:
                rows = cur.execute(
                    f"""SELECT i.path, s.file_hash
                    FROM files AS i
                    JOIN sources AS s ON s.source = i.source
                    WHERE i.path IN ({ph})""",
                    chunk,
                ).fetchall()
                for path, file_hash in rows:
                    if file_hash:
                        result[path] = file_hash
            else:
                rows = cur.execute(f"SELECT path FROM files WHERE path IN ({ph})", chunk).fetchall()
                for (path,) in rows:
                    result[path] = path
        return result

    def find_sources_with_trigger_keys(self, trigger_keys: tuple[str, ...], parser_status_name: str) -> list[str]:
        if not trigger_keys:
            return []
        source_columns, meta_keys = _split_trigger_keys(trigger_keys)
        found: list[str] = []
        cur = self.get_reader_cursor()
        try:
            if meta_keys:
                placeholders = ",".join(["?"] * len(meta_keys))
                cur.execute(
                    f"""SELECT i.source FROM meta_info mi
                    JOIN files i ON i.path = mi.path
                    WHERE mi.key IN ({placeholders})
                    AND i.source NOT IN (
                        SELECT cs.source FROM collection_status cs
                        WHERE cs.collector = ?
                    )
                    UNION
                    SELECT s.source FROM tags t
                    JOIN sources s ON s.file_hash = t.file_hash
                    WHERE t.key IN ({placeholders})
                    AND s.source NOT IN (
                        SELECT cs.source FROM collection_status cs
                        WHERE cs.collector = ?
                    )""",
                    meta_keys + [parser_status_name] + meta_keys + [parser_status_name],
                )
                found.extend(row[0] for row in cur.fetchall())
            if source_columns:
                cur.execute(
                    """SELECT s.source FROM sources s
                    WHERE s.source NOT IN (
                        SELECT cs.source FROM collection_status cs
                        WHERE cs.collector = ?
                    )""",
                    (parser_status_name,),
                )
                found.extend(row[0] for row in cur.fetchall())
        finally:
            cur.close()
        return list(dict.fromkeys(found))

    def get_trigger_metadata(self, sources: list[str], trigger_keys: tuple[str, ...]) -> dict[str, dict[str, str]]:
        if not sources or not trigger_keys:
            return {}
        source_columns, meta_keys = _split_trigger_keys(trigger_keys)
        result: dict[str, dict[str, str]] = {}
        key_ph = ",".join(["?"] * len(meta_keys))
        column_sql = ", ".join(f"s.{column}" for column in source_columns)
        cur = self.get_reader_cursor()
        try:
            chunk_size = 900
            for i in range(0, len(sources), chunk_size):
                chunk = sources[i : i + chunk_size]
                src_ph = ",".join(["?"] * len(chunk))
                if meta_keys:
                    cur.execute(
                        f"SELECT path, key, value FROM meta_info WHERE path IN ({src_ph}) AND key IN ({key_ph})",
                        chunk + meta_keys,
                    )
                    for path, key, value in cur.fetchall():
                        result.setdefault(path, {})[key] = value
                    cur.execute(
                        f"""SELECT i.path, t.key, t.value FROM tags t
                        JOIN sources s ON s.file_hash = t.file_hash
                        JOIN files i ON i.source = s.source
                        WHERE i.path IN ({src_ph}) AND t.key IN ({key_ph})""",
                        chunk + meta_keys,
                    )
                    for path, key, value in cur.fetchall():
                        result.setdefault(path, {})[key] = value
                if source_columns:
                    cur.execute(f"SELECT s.source, {column_sql} FROM sources s WHERE s.source IN ({src_ph})", chunk)
                    for row in cur.fetchall():
                        values = result.setdefault(row[0], {})
                        for index, column in enumerate(source_columns, start=1):
                            if row[index] is not None:
                                values[column] = str(row[index])
        finally:
            cur.close()
        return result
