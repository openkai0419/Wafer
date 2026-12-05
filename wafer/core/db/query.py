from __future__ import annotations

import os
import re
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeVar

from ...constants import VIRTUAL_PATH_SEPARATOR
from .db_utils import escape_like, open_readonly
from .key_value import SCOPE_ALL, SCOPE_META_INFO, SCOPE_TAG, iter_data_scopes, key_prefix_lookup_sql
from .schema import KEY_ID, SOURCE_ID, is_current_schema
from ..common.paths import normalize_path
from ..common.virtual_paths import build_virtual_path, is_virtual_path, split_virtual_path
from ..profiling import profiler
from ..logs import AppLogger


SYSTEM_FILE_HASH_KEY = "file_hash"

STANDARD_KEYS_FILES = ("name", "path")
STANDARD_KEYS_SOURCES = ("size", "modified", "created", "collected")
STANDARD_KEYS = STANDARD_KEYS_FILES + STANDARD_KEYS_SOURCES

ALL_FILES_SQL = "SELECT id FROM files"

T = TypeVar("T")


@lru_cache(maxsize=64)
def compiled_regex(pattern: str) -> re.Pattern:
    return re.compile(pattern)


def regexp(pattern: str, value) -> bool:
    return value is not None and compiled_regex(pattern).search(str(value)) is not None


def path_prefix_bounds(prefix: str) -> tuple[str, str]:
    return prefix, prefix[:-1] + chr(ord(prefix[-1]) + 1)


def path_prefix_condition(column: str, prefix: str) -> tuple[str, list]:
    return f"({column} >= ? AND {column} < ?)", list(path_prefix_bounds(prefix))


def standard_key_columns(key: str) -> tuple[str, str] | None:
    if key in STANDARD_KEYS_FILES:
        return ("files AS f", f"f.{key}")
    if key in STANDARD_KEYS_SOURCES:
        return ("files AS f JOIN sources AS s ON s.id = f.source_id", f"CAST(s.{key} AS TEXT)")
    return None


def standard_key_expression(key: str, files_alias: str) -> str:
    if key in STANDARD_KEYS_FILES:
        return f"{files_alias}.{key}"
    return f"(SELECT CAST(s.{key} AS TEXT) FROM sources AS s WHERE s.id = {files_alias}.source_id)"


def file_hash_expression(files_alias: str) -> str:
    return f"(SELECT h.file_hash FROM sources AS s JOIN hashes AS h ON h.id = s.hash_id WHERE s.id = {files_alias}.source_id)"


@dataclass(frozen=True, slots=True)
class KeyValueTable:
    table: str
    key_id: str
    value: str
    file_id: str
    files_join: str
    per_file_from: str
    per_file_match: str


KEY_VALUE_TABLES = {
    "meta_info": KeyValueTable("meta_info AS mi", "mi.key_id", 'mi."value"', "mi.file_id", "", "meta_info AS mi", "mi.file_id = {files}.id"),
    "tags": KeyValueTable(
        "tags AS t",
        "t.key_id",
        't."value"',
        "f.id",
        " JOIN sources AS s ON s.hash_id = t.hash_id JOIN files AS f ON f.source_id = s.id",
        "sources AS s JOIN tags AS t ON t.hash_id = s.hash_id",
        "s.id = {files}.source_id",
    ),
}


def placeholders(values) -> str:
    return ",".join("?" for _ in values)


def key_ids_sql(keys) -> str:
    return f"(SELECT id FROM keys WHERE key IN ({placeholders(keys)}))"


def _key_filter(spec: KeyValueTable, keys, exclude_keys) -> tuple[str, list[str], list]:
    join, conds, params = "", [], []
    if keys:
        join = f" JOIN keys AS k ON k.id = {spec.key_id}"
        conds.append(f"k.key IN ({placeholders(keys)})")
        params.extend(keys)
    if exclude_keys:
        conds.append(f"NOT EXISTS (SELECT 1 FROM keys AS excluded WHERE excluded.id = {spec.key_id} AND excluded.key IN ({placeholders(exclude_keys)}))")
        params.extend(exclude_keys)
    return join, conds, params


def key_value_file_query(table: str, value_conditions, keys=(), exclude_keys=()) -> tuple[str, list]:
    spec = KEY_VALUE_TABLES[table]
    key_join, conds, params = _key_filter(spec, keys, exclude_keys)
    value_conds, value_params = value_conditions(spec.value)
    return f"SELECT {spec.file_id} AS id FROM {spec.table}{spec.files_join}{key_join}{where_clause([*conds, *value_conds])}", [*params, *value_params]


