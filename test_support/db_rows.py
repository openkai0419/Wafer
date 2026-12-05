import sqlite3


def _rows(conn: sqlite3.Connection, select: str, order: str, column: str = "", value: str | None = None) -> list[tuple]:
    if value is None:
        return conn.execute(f"{select} ORDER BY {order}").fetchall()
    return conn.execute(f"{select} WHERE {column} = ? ORDER BY {order}", (value,)).fetchall()


def file_rows(conn: sqlite3.Connection) -> list[tuple]:
    return _rows(
        conn,
        "SELECT f.path, s.source, f.name, f.aspect_ratio, f.source_extension FROM files AS f JOIN sources AS s ON s.id = f.source_id",
        "f.path",
    )


def source_rows(conn: sqlite3.Connection) -> list[tuple]:
    return _rows(
        conn,
        "SELECT s.source, h.file_hash, s.size, s.modified, s.created, s.collected FROM sources AS s JOIN hashes AS h ON h.id = s.hash_id",
        "s.source",
    )


def meta_rows(conn: sqlite3.Connection, path: str | None = None) -> list[tuple]:
    return _rows(
        conn,
        "SELECT f.path, k.key, m.value, m.value_num, m.locked FROM meta_info AS m JOIN files AS f ON f.id = m.file_id JOIN keys AS k ON k.id = m.key_id",
        "f.path, k.key",
        "f.path",
        path,
    )


def tag_rows(conn: sqlite3.Connection, file_hash: str | None = None) -> list[tuple]:
    return _rows(
        conn,
        "SELECT h.file_hash, k.key, t.value, t.value_num, t.locked FROM tags AS t JOIN hashes AS h ON h.id = t.hash_id JOIN keys AS k ON k.id = t.key_id",
        "h.file_hash, k.key",
        "h.file_hash",
        file_hash,
    )


def status_rows(conn: sqlite3.Connection, source: str | None = None) -> list[tuple]:
    return _rows(
        conn,
        "SELECT s.source, c.name, cs.status, cs.collected_at FROM collection_status AS cs JOIN sources AS s ON s.id = cs.source_id JOIN collectors AS c ON c.id = cs.collector_id",
        "s.source, c.name",
        "s.source",
        source,
    )


def collector_status(conn: sqlite3.Connection, source: str, collector: str) -> str | None:
    return next((status for _, name, status, _ in status_rows(conn, source) if name == collector), None)


def count_status(conn: sqlite3.Connection, collector: str | None = None, status: str | None = None) -> int:
    return sum(1 for _, name, current, _ in status_rows(conn) if collector in (None, name) and status in (None, current))


def filter_paths(conn: sqlite3.Connection, filter_cls, params: dict) -> set[str] | None:
    sql, bind = filter_cls.build_file_query(params, str)
    condition, condition_bind = filter_cls.build_file_condition(params, str, "f")
    if sql is None:
        assert condition is None
        return None
    ids = [row[0] for row in conn.execute(sql, bind)]
    assert len(ids) == len(set(ids))
    by_query = sorted(row[0] for row in conn.execute(f"SELECT path FROM files WHERE id IN ({sql})", bind))
    by_condition = sorted(row[0] for row in conn.execute(f"SELECT f.path FROM files AS f WHERE {condition}", condition_bind))
    assert by_query == by_condition
    return set(by_query)


def all_rows(conn: sqlite3.Connection) -> dict[str, list[tuple]]:
    return {"files": file_rows(conn), "sources": source_rows(conn), "meta": meta_rows(conn), "tags": tag_rows(conn), "status": status_rows(conn)}
