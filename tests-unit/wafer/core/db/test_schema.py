import sqlite3

from test_support.db_rows import file_rows, meta_rows, source_rows
from wafer.core.db.schema import TABLES, changed_tables, ensure_schema, expected_table_signature, is_current_schema, schema_columns, table_signature


def new_db(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    ensure_schema(conn)
    return conn


def fill_one_file(conn):
    conn.execute("INSERT INTO hashes (file_hash) VALUES ('hash1')")
    conn.execute("INSERT INTO keys (key) VALUES ('k')")
    conn.execute("INSERT INTO sources (source, hash_id, size, modified) VALUES ('src1', 1, 100, 1.0)")
    conn.execute("INSERT INTO files (path, source_id, aspect_ratio) VALUES ('c:/a.jpg', 1, 1.0)")
    conn.execute("INSERT INTO meta_info (file_id, key_id, value) VALUES (1, 1, 'v')")
    conn.commit()


def index_names(conn):
    return {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite_%'")}


def test_new_database_has_the_current_schema(tmp_path):
    conn = new_db(tmp_path / "new.db")
    try:
        assert is_current_schema(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert {"id", "path"} <= schema_columns("files")
        assert changed_tables(conn) == set()
        for name, _, _ in TABLES:
            assert table_signature(conn, name) == expected_table_signature(name)
            assert schema_columns(name) == {row[1] for row in conn.execute(f"PRAGMA table_info('{name}')")}
    finally:
        conn.close()


def test_empty_database_is_not_current(tmp_path):
    conn = sqlite3.connect(tmp_path / "empty.db")
    try:
        assert not is_current_schema(conn)
    finally:
        conn.close()


def test_indexes_follow_the_ids(tmp_path):
    conn = new_db(tmp_path / "new.db")
    try:
        assert {"idx_meta_info_key_file", "idx_meta_info_key_num", "idx_tags_key_hash", "idx_tags_key_num", "idx_files_source_id", "idx_sources_hash_id"} <= index_names(conn)
        assert {"idx_meta_info_key_value", "idx_tags_key_value"}.isdisjoint(index_names(conn))
    finally:
        conn.close()


def test_files_full_joins_source_and_hash(tmp_path):
    conn = new_db(tmp_path / "new.db")
    try:
        fill_one_file(conn)
        assert conn.execute("SELECT id, path, name, source, aspect_ratio, source_extension, file_hash, size, modified, created, collected FROM files_full").fetchall() == [
            (1, "c:/a.jpg", None, "src1", 1.0, None, "hash1", 100, 1.0, None, None)
        ]
    finally:
        conn.close()


def test_files_full_listing_starts_from_files_and_skips_hashes(tmp_path):
    conn = new_db(tmp_path / "new.db")
    try:
        fill_one_file(conn)
        details = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN SELECT path FROM files_full")]
        assert details[0] == "SCAN f"
        assert not any(" h " in f" {detail} " or "hashes" in detail for detail in details)
    finally:
        conn.close()


def test_deleting_a_source_cascades_to_files_and_meta(tmp_path):
    conn = new_db(tmp_path / "new.db")
    try:
        fill_one_file(conn)
        conn.execute("INSERT INTO collectors (name) VALUES ('exif')")
        conn.execute("INSERT INTO collection_status (source_id, collector_id, status) VALUES (1, 1, 'ok')")
        conn.execute("DELETE FROM sources WHERE source = 'src1'")
        assert [conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in ("files", "meta_info", "collection_status")] == [0, 0, 0]
    finally:
        conn.close()


def test_schema_change_recreates_and_preserves_rows(tmp_path):
    db_path = tmp_path / "new.db"
    conn = new_db(db_path)
    fill_one_file(conn)
    conn.execute("ALTER TABLE sources ADD COLUMN extra_col TEXT")
    conn.commit()
    conn.close()

    conn = new_db(db_path)
    try:
        assert "extra_col" not in {row[1] for row in conn.execute("PRAGMA table_info('sources')")}
        assert source_rows(conn) == [("src1", "hash1", 100, 1.0, None, None)]
        assert file_rows(conn) == [("c:/a.jpg", "src1", None, 1.0, None)]
        assert meta_rows(conn) == [("c:/a.jpg", "k", "v", None, 0)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()