def key_value_file_condition(table: str, value_conditions, files_alias: str, keys=(), exclude_keys=()) -> tuple[str, list]:
    spec = KEY_VALUE_TABLES[table]
    key_join, conds, params = _key_filter(spec, keys, exclude_keys)
    value_conds, value_params = value_conditions(spec.value)
    match = spec.per_file_match.format(files=files_alias)
    condition = f"EXISTS (SELECT 1 FROM {spec.per_file_from}{key_join}{where_clause([match, *conds, *value_conds])})"
    if not keys:
        return condition, [*params, *value_params]
    any_row = f"EXISTS (SELECT 1 FROM {spec.table} JOIN keys AS k ON k.id = {spec.key_id} WHERE k.key IN ({placeholders(keys)}))"
    return f"({any_row} AND {condition})", [*keys, *params, *value_params]


def standard_key_file_query(key: str, value_conditions) -> tuple[str | None, list]:
    cols = standard_key_columns(key)
    if cols is None:
        return None, []
    from_clause, val_col = cols
    value_conds, value_params = value_conditions(val_col)
    return f"SELECT f.id AS id FROM {from_clause}{where_clause(value_conds)}", value_params


def file_hash_file_query(value_conditions) -> tuple[str, list]:
    value_conds, value_params = value_conditions("h.file_hash")
    return f"SELECT f.id AS id FROM hashes AS h JOIN sources AS s ON s.hash_id = h.id JOIN files AS f ON f.source_id = s.id{where_clause(value_conds)}", value_params


def _value_condition(expression: str, value_conditions) -> tuple[str, list]:
    conds, params = value_conditions(expression)
    return (f"({' AND '.join(conds)})" if conds else "1"), params


def _searched_keys(keys) -> tuple[list[str], list[str], bool]:
    query_all = not keys
    non_std_keys = [k for k in keys if k != SYSTEM_FILE_HASH_KEY and k not in STANDARD_KEYS]
    std_keys = list(STANDARD_KEYS) if query_all else [k for k in keys if k in STANDARD_KEYS]
    return non_std_keys, std_keys, query_all or SYSTEM_FILE_HASH_KEY in keys


def _matches_every_file(keys, value_conditions) -> bool:
    return (not keys or "path" in keys) and not value_conditions("path")[0]


def key_file_queries(keys, value_conditions) -> tuple[list[str], list]:
    if _matches_every_file(keys, value_conditions):
        return [ALL_FILES_SQL], []
    non_std_keys, std_keys, with_hash = _searched_keys(keys)
    queries = []
    if not keys or non_std_keys:
        queries.append(key_value_file_query("meta_info", value_conditions, keys=non_std_keys, exclude_keys=() if keys else (SYSTEM_FILE_HASH_KEY,)))
        queries.append(key_value_file_query("tags", value_conditions, keys=non_std_keys))
    queries.extend(standard_key_file_query(k, value_conditions) for k in std_keys)
    if with_hash:
        queries.append(file_hash_file_query(value_conditions))
    queries = [(sql, params) for sql, params in queries if sql is not None]
    return [sql for sql, _ in queries], [p for _, params in queries for p in params]


def key_file_conditions(keys, value_conditions, files_alias: str) -> tuple[list[str], list]:
    if _matches_every_file(keys, value_conditions):
        return ["1"], []
    non_std_keys, std_keys, with_hash = _searched_keys(keys)
    conditions = []
    if not keys or non_std_keys:
        conditions.append(key_value_file_condition("meta_info", value_conditions, files_alias, keys=non_std_keys, exclude_keys=() if keys else (SYSTEM_FILE_HASH_KEY,)))
        conditions.append(key_value_file_condition("tags", value_conditions, files_alias, keys=non_std_keys))
    conditions.extend(_value_condition(standard_key_expression(k, files_alias), value_conditions) for k in std_keys)
    if with_hash:
        conditions.append(_value_condition(file_hash_expression(files_alias), value_conditions))
    return [sql for sql, _ in conditions], [p for _, params in conditions for p in params]


def where_clause(conditions) -> str:
    return f" WHERE {' AND '.join(conditions)}" if conditions else ""


def parse_keywords(keywords, separator: str | None = None, trim: bool = True) -> tuple[list[str], list[str]]:
    if isinstance(keywords, str):
        words = keywords.split(separator) if separator else [keywords]
        if trim:
            words = [w.strip() for w in words]
    else:
        words = list(keywords or [])
    include = [w for w in words if w.strip() and not w.startswith("-")]
    exclude = [w[1:] for w in words if w.startswith("-") and w[1:].strip()]
    return include, exclude


_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_]\w*$")


