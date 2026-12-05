import sqlite3

from wafer.core.db.file_db import FileDB
from wafer.core.common.virtual_paths import build_virtual_path


def _make_db(tmp_path):
    db = FileDB(tmp_path / "test.db")
    db.start()
    db.initialize_database()
    return db


def _seed(db, source="src1", file_hash="h1", tag_key="rating", tag_value="5"):
    db.upsert_sources([(source, file_hash, 100, 1.0, None, None)], [(source, source, None, 1.5, None)])
    db.upsert_results([], [], [(source, tag_key, tag_value, None)], [])


def _get_tag(db, file_hash, key):
    cur = db.read_conn.cursor()
    row = cur.execute(
        "SELECT value, locked FROM tags WHERE file_hash=? AND key=?",
        (file_hash, key),
    ).fetchone()
    cur.close()
    return row


def _get_meta(db, path, key):
    cur = db.read_conn.cursor()
    row = cur.execute(
        "SELECT value, locked FROM meta_info WHERE path=? AND key=?",
        (path, key),
    ).fetchone()
    cur.close()
    return row


def _apply(db, path, upserts, deletes, **kwargs):
    res = db.apply_user_kv([path], upserts, deletes, scope="tag", **kwargs)
    if path not in res:
        return None, [], []
    return res[path]


def test_collector_upsert_respects_lock(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("rating", "9", 9.0, 1)], [])
    db.upsert_results([], [], [("src1", "rating", "3", 3.0)], [])
    val, locked = _get_tag(db, "h1", "rating")
    assert val == "9"
    assert locked == 1
    db.close()


def test_user_upsert_overwrites_lock(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("rating", "9", 9.0, 1)], [])
    _apply(db, "src1", [("rating", "7", 7.0, 0)], [])
    val, locked = _get_tag(db, "h1", "rating")
    assert val == "7"
    assert locked == 0
    db.close()


def test_apply_user_tags_delete_respects_lock(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("rating", "9", 9.0, 1), ("color", "red", None, 0)], [])
    file_hash, applied, deleted = _apply(db, "src1", [], ["rating", "color"])
    assert file_hash == "h1"
    assert deleted == ["color"]
    assert _get_tag(db, "h1", "rating") is not None
    assert _get_tag(db, "h1", "color") is None
    db.close()


def test_lock_only_does_not_change_value(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("rating", "5", 5.0, 0)], [])
    fh, applied, deleted = _apply(db, "src1", [("rating", "ignored", None, 1)], [], lock_only=True)
    assert applied == ["rating"]
    val, locked = _get_tag(db, "h1", "rating")
    assert val == "5"
    assert locked == 1
    db.close()


def test_lock_only_skips_missing_keys(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    fh, applied, deleted = _apply(db, "src1", [("ghost", "x", None, 1)], [], lock_only=True)
    assert applied == []
    assert _get_tag(db, "h1", "ghost") is None
    db.close()


def test_migrate_tags_on_hash_change_preserves_all(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("locked_tag", "L", None, 1), ("free_tag", "F", None, 0)], [])
    db.upsert_sources([("src1", "h2", 100, 2.0, None, None)], [("src1", "src1", None, 1.5, None)])
    assert _get_tag(db, "h2", "rating") is not None
    assert _get_tag(db, "h2", "locked_tag") == ("L", 1)
    assert _get_tag(db, "h2", "free_tag") == ("F", 0)
    db.close()


def test_apply_user_tags_unknown_path_returns_empty(tmp_path):
    db = _make_db(tmp_path)
    res = db.apply_user_kv(["missing_path"], [("k", "v", None, 0)], [], scope="tag")
    assert res == {}
    db.close()


def test_rename_preserves_lock_and_value(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("rating", "9", 9.0, 1)], [])
    file_hash, applied, deleted = _apply(
        db,
        "src1",
        [],
        [],
        renames=[("rating", "score", "9", 9.0, 1)],
    )
    assert file_hash == "h1"
    assert applied == ["score"]
    assert deleted == ["rating"]
    assert _get_tag(db, "h1", "rating") is None
    assert _get_tag(db, "h1", "score") == ("9", 1)
    db.close()


