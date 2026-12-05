import pytest

from wafer.core.db.file_db import SOURCE_TRIGGER_KEYS, FileDB, _split_trigger_keys


@pytest.fixture
def db(tmp_path):
    database = FileDB(tmp_path / "test.db")
    database.start()
    database.initialize_database()
    yield database
    database.close()


def _seed(database, source="src1", file_hash="fast1", path=None):
    path = path or source
    database.upsert_sources([(source, file_hash, 100, 1.0, None, None)], [(path, source, None, 1.0, None)])
    database.upsert_results([], [], [(source, "wd14.general", "cat", None)], [])


def test_split_trigger_keys():
    source_columns, meta_keys = _split_trigger_keys(("file_hash", "exiftool.Comment", "size"))
    assert source_columns == ["file_hash", "size"]
    assert meta_keys == ["exiftool.Comment"]


def test_update_source_hashes_replaces_hash_and_keeps_tags(db):
    _seed(db)
    impacted = db.update_source_hashes([("src1", "full1", "full_hash", "fast1")])
    assert impacted == ["src1"]

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT file_hash FROM sources WHERE source = 'src1'").fetchone()[0] == "full1"
    assert cur.execute("SELECT value FROM tags WHERE file_hash = 'full1' AND key = 'wd14.general'").fetchone()[0] == "cat"
    cur.close()


def test_update_source_hashes_does_not_return_siblings_sharing_old_hash(db):
    _seed(db, source="src1", file_hash="shared", path="src1")
    _seed(db, source="src2", file_hash="shared", path="src2")
    assert db.update_source_hashes([("src1", "full1", "full_hash", "shared")]) == ["src1"]


def test_update_source_hashes_ignores_unchanged_and_unknown(db):
    _seed(db)
    assert db.update_source_hashes([("src1", "fast1", "full_hash", "fast1")]) == []
    assert db.update_source_hashes([("missing", "full1", "full_hash", "fast1")]) == []
    assert db.update_source_hashes([]) == []
    assert db.update_source_hashes([("src1", "", "full_hash", "fast1")]) == []


def _source_hash(database, source="src1"):
    cur = database.read_conn.cursor()
    row = cur.execute("SELECT file_hash FROM sources WHERE source = ?", (source,)).fetchone()
    cur.close()
    return row[0]


def test_update_hash_is_dropped_for_requeued_row(db):
    _seed(db)
    db.insert_pending(["src1"], ["full_hash"])
    db.mark_dispatched(["src1"], "full_hash")
    db.insert_pending(["src1"], ["full_hash"])

    assert db.update_source_hashes([("src1", "f" * 64, "full_hash", "fast1")]) == []
    assert _source_hash(db) == "fast1"


def test_update_hash_applies_for_dispatched_row(db):
    _seed(db)
    db.insert_pending(["src1"], ["full_hash"])
    db.mark_dispatched(["src1"], "full_hash")

    assert db.update_source_hashes([("src1", "f" * 64, "full_hash", "fast1")]) == ["src1"]
    assert _source_hash(db) == "f" * 64


def _tags_of(database, file_hash):
    cur = database.read_conn.cursor()
    rows = dict(cur.execute("SELECT key, value FROM tags WHERE file_hash = ?", (file_hash,)).fetchall())
    cur.close()
    return rows


def test_hash_computed_from_content_changed_meanwhile_is_not_applied(db):
    _seed(db, file_hash="p1")
    db.insert_pending(["src1"], ["full_hash"])
    db.mark_dispatched(["src1"], "full_hash")
    db.upsert_sources([("src1", "p2", 200, 2.0, None, None)], [("src1", "src1", None, 1.0, None)])

    assert db.update_source_hashes([("src1", "f" * 64, "full_hash", "p1")]) == []
    assert _source_hash(db) == "p2"
    assert _tags_of(db, "p2") == {"wd14.general": "cat"}
    assert _tags_of(db, "f" * 64) == {}

    assert db.update_source_hashes([("src1", "e" * 64, "full_hash", "p2")]) == ["src1"]
    assert _source_hash(db) == "e" * 64
    assert _tags_of(db, "e" * 64) == {"wd14.general": "cat"}


def test_hash_without_a_known_base_is_not_applied(db):
    _seed(db)

    assert db.update_source_hashes([("src1", "f" * 64, "full_hash", None)]) == []
    assert _source_hash(db) == "fast1"


def test_update_hash_ignores_pending_rows_of_other_parsers(db):
    _seed(db)
    db.insert_pending(["src1"], ["wd14"])

    assert db.update_source_hashes([("src1", "f" * 64, "full_hash", "fast1")]) == ["src1"]


def test_update_source_hashes_does_not_overwrite_existing_tag_of_target_hash(db):
    _seed(db)
    _seed(db, source="src2", file_hash="full1")
    db.upsert_results([], [], [("src2", "wd14.general", "dog", None)], [])
    db.update_source_hashes([("src1", "full1", "full_hash", "fast1")])

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT value FROM tags WHERE file_hash = 'full1' AND key = 'wd14.general'").fetchone()[0] == "dog"
    cur.close()


def test_get_trigger_metadata_returns_source_columns(db):
    _seed(db)
    metadata = db.get_trigger_metadata(["src1"], ("file_hash", "size"))
    assert metadata["src1"]["file_hash"] == "fast1"
    assert metadata["src1"]["size"] == "100"


def test_get_trigger_metadata_mixes_source_columns_and_meta_keys(db):
    _seed(db)
    db.upsert_sources([], [], [("src1", "exiftool.Comment", "hello", None)])
    metadata = db.get_trigger_metadata(["src1"], ("file_hash", "exiftool.Comment"))
    assert metadata["src1"] == {"file_hash": "fast1", "exiftool.Comment": "hello"}


