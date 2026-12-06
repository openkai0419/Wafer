import sqlite3
import threading
import time

import pytest

from test_support.db_rows import all_rows, file_rows
from test_support.old_schema import create_old_schema, old_rows
from wafer.core.common.virtual_paths import build_virtual_path
from wafer.core.db import migrate_ids
from wafer.core.db.file_db import FileDB
from wafer.core.db.migrate_ids import migrate_to_ids, needs_id_migration
from wafer.core.db.schema import is_current_schema
from wafer.core.logs import AppLogger

ARCHIVE = "c:/a.zip"
ARCHIVE_CHILD = build_virtual_path(ARCHIVE, "x.png")


def make_old_db(db_path, fill) -> dict[str, list[tuple]]:
    conn = sqlite3.connect(db_path)
    try:
        create_old_schema(conn)
        fill(conn)
        conn.commit()
        return old_rows(conn)
    finally:
        conn.close()


def fill_every_kind(conn):
    conn.executemany("INSERT INTO hash_index (file_hash) VALUES (?)", [("h-shared",), ("h-c",), ("h-tags-only",), ("h-unused",)])
    conn.executemany(
        "INSERT INTO sources (source, file_hash, size, modified, created, collected) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (ARCHIVE, "h-shared", 100, 1.5, 1.0, None),
            ("c:/b.png", "h-shared", 100, 2.5, None, 3.0),
            ("c:/c.png", "h-c", None, None, None, None),
        ],
    )
    conn.executemany(
        "INSERT INTO files (path, source, name, aspect_ratio, source_extension) VALUES (?, ?, ?, ?, ?)",
        [
            (ARCHIVE, ARCHIVE, "a.zip", None, None),
            (ARCHIVE_CHILD, ARCHIVE, "x.png", 1.25, "zip"),
            ("c:/b.png", "c:/b.png", "b.png", 0.5, None),
            ("c:/c.png", "c:/c.png", None, None, None),
        ],
    )
    conn.executemany(
        "INSERT INTO meta_info (path, key, value, value_num, locked) VALUES (?, ?, ?, ?, ?)",
        [
            (ARCHIVE_CHILD, "exif.width", "640", 640.0, 0),
            (ARCHIVE_CHILD, "user.note", "kept", None, 1),
            ("c:/b.png", "exif.width", "320", 320.0, 0),
            ("c:/c.png", "shared.key", "meta", None, 0),
        ],
    )
    conn.executemany(
        "INSERT INTO tags (file_hash, key, value, value_num, locked) VALUES (?, ?, ?, ?, ?)",
        [
            ("h-shared", "wd14.cat", "0.9", 0.9, 0),
            ("h-shared", "user.star", "5", 5.0, 1),
            ("h-tags-only", "shared.key", "tag", None, 0),
        ],
    )
    conn.executemany(
        "INSERT INTO collection_status (source, collector, status, collected_at) VALUES (?, ?, ?, ?)",
        [
            (ARCHIVE, "exif", "ok", 10.0),
            (ARCHIVE, "zip", "dispatched", None),
            ("c:/b.png", "exif", "fail", 11.0),
            ("c:/c.png", "exif", "pending", None),
            ("c:/c.png", "wd14", "ok", 12.0),
        ],
    )


def fill_files_out_of_path_order(paths):
    def fill(conn):
        conn.execute("INSERT INTO hash_index (file_hash) VALUES ('h')")
        for path in paths:
            conn.execute("INSERT INTO sources (source, file_hash) VALUES (?, 'h')", (path,))
            conn.execute("INSERT INTO files (path, source) VALUES (?, ?)", (path, path))

    return fill


def open_db(db_path) -> FileDB:
    db = FileDB(db_path)
    db.start()
    return db


def migrate(db_path):
    conn = sqlite3.connect(db_path)
    try:
        migrate_to_ids(conn)
    finally:
        conn.close()


def read(db_path, query):
    conn = sqlite3.connect(db_path)
    try:
        return query(conn)
    finally:
        conn.close()


def user_version(conn):
    return conn.execute("PRAGMA user_version").fetchone()[0]