def test_rename_with_value_and_lock_change(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    file_hash, applied, deleted = _apply(
        db,
        "src1",
        [],
        [],
        renames=[("rating", "stars", "10", 10.0, 1)],
    )
    assert applied == ["stars"]
    assert deleted == ["rating"]
    assert _get_tag(db, "h1", "stars") == ("10", 1)


def test_rename_collision_skipped(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    _apply(db, "src1", [("color", "red", None, 0)], [])
    file_hash, applied, deleted = _apply(
        db,
        "src1",
        [],
        [],
        renames=[("rating", "color", "5", 5.0, 0)],
    )
    assert applied == []
    assert deleted == []
    assert _get_tag(db, "h1", "rating") == ("5", 0)
    assert _get_tag(db, "h1", "color") == ("red", 0)
    db.close()


def test_rename_unknown_old_key_no_change(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    file_hash, applied, deleted = _apply(
        db,
        "src1",
        [],
        [],
        renames=[("ghost", "stars", "1", 1.0, 0)],
    )
    assert applied == []
    assert deleted == []
    assert _get_tag(db, "h1", "stars") is None
    db.close()


def test_apply_user_tags_multiple_paths(tmp_path):
    db = _make_db(tmp_path)
    db.upsert_sources(
        [("p1", "h1", 100, 1.0, None, None), ("p2", "h2", 100, 1.0, None, None)],
        [("p1", "p1", None, 1.5, None), ("p2", "p2", None, 1.5, None)],
    )
    results = db.apply_user_kv(
        ["p1", "p2", "missing"],
        [("mark.1", "1", 1.0, 0)],
        [],
        scope="tag",
    )
    assert set(results.keys()) == {"p1", "p2"}
    assert results["p1"][0] == "h1"
    assert "mark.1" in results["p1"][1]
    assert _get_tag(db, "h1", "mark.1") is not None
    assert _get_tag(db, "h2", "mark.1") is not None
    delres = db.apply_user_kv(["p1", "p2"], [], ["mark.1"], scope="tag")
    assert "mark.1" in delres["p1"][2]
    assert _get_tag(db, "h1", "mark.1") is None
    db.close()


def test_apply_user_tags_child_path_uses_source_hash(tmp_path):
    db = _make_db(tmp_path)
    source = "archive.zip"
    child = build_virtual_path(source, "folder/image.png")
    db.upsert_sources(
        [(source, "hash_zip", 100, 1.0, None, None)],
        [(source, source, None, 1.0, None), (child, source, None, 1.5, None)],
    )
    result = db.apply_user_kv([child], [("rating", "5", 5.0, 0)], [], scope="tag")
    assert result[child][0] == "hash_zip"
    assert "rating" in result[child][1]
    assert _get_tag(db, "hash_zip", "rating") == ("5", 0)
    db.close()


def test_apply_user_meta_info_path_scoped(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    result = db.apply_user_kv(["src1"], [("mark.1", "1", None, 0)], [], scope="meta_info")
    assert result["src1"][0] == "src1"
    assert "mark.1" in result["src1"][1]
    assert _get_meta(db, "src1", "mark.1") == ("1", 0)
    db.close()


def test_user_meta_info_lock_blocks_collector_overwrite(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    db.apply_user_kv(["src1"], [("exif.rating", "9", 9.0, 1)], [], scope="meta_info")
    db.upsert_sources([], [], [("src1", "exif.rating", "3", 3.0)])
    assert _get_meta(db, "src1", "exif.rating") == ("9", 1)
    db.apply_user_kv(["src1"], [("exif.rating", "7", 7.0, 0)], [], scope="meta_info")
    assert _get_meta(db, "src1", "exif.rating") == ("7", 0)
    db.close()


def test_apply_user_meta_info_delete_respects_lock(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    db.apply_user_kv(["src1"], [("locked", "L", None, 1), ("free", "F", None, 0)], [], scope="meta_info")
    target, applied, deleted = db.apply_user_kv(["src1"], [], ["locked", "free"], scope="meta_info")["src1"]
    assert target == "src1"
    assert deleted == ["free"]
    assert _get_meta(db, "src1", "locked") is not None
    assert _get_meta(db, "src1", "free") is None
    db.close()


def test_apply_user_kv_star_deletes_tag_and_meta(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    db.apply_user_kv(["src1"], [("mark.1", "1", None, 0)], [], scope="tag")
    db.apply_user_kv(["src1"], [("mark.1", "1", None, 0)], [], scope="meta_info")
    result = db.apply_user_kv(["src1"], [], ["mark.1"], scope="*")
    assert result["src1"][2] == ["mark.1"]
    assert _get_tag(db, "h1", "mark.1") is None
    assert _get_meta(db, "src1", "mark.1") is None
    db.close()


def test_convert_key_scope_meta_to_tag_is_rerunnable(tmp_path):
    db = _make_db(tmp_path)
    _seed(db)
    db.apply_user_kv(["src1"], [("mark.1", "1", None, 0)], [], scope="meta_info")
    first = db.convert_key_scope("mark.1", "tag")
    second = db.convert_key_scope("mark.1", "tag")
    assert first["from_scope"] == "meta_info"
    assert first["to_scope"] == "tag"
    assert first["paths"] == ["src1"]
    assert first["targets"] == {"src1": "h1"}
    assert _get_tag(db, "h1", "mark.1") == ("1", 0)
    assert _get_meta(db, "src1", "mark.1") is None
    assert second["to_scope"] == "tag"
    assert second["paths"] == []
    assert second["targets"] == {}
    assert _get_tag(db, "h1", "mark.1") == ("1", 0)
    db.close()


def test_convert_key_scope_tag_to_meta_expands_to_paths(tmp_path):
    db = _make_db(tmp_path)
    db.upsert_sources(
        [("src1", "h1", 100, 1.0, None, None)],
        [("src1", "src1", None, 1.0, None), ("child", "src1", None, 1.0, None)],
    )
    db.upsert_results([], [], [("src1", "mark.1", "1", None)], [])
    result = db.convert_key_scope("mark.1", "meta_info")
    assert result["from_scope"] == "tag"
    assert set(result["paths"]) == {"src1", "child"}
    assert result["targets"] == {"src1": "h1", "child": "h1"}
    assert _get_meta(db, "src1", "mark.1") == ("1", 0)
    assert _get_meta(db, "child", "mark.1") == ("1", 0)
    assert _get_tag(db, "h1", "mark.1") is None
    db.close()


def test_meta_info_locked_migration_preserves_rows(tmp_path):
    db_path = tmp_path / "old.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        PRAGMA foreign_keys=ON;
        CREATE TABLE hash_index (file_hash TEXT PRIMARY KEY);
        CREATE TABLE sources (
            source TEXT PRIMARY KEY,
            file_hash TEXT NOT NULL,
            size INTEGER,
            modified REAL,
            FOREIGN KEY(file_hash) REFERENCES hash_index(file_hash) ON DELETE CASCADE
        );
        CREATE TABLE files (
            path TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            aspect_ratio REAL,
            FOREIGN KEY(source) REFERENCES sources(source) ON UPDATE CASCADE ON DELETE CASCADE
        );
        CREATE TABLE meta_info (
            path TEXT NOT NULL,
            key TEXT NOT NULL,
            value TEXT,
            value_num REAL,
            PRIMARY KEY(path, key),
            FOREIGN KEY(path) REFERENCES files(path) ON UPDATE CASCADE ON DELETE CASCADE
        );
        CREATE TABLE tags (
            file_hash TEXT NOT NULL,
            key TEXT NOT NULL,
            value TEXT,
            value_num REAL,
            locked INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(file_hash, key),
            FOREIGN KEY(file_hash) REFERENCES hash_index(file_hash) ON UPDATE CASCADE ON DELETE CASCADE
        );
        CREATE TABLE collection_status (
            source TEXT NOT NULL,
            collector TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            collected_at REAL,
            PRIMARY KEY(source, collector),
            FOREIGN KEY(source) REFERENCES sources(source) ON UPDATE CASCADE ON DELETE CASCADE
        );
        INSERT INTO hash_index(file_hash) VALUES ('h1');
        INSERT INTO sources(source, file_hash, size, modified) VALUES ('src1', 'h1', 1, 1.0);
        INSERT INTO files(path, source, aspect_ratio) VALUES ('src1', 'src1', 1.0);
        INSERT INTO meta_info(path, key, value, value_num) VALUES ('src1', 'exif.width', '100', 100.0);
        """
    )
    conn.commit()
    conn.close()

    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    row = db.conn.execute("SELECT value, locked FROM meta_info WHERE path = ? AND key = ?", ("src1", "exif.width")).fetchone()
    assert row == ("100", 0)
    db.close()
