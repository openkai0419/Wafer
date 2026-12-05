import pytest
import sqlite3
import threading

from pathlib import Path

from wafer.core.db.file_db import (
    FileDB,
    _table_signature,
    _expected_table_signature,
    _TABLES,
    count_pending_sources,
    iter_source_stats,
    read_pending_sources,
    schema_columns,
    source_tree_condition,
)
from wafer.core.common.virtual_paths import build_virtual_path


def source_stats(conn):
    return {source: (modified, size) for source, modified, size in iter_source_stats(conn)}


def test_filedb_start_exit(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    assert db.conn is not None
    assert db.read_conn is not None
    db.close()
    assert db.conn is None
    assert db.read_conn is None


def test_filedb_start_waits_out_a_lock_longer_than_the_write_busy_timeout(tmp_path, monkeypatch):
    import wafer.core.db.file_db as file_db

    monkeypatch.setattr(file_db, "WRITE_BUSY_TIMEOUT_SECONDS", 0.05)
    db_path = tmp_path / "test.db"
    holder = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
    holder.execute("CREATE TABLE t (x)")
    holder.execute("BEGIN EXCLUSIVE")
    release = threading.Timer(0.5, holder.execute, args=("COMMIT",))
    release.start()
    db = FileDB(db_path)
    try:
        db.start()
        assert db.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        release.join()
        holder.close()
        db.close()


def test_filedb_write_connection_keeps_the_short_busy_timeout_after_start(tmp_path):
    import wafer.core.db.file_db as file_db

    db = FileDB(tmp_path / "test.db")
    db.start()
    try:
        assert db.conn.execute("PRAGMA busy_timeout").fetchone()[0] == int(file_db.WRITE_BUSY_TIMEOUT_SECONDS * 1000)
    finally:
        db.close()


def _index_names(db_path):
    with sqlite3.connect(db_path) as conn:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}


def test_value_indexes_are_not_created(tmp_path):
    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.close()
    assert {"idx_meta_info_key_value", "idx_tags_key_value"}.isdisjoint(_index_names(db_path))
    assert {"idx_meta_info_key_fid", "idx_meta_info_key_num", "idx_tags_key_fid", "idx_tags_key_num"} <= _index_names(db_path)


def test_schema_columns_match_the_created_tables(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    try:
        for name in ("files", "sources", "meta_info"):
            assert schema_columns(name) == {row[1] for row in db.conn.execute(f"PRAGMA table_info('{name}')")}
    finally:
        db.close()


def test_filedb_double_close_no_error(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.close()
    db.close()


def test_filedb_upsert_and_load(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    sources = [("src1", "hash1", 100, 1.0, None, None)]
    images = [("c:/test/img.jpg", "src1", None, 1.5, None)]
    metas = [("c:/test/img.jpg", "dpi", "72", None)]
    db.upsert_sources(sources, images, metas)
    db.upsert_results([], [], [("src1", "rating", "5", 5.0)], [])
    prev = source_stats(db.read_conn)
    assert "src1" in prev
    assert prev["src1"] == (1.0, 100)
    db.close()


def test_filedb_delete_sources(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    sources = [("src1", "hash1", 100, 1.0, None, None)]
    db.upsert_sources(sources, [])
    db.delete_sources(["src1"])
    prev = source_stats(db.read_conn)
    assert "src1" not in prev
    db.close()


def test_filedb_delete_sources_by_path_prefixes(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    sources = [
        ("/root/dir/a.jpg", "hash1", 100, 1.0, None, None),
        ("/root/dir/nested/b.jpg", "hash2", 100, 1.0, None, None),
        ("/root/dir2/c.jpg", "hash3", 100, 1.0, None, None),
    ]
    images = [(source, source, None, 1.0, None) for source, *_ in sources]
    db.upsert_sources(sources, images)

    db.delete_source_trees(["/root/dir"])

    prev = source_stats(db.read_conn)
    assert set(prev) == {"/root/dir2/c.jpg"}
    rows = db.conn.execute("SELECT path FROM files ORDER BY path").fetchall()
    assert rows == [("/root/dir2/c.jpg",)]
    db.close()


def test_filedb_delete_sources_by_path_prefixes_escapes_like(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    sources = [
        ("/root/a_%/file.jpg", "hash1", 100, 1.0, None, None),
        ("/root/aX%/file.jpg", "hash2", 100, 1.0, None, None),
    ]
    db.upsert_sources(sources, [(source, source, None, 1.0, None) for source, *_ in sources])

    db.delete_source_trees(["/root/a_%"])

    prev = source_stats(db.read_conn)
    assert set(prev) == {"/root/aX%/file.jpg"}
    db.close()


def test_source_tree_condition_searches_the_source_indexes(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    condition, args = source_tree_condition("/root/dir")
    for table in ("sources", "collection_status"):
        plan = " ".join(row[3] for row in db.conn.execute(f"EXPLAIN QUERY PLAN SELECT * FROM {table} WHERE {condition}", args))
        assert "SCAN" not in plan, plan
    db.close()


def test_schema_no_change_preserves_data(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, 1.0, None)],
        [("c:/a.jpg", "k", "v", None)],
    )
    db.upsert_results([], [], [("src1", "tag", "val", None)], [])
    db.close()
    db2 = FileDB(tmp_path / "test.db")
    db2.start()
    db2.initialize_database()
    prev = source_stats(db2.read_conn)
    assert "src1" in prev
    db2.close()


def test_schema_change_recreates_and_preserves_rows(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, 1.0, None)],
    )
    db.conn.execute("ALTER TABLE sources ADD COLUMN extra_col TEXT")
    db.conn.commit()
    db.close()
    db2 = FileDB(tmp_path / "test.db")
    db2.start()
    db2.initialize_database()
    prev = source_stats(db2.read_conn)
    assert prev == {"src1": (1.0, 100)}
    cols = [r[1] for r in db2.conn.execute("PRAGMA table_info('sources')").fetchall()]
    assert "extra_col" not in cols
    db2.close()


def test_schema_change_cascades_to_children_without_data_loss(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, 1.0, None)],
        [("c:/a.jpg", "k", "v", None)],
    )
    db.conn.execute("ALTER TABLE sources ADD COLUMN extra_col TEXT")
    db.conn.commit()
    db.close()
    db2 = FileDB(tmp_path / "test.db")
    db2.start()
    db2.initialize_database()
    imgs = db2.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    metas = db2.conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0]
    assert imgs == 1
    assert metas == 1
    row = db2.conn.execute("SELECT value FROM meta_info WHERE path = ? AND key = ?", ("c:/a.jpg", "k")).fetchone()
    assert row == ("v",)
    db2.close()


