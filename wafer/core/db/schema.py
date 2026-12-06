import sqlite3

from ..logs import AppLogger

SCHEMA_VERSION = 2

HASH_ID = "(SELECT id FROM hashes WHERE file_hash = ?)"
KEY_ID = "(SELECT id FROM keys WHERE key = ?)"
COLLECTOR_ID = "(SELECT id FROM collectors WHERE name = ?)"
SOURCE_ID = "(SELECT id FROM sources WHERE source = ?)"
FILE_ID = "(SELECT id FROM files WHERE path = ?)"

TABLES = (
    (
        "hashes",
        (),
        """CREATE TABLE IF NOT EXISTS hashes (
        id INTEGER PRIMARY KEY,
        file_hash TEXT NOT NULL,
        UNIQUE(file_hash)
    )""",
    ),
    (
        "keys",
        (),
        """CREATE TABLE IF NOT EXISTS keys (
        id INTEGER PRIMARY KEY,
        key TEXT NOT NULL,
        UNIQUE(key)
    )""",
    ),
    (
        "collectors",
        (),
        """CREATE TABLE IF NOT EXISTS collectors (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        UNIQUE(name)
    )""",
    ),
    (
        "sources",
        ("hashes",),
        """CREATE TABLE IF NOT EXISTS sources (
        id INTEGER PRIMARY KEY,
        source TEXT NOT NULL,
        hash_id INTEGER NOT NULL,
        size INTEGER,
        modified REAL,
        created REAL,
        collected REAL,
        UNIQUE(source),
        FOREIGN KEY(hash_id) REFERENCES hashes(id)
    )""",
    ),
    (
        "files",
        ("sources",),
        """CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY,
        path TEXT NOT NULL,
        source_id INTEGER NOT NULL,
        name TEXT,
        aspect_ratio REAL,
        source_extension TEXT,
        UNIQUE(path),
        FOREIGN KEY(source_id) REFERENCES sources(id) ON DELETE CASCADE
    )""",
    ),
    (
        "meta_info",
        ("files", "keys"),
        """CREATE TABLE IF NOT EXISTS meta_info (
        file_id INTEGER NOT NULL,
        key_id INTEGER NOT NULL,
        value TEXT,
        value_num REAL,
        locked INTEGER NOT NULL DEFAULT 0,
        UNIQUE(file_id, key_id),
        FOREIGN KEY(file_id) REFERENCES files(id) ON DELETE CASCADE,
        FOREIGN KEY(key_id) REFERENCES keys(id)
    )""",
    ),
    (
        "tags",
        ("hashes", "keys"),
        """CREATE TABLE IF NOT EXISTS tags (
        hash_id INTEGER NOT NULL,
        key_id INTEGER NOT NULL,
        value TEXT,
        value_num REAL,
        locked INTEGER NOT NULL DEFAULT 0,
        UNIQUE(hash_id, key_id),
        FOREIGN KEY(hash_id) REFERENCES hashes(id) ON DELETE CASCADE,
        FOREIGN KEY(key_id) REFERENCES keys(id)
    )""",
    ),
    (
        "collection_status",
        ("sources", "collectors"),
        """CREATE TABLE IF NOT EXISTS collection_status (
        source_id INTEGER NOT NULL,
        collector_id INTEGER NOT NULL,
        status TEXT DEFAULT 'pending',
        collected_at REAL,
        PRIMARY KEY(source_id, collector_id),
        FOREIGN KEY(source_id) REFERENCES sources(id) ON DELETE CASCADE,
        FOREIGN KEY(collector_id) REFERENCES collectors(id)
    )""",
    ),
)

VIEWS = (
    (
        "files_full",
        """CREATE VIEW files_full AS
        SELECT f.id, f.path, f.name, s.source, f.aspect_ratio, f.source_extension,
               h.file_hash, s.size, s.modified, s.created, s.collected
        FROM files f
        JOIN sources s ON s.id = f.source_id
        LEFT JOIN hashes h ON h.id = s.hash_id""",
    ),
)

INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_sources_hash_id ON sources(hash_id)",
    "CREATE INDEX IF NOT EXISTS idx_sources_modified ON sources(modified)",
    "CREATE INDEX IF NOT EXISTS idx_sources_created ON sources(created)",
    "CREATE INDEX IF NOT EXISTS idx_sources_collected ON sources(collected)",
    "CREATE INDEX IF NOT EXISTS idx_sources_size ON sources(size)",
    "CREATE INDEX IF NOT EXISTS idx_files_source_id ON files(source_id)",
    "CREATE INDEX IF NOT EXISTS idx_files_source_extension ON files(source_extension, source_id)",
    "CREATE INDEX IF NOT EXISTS idx_files_name ON files(name)",
    "CREATE INDEX IF NOT EXISTS idx_meta_info_key_file ON meta_info(key_id, file_id)",
    "CREATE INDEX IF NOT EXISTS idx_meta_info_key_num ON meta_info(key_id, value_num)",
    "CREATE INDEX IF NOT EXISTS idx_tags_key_hash ON tags(key_id, hash_id)",
    "CREATE INDEX IF NOT EXISTS idx_tags_key_num ON tags(key_id, value_num)",
    "CREATE INDEX IF NOT EXISTS idx_cs_collector_status ON collection_status(collector_id, status)",
)