def test_find_sources_with_trigger_keys_uses_source_columns(db):
    _seed(db)
    _seed(db, source="src2", file_hash="fast2")
    assert sorted(db.find_sources_with_trigger_keys(("file_hash",), "full_hash")) == ["src1", "src2"]

    db.insert_pending(["src1"], ["full_hash"])
    assert db.find_sources_with_trigger_keys(("file_hash",), "full_hash") == ["src2"]


def test_source_trigger_keys_match_sources_columns(db):
    cur = db.read_conn.cursor()
    columns = {row[1] for row in cur.execute("PRAGMA table_info(sources)").fetchall()}
    cur.close()
    assert set(SOURCE_TRIGGER_KEYS) <= columns


def test_delete_sources_keeps_remaining_sources_sharing_hash(db):
    _seed(db, source="src1", file_hash="shared")
    _seed(db, source="src2", file_hash="shared")
    _seed(db, source="src3", file_hash="shared")

    assert db.delete_sources(["src2", "src3"]) is None

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT source FROM sources").fetchall() == [("src1",)]
    assert cur.execute("SELECT COUNT(*) FROM collection_status").fetchone()[0] == 0
    cur.close()


def test_delete_source_trees_keeps_remaining_sources_sharing_hash(db):
    _seed(db, source="root/a.png", file_hash="shared")
    _seed(db, source="keep/b.png", file_hash="shared")

    assert db.delete_source_trees(["root"]) is None

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT source FROM sources").fetchall() == [("keep/b.png",)]
    assert cur.execute("SELECT COUNT(*) FROM collection_status").fetchone()[0] == 0
    cur.close()


def test_result_deletes_separates_scopes(db):
    _seed(db, source="src1", file_hash="hash1")
    db.upsert_sources([], [], [("src1", "exiftool.Comment", "hello", None)])

    db.upsert_results([], [], [], [], [("src1", "src1", ["exiftool.Comment"], [])], cleanup=False)

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM meta_info WHERE key = 'exiftool.Comment'").fetchone()[0] == 0
    assert cur.execute("SELECT COUNT(*) FROM tags WHERE key = 'wd14.general'").fetchone()[0] == 1
    cur.close()


def test_result_deletes_deletes_tag_scope_only(db):
    _seed(db, source="src1", file_hash="hash1")
    db.upsert_sources([], [], [("src1", "wd14.general", "hello", None)])

    db.upsert_results([], [], [], [], [("src1", "src1", [], ["wd14.general"])], cleanup=False)

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM tags WHERE key = 'wd14.general'").fetchone()[0] == 0
    assert cur.execute("SELECT COUNT(*) FROM meta_info WHERE key = 'wd14.general'").fetchone()[0] == 1
    cur.close()


def _tag_of_source(database, source, key):
    cur = database.read_conn.cursor()
    row = cur.execute(
        "SELECT t.value FROM tags t JOIN sources s ON s.file_hash = t.file_hash WHERE s.source = ? AND t.key = ?",
        (source, key),
    ).fetchone()
    cur.close()
    return row[0] if row else None


def test_collection_tags_follow_hash_replaced_while_in_flight(db):
    db.upsert_sources([("src1", "fast1", 100, 1.0, None, None)], [("src1", "src1", None, 1.0, None)])
    db.update_source_hashes([("src1", "full1", "full_hash", "fast1")])

    db.upsert_results([], [], [("src1", "wd14.tags", "1girl", None)], [("src1", "wd14", "ok", 1.0)])

    assert _tag_of_source(db, "src1", "wd14.tags") == "1girl"
    cur = db.read_conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM tags WHERE file_hash = 'fast1'").fetchone()[0] == 0
    cur.close()


def test_collection_tags_for_unknown_source_are_dropped(db):
    db.upsert_results([], [], [("missing", "wd14.tags", "1girl", None)], [])

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM tags").fetchone()[0] == 0
    cur.close()


def test_collection_tags_keep_locked_value(db):
    _seed(db)
    db.apply_user_kv(["src1"], [("wd14.general", "dog", None, 1)], [])

    db.upsert_results([], [], [("src1", "wd14.general", "cat", None)], [])

    assert _tag_of_source(db, "src1", "wd14.general") == "dog"


def test_delete_tags_follow_hash_replaced_while_in_flight(db):
    _seed(db)
    db.update_source_hashes([("src1", "full1", "full_hash", "fast1")])

    db.upsert_results([], [], [], [], [("src1", "src1", [], ["wd14.general"])], cleanup=False)

    assert _tag_of_source(db, "src1", "wd14.general") is None


def test_hash_change_requeues_the_other_file_hash_parsers_in_its_transaction(db):
    _seed(db)
    _seed(db, source="src2", file_hash="fast2")
    seen = []
    db.on_pending_added = seen.append
    statements = []
    db.conn.set_trace_callback(statements.append)

    changed = db.update_source_hashes([("src1", "full1", "full_hash", "fast1"), ("src2", "fast2", "full_hash", "fast2")], file_hash_parsers=["full_hash", "duplicate"])

    db.conn.set_trace_callback(None)
    assert [s for s in statements if s in ("BEGIN ", "COMMIT")] == ["BEGIN ", "COMMIT"]
    assert changed == ["src1"]
    assert db.read_conn.execute("SELECT source, collector, status FROM collection_status").fetchall() == [("src1", "duplicate", "pending")]
    assert seen == [{"duplicate": 1}]