def test_detect_no_changes_on_fresh_db(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    changed = db._detect_changed_tables()
    assert changed == set()
    db.close()


def test_table_signature_matches_expected(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    for name, _, create_sql in _TABLES:
        actual = _table_signature(db.conn, name)
        expected = _expected_table_signature(name, create_sql)
        assert actual == expected, f"{name}: actual={actual} expected={expected}"
    db.close()


def test_upsert_sources(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    sources = [("src1", "hash1", 100, 1.0, None, None)]
    images = [("c:/a.jpg", "src1", None, None, None)]
    db.upsert_sources(sources, images)
    prev = source_stats(db.read_conn)
    assert "src1" in prev
    row = db.read_conn.execute("SELECT aspect_ratio FROM files WHERE path='c:/a.jpg'").fetchone()
    assert row[0] is None
    db.close()


def test_upsert_sources_preserves_existing_aspect(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, 1.5, None)],
    )
    db.upsert_sources(
        [("src1", "hash1", 100, 2.0, None, None)],
        [("c:/a.jpg", "src1", None, None, None)],
    )
    row = db.read_conn.execute("SELECT aspect_ratio FROM files WHERE path='c:/a.jpg'").fetchone()
    assert row[0] == 1.5
    db.close()


def test_upsert_results(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, None, None)],
    )
    db.upsert_results(
        [("c:/a.jpg", "src1", None, 1.5, None)],
        [("c:/a.jpg", "width", "1920", 1920.0)],
        [("src1", "rating", "5", 5.0)],
        [("src1", "exif", "ok", 2.0)],
    )
    row = db.read_conn.execute("SELECT aspect_ratio FROM files WHERE path='c:/a.jpg'").fetchone()
    assert row[0] == 1.5
    cs_row = db.read_conn.execute("SELECT status FROM collection_status WHERE source='src1' AND collector='exif'").fetchone()
    assert cs_row[0] == "ok"
    meta_row = db.read_conn.execute("SELECT value FROM meta_info WHERE path='c:/a.jpg' AND key='width'").fetchone()
    assert meta_row[0] == "1920"
    tag_row = db.read_conn.execute("SELECT value FROM tags WHERE file_hash='hash1' AND key='rating'").fetchone()
    assert tag_row[0] == "5"
    db.close()


def test_upsert_results_skips_unregistered_entries_and_keeps_the_rest(tmp_path, monkeypatch):
    from wafer.core.db import file_db as file_db_module

    warnings = []
    monkeypatch.setattr(file_db_module.AppLogger, "warning", lambda msg, *a, **k: warnings.append(msg))
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources([("c:/a.zip", "hash1", 100, 1.0, None, None)], [("c:/a.zip", "c:/a.zip", None, None, None)])

    db.upsert_results(
        [("c:/a.zip::1.png", "c:/a.zip", "1.png", 1.0, "zip"), ("//?/c:/a.zip::1.png", "//?/c:/a.zip", "1.png", 1.0, "zip")],
        [("c:/a.zip", "zip.entries", "1", 1.0), ("//?/c:/a.zip", "zip.entries", "1", 1.0), ("c:/deleted.png", "exif.w", "1", 1.0)],
        [("c:/a.zip", "zip.k", "v", None), ("//?/c:/a.zip", "zip.k", "v", None)],
        [("c:/a.zip", "zip", "ok", 1.0), ("//?/c:/a.zip", "zip", "ok", 1.0)],
    )

    conn = db.read_conn
    assert [r[0] for r in conn.execute("SELECT path FROM files ORDER BY path")] == ["c:/a.zip", "c:/a.zip::1.png"]
    assert conn.execute("SELECT path, value FROM meta_info").fetchall() == [("c:/a.zip", "1")]
    assert conn.execute("SELECT file_hash, value FROM tags").fetchall() == [("hash1", "v")]
    assert conn.execute("SELECT source, status FROM collection_status").fetchall() == [("c:/a.zip", "ok")]
    assert len(warnings) == 1 and "1 sources, 2 paths" in warnings[0]
    db.close()


def test_insert_pending(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None), ("src2", "hash2", 200, 2.0, None, None)],
        [("c:/a.jpg", "src1", None, None, None), ("c:/b.jpg", "src2", None, None, None)],
    )
    db.insert_pending(["src1", "src2"], ["exif"])
    rows = read_pending_sources(db.read_conn, "exif", 5000)
    assert len(rows) == 2
    sources = {r[0] for r in rows}
    assert sources == {"src1", "src2"}
    db.close()


def test_pending_sources_carry_what_a_dispatch_batch_needs(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources([("src1", "hash1", 100, 1.0, None, None)], [("c:/a.jpg", "src1", None, None, None)])
    db.insert_pending(["src1"], ["exif"])
    assert read_pending_sources(db.read_conn, "exif", 5000) == [("src1", 1.0, 100, "hash1")]
    assert read_pending_sources(db.read_conn, "exif", 10) == [("src1", 1.0, 100, "hash1")]
    assert source_stats(db.read_conn) == {"src1": (1.0, 100)}
    db.close()


def test_read_pending_sources_excludes_completed(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None), ("src2", "hash2", 200, 2.0, None, None)],
        [("c:/a.jpg", "src1", None, None, None), ("c:/b.jpg", "src2", None, None, None)],
    )
    db.insert_pending(["src1", "src2"], ["exif"])
    db.mark_dispatched(["src1"], "exif")
    db.upsert_results([], [], [], [("src1", "exif", "ok", 1.0)])
    rows = read_pending_sources(db.read_conn, "exif", 5000)
    assert len(rows) == 1
    assert rows[0][0] == "src2"
    db.close()


def test_collection_status_cascade_delete(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, None, None)],
    )
    db.insert_pending(["src1"], ["exif"])
    db.delete_sources(["src1"])
    rows = db.conn.execute("SELECT COUNT(*) FROM collection_status").fetchone()[0]
    assert rows == 0
    db.close()


def test_rename_paths_single_file(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("c:/old/img.jpg", "hash1", 100, 1.0, None, None)],
        [("c:/old/img.jpg", "c:/old/img.jpg", None, 1.5, None)],
        [("c:/old/img.jpg", "width", "1920", 1920.0), ("c:/old/img.jpg", "name", "img.jpg", None), ("c:/old/img.jpg", "path", "c:/old/img.jpg", None)],
    )
    db.upsert_results([], [], [("c:/old/img.jpg", "rating", "5", 5.0)], [])
    db.insert_pending(["c:/old/img.jpg"], ["exif"])
    missing = db.rename_paths([("c:/old/img.jpg", "c:/new/img.jpg")])
    assert missing == []
    assert db.read_conn.execute("SELECT COUNT(*) FROM sources WHERE source='c:/old/img.jpg'").fetchone()[0] == 0
    src_row = db.read_conn.execute("SELECT file_hash, size FROM sources WHERE source='c:/new/img.jpg'").fetchone()
    assert src_row == ("hash1", 100)
    file_row = db.read_conn.execute("SELECT aspect_ratio FROM files WHERE path='c:/new/img.jpg'").fetchone()
    assert file_row[0] == 1.5
    meta_row = db.read_conn.execute("SELECT value FROM meta_info WHERE path='c:/new/img.jpg' AND key='width'").fetchone()
    assert meta_row[0] == "1920"
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info WHERE path='c:/old/img.jpg'").fetchone()[0] == 0
    tag_row = db.read_conn.execute("SELECT value FROM tags WHERE file_hash='hash1' AND key='rating'").fetchone()
    assert tag_row[0] == "5"
    cs_row = db.read_conn.execute("SELECT source FROM collection_status WHERE source='c:/new/img.jpg'").fetchone()
    assert cs_row is not None
    assert db.read_conn.execute("SELECT COUNT(*) FROM collection_status WHERE source='c:/old/img.jpg'").fetchone()[0] == 0
    db.close()


