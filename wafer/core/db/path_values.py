from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path


from ..logs import AppLogger
from .db_utils import open_readonly
from .query import STANDARD_KEYS_SOURCES, SYSTEM_FILE_HASH_KEY

SQL_CHUNK_SIZE = 4000
MAX_FILTER_KEYS = 1000


@dataclass(frozen=True, slots=True)
class PathValue:
    text: str
    number: float | None = None


def fetch_path_values(db_path: str | Path | None, paths: list[str], keys: Sequence[str] | None = None) -> dict[str, dict[str, PathValue]]:
    result: dict[str, dict[str, PathValue]] = {}
    _read_chunks(db_path, paths, values_reader(result, keys), "path values")
    return result


def read_path_values(conn: sqlite3.Connection, paths: list[str], keys: Sequence[str] | None = None) -> dict[str, dict[str, PathValue]]:
    result: dict[str, dict[str, PathValue]] = {}
    read_in_chunks(conn, paths, values_reader(result, keys))
    return result


def values_reader(result: dict[str, dict[str, PathValue]], keys: Sequence[str] | None) -> Callable[[sqlite3.Connection, list[str], str], None]:
    key_list = list(dict.fromkeys(keys)) if keys is not None else None
    if key_list is not None and len(key_list) > MAX_FILTER_KEYS:
        key_list = None
    key_clause = f" AND k.key IN ({','.join('?' * len(key_list))})" if key_list else ""
    key_params = key_list or []
    columns = ", ".join(f"s.{name}" for name in STANDARD_KEYS_SOURCES)
    file_keys = frozenset(("path", "name", SYSTEM_FILE_HASH_KEY, *STANDARD_KEYS_SOURCES))
    wanted = file_keys if key_list is None else file_keys.intersection(key_list)

    def read(conn: sqlite3.Connection, chunk: list[str], placeholders: str) -> None:
        if key_list is None or key_list:
            for path, key, value, number in conn.execute(
                f"SELECT f.path, k.key, mi.value, mi.value_num FROM files AS f JOIN meta_info AS mi ON mi.file_id = f.id JOIN keys AS k ON k.id = mi.key_id WHERE f.path IN ({placeholders}){key_clause}",
                [*chunk, *key_params],
            ):
                result.setdefault(path, {})[key] = PathValue(value or "", number)
            for path, key, value, number in conn.execute(
                f"SELECT f.path, k.key, t.value, t.value_num FROM files AS f JOIN sources AS s ON s.id = f.source_id JOIN tags AS t ON t.hash_id = s.hash_id JOIN keys AS k ON k.id = t.key_id WHERE f.path IN ({placeholders}){key_clause}",
                [*chunk, *key_params],
            ):
                result.setdefault(path, {})[key] = PathValue(value or "", number)
        if not wanted:
            return
        for path, name, file_hash, *numbers in conn.execute(
            f"SELECT f.path, f.name, h.file_hash, {columns} FROM files AS f JOIN sources AS s ON s.id = f.source_id JOIN hashes AS h ON h.id = s.hash_id WHERE f.path IN ({placeholders})",
            chunk,
        ):
            entry = result.setdefault(path, {})
            if "path" in wanted:
                entry["path"] = PathValue(path or "")
            if name is not None and "name" in wanted:
                entry["name"] = PathValue(str(name))
            if file_hash and SYSTEM_FILE_HASH_KEY in wanted:
                entry[SYSTEM_FILE_HASH_KEY] = PathValue(str(file_hash))
            for key, value in zip(STANDARD_KEYS_SOURCES, numbers):
                if value is not None and key in wanted:
                    entry[key] = PathValue(str(value), float(value) if isinstance(value, (int, float)) else None)

    return read


def fetch_sources(db_path: str | Path | None, paths: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}

    def read(conn: sqlite3.Connection, chunk: list[str], placeholders: str) -> None:
        for path, source in conn.execute(f"SELECT f.path, s.source FROM files AS f JOIN sources AS s ON s.id = f.source_id WHERE f.path IN ({placeholders})", chunk):
            result[path] = source

    _read_chunks(db_path, paths, read, "file sources")
    return result


def _read_chunks(
    db_path: str | Path | None,
    paths: list[str],
    read: Callable[[sqlite3.Connection, list[str], str], None],
    what: str,
) -> None:
    if not db_path or not paths or not os.path.isfile(str(db_path)):
        return
    try:
        conn = open_readonly(db_path)
    except sqlite3.Error as e:
        AppLogger.warning(f"Failed to open database for {what}: {db_path}", exc=e)
        return
    try:
        read_in_chunks(conn, paths, read)
    except sqlite3.Error as e:
        AppLogger.warning(f"Failed to read {what}: {db_path}", exc=e)
    finally:
        conn.close()


def read_in_chunks(conn: sqlite3.Connection, paths: list[str], read: Callable[[sqlite3.Connection, list[str], str], None]) -> None:
    for start in range(0, len(paths), SQL_CHUNK_SIZE):
        chunk = paths[start : start + SQL_CHUNK_SIZE]
        read(conn, chunk, ",".join("?" * len(chunk)))