def _kv_sort_join(meta_key: str, conn: sqlite3.Connection | None = None):
    if not _IDENTIFIER_RE.fullmatch(meta_key):
        raise ValueError(f"Invalid META_KEY: {meta_key!r}")
    meta_join = f" LEFT JOIN meta_info AS _mi ON _mi.file_id = m.id AND _mi.key_id = {KEY_ID}"
    if conn is not None and not conn.execute(f"SELECT 1 FROM tags WHERE key_id = {KEY_ID} LIMIT 1", (meta_key,)).fetchone():
        select = f", _mi.value AS {meta_key}, _mi.value_num AS {meta_key}_num"
        return meta_join, select, "_mi.value_num", [meta_key]
    join = (
        f"{meta_join}"
        " LEFT JOIN ("
        "SELECT f.id, t.value, t.value_num"
        " FROM tags t JOIN sources s ON s.hash_id = t.hash_id"
        " JOIN files f ON f.source_id = s.id"
        f" WHERE t.key_id = {KEY_ID}"
        ") AS _tg ON _tg.id = m.id"
    )
    select = f", COALESCE(_tg.value, _mi.value) AS {meta_key}, COALESCE(_tg.value_num, _mi.value_num) AS {meta_key}_num"
    order_expr = "COALESCE(_tg.value_num, _mi.value_num)"
    return join, select, order_expr, [meta_key, meta_key]


STOP_CHECK_STEPS = 10_000

_warned_old_schema: set[str] = set()


def run_search(db_path, search: Callable[[FileSearchEngine], T], should_stop: Callable[[], bool] | None = None) -> T | None:
    engine = FileSearchEngine(db_path, should_stop)
    try:
        return search(engine)
    except sqlite3.OperationalError as e:
        if should_stop is None or not should_stop():
            raise
        AppLogger.debug(f"search stopped: {e}")
        return None
    finally:
        engine.close()


class FileSearchEngine:
    def __init__(self, db_path, should_stop: Callable[[], bool] | None = None):
        self.db_path = str(db_path)
        self.should_stop = should_stop
        self._local = threading.local()
        self._connections = []
        self._lock = threading.Lock()

    @property
    def conn(self):
        return getattr(self._local, "conn", None)

    @conn.setter
    def conn(self, value):
        self._local.conn = value
        if value is not None:
            with self._lock:
                self._connections.append(value)

    @profiler.profile
    def _connect_if_needed(self):
        if self.conn:
            return True
        try:
            if not os.path.exists(self.db_path):
                return False
            conn = open_readonly(self.db_path)
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            required = ("meta_info", "tags", "files", "files_full")
            for name in required:
                cur.execute("SELECT name FROM sqlite_master WHERE name=?", (name,))
                if not cur.fetchone():
                    AppLogger.warning(f"Required table/view '{name}' not found in DB.")
                    conn.close()
                    return False
            if not is_current_schema(conn):
                conn.close()
                if self.db_path not in _warned_old_schema:
                    _warned_old_schema.add(self.db_path)
                    AppLogger.warning(f"Search is empty until the database finishes updating to the new format: {self.db_path}")
                return False
            conn.create_function("regexp", 2, regexp, deterministic=True)
            if self.should_stop is not None:
                conn.set_progress_handler(self.should_stop, STOP_CHECK_STEPS)
            self.conn = conn
            return True
        except sqlite3.OperationalError as e:
            AppLogger.warning(f"DB connection failed: {e}", exc=e)
            return False

    def close(self):
        with self._lock:
            conns, self._connections = self._connections, []
        for conn in conns:
            try:
                conn.close()
            except sqlite3.Error as e:
                AppLogger.warning(f"FileSearchEngine close failed: {e}", exc=e)
        self._local = threading.local()

    def _normalize_path(self, path):
        if is_virtual_path(path):
            parts = split_virtual_path(path)
            if parts:
                return build_virtual_path(normalize_path(parts[0]), parts[1])
        return normalize_path(path)

    @profiler.profile
    def fetch(self, sql, params):
        cur = self.conn.cursor()
        return cur.execute(sql, params).fetchall()

    @profiler.profile
    def get_kv_keys_by_prefix(self, scope: str, key_prefix: str, paths: list[str] | None = None) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        if not key_prefix or not self._connect_if_needed():
            return result
        if scope not in (SCOPE_TAG, SCOPE_META_INFO, SCOPE_ALL):
            return result
        cur = self.conn.cursor()
        like_pattern = f"{escape_like(key_prefix)}%"

        def _consume(rows):
            for row in rows:
                key = row["key"]
                if not key or not key.startswith(key_prefix):
                    continue
                suffix = key[len(key_prefix) :]
                if not suffix:
                    continue
                values = result.setdefault(row["path"], [])
                if suffix not in values:
                    values.append(suffix)

        norm_paths = [self._normalize_path(p) for p in paths] if paths is not None else None
        for data_scope in iter_data_scopes(scope):
            base_sql, path_expr = key_prefix_lookup_sql(data_scope)
            if norm_paths is None:
                _consume(cur.execute(base_sql, (like_pattern,)).fetchall())
                continue
            for start in range(0, len(norm_paths), 900):
                chunk = norm_paths[start : start + 900]
                placeholders = ",".join("?" * len(chunk))
                _consume(cur.execute(f"{base_sql} AND {path_expr} IN ({placeholders})", (like_pattern, *chunk)).fetchall())
        for path, suffixes in result.items():
            result[path] = sorted(suffixes, key=lambda x: (len(x), x))
        return result

    @profiler.profile
    def get_file_record(self, path):
        if not self._connect_if_needed():
            return {}
        cur = self.conn.cursor()
        norm_path = self._normalize_path(path)
        row = cur.execute(
            "SELECT f.path, s.source, f.name, f.aspect_ratio, f.source_extension FROM files AS f JOIN sources AS s ON s.id = f.source_id WHERE f.path = ?",
            (norm_path,),
        ).fetchone()
        return dict(row) if row else {}

    @profiler.profile
    def has_source_children(self, source: str) -> bool:
        if not self._connect_if_needed():
            return False
        cur = self.conn.cursor()
        norm_source = self._normalize_path(source)
        condition, bind = path_prefix_condition("path", f"{norm_source}{VIRTUAL_PATH_SEPARATOR}")
        row = cur.execute(f"SELECT 1 FROM files WHERE source_id = {SOURCE_ID} AND {condition} LIMIT 1", (norm_source, *bind)).fetchone()
        return row is not None

    def get_all_metadata_with_locks(self, path):
        if not self._connect_if_needed():
            return {}, {}, None, {}, {}
        conn = self.conn
        conn.execute("BEGIN")
        try:
            return read_metadata_with_locks(conn.cursor(), self._normalize_path(path))
        finally:
            conn.commit()

    @profiler.profile
    def get_collection_status(self, path):
        if not self._connect_if_needed():
            return []
        cur = self.conn.cursor()
        norm_path = self._normalize_path(path)
        rows = cur.execute(
            """SELECT c.name AS collector, cs.status, cs.collected_at, s.modified
            FROM files f
            JOIN sources s ON s.id = f.source_id
            JOIN collection_status cs ON cs.source_id = s.id
            JOIN collectors c ON c.id = cs.collector_id
            WHERE f.path = ?
              AND cs.status IN ('ok', 'fail')
            ORDER BY c.name""",
            (norm_path,),
        ).fetchall()
        result = []
        for r in rows:
            status = r["status"]
            if status == "ok" and (r["collected_at"] is None or r["modified"] is None or r["collected_at"] < r["modified"]):
                continue
            result.append((r["collector"], status))
        return result