_EXPECTED_SIGNATURES: dict[str, frozenset] = {}


def table_signature(conn: sqlite3.Connection, name: str) -> frozenset | None:
    rows = conn.execute(f"PRAGMA table_info('{name}')").fetchall()
    if not rows:
        return None
    return frozenset((r[1], r[2], r[3], r[4], r[5]) for r in rows)


def expected_table_signature(name: str) -> frozenset:
    if name not in _EXPECTED_SIGNATURES:
        tmp = sqlite3.connect(":memory:")
        try:
            for _, _, sql in TABLES:
                tmp.execute(sql)
            _EXPECTED_SIGNATURES[name] = table_signature(tmp, name)
        finally:
            tmp.close()
    return _EXPECTED_SIGNATURES[name]


def schema_columns(name: str) -> frozenset[str]:
    return frozenset(column for column, *_ in expected_table_signature(name))


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def is_current_schema(conn: sqlite3.Connection) -> bool:
    return _table_exists(conn, "keys") and "id" in {row[1] for row in conn.execute("PRAGMA table_info('files')")}


def _table_columns(conn: sqlite3.Connection, name: str) -> list[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info('{name}')").fetchall()]


def _quote_identifier(name: str) -> str:
    return f'"{name.replace(chr(34), chr(34) * 2)}"'


def changed_tables(conn: sqlite3.Connection) -> set[str]:
    changed = set()
    for name, _, _ in TABLES:
        actual = table_signature(conn, name)
        if actual is not None and actual != expected_table_signature(name):
            changed.add(name)
    for name, deps, _ in TABLES:
        if name not in changed and any(d in changed for d in deps):
            changed.add(name)
    return changed


def create_tables(conn: sqlite3.Connection) -> None:
    for _, _, sql in TABLES:
        conn.execute(sql)


def create_views_and_indexes(conn: sqlite3.Connection) -> None:
    for name, sql in VIEWS:
        conn.execute(f"DROP VIEW IF EXISTS {name}")
        conn.execute(sql)
    for sql in INDEXES:
        conn.execute(sql)


def ensure_schema(conn: sqlite3.Connection) -> None:
    changed = changed_tables(conn)
    for name, _ in reversed(VIEWS):
        conn.execute(f"DROP VIEW IF EXISTS {name}")
    if changed:
        AppLogger.info(f"[Schema] Recreating tables: {changed}")
        _recreate_tables(conn, changed)
    conn.execute("PRAGMA foreign_keys=ON")
    create_tables(conn)
    create_views_and_indexes(conn)
    if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def _recreate_tables(conn: sqlite3.Connection, tables: set[str]) -> None:
    ordered_tables = [name for name, _, _ in TABLES if name in tables and table_signature(conn, name) is not None]
    if not ordered_tables:
        return
    backup_names = {name: f"__old__{name}" for name in ordered_tables}
    conn.execute("PRAGMA foreign_keys=OFF")
    isolation_level = conn.isolation_level
    conn.isolation_level = None
    try:
        conn.execute("BEGIN")
        try:
            for name in reversed(ordered_tables):
                backup_name = backup_names[name]
                conn.execute(f"DROP TABLE IF EXISTS {_quote_identifier(backup_name)}")
                conn.execute(f"ALTER TABLE {_quote_identifier(name)} RENAME TO {_quote_identifier(backup_name)}")
            create_tables(conn)
            for name in ordered_tables:
                backup_name = backup_names[name]
                columns = [column for column in _table_columns(conn, backup_name) if column in set(_table_columns(conn, name))]
                if columns:
                    columns_sql = ", ".join(_quote_identifier(column) for column in columns)
                    conn.execute(f"INSERT INTO {_quote_identifier(name)} ({columns_sql}) SELECT {columns_sql} FROM {_quote_identifier(backup_name)}")
            for name in reversed(ordered_tables):
                conn.execute(f"DROP TABLE IF EXISTS {_quote_identifier(backup_names[name])}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.isolation_level = isolation_level
        conn.execute("PRAGMA foreign_keys=ON")
