import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_support.db_rows import all_rows
from test_support.old_schema import create_old_schema, old_rows

ROOT = Path(__file__).resolve().parents[2]
ROWS = 20_000
WAIT_SECONDS = 25

CHILD = """
import sys, time
from pathlib import Path
from wafer.core.db import migrate_ids
from wafer.core.db.file_db import FileDB

db_path, marker, stage = sys.argv[1:4]


def hold():
    Path(marker).write_text(stage)
    while True:
        time.sleep(1)


if stage == "copy":
    copy_table = migrate_ids.copy_table

    def copy_then_hold(conn, name):
        copy_table(conn, name)
        if name == "tags":
            hold()

    migrate_ids.copy_table = copy_then_hold
elif stage == "vacuum":
    migrate_to_ids = migrate_ids.migrate_to_ids
    progress = []

    def hold_inside_vacuum():
        progress.append(1)
        if len(progress) == 50:
            hold()
        return 0

    def migrate_then_hold_in_vacuum(conn):
        migrate_to_ids(conn)
        conn.set_progress_handler(hold_inside_vacuum, 1000)

    migrate_ids.migrate_to_ids = migrate_then_hold_in_vacuum

db = FileDB(db_path)
db.start()
try:
    print(db.initialize_database())
finally:
    db.close()
"""


def fill(conn):
    conn.executemany("INSERT INTO hash_index (file_hash) VALUES (?)", [(f"h{i // 2}",) for i in range(0, ROWS, 2)])
    conn.executemany("INSERT INTO sources (source, file_hash, size, modified) VALUES (?, ?, ?, ?)", [(f"c:/s/{i:06d}.png", f"h{i // 2}", i, float(i)) for i in range(ROWS)])
    conn.executemany("INSERT INTO files (path, source, name, aspect_ratio) VALUES (?, ?, ?, ?)", [(f"c:/s/{i:06d}.png", f"c:/s/{i:06d}.png", f"{i:06d}.png", 1.5) for i in range(ROWS)])
    conn.executemany(
        "INSERT INTO meta_info (path, key, value, value_num, locked) VALUES (?, ?, ?, ?, ?)",
        [(f"c:/s/{i:06d}.png", key, f"{key}-{i}", float(i), i % 7 == 0) for i in range(ROWS) for key in ("exif.width", "exif.model")],
    )
    conn.executemany("INSERT INTO tags (file_hash, key, value, value_num) VALUES (?, ?, ?, ?)", [(f"h{i}", "wd14.tag", f"t{i}", None) for i in range(ROWS // 2)])
    conn.executemany("INSERT INTO collection_status (source, collector, status) VALUES (?, ?, ?)", [(f"c:/s/{i:06d}.png", "exif", ("ok", "pending", "fail")[i % 3]) for i in range(ROWS)])


def make_old_db(db_path) -> dict[str, list[tuple]]:
    conn = sqlite3.connect(db_path)
    try:
        create_old_schema(conn)
        fill(conn)
        conn.commit()
        return old_rows(conn)
    finally:
        conn.close()


def start_child(db_path, appdata, marker, stage) -> subprocess.Popen:
    env = {**os.environ, "WIN_PD_OVERRIDE_LOCAL_APPDATA": str(appdata)}
    return subprocess.Popen([sys.executable, "-c", CHILD, str(db_path), str(marker), stage], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def kill_when_held(child: subprocess.Popen, marker: Path):
    deadline = time.monotonic() + WAIT_SECONDS
    try:
        while not marker.exists():
            assert child.poll() is None, child.communicate()[1][-2000:]
            assert time.monotonic() < deadline, "the child never reached the held stage"
            time.sleep(0.05)
    finally:
        child.terminate()
        child.wait(timeout=WAIT_SECONDS)


def read(db_path, query):
    conn = sqlite3.connect(db_path)
    try:
        return query(conn)
    finally:
        conn.close()


@pytest.mark.parametrize(("stage", "version_after_kill", "old_tables_after_kill"), [("copy", 0, True), ("vacuum", 1, False)])
def test_killed_migration_completes_on_restart(tmp_path, stage, version_after_kill, old_tables_after_kill):
    db_path = tmp_path / "old.db"
    appdata = tmp_path / "appdata"
    before = make_old_db(db_path)

    kill_when_held(start_child(db_path, appdata, tmp_path / "held", stage), tmp_path / "held")

    assert read(db_path, lambda conn: conn.execute("PRAGMA user_version").fetchone()[0]) == version_after_kill
    has_old_tables = read(db_path, lambda conn: conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'hash_index'").fetchone() is not None)
    assert has_old_tables == old_tables_after_kill
    if old_tables_after_kill:
        assert read(db_path, old_rows) == before

    restart = start_child(db_path, appdata, tmp_path / "unused", "none")
    stdout, stderr = restart.communicate(timeout=WAIT_SECONDS)
    assert restart.returncode == 0, stderr[-2000:]
    assert stdout.strip().splitlines()[-1] == "True"
    assert read(db_path, lambda conn: conn.execute("PRAGMA user_version").fetchone()[0]) == 2
    assert read(db_path, all_rows) == before