def unreferenced_ids(conn):
    return {
        "hashes": conn.execute("SELECT file_hash FROM hashes WHERE id NOT IN (SELECT hash_id FROM sources UNION SELECT hash_id FROM tags)").fetchall(),
        "keys": conn.execute("SELECT key FROM keys WHERE id NOT IN (SELECT key_id FROM meta_info UNION SELECT key_id FROM tags)").fetchall(),
        "collectors": conn.execute("SELECT name FROM collectors WHERE id NOT IN (SELECT collector_id FROM collection_status)").fetchall(),
    }


def test_migration_keeps_every_row(tmp_path):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)

    migrate(db_path)

    conn = sqlite3.connect(db_path)
    try:
        assert all_rows(conn) == before
        assert not needs_id_migration(conn)
        assert is_current_schema(conn)
        assert user_version(conn) == 1
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert unreferenced_ids(conn) == {"hashes": [], "keys": [], "collectors": []}
        assert {h for (h,) in conn.execute("SELECT file_hash FROM hashes")} == {"h-shared", "h-c", "h-tags-only"}
        assert conn.execute("SELECT path, source FROM files_full WHERE path = ?", (ARCHIVE_CHILD,)).fetchall() == [(ARCHIVE_CHILD, ARCHIVE)]
    finally:
        conn.close()


def test_migration_keeps_file_order(tmp_path):
    db_path = tmp_path / "old.db"
    paths = ["c:/z.png", "c:/a.png", "c:/m.png", "c:/b.png"]
    make_old_db(db_path, fill_files_out_of_path_order(paths))
    old_order = read(db_path, lambda conn: [path for (path,) in conn.execute("SELECT path FROM files ORDER BY rowid")])

    migrate(db_path)

    assert old_order == paths
    assert read(db_path, lambda conn: [path for (path,) in conn.execute("SELECT path FROM files ORDER BY id")]) == old_order