def test_load_source_signatures(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("c:/a.jpg", "hash_a", 100, 1.0, None, None), ("c:/b.jpg", "hash_b", 200, 2.0, None, None)],
        [("c:/a.jpg", "c:/a.jpg", None, 1.0, None), ("c:/b.jpg", "c:/b.jpg", None, 1.0, None)],
    )

    signatures = db.load_source_signatures(["c:/a.jpg", "c:/missing.jpg", "c:/b.jpg", "c:/a.jpg"])

    assert signatures == {"c:/a.jpg": ("hash_a", 100), "c:/b.jpg": ("hash_b", 200)}
    db.close()


def test_rename_paths_updates_virtual_children_by_source_prefix(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    source = "c:/data/archive.zip"
    new_source = "c:/new/renamed.zip"
    child = build_virtual_path(source, "folder/a%b::c.png")
    new_child = build_virtual_path(new_source, "folder/a%b::c.png")
    other_source = "c:/data/archive.zip2"
    other_child = build_virtual_path(other_source, "folder/a.png")
    db.upsert_sources(
        [(source, "hash_zip", 100, 1.0, None, None), (other_source, "hash_other", 200, 2.0, None, None)],
        [
            (source, source, "archive.zip", 1.0, None),
            (child, source, "a%b::c.png", 1.5, "zip"),
            (other_source, other_source, "archive.zip2", 1.0, None),
            (other_child, other_source, "a.png", 1.0, "zip"),
        ],
        [
            (source, "path", source, None),
            (child, "path", child, None),
        ],
    )
    db.insert_pending([source, other_source], ["zip"])
    db.rename_paths([(source, new_source)])

    assert db.read_conn.execute("SELECT COUNT(*) FROM files WHERE path = ?", (child,)).fetchone()[0] == 0
    row = db.read_conn.execute("SELECT source, source_extension FROM files WHERE path = ?", (new_child,)).fetchone()
    assert row == (new_source, "zip")
    assert db.read_conn.execute("SELECT source FROM collection_status WHERE collector='zip' AND source = ?", (new_source,)).fetchone() is not None
    assert db.read_conn.execute("SELECT path FROM files WHERE path = ?", (other_child,)).fetchone()[0] == other_child
    assert db.read_conn.execute("SELECT name FROM files WHERE path = ?", (new_child,)).fetchone()[0] == "a%b::c.png"
    assert db.read_conn.execute("SELECT name FROM files WHERE path = ?", (new_source,)).fetchone()[0] == "renamed.zip"
    db.close()


def test_collection_results_return_how_many_archive_children_they_removed(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    source = "c:/data/archive.zip"
    kept = build_virtual_path(source, "a.png")
    gone = build_virtual_path(source, "b.png")
    db.upsert_sources(
        [(source, "hash_zip", 100, 1.0, None, None)],
        [(source, source, "archive.zip", 1.0, None), (kept, source, "a.png", 1.0, "zip"), (gone, source, "b.png", 1.0, "zip")],
        [],
    )
    status = [(source, "zip", "ok", 1.0)]

    assert db.upsert_results([(kept, source, "a.png", 1.0, "zip")], [], [], status) == 1
    assert db.upsert_results([(kept, source, "a.png", 1.0, "zip")], [], [], status) == 0
    assert db.upsert_results([], [], [], status, cleanup=False) == 0
    assert db.upsert_results([], [], [], status) == 1
    db.close()


def test_rename_paths_batch(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [
            ("c:/dir/a.jpg", "hash_a", 100, 1.0, None, None),
            ("c:/dir/b.jpg", "hash_b", 200, 2.0, None, None),
        ],
        [
            ("c:/dir/a.jpg", "c:/dir/a.jpg", None, 1.0, None),
            ("c:/dir/b.jpg", "c:/dir/b.jpg", None, 2.0, None),
        ],
        [("c:/dir/a.jpg", "k", "v1", None), ("c:/dir/b.jpg", "k", "v2", None)],
    )
    db.rename_paths(
        [
            ("c:/dir/a.jpg", "c:/new/a.jpg"),
            ("c:/dir/b.jpg", "c:/new/b.jpg"),
        ]
    )
    prev = source_stats(db.read_conn)
    assert "c:/new/a.jpg" in prev
    assert "c:/new/b.jpg" in prev
    assert "c:/dir/a.jpg" not in prev
    assert "c:/dir/b.jpg" not in prev
    meta_a = db.read_conn.execute("SELECT value FROM meta_info WHERE path='c:/new/a.jpg' AND key='k'").fetchone()
    assert meta_a[0] == "v1"
    db.close()


def test_rename_paths_updates_filename(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("c:/dir/old_name.jpg", "hash1", 100, 1.0, None, None)],
        [("c:/dir/old_name.jpg", "c:/dir/old_name.jpg", "old_name.jpg", 1.0, None)],
        [("c:/dir/old_name.jpg", "path", "c:/dir/old_name.jpg", None)],
    )
    db.rename_paths([("c:/dir/old_name.jpg", "c:/dir/new_name.jpg")])
    row = db.read_conn.execute("SELECT name FROM files WHERE path='c:/dir/new_name.jpg'").fetchone()
    assert row[0] == "new_name.jpg"
    db.close()


def test_rename_paths_nonexistent_source(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    missing = db.rename_paths([("c:/nonexistent.jpg", "c:/new.jpg")])
    assert missing == ["c:/new.jpg"]
    assert db.read_conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    db.close()


def test_rename_paths_replaces_a_registered_destination(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    sources = [("c:/a.png", "hash_a", 1, 1.0, None, None), ("c:/b.png", "hash_b", 2, 2.0, None, None), ("c:/z.zip", "hash_z", 3, 3.0, None, None)]
    db.upsert_sources(sources, [(source, source, None, 1.0, None) for source, *_ in sources], [("c:/b.png", "k", "old b", None)])

    missing = db.rename_paths([("c:/z.zip", "c:/zz.zip"), ("c:/a.png", "c:/b.png")])

    assert missing == []
    rows = db.read_conn.execute("SELECT source, file_hash FROM sources ORDER BY source").fetchall()
    assert rows == [("c:/b.png", "hash_a"), ("c:/zz.zip", "hash_z")]
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0] == 0
    db.close()


def test_rename_paths_keeps_the_destination_when_the_source_is_unknown(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources([("c:/b.png", "hash_b", 2, 2.0, None, None)], [("c:/b.png", "c:/b.png", None, 1.0, None)])

    missing = db.rename_paths([("c:/a.png", "c:/b.png")])

    assert missing == ["c:/b.png"]
    assert db.read_conn.execute("SELECT source FROM sources").fetchall() == [("c:/b.png",)]
    db.close()


def _setup_db_with_pending(tmp_path, sources_count=3):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    srcs = [(f"src{i}", f"h{i}", 100, 1.0, None, None) for i in range(sources_count)]
    imgs = [(f"src{i}", f"src{i}", None, 1.0, None) for i in range(sources_count)]
    db.upsert_sources(srcs, imgs)
    db.insert_pending([f"src{i}" for i in range(sources_count)], ["exif"])
    return db


def test_mark_dispatched(tmp_path):
    db = _setup_db_with_pending(tmp_path)
    db.mark_dispatched(["src0", "src1"], "exif")
    pending = read_pending_sources(db.read_conn, "exif", 5000)
    assert len(pending) == 1
    assert pending[0][0] == "src2"
    dispatched = db.read_conn.execute("SELECT source FROM collection_status WHERE status='dispatched' ORDER BY source").fetchall()
    assert [r[0] for r in dispatched] == ["src0", "src1"]
    db.close()


def test_mark_dispatched_empty(tmp_path):
    db = _setup_db_with_pending(tmp_path)
    db.mark_dispatched([], "exif")
    pending = read_pending_sources(db.read_conn, "exif", 5000)
    assert len(pending) == 3
    db.close()


def test_mark_dispatched_only_affects_pending(tmp_path):
    db = _setup_db_with_pending(tmp_path)
    db.conn.execute("UPDATE collection_status SET status='ok' WHERE source='src0'")
    db.conn.commit()
    db.mark_dispatched(["src0", "src1"], "exif")
    ok = db.read_conn.execute("SELECT status FROM collection_status WHERE source='src0'").fetchone()
    assert ok[0] == "ok"
    db.close()


def test_reset_stale(tmp_path):
    db = _setup_db_with_pending(tmp_path)
    db.mark_dispatched(["src0", "src1"], "exif")
    reset = db.reset_stale(["exif"])
    assert {name: sorted(sources) for name, sources in reset.items()} == {"exif": ["src0", "src1"]}
    pending = read_pending_sources(db.read_conn, "exif", 5000)
    assert len(pending) == 3
    db.close()


def test_reset_stale_keeps_the_given_sources_dispatched(tmp_path):
    db = _setup_db_with_pending(tmp_path)
    db.mark_dispatched(["src0", "src1"], "exif")
    reset = db.reset_stale(["exif"], keep={"exif": {"src0"}})
    assert reset == {"exif": ["src1"]}
    status = db.read_conn.execute("SELECT status FROM collection_status WHERE source='src0'").fetchone()
    assert status[0] == "dispatched"
    db.close()


def test_reset_stale_does_not_affect_ok(tmp_path):
    db = _setup_db_with_pending(tmp_path)
    db.conn.execute("UPDATE collection_status SET status='ok' WHERE source='src0'")
    db.conn.commit()
    db.mark_dispatched(["src1"], "exif")
    reset = db.reset_stale(["exif"])
    assert reset == {"exif": ["src1"]}
    ok = db.read_conn.execute("SELECT status FROM collection_status WHERE source='src0'").fetchone()
    assert ok[0] == "ok"
    db.close()


def _write_exif_result(db):
    db.upsert_results([], [("src0", "exif.w", "1", 1.0)], [], [("src0", "exif", "ok", 2.0)])
    status = db.read_conn.execute("SELECT status, collected_at FROM collection_status WHERE source='src0' AND collector='exif'").fetchone()
    meta = db.read_conn.execute("SELECT value FROM meta_info WHERE path='src0' AND key='exif.w'").fetchone()
    return status, meta


def test_result_keeps_requeued_pending_row(tmp_path):
    db = _setup_db_with_pending(tmp_path, 1)
    db.mark_dispatched(["src0"], "exif")
    db.insert_pending(["src0"], ["exif"])

    assert _write_exif_result(db) == (("pending", None), ("1",))
    db.close()


def test_result_updates_dispatched_row(tmp_path):
    db = _setup_db_with_pending(tmp_path, 1)
    db.mark_dispatched(["src0"], "exif")

    assert _write_exif_result(db) == (("ok", 2.0), ("1",))
    db.close()


def test_result_inserts_missing_row(tmp_path):
    db = _setup_db_with_pending(tmp_path, 1)
    db.conn.execute("DELETE FROM collection_status")
    db.conn.commit()

    assert _write_exif_result(db) == (("ok", 2.0), ("1",))
    db.close()


def test_concurrent_writes_no_error(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    count = 50
    srcs = [(f"src{i}", f"h{i}", 100, 1.0, None, None) for i in range(count)]
    imgs = [(f"src{i}", f"src{i}", None, 1.0, None) for i in range(count)]
    db.upsert_sources(srcs, imgs)
    db.insert_pending([f"src{i}" for i in range(count)], ["exif"])
    errors = []
    barrier = threading.Barrier(2)

    def writer_a():
        try:
            barrier.wait()
            db.mark_dispatched([f"src{i}" for i in range(0, count, 2)], "exif")
        except Exception as e:
            errors.append(e)

    def writer_b():
        try:
            barrier.wait()
            db.upsert_sources(
                [(f"src_new{i}", f"hn{i}", 200, 2.0, None, None) for i in range(10)],
                [(f"src_new{i}", f"src_new{i}", None, 1.0, None) for i in range(10)],
            )
        except Exception as e:
            errors.append(e)

    t1 = threading.Thread(target=writer_a)
    t2 = threading.Thread(target=writer_b)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert errors == [], f"Concurrent writes raised errors: {errors}"
    db.close()


def test_checkpoint_during_writes_from_other_threads_fails_nothing(tmp_path, monkeypatch):
    import wafer.core.db.file_db as file_db_module

    db = _setup_db_with_pending(tmp_path, sources_count=2000)
    sources = [f"src{i}" for i in range(2000)]
    failures = []
    real_debug = file_db_module.AppLogger.debug

    def record_checkpoint_failure(message, *args, **kwargs):
        if message.startswith("wal_checkpoint"):
            failures.append(message)
        return real_debug(message, *args, **kwargs)

    monkeypatch.setattr(file_db_module.AppLogger, "debug", record_checkpoint_failure)
    writing = threading.Event()
    writing.set()

    def writer():
        try:
            for _ in range(100):
                db.mark_dispatched(sources, "exif")
                db.reset_stale(["exif"])
        except Exception as e:
            failures.append(f"writer: {type(e).__name__}: {e}")
        finally:
            writing.clear()

    def checkpointer():
        while writing.is_set():
            db.checkpoint("PASSIVE")

    threads = [threading.Thread(target=writer), threading.Thread(target=checkpointer)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    db.close()
    assert failures == []


def _setup_db_with_collected(tmp_path, collectors=("exif",)):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    srcs = [("src0", "h0", 100, 1.0, None, None), ("src1", "h1", 200, 2.0, None, None)]
    imgs = [("c:/a.jpg", "src0", None, 1.5, None), ("c:/b.jpg", "src1", None, 1.0, None)]
    metas = [
        ("c:/a.jpg", "exif.width", "1920", 1920.0),
        ("c:/a.jpg", "exif.height", "1080", 1080.0),
        ("c:/b.jpg", "exif.width", "800", 800.0),
        ("c:/a.jpg", "basic.name", "a.jpg", None),
    ]
    tags = [
        ("src0", "exif.camera", "Canon", None),
        ("src1", "exif.camera", "Nikon", None),
        ("src0", "ai.style", "portrait", None),
    ]
    db.upsert_sources(srcs, imgs, metas)
    db.upsert_results([], [], tags, [])
    for coll in collectors:
        db.insert_pending(["src0", "src1"], [coll])
        db.mark_dispatched(["src0", "src1"], coll)
        db.conn.execute(
            "UPDATE collection_status SET status='ok', collected_at=1.0 WHERE collector=?",
            (coll,),
        )
        db.conn.commit()
    return db


def test_reset_collection_delete_deletes_source_extension_children(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    source = "archive.zip"
    child = build_virtual_path(source, "folder/image.png")
    db.upsert_sources(
        [(source, "hash_zip", 100, 1.0, None, None)],
        [(source, source, None, 1.0, None)],
    )
    db.upsert_results(
        [(child, source, "image.png", 1.0, "zip")],
        [(child, "path", child, None)],
        [],
        [(source, "zip", "ok", 2.0)],
    )
    db.reset_collection("zip", delete=True, re_collect=False)
    paths = [row[0] for row in db.read_conn.execute("SELECT path FROM files ORDER BY path").fetchall()]
    assert paths == [source]
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info WHERE path = ?", (child,)).fetchone()[0] == 0
    assert db.read_conn.execute("SELECT COUNT(*) FROM collection_status WHERE collector = 'zip'").fetchone()[0] == 0
    db.close()


def test_reset_collection_delete_no_match(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del, child_del, _ = db.reset_collection("nonexistent", delete=True, re_collect=False)
    assert meta_del == 0
    assert tags_del == 0
    assert child_del == 0
    db.close()


def test_reset_collection_delete_scoped_by_source_and_collector(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del, child_del, _ = db.reset_collection("exif", sources=["src0"], delete=True, re_collect=False)
    assert (meta_del, tags_del, child_del) == (2, 1, 0)
    keys = sorted(r[0] for r in db.read_conn.execute("SELECT key FROM meta_info").fetchall())
    assert keys == ["basic.name", "exif.width"]
    tags = sorted(r[0] for r in db.read_conn.execute("SELECT key FROM tags").fetchall())
    assert tags == ["ai.style", "exif.camera"]
    db.close()


def test_delete_keys_deletes_specific_keys(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del = db.reset_collection(keys=["exif.width"], re_collect=False)[:2]
    assert meta_del == 2
    assert tags_del == 0
    remaining = db.read_conn.execute("SELECT key FROM meta_info WHERE key = 'exif.width'").fetchall()
    assert remaining == []
    kept = db.read_conn.execute("SELECT key FROM meta_info WHERE key = 'exif.height'").fetchall()
    assert len(kept) == 1
    db.close()


def test_delete_keys_deletes_from_tags(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del = db.reset_collection(keys=["exif.camera"], re_collect=False)[:2]
    assert meta_del == 0
    assert tags_del == 2
    remaining = db.read_conn.execute("SELECT key FROM tags WHERE key = 'exif.camera'").fetchall()
    assert remaining == []
    db.close()


def test_delete_keys_empty_list(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del = db.reset_collection(keys=[], re_collect=False)[:2]
    assert meta_del == 0
    assert tags_del == 0
    db.close()


def test_delete_keys_no_match(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del = db.reset_collection(keys=["nonexistent.key"], re_collect=False)[:2]
    assert meta_del == 0
    assert tags_del == 0
    db.close()


def test_reset_collection_recollect_by_collector(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_before = db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0]
    tags_before = db.read_conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0]
    affected = sum(db.reset_collection("exif")[3].values())
    assert affected == 2
    rows = db.read_conn.execute("SELECT status, collected_at FROM collection_status WHERE collector='exif'").fetchall()
    assert len(rows) == 2
    for status, collected_at in rows:
        assert status == "pending"
        assert collected_at is None
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0] == meta_before
    assert db.read_conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == tags_before
    db.close()


def test_reset_collection_recollect_by_sources(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ocr"))
    affected = sum(db.reset_collection(sources=["src0"])[3].values())
    assert affected == 2
    rows = db.read_conn.execute("SELECT status FROM collection_status WHERE source='src0'").fetchall()
    assert all(status == "pending" for (status,) in rows)
    other = db.read_conn.execute("SELECT status FROM collection_status WHERE source='src1'").fetchall()
    assert all(status == "ok" for (status,) in other)
    db.close()


def test_reset_collection_recollect_collector_and_sources(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ocr"))
    affected = sum(db.reset_collection("exif", sources=["src0"])[3].values())
    assert affected == 1
    db.close()


def test_reset_collection_recollect_by_prefixes(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    affected = sum(db.reset_collection(prefixes=["src0"])[3].values())
    assert affected == 1
    db.close()


def test_reset_collection_recollect_all(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ocr"))
    affected = sum(db.reset_collection()[3].values())
    assert affected == 4
    rows = db.read_conn.execute("SELECT status FROM collection_status").fetchall()
    assert all(status == "pending" for (status,) in rows)
    db.close()


def test_reset_collection_recollect_no_match(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    affected = sum(db.reset_collection("nonexistent")[3].values())
    assert affected == 0
    db.close()


def test_reset_collection_delete_and_recollect_atomic(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del, child_del, pending = db.reset_collection("exif", delete=True, re_collect=True)
    assert meta_del == 3
    assert tags_del == 2
    assert child_del == 0
    assert pending == {"exif": 2}
    assert [r[0] for r in db.read_conn.execute("SELECT key FROM meta_info").fetchall()] == ["basic.name"]
    rows = db.read_conn.execute("SELECT status, collected_at FROM collection_status WHERE collector='exif'").fetchall()
    assert len(rows) == 2
    for status, collected_at in rows:
        assert status == "pending"
        assert collected_at is None
    db.close()


def test_reset_collection_delete_only_drops_status(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del, _, pending = db.reset_collection("exif", delete=True, re_collect=False)
    assert meta_del == 3
    assert tags_del == 2
    assert pending == {}
    assert db.read_conn.execute("SELECT COUNT(*) FROM collection_status WHERE collector='exif'").fetchone()[0] == 0
    db.close()


def test_reset_collection_keys_delete_recollect_combined(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ocr"))
    meta_del, tags_del, _, pending = db.reset_collection("exif", keys=["basic.name"], delete=True, re_collect=True)
    assert ("basic.name",) not in db.read_conn.execute("SELECT key FROM meta_info").fetchall()
    assert meta_del == 4
    assert tags_del == 2
    assert pending == {"exif": 2}
    ocr = db.read_conn.execute("SELECT status FROM collection_status WHERE collector='ocr'").fetchall()
    assert all(status == "ok" for (status,) in ocr)
    db.close()


def test_reset_collection_recollect_only_keeps_data(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_before = db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0]
    _, _, _, pending = db.reset_collection("exif", delete=False, re_collect=True)
    assert pending == {"exif": 2}
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0] == meta_before
    db.close()


def test_reset_collection_refuses_whole_db_delete_without_scope(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_before = db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0]
    meta_del, tags_del, child_del, pending = db.reset_collection(None, delete=True, re_collect=False)
    assert (meta_del, tags_del, child_del) == (0, 0, 0)
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0] == meta_before
    db.close()


def test_reset_collection_all_collectors_delete_scoped_by_source(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_del, tags_del, child_del, _ = db.reset_collection(None, sources=["src0"], delete=True, re_collect=False)
    assert (meta_del, tags_del, child_del) == (3, 2, 0)
    keys = sorted(r[0] for r in db.read_conn.execute("SELECT key FROM meta_info").fetchall())
    assert keys == ["exif.width"]
    tags = [r[0] for r in db.read_conn.execute("SELECT key FROM tags").fetchall()]
    assert tags == ["exif.camera"]
    db.close()


def test_reset_collection_refuses_whole_db_delete_with_empty_scope_values(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    meta_before = db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0]
    meta_del, tags_del, child_del, pending = db.reset_collection(None, sources=[""], delete=True, re_collect=False)
    assert (meta_del, tags_del, child_del) == (0, 0, 0)
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0] == meta_before
    db.close()


def _setup_prefix_db(tmp_path):
    db = FileDB(tmp_path / "prefix.db")
    db.start()
    db.initialize_database()
    sources = ["d_r", "d_r/child", "d_r/child/deep", "dXr", "d_r%weird"]
    srcs = [(s, f"h{i}", 100, 1.0, None, None) for i, s in enumerate(sources)]
    imgs = [(f"{s}/img.jpg", s, None, 1.0, None) for s in sources]
    metas = [(f"{s}/img.jpg", "exif.width", "10", 10.0) for s in sources]
    db.upsert_sources(srcs, imgs, metas)
    db.insert_pending(sources, ["exif"])
    db.mark_dispatched(sources, "exif")
    db.conn.execute("UPDATE collection_status SET status='ok', collected_at=1.0")
    db.conn.commit()
    return db, sources


def test_reset_collection_prefix_scoped_delete_with_special_chars(tmp_path):
    db, sources = _setup_prefix_db(tmp_path)
    db.reset_collection("exif", prefixes=["d_r"], delete=True, re_collect=True)
    pending = {s for (s,) in db.read_conn.execute("SELECT source FROM collection_status WHERE status='pending'").fetchall()}
    assert pending == {"d_r", "d_r/child", "d_r/child/deep"}
    remaining_meta = {r[0] for r in db.read_conn.execute("SELECT path FROM meta_info").fetchall()}
    assert remaining_meta == {"dXr/img.jpg", "d_r%weird/img.jpg"}
    ok = {s for (s,) in db.read_conn.execute("SELECT source FROM collection_status WHERE status='ok'").fetchall()}
    assert ok == {"dXr", "d_r%weird"}
    db.close()


def test_delete_all_sources(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    affected = db.delete_all_sources()
    assert affected == 2
    assert db.read_conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    assert db.read_conn.execute("SELECT COUNT(*) FROM meta_info").fetchone()[0] == 0
    assert db.read_conn.execute("SELECT COUNT(*) FROM collection_status").fetchone()[0] == 0
    db.close()


def test_ensure_hash_indexes_deduplicates(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    cur = db.conn.cursor()
    db._ensure_hash_indexes(cur, [("src1", "hash1", 100, 1.0), ("src2", "hash2", 200, 2.0), ("src3", "hash1", 300, 3.0)])
    db.conn.commit()
    rows = db.conn.execute("SELECT COUNT(*) FROM hash_index").fetchone()[0]
    assert rows == 2
    cur.close()
    db.close()


def test_backup_and_recreate_corrupt_db(tmp_path):
    db_path = tmp_path / "corrupt.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE dummy (id INTEGER, data TEXT)")
    conn.executemany(
        "INSERT INTO dummy VALUES (?, ?)",
        [(i, "x" * 200) for i in range(500)],
    )
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()
    with open(str(db_path), "r+b") as f:
        f.seek(4096 * 2)
        f.write(b"\x00" * 4096)
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    assert db.conn is not None
    assert db.backup_path.exists()
    db.close()


def test_insert_pending_skips_missing_sources(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None)],
        [("c:/a.jpg", "src1", None, None, None)],
    )
    db.insert_pending(["src1", "nonexistent_src"], ["exif"])
    rows = db.read_conn.execute("SELECT source FROM collection_status WHERE collector='exif'").fetchall()
    sources = {r[0] for r in rows}
    assert sources == {"src1"}
    assert "nonexistent_src" not in sources
    db.close()


def _setup_db_for_parser(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources(
        [("src1", "hash1", 100, 1.0, None, None), ("src2", "hash2", 200, 2.0, None, None)],
        [("src1", "src1", None, 1.0, None), ("src2", "src2", None, 1.5, None)],
        [("src1", "exif.parameters", "steps:20", None), ("src1", "exif.other", "val", None), ("src2", "exif.parameters", "steps:30", None)],
    )
    db.upsert_results([], [], [("src1", "wd14.general", "cat", None)], [])
    return db


def test_result_deletes_no_source(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    db.upsert_results(
        [],
        [],
        [],
        [],
        [
            ("src1", None, ["exif.parameters"], ["wd14.general"]),
        ],
    )
    cur = db.read_conn.cursor()
    cur.execute("SELECT key FROM meta_info WHERE path='src1'")
    meta_keys = {r[0] for r in cur.fetchall()}
    assert "exif.parameters" not in meta_keys
    cur.execute("SELECT key FROM tags WHERE file_hash='hash1'")
    tag_keys = {r[0] for r in cur.fetchall()}
    assert "wd14.general" in tag_keys
    cur.close()
    db.close()


def test_result_deletes_empty(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    db.upsert_results([], [], [], [], [], cleanup=False)
    cur = db.read_conn.cursor()
    cur.execute("SELECT COUNT(*) FROM meta_info WHERE path='src1'")
    assert cur.fetchone()[0] == 2
    cur.close()
    db.close()


def test_find_sources_with_trigger_keys(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    sources = db.find_sources_with_trigger_keys(("exif.parameters",), "sd_meta")
    assert set(sources) == {"src1", "src2"}
    db.close()


def test_find_sources_with_trigger_keys_excludes_processed(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    db.insert_pending(["src1"], ["sd_meta"])
    db.upsert_results([], [], [], [("src1", "sd_meta", "ok", 1.0)])
    sources = db.find_sources_with_trigger_keys(("exif.parameters",), "sd_meta")
    assert "src1" not in sources
    assert "src2" in sources
    db.close()


def test_find_sources_with_trigger_keys_from_tags(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    sources = db.find_sources_with_trigger_keys(("wd14.general",), "tag_proc")
    assert "src1" in sources
    db.close()


def test_find_sources_with_trigger_keys_returns_the_archive_for_its_entries(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    archive = "c:/a.zip"
    entry = build_virtual_path(archive, "x.png")
    db.upsert_sources(
        [(archive, "hash_zip", 100, 1.0, None, None)],
        [(archive, archive, None, 1.0, None), (entry, archive, None, 1.0, None)],
        [(entry, "exif.parameters", "steps:20", None)],
    )
    db.upsert_results([], [], [(archive, "wd14.general", "cat", None)], [])

    assert db.find_sources_with_trigger_keys(("exif.parameters", "wd14.general"), "sd_meta") == [archive]
    db.insert_pending([archive], ["sd_meta"])
    assert db.find_sources_with_trigger_keys(("exif.parameters", "wd14.general"), "sd_meta") == []
    db.close()


def test_get_trigger_metadata(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    meta = db.get_trigger_metadata(["src1", "src2"], ("exif.parameters",))
    assert meta["src1"] == {"exif.parameters": "steps:20"}
    assert meta["src2"] == {"exif.parameters": "steps:30"}
    db.close()


def test_get_trigger_metadata_includes_tags(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    meta = db.get_trigger_metadata(["src1"], ("wd14.general",))
    assert meta["src1"] == {"wd14.general": "cat"}
    db.close()


def test_get_trigger_metadata_empty(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    meta = db.get_trigger_metadata([], ("exif.parameters",))
    assert meta == {}
    meta = db.get_trigger_metadata(["src1"], ())
    assert meta == {}
    db.close()


def test_failed_schema_recreate_keeps_the_old_tables(tmp_path):
    import pytest

    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE hash_index (file_hash TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE sources (source TEXT PRIMARY KEY, file_hash TEXT, size INTEGER, modified REAL, created REAL, collected REAL)")
    conn.execute("INSERT INTO sources (source, file_hash) VALUES ('src1', NULL)")
    conn.commit()
    conn.close()

    db = FileDB(path)
    db.start()
    with pytest.raises(sqlite3.IntegrityError):
        db.initialize_database()
    db.close()

    conn = sqlite3.connect(path)
    tables = sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"))
    rows = conn.execute("SELECT source FROM sources").fetchall()
    conn.close()
    assert tables == ["hash_index", "sources"]
    assert rows == [("src1",)]


def _db_with_sources(tmp_path, count=2):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    names = [chr(ord("a") + i) for i in range(count)]
    db.upsert_sources([(n, f"h{n}", 1, 1.0, None, None) for n in names], [(f"c:/{n}.jpg", n, None, None, None) for n in names])
    return db


def test_insert_pending_counts_only_rows_that_become_pending(tmp_path):
    db = _db_with_sources(tmp_path)
    assert db.insert_pending(["a", "b"], ["exif"]) == {"exif": 2}
    assert db.insert_pending(["a", "b"], ["exif"]) == {}
    db.mark_dispatched(["a"], "exif")
    assert db.insert_pending(["a"], ["exif"]) == {"exif": 1}
    db.close()


def test_insert_pending_counts_per_collector(tmp_path):
    db = _db_with_sources(tmp_path)
    assert db.insert_pending(["a", "b"], ["exif", "ffmpeg"]) == {"exif": 2, "ffmpeg": 2}
    db.mark_dispatched(["a"], "ffmpeg")
    assert db.insert_pending(["a", "b"], ["exif", "ffmpeg"]) == {"ffmpeg": 1}
    db.close()


def test_insert_pending_counts_rows_reset_from_ok(tmp_path):
    db = _setup_db_with_collected(tmp_path)
    assert db.insert_pending(["src0", "src1"], ["exif"]) == {"exif": 2}
    db.close()


def test_insert_pending_counts_only_existing_sources_after_integrity_error(tmp_path):
    db = _db_with_sources(tmp_path, 1)
    assert db.insert_pending(["a", "missing"], ["exif"]) == {"exif": 1}
    assert db.insert_pending(["a", "missing"], ["exif"]) == {}
    db.close()


def test_insert_pending_with_nothing_returns_empty(tmp_path):
    db = _db_with_sources(tmp_path)
    assert db.insert_pending([], ["exif"]) == {}
    assert db.insert_pending(["a"], []) == {}
    db.close()


def test_mark_pending_without_a_collector_counts_each_collector(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ffmpeg"))
    db.conn.execute("UPDATE collection_status SET status='pending', collected_at=NULL WHERE collector='ffmpeg' AND source='src0'")
    db.conn.commit()
    with db._write_lock, db.conn:
        cur = db.conn.cursor()
        counts = db._mark_pending_cur(cur, None, None, None)
        cur.close()
    assert counts == {"exif": 2, "ffmpeg": 1}
    db.close()


def test_mark_pending_counts_by_scope(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ffmpeg"))
    with db._write_lock, db.conn:
        cur = db.conn.cursor()
        assert db._mark_pending_cur(cur, "exif", None, None) == {"exif": 2}
        assert db._mark_pending_cur(cur, "exif", None, None) == {}
        assert db._mark_pending_cur(cur, None, ["src0"], None) == {"ffmpeg": 1}
        assert db._mark_pending_cur(cur, None, None, ["src1"]) == {"ffmpeg": 1}
        cur.close()
    db.close()


def test_reset_collection_recollect_returns_the_total_of_new_pending_rows(tmp_path):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ocr"))
    assert sum(db.reset_collection()[3].values()) == 4
    assert sum(db.reset_collection()[3].values()) == 0
    db.close()


def test_count_pending_sources(tmp_path):
    db = _db_with_sources(tmp_path, 3)
    assert count_pending_sources(db.read_conn, "exif") == 0
    db.insert_pending(["a", "b", "c"], ["exif"])
    db.insert_pending(["a"], ["ffmpeg"])
    db.mark_dispatched(["c"], "exif")
    assert count_pending_sources(db.read_conn, "exif") == 2
    assert count_pending_sources(db.read_conn, "ffmpeg") == 1
    db.close()


def test_mark_pending_counts_a_row_once_for_overlapping_scopes(tmp_path, monkeypatch):
    db = _setup_db_with_collected(tmp_path, collectors=("exif", "ffmpeg"))
    monkeypatch.setattr(FileDB, "_source_scopes", staticmethod(lambda s, p: iter([("source = ?", ["src0"]), ("source IN (?, ?)", ["src0", "src1"])])))
    with db._write_lock, db.conn:
        cur = db.conn.cursor()
        counts = db._mark_pending_cur(cur, None, None, ["x"])
        cur.close()
    assert counts == {"exif": 2, "ffmpeg": 2}
    db.close()


def _archive_with_child(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    source = "/a.zip"
    child = build_virtual_path(source, "old.png")
    db.upsert_sources([(source, "hash_zip", 100, 1.0, None, None)], [(source, source, None, 1.0, None)])
    db.upsert_results([(child, source, "old.png", 1.0, "zip")], [], [], [(source, "zip", "ok", 2.0)])
    return db, source, child


def _file_paths(db, source):
    return [row[0] for row in db.read_conn.execute("SELECT path FROM files WHERE source = ? ORDER BY path", (source,))]


def test_empty_ok_result_deletes_archive_children(tmp_path):
    db, source, _ = _archive_with_child(tmp_path)
    db.upsert_results([], [], [], [(source, "zip", "ok", 3.0)])
    assert _file_paths(db, source) == [source]
    db.close()


def test_failed_result_keeps_archive_children(tmp_path):
    db, source, child = _archive_with_child(tmp_path)
    db.upsert_results([], [], [], [(source, "zip", "fail", 3.0)])
    assert _file_paths(db, source) == [source, child]
    db.close()


def test_new_pending_rows_are_reported_but_stale_resets_are_not(tmp_path):
    db = _db_with_sources(tmp_path, 1)
    seen = []
    db.on_pending_added = seen.append
    db.insert_pending(["a"], ["exif"])
    db.mark_dispatched(["a"], "exif")
    db.reset_stale(["exif"])
    db.unmark_dispatched(["a"], "exif")
    assert seen == [{"exif": 1}]
    db.close()


def test_reset_collection_reports_new_pending_rows(tmp_path):
    db = _db_with_sources(tmp_path, 1)
    db.insert_pending(["a"], ["exif"])
    db.mark_collected(["a"], "exif")
    seen = []
    db.on_pending_added = seen.append
    assert db.reset_collection("exif")[3] == {"exif": 1}
    db.reset_collection("exif")
    assert seen == [{"exif": 1}]
    db.close()


def test_result_writes_status_data_and_deletes_in_one_transaction(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    statements = []
    db.conn.set_trace_callback(statements.append)
    db.upsert_results(
        [],
        [("src1", "exif.width", "10", 10.0)],
        [("src1", "wd14.copyright", "x", None)],
        [("src1", "exif", "ok", 2.0)],
        [("src1", "src1", ["exif.parameters"], ["wd14.general"])],
        cleanup=False,
    )
    db.conn.set_trace_callback(None)
    assert [s for s in statements if s in ("BEGIN ", "COMMIT")] == ["BEGIN ", "COMMIT"]
    meta = dict(db.read_conn.execute("SELECT key, value FROM meta_info WHERE path = 'src1'"))
    tags = dict(db.read_conn.execute("SELECT key, value FROM tags WHERE file_hash = 'hash1'"))
    assert meta.get("exif.width") == "10" and "exif.parameters" not in meta
    assert tags.get("wd14.copyright") == "x" and "wd14.general" not in tags
    db.close()


def test_result_write_is_rolled_back_as_a_whole(tmp_path, monkeypatch):
    db = _setup_db_for_parser(tmp_path)
    before = db.read_conn.execute("SELECT key, value FROM meta_info ORDER BY key").fetchall()

    def broken(cur, deletes):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(FileDB, "_delete_result_keys", staticmethod(broken))
    with pytest.raises(sqlite3.OperationalError):
        db.upsert_results([], [("src1", "exif.width", "10", 10.0)], [], [("src1", "exif", "ok", 2.0)], [("src1", "src1", ["exif.parameters"], [])])
    assert db.read_conn.execute("SELECT key, value FROM meta_info ORDER BY key").fetchall() == before
    assert db.read_conn.execute("SELECT status FROM collection_status WHERE source = 'src1' AND collector = 'exif'").fetchall() in ([], [("pending",)], [("dispatched",)])
    db.close()


def _statuses(db):
    return sorted(db.read_conn.execute("SELECT source, collector, status FROM collection_status").fetchall())


def test_registered_sources_and_their_pending_rows_commit_in_one_transaction(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    seen = []
    db.on_pending_added = seen.append
    statements = []
    db.conn.set_trace_callback(statements.append)

    db.upsert_sources(
        [("a", "ha", 1, 1.0, None, None), ("b", "hb", 1, 1.0, None, None)],
        [("a", "a", None, 1.0, None), ("b", "b", None, 1.0, None)],
        pending={"exif": ["a"], "full_hash": ["a", "b"]},
    )

    db.conn.set_trace_callback(None)
    assert [s for s in statements if s in ("BEGIN ", "COMMIT")] == ["BEGIN ", "COMMIT"]
    assert _statuses(db) == [("a", "exif", "pending"), ("a", "full_hash", "pending"), ("b", "full_hash", "pending")]
    assert seen == [{"exif": 1, "full_hash": 2}]
    db.close()


def test_registration_is_rolled_back_with_its_pending_rows(tmp_path, monkeypatch):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(FileDB, "_insert_pending_cur", staticmethod(broken))
    with pytest.raises(sqlite3.OperationalError):
        db.upsert_sources([("a", "ha", 1, 1.0, None, None)], [("a", "a", None, 1.0, None)], pending={"exif": ["a"]})
    assert db.read_conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    db.close()


def test_result_write_adds_the_triggered_pending_rows_in_its_transaction(tmp_path):
    db = _setup_db_for_parser(tmp_path)
    seen = []
    db.on_pending_added = seen.append
    statements = []
    db.conn.set_trace_callback(statements.append)

    db.upsert_results([], [("src1", "exif.width", "10", 10.0)], [], [("src1", "exif", "ok", 2.0)], pending={"nai": ["src1", "missing"]})

    db.conn.set_trace_callback(None)
    assert [s for s in statements if s in ("BEGIN ", "COMMIT")] == ["BEGIN ", "COMMIT"]
    assert ("src1", "nai", "pending") in _statuses(db)
    assert seen == [{"nai": 1}]
    db.close()


def _db_with_text_file(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    db.upsert_sources([("c:/a.txt", "h", 1, 1.0, None, None)], [("c:/a.txt", "c:/a.txt", None, 1.0, None)])
    db.upsert_results([], [], [], [("c:/a.txt", "color", "ok", 1.0)])
    return db


def test_rename_adds_only_the_missing_pending_rows_of_the_new_name(tmp_path):
    db = _db_with_text_file(tmp_path)
    seen = []
    db.on_pending_added = seen.append

    missing = db.rename_paths([("c:/a.txt", "c:/a.png")], pending={"exif": ["c:/a.png"], "color": ["c:/a.png"]})

    assert missing == []
    assert _statuses(db) == [("c:/a.png", "color", "ok"), ("c:/a.png", "exif", "pending")]
    assert seen == [{"exif": 1}]
    db.close()


def test_rename_is_rolled_back_with_its_pending_rows(tmp_path, monkeypatch):
    db = _db_with_text_file(tmp_path)

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(FileDB, "_insert_pending_cur", staticmethod(broken))
    with pytest.raises(sqlite3.OperationalError):
        db.rename_paths([("c:/a.txt", "c:/a.png")], pending={"exif": ["c:/a.png"]})
    assert [row[0] for row in db.read_conn.execute("SELECT source FROM sources")] == ["c:/a.txt"]
    db.close()


def test_rename_adds_no_pending_rows_to_a_name_it_did_not_rename(tmp_path):
    db = _db_with_text_file(tmp_path)

    missing = db.rename_paths([("c:/unknown.wafer-partial", "c:/a.txt")], pending={"exif": ["c:/a.txt"]})

    assert missing == ["c:/a.txt"]
    assert _statuses(db) == [("c:/a.txt", "color", "ok")]
    db.close()
