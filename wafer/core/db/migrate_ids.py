import os
import sqlite3
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

from ..common.paths import resolve_temp_path
from ..logs import AppLogger
from ..platform.process_lock import file_lock
from .schema import SCHEMA_VERSION, create_tables, create_views_and_indexes

COPIED_VERSION = 1
LOCK_FILE_NAME = "db-id-migration.lock"
LOCK_TIMEOUT_SECONDS = 2 * 60 * 60

OLD_TABLES = ("hash_index", "sources", "files", "meta_info", "tags", "collection_status")

COPY_SQL = {
    "hashes": "INSERT INTO hashes (id, file_hash) SELECT rowid, file_hash FROM old_hash_index ORDER BY rowid",
    "keys": "INSERT INTO keys (key) SELECT key FROM old_meta_info UNION SELECT key FROM old_tags ORDER BY 1",
    "collectors": "INSERT INTO collectors (name) SELECT DISTINCT collector FROM old_collection_status ORDER BY 1",
    "sources": """INSERT INTO sources (id, source, hash_id, size, modified, created, collected)
        SELECT s.rowid, s.source, h.id, s.size, s.modified, s.created, s.collected
        FROM old_sources AS s JOIN hashes AS h ON h.file_hash = s.file_hash
        ORDER BY s.rowid""",
    "files": """INSERT INTO files (id, path, source_id, name, aspect_ratio, source_extension)
        SELECT f.rowid, f.path, s.id, f.name, f.aspect_ratio, f.source_extension
        FROM old_files AS f JOIN sources AS s ON s.source = f.source
        ORDER BY f.rowid""",
    "meta_info": """INSERT INTO meta_info (file_id, key_id, value, value_num, locked)
        SELECT f.id, k.id, m.value, m.value_num, m.locked
        FROM old_meta_info AS m JOIN files AS f ON f.path = m.path JOIN keys AS k ON k.key = m.key""",
    "tags": """INSERT INTO tags (hash_id, key_id, value, value_num, locked)
        SELECT h.id, k.id, t.value, t.value_num, t.locked
        FROM old_tags AS t JOIN hashes AS h ON h.file_hash = t.file_hash JOIN keys AS k ON k.key = t.key""",
    "collection_status": """INSERT INTO collection_status (source_id, collector_id, status, collected_at)
        SELECT s.id, c.id, cs.status, cs.collected_at
        FROM old_collection_status AS cs JOIN sources AS s ON s.source = cs.source JOIN collectors AS c ON c.name = cs.collector""",
}

DROPPED_ROW_LABELS = {
    "sources": "sources whose hash was missing",
    "files": "files whose source was missing",
    "meta_info": "meta rows whose file was missing",
    "tags": "tag rows whose hash was missing",
    "collection_status": "collection status rows whose source was missing",
}

UNREFERENCED_SQL = (
    "DELETE FROM hashes WHERE id NOT IN (SELECT hash_id FROM sources) AND id NOT IN (SELECT hash_id FROM tags)",
    "DELETE FROM keys WHERE id NOT IN (SELECT key_id FROM meta_info) AND id NOT IN (SELECT key_id FROM tags)",
    "DELETE FROM collectors WHERE id NOT IN (SELECT collector_id FROM collection_status)",
)


def needs_id_migration(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'hash_index'").fetchone() is not None


def is_copied_not_vacuumed(conn: sqlite3.Connection) -> bool:
    return conn.execute("PRAGMA user_version").fetchone()[0] == COPIED_VERSION


def has_unfinished_migration(conn: sqlite3.Connection) -> bool:
    return needs_id_migration(conn) or is_copied_not_vacuumed(conn)


def copy_table(conn: sqlite3.Connection, name: str) -> None:
    conn.execute(COPY_SQL[name])


def migrate_to_ids(conn: sqlite3.Connection) -> None:
    foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    isolation_level = conn.isolation_level
    conn.isolation_level = None
    conn.execute("PRAGMA foreign_keys=OFF")
    dropped: dict[str, int] = {}
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("DROP VIEW IF EXISTS files_full")
            for name in OLD_TABLES:
                conn.execute(f"ALTER TABLE {name} RENAME TO old_{name}")
            create_tables(conn)
            copied: dict[str, int] = {}
            for name in COPY_SQL:
                changes = conn.total_changes
                copy_table(conn, name)
                copied[name] = conn.total_changes - changes
            dropped.update((name, conn.execute(f"SELECT COUNT(*) FROM old_{name}").fetchone()[0] - copied[name]) for name in DROPPED_ROW_LABELS)
            for sql in UNREFERENCED_SQL:
                conn.execute(sql)
            for name in OLD_TABLES:
                conn.execute(f"DROP TABLE old_{name}")
            create_views_and_indexes(conn)
            conn.execute(f"PRAGMA user_version = {COPIED_VERSION}")
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    finally:
        conn.isolation_level = isolation_level
        conn.execute(f"PRAGMA foreign_keys={foreign_keys}")
    skipped = [f"{DROPPED_ROW_LABELS[name]}: {count}" for name, count in dropped.items() if count]
    if skipped:
        AppLogger.warning(f"[DB] Migration to integer ids skipped rows that pointed to missing data: {', '.join(skipped)}")


def vacuum_after_copy(conn: sqlite3.Connection) -> None:
    conn.execute("VACUUM")
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()


def analyze_after_copy(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("ANALYZE")
    except sqlite3.Error as e:
        AppLogger.warning(f"[DB] Migrated to integer ids, but updating the search statistics failed; searches may be slower until the next cleanup: {e}", exc=e)


def _size_mb(db_path: Path) -> float:
    return os.path.getsize(db_path) / 2**20


@contextmanager
def _migration_lock():
    lock_path = resolve_temp_path(LOCK_FILE_NAME)
    with ExitStack() as stack:
        try:
            stack.enter_context(file_lock(lock_path, timeout=0))
        except TimeoutError:
            AppLogger.debug("[DB] Waiting for another database to finish migrating to integer ids")
            stack.enter_context(file_lock(lock_path, timeout=LOCK_TIMEOUT_SECONDS))
        yield


def complete_id_migration(conn: sqlite3.Connection, db_path: Path) -> bool:
    if not has_unfinished_migration(conn):
        return False
    try:
        with _migration_lock():
            if not has_unfinished_migration(conn):
                return False
            started = time.perf_counter()
            before = _size_mb(db_path)
            if needs_id_migration(conn):
                migrate_to_ids(conn)
            try:
                vacuum_after_copy(conn)
            except sqlite3.Error as e:
                AppLogger.warning(f"[DB] Migrated to integer ids, but shrinking the file failed; the database works and the space will be reclaimed on the next start: {e}", exc=e)
                analyze_after_copy(conn)
                return True
            analyze_after_copy(conn)
    except Exception as e:
        AppLogger.error(f"[DB] Migration to integer ids failed; the database will be migrated on the next start: {e}", exc=e)
        raise
    AppLogger.info(f"[DB] Migrated to integer ids: {before:.0f}MB -> {_size_mb(db_path):.0f}MB in {time.perf_counter() - started:.1f}s")
    return True