def read_metadata_with_locks(cur: sqlite3.Cursor, norm_path: str):
        file_row = cur.execute(
            """
            SELECT f.id, f.path, f.name, s.source, f.aspect_ratio, f.source_extension,
                   s.hash_id, h.file_hash, s.size, s.modified, s.created, s.collected
            FROM files AS f
            JOIN sources AS s ON s.id = f.source_id
            JOIN hashes AS h ON h.id = s.hash_id
            WHERE f.path = ?
            """,
            (norm_path,),
        ).fetchone()
        if not file_row:
            return {}, {}, None, {}, {}
        file_record = {
            "path": file_row["path"],
            "name": file_row["name"],
            "source": file_row["source"],
            "aspect_ratio": file_row["aspect_ratio"],
            "source_extension": file_row["source_extension"],
        }
        source_record = {
            "source": file_row["source"],
            "file_hash": file_row["file_hash"],
            "size": file_row["size"],
            "modified": file_row["modified"],
            "created": file_row["created"],
            "collected": file_row["collected"],
        }
        meta_rows = cur.execute(
            "SELECT k.key, mi.value, mi.locked FROM meta_info AS mi JOIN keys AS k ON k.id = mi.key_id WHERE mi.file_id = ? ORDER BY k.key",
            (file_row["id"],),
        ).fetchall()
        meta_info = {r["key"]: (r["value"], bool(r["locked"])) for r in meta_rows}
        file_hash = file_row["file_hash"]
        if not file_hash:
            return source_record, file_record, None, {}, meta_info
        tag_rows = cur.execute(
            "SELECT k.key, t.value, t.locked FROM tags AS t JOIN keys AS k ON k.id = t.key_id WHERE t.hash_id = ? ORDER BY k.key",
            (file_row["hash_id"],),
        ).fetchall()
        tags_with_lock = {r["key"]: (r["value"], bool(r["locked"])) for r in tag_rows}
        return source_record, file_record, file_hash, tags_with_lock, meta_info