def test_migration_is_one_transaction(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)
    copied = []
    copy_table = migrate_ids.copy_table

    def copy_then_fail_after_tags(conn, name):
        copy_table(conn, name)
        copied.append(name)
        if name == "tags":
            raise RuntimeError("stop after tags")

    monkeypatch.setattr(migrate_ids, "copy_table", copy_then_fail_after_tags)

    with pytest.raises(RuntimeError, match="stop after tags"):
        migrate(db_path)

    assert "tags" in copied
    conn = sqlite3.connect(db_path)
    try:
        assert needs_id_migration(conn)
        assert old_rows(conn) == before
        assert user_version(conn) == 0
        assert {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")} == {"hash_index", "sources", "files", "meta_info", "tags", "collection_status"}
    finally:
        conn.close()


def test_second_start_does_not_migrate(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)
    db = open_db(db_path)
    assert db.initialize_database() is True
    db.close()

    def must_not_run(conn):
        raise AssertionError("migrated twice")

    monkeypatch.setattr(migrate_ids, "migrate_to_ids", must_not_run)
    db = open_db(db_path)
    try:
        assert db.initialize_database() is False
        assert not needs_id_migration(db.conn)
        assert user_version(db.conn) == 2
        assert all_rows(db.conn) == before
    finally:
        db.close()


def test_new_database_starts_at_the_current_version(tmp_path):
    db = open_db(tmp_path / "new.db")
    try:
        assert db.initialize_database() is False
        assert user_version(db.conn) == 2
        assert is_current_schema(db.conn)
    finally:
        db.close()


def test_interrupted_vacuum_resumes(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)
    migrate(db_path)
    assert read(db_path, lambda conn: conn.execute("PRAGMA freelist_count").fetchone()[0]) > 0

    def must_not_run(conn):
        raise AssertionError("copied twice")

    monkeypatch.setattr(migrate_ids, "migrate_to_ids", must_not_run)
    db = open_db(db_path)
    try:
        assert db.initialize_database() is True
        assert user_version(db.conn) == 2
        assert db.conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
        assert all_rows(db.conn) == before
    finally:
        db.close()


def test_failed_migration_raises_and_retries(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)
    errors = []
    monkeypatch.setattr(AppLogger, "error", staticmethod(lambda text, exc=None: errors.append((text, exc))))

    def disk_full(conn):
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(migrate_ids, "migrate_to_ids", disk_full)
        db = open_db(db_path)
        try:
            with pytest.raises(sqlite3.OperationalError, match="disk is full"):
                db.initialize_database()
        finally:
            db.close()

    assert len(errors) == 1
    assert "database or disk is full" in errors[0][0]
    db = open_db(db_path)
    try:
        assert db.initialize_database() is True
        assert user_version(db.conn) == 2
        assert all_rows(db.conn) == before
    finally:
        db.close()


def test_migrations_run_one_at_a_time(tmp_path, monkeypatch):
    db_paths = [tmp_path / "one.db", tmp_path / "two.db"]
    for db_path in db_paths:
        make_old_db(db_path, fill_every_kind)
    spans: list[tuple[float, float]] = []
    entries: list[float] = []
    migrate = migrate_ids.migrate_to_ids

    def migrate_and_record(conn):
        started = time.perf_counter()
        entries.append(started)
        deadline = started + 0.5
        while len(entries) < len(db_paths) and time.perf_counter() < deadline:
            time.sleep(0.01)
        migrate(conn)
        spans.append((started, time.perf_counter()))

    monkeypatch.setattr(migrate_ids, "migrate_to_ids", migrate_and_record)
    barrier = threading.Barrier(len(db_paths))
    failures = []

    def start(db_path):
        db = open_db(db_path)
        try:
            barrier.wait()
            db.initialize_database()
        except Exception as error:
            failures.append(error)
        finally:
            db.close()

    threads = [threading.Thread(target=start, args=(db_path,)) for db_path in db_paths]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert failures == []
    assert len(spans) == 2
    (first_start, first_end), (second_start, second_end) = sorted(spans)
    assert first_end <= second_start
    for db_path in db_paths:
        assert read(db_path, lambda conn: file_rows(conn)) != []


def fill_with_orphans(conn):
    conn.execute("PRAGMA foreign_keys=OFF")
    fill_every_kind(conn)
    conn.execute("INSERT INTO sources (source, file_hash) VALUES ('c:/lost-hash.png', 'h-gone')")
    conn.execute("INSERT INTO files (path, source) VALUES ('c:/lost-source.png', 'c:/gone.png')")
    conn.executemany("INSERT INTO meta_info (path, key, value) VALUES (?, ?, ?)", [("c:/gone.png", "exif.width", "1"), ("c:/gone.png", "orphan.only", "2")])
    conn.execute("INSERT INTO tags (file_hash, key, value) VALUES ('h-gone', 'wd14.cat', '1')")
    conn.execute("INSERT INTO collection_status (source, collector, status) VALUES ('c:/gone.png', 'orphan-collector', 'ok')")


def capture(monkeypatch, level):
    logged = []
    monkeypatch.setattr(AppLogger, level, staticmethod(lambda text, exc=None: logged.append(text)))
    return logged


def test_rows_pointing_to_missing_data_are_skipped_and_reported(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    make_old_db(db_path, fill_with_orphans)
    expected = make_old_db(tmp_path / "clean.db", fill_every_kind)
    warnings = capture(monkeypatch, "warning")

    migrate(db_path)

    assert warnings == [
        "[DB] Migration to integer ids skipped rows that pointed to missing data: "
        "sources whose hash was missing: 1, files whose source was missing: 1, meta rows whose file was missing: 2, "
        "tag rows whose hash was missing: 1, collection status rows whose source was missing: 1"
    ]
    conn = sqlite3.connect(db_path)
    try:
        assert all_rows(conn) == expected
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert unreferenced_ids(conn) == {"hashes": [], "keys": [], "collectors": []}
    finally:
        conn.close()


def test_clean_migration_reports_nothing_skipped(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    make_old_db(db_path, fill_every_kind)
    warnings = capture(monkeypatch, "warning")

    migrate(db_path)

    assert warnings == []


def test_racing_starts_on_one_database_migrate_and_vacuum_once(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)
    calls = {"migrate": 0, "vacuum": 0}
    saw_old_layout: list[int] = []
    needs = migrate_ids.needs_id_migration
    migrate = migrate_ids.migrate_to_ids
    vacuum = migrate_ids.vacuum_after_copy

    def needs_and_record(conn):
        result = needs(conn)
        if result:
            saw_old_layout.append(threading.get_ident())
        return result

    def migrate_after_both_saw_old_layout(conn):
        calls["migrate"] += 1
        deadline = time.perf_counter() + 2
        while len(set(saw_old_layout)) < 2 and time.perf_counter() < deadline:
            time.sleep(0.01)
        migrate(conn)

    def vacuum_and_count(conn):
        calls["vacuum"] += 1
        vacuum(conn)

    monkeypatch.setattr(migrate_ids, "needs_id_migration", needs_and_record)
    monkeypatch.setattr(migrate_ids, "migrate_to_ids", migrate_after_both_saw_old_layout)
    monkeypatch.setattr(migrate_ids, "vacuum_after_copy", vacuum_and_count)
    barrier = threading.Barrier(2)
    results: list[bool] = []
    failures = []

    def start():
        db = open_db(db_path)
        try:
            barrier.wait()
            results.append(db.initialize_database())
        except Exception as error:
            failures.append(error)
        finally:
            db.close()

    threads = [threading.Thread(target=start) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert failures == []
    assert len(set(saw_old_layout)) == 2
    assert sorted(results) == [False, True]
    assert calls == {"migrate": 1, "vacuum": 1}
    assert read(db_path, user_version) == 2
    assert read(db_path, all_rows) == before


def fill_every_kind_and_analyze(conn):
    fill_every_kind(conn)
    conn.execute("ANALYZE")


def statistics(conn):
    names = {name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'index')")}
    rows = conn.execute("SELECT tbl, idx FROM sqlite_stat1").fetchall()
    return {"stale": [row for row in rows if not {name for name in row if name}.issubset(names)], "indexes": {idx for _, idx in rows}}


NEW_INDEXES = {"idx_meta_info_key_file", "idx_tags_key_hash", "idx_files_source_id", "idx_sources_hash_id", "sqlite_autoindex_keys_1"}


@pytest.mark.parametrize("vacuum_fails", [False, True])
def test_migration_analyzes_before_vacuum(tmp_path, monkeypatch, vacuum_fails):
    db_path = tmp_path / "old.db"
    make_old_db(db_path, fill_every_kind_and_analyze)
    assert "sqlite_autoindex_hash_index_1" in read(db_path, statistics)["indexes"]
    calls = []
    analyze, vacuum = migrate_ids.analyze_after_copy, migrate_ids.vacuum_after_copy

    def record_analyze(conn):
        calls.append("analyze")
        analyze(conn)

    def record_vacuum(conn):
        calls.append("vacuum")
        if vacuum_fails:
            raise sqlite3.OperationalError("database or disk is full")
        vacuum(conn)

    monkeypatch.setattr(migrate_ids, "analyze_after_copy", record_analyze)
    monkeypatch.setattr(migrate_ids, "vacuum_after_copy", record_vacuum)
    db = open_db(db_path)
    try:
        assert db.initialize_database() is True
    finally:
        db.close()

    assert calls == ["analyze", "vacuum"]
    after = read(db_path, statistics)
    assert after["stale"] == []
    assert NEW_INDEXES <= after["indexes"]


class Killed(BaseException):
    pass


def test_killed_during_analyze_refreshes_statistics_on_next_start(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    make_old_db(db_path, fill_every_kind_and_analyze)

    def killed(conn):
        raise Killed

    with monkeypatch.context() as patch:
        patch.setattr(migrate_ids, "analyze_after_copy", killed)
        db = open_db(db_path)
        try:
            with pytest.raises(Killed):
                db.initialize_database()
        finally:
            db.close()
    interrupted = read(db_path, statistics)
    assert interrupted["stale"] and not NEW_INDEXES & interrupted["indexes"]

    db = open_db(db_path)
    try:
        assert db.initialize_database() is True
    finally:
        db.close()

    after = read(db_path, statistics)
    assert read(db_path, user_version) == 2
    assert after["stale"] == []
    assert NEW_INDEXES <= after["indexes"]


def test_failed_vacuum_keeps_the_database_usable(tmp_path, monkeypatch):
    db_path = tmp_path / "old.db"
    before = make_old_db(db_path, fill_every_kind)
    warnings = capture(monkeypatch, "warning")
    errors = capture(monkeypatch, "error")

    def disk_full(conn):
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(migrate_ids, "vacuum_after_copy", disk_full)
        db = open_db(db_path)
        try:
            assert db.initialize_database() is True
            assert user_version(db.conn) == 1
            assert is_current_schema(db.conn)
            assert all_rows(db.conn) == before
        finally:
            db.close()

    assert errors == []
    assert len(warnings) == 1 and "database or disk is full" in warnings[0]
    db = open_db(db_path)
    try:
        assert db.initialize_database() is True
        assert user_version(db.conn) == 2
        assert db.conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
    finally:
        db.close()
