import sqlite3

OLD_TABLES = (
    "CREATE TABLE IF NOT EXISTS hash_index (file_hash TEXT PRIMARY KEY)",
    """CREATE TABLE IF NOT EXISTS sources (
        source TEXT PRIMARY KEY,
        file_hash TEXT NOT NULL,
        size INTEGER,
        modified REAL,
        created REAL,
        collected REAL,
        FOREIGN KEY(file_hash) REFERENCES hash_index(file_hash) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS files (
        path TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        name TEXT,
        aspect_ratio REAL,
        source_extension TEXT,
        FOREIGN KEY(source) REFERENCES sources(source) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS meta_info (
        path TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT,
        value_num REAL,
        locked INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(path, key),
        FOREIGN KEY(path) REFERENCES files(path) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS tags (
        file_hash TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT,
        value_num REAL,
        locked INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(file_hash, key),
        FOREIGN KEY(file_hash) REFERENCES hash_index(file_hash) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS collection_status (
        source TEXT NOT NULL,
        collector TEXT NOT NULL,
        status TEXT DEFAULT 'pending',
        collected_at REAL,
        PRIMARY KEY(source, collector),
        FOREIGN KEY(source) REFERENCES sources(source) ON UPDATE CASCADE ON DELETE CASCADE
    )""",
)

OLD_VIEWS = (
    """CREATE VIEW files_full AS
        SELECT i.path, i.name, i.source, i.aspect_ratio, i.source_extension,
               s.file_hash, s.size, s.modified, s.created, s.collected
        FROM files i JOIN sources s ON s.source = i.source""",
)

OLD_INDEXES_SQL = """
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

OLD_ROWS_SQL = {
    "files": "SELECT path, source, name, aspect_ratio, source_extension FROM files ORDER BY path",
    "sources": "SELECT source, file_hash, size, modified, created, collected FROM sources ORDER BY source",
    "meta": "SELECT path, key, value, value_num, locked FROM meta_info ORDER BY path, key",
    "tags": "SELECT file_hash, key, value, value_num, locked FROM tags ORDER BY file_hash, key",
    "status": "SELECT source, collector, status, collected_at FROM collection_status ORDER BY source, collector",
}


def create_old_schema(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    for sql in OLD_TABLES:
        conn.execute(sql)
    for sql in OLD_VIEWS:
        conn.execute(sql)
    conn.executescript(OLD_INDEXES_SQL)


def old_rows(conn: sqlite3.Connection) -> dict[str, list[tuple]]:
    return {table: conn.execute(sql).fetchall() for table, sql in OLD_ROWS_SQL.items()}
