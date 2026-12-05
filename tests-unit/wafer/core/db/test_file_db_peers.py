import pytest

from wafer.core.db.file_db import PEER_CHUNK, FileDB, in_any_tree, outermost_trees, source_tree_condition


@pytest.fixture
def db(tmp_path):
    database = FileDB(tmp_path / "test.db")
    database.start()
    database.initialize_database()
    yield database
    database.close()


class RecordingFinder:
    def __init__(self, result=None):
        self.result = result or {}
        self.calls: list[dict[str, str | None]] = []

    def __call__(self, cursor, sources):
        placeholders = ",".join("?" * len(sources))
        found = dict(cursor.execute(f"SELECT source, file_hash FROM sources WHERE source IN ({placeholders})", sources).fetchall())
        self.calls.append({source: found.get(source) for source in sources})
        return self.result

    def sources(self):
        return [sorted(call) for call in self.calls]


def _register(database, *sources, file_hash="h1"):
    database.upsert_sources([(source, file_hash, 10, 1.0, None, None) for source in sources], [(source, source, None, 1.0, None) for source in sources])


def _status(database, source, collector):
    cur = database.read_conn.cursor()
    try:
        row = cur.execute("SELECT status FROM collection_status WHERE source = ? AND collector = ?", (source, collector)).fetchone()
    finally:
        cur.close()
    return row[0] if row else None


def _mark_ok(database, source, *collectors):
    database.upsert_results([], [], [], [(source, collector, "ok", 1.0) for collector in collectors])


def test_upsert_calls_peers_before_and_after_with_db_state(db):
    _register(db, "a", file_hash="h1")
    finder = RecordingFinder()
    db.peer_finder = finder

    _register(db, "a", file_hash="h2")

    assert finder.calls == [{"a": "h1"}, {"a": "h2"}]


def test_peers_are_queued_only_for_their_parser(db):
    _register(db, "a", "b")
    _mark_ok(db, "b", "duplicate", "mapping")
    db.peer_finder = RecordingFinder({"duplicate": {"b"}})

    _register(db, "a", file_hash="h2")

    assert _status(db, "b", "duplicate") == "pending"
    assert _status(db, "b", "mapping") == "ok"
    assert _status(db, "a", "duplicate") is None


def test_deleted_sources_are_not_queued(db):
    _register(db, "a", "b")
    db.peer_finder = RecordingFinder({"duplicate": {"a", "b", "missing"}})

    db.delete_sources(["a"])

    cur = db.read_conn.cursor()
    rows = cur.execute("SELECT source, collector, status FROM collection_status").fetchall()
    cur.close()
    assert rows == [("b", "duplicate", "pending")]


def test_delete_by_paths_calls_peers_only_before(db):
    _register(db, "a", "b")
    finder = RecordingFinder()
    db.peer_finder = finder

    db.delete_sources(["a"])

    assert finder.calls == [{"a": "h1"}]


def test_delete_by_prefix_passes_sources_under_folder(db):
    _register(db, "root/x.png", "root/sub/y.png", "rootless.png", "file.png")
    finder = RecordingFinder()
    db.peer_finder = finder

    db.delete_source_trees(["root", "file.png"])

    assert sorted(source for call in finder.calls for source in call) == ["file.png", "root/sub/y.png", "root/x.png"]
    assert all(file_hash == "h1" for call in finder.calls for file_hash in call.values())


def test_delete_by_prefix_reads_folder_in_chunks(db):
    sources = [f"root/{i:04d}.png" for i in range(PEER_CHUNK + 1)]
    _register(db, *sources)
    finder = RecordingFinder()
    db.peer_finder = finder

    db.delete_source_trees(["root"])

    assert sorted(len(call) for call in finder.calls) == [1, PEER_CHUNK]


def same_hash_finder(cursor, sources):
    placeholders = ",".join("?" * len(sources))
    rows = cursor.execute(
        f"SELECT s.source FROM sources s JOIN sources t ON t.file_hash = s.file_hash WHERE t.source IN ({placeholders})",
        sources,
    ).fetchall()
    return {"duplicate": {source for (source,) in rows}}


@pytest.fixture
def queued(db, monkeypatch):
    seen: list[dict[str, set[str]]] = []
    original = FileDB._queue_peers

    def record(cur, found):
        seen.append({name: set(sources) for name, sources in found.items()})
        original(cur, found)

    monkeypatch.setattr(FileDB, "_queue_peers", staticmethod(record))
    return seen


def test_delete_by_prefix_does_not_hold_deleted_peers(db, queued):
    _register(db, *(f"root/sub/{i:04d}.png" for i in range(2 * PEER_CHUNK + 1)), "root.png", "keep.png", "root0/x.png", "rootx")
    db.peer_finder = same_hash_finder

    db.delete_source_trees(["root", "root.png"])

    assert queued[-1] == {"duplicate": {"keep.png", "root0/x.png", "rootx"}}
    assert _status(db, "keep.png", "duplicate") == "pending"


def test_delete_by_nested_prefixes_drops_peers_inside_either(db, queued):
    _register(db, "a/x.png", "a/b/y.png", "a/b/c/z.png", "keep.png")
    db.peer_finder = same_hash_finder

    db.delete_source_trees(["a/b", "a", "a/b/c"])

    assert queued[-1] == {"duplicate": {"keep.png"}}
    assert _status(db, "keep.png", "duplicate") == "pending"


def test_delete_by_prefix_keeps_siblings_sharing_the_name(db, queued):
    _register(db, "a/x.png", "a_b/x.png", "ab", "a.png", "a b/x.png", "a0/x.png")
    db.peer_finder = same_hash_finder

    db.delete_source_trees(["a"])

    assert queued[-1] == {"duplicate": {"a_b/x.png", "ab", "a.png", "a b/x.png", "a0/x.png"}}


def test_delete_by_prefix_matches_folders_after_unrelated_siblings(db, queued):
    _register(db, "a b/x.png", "a/c/y.png", "a/x.png", "keep.png")
    db.peer_finder = same_hash_finder

    db.delete_source_trees(["a b", "a", "a/c"])

    assert queued[-1] == {"duplicate": {"keep.png"}}


NAMES = [
    "c:/root/a.png",
    "c:/root/sub/b.png",
    "c:/root.png",
    "c:/root0/x.png",
    "c:/rootx",
    "c:/root b/x.png",
    "c:/日本/x.png",
    "c:/日本語/x.png",
    "c:/Root/a.png",
    "c:/root/\U0001f600.png",
    "c:/z/a.png",
]


@pytest.mark.parametrize("prefixes", [["c:/root"], ["c:/root/"], ["c:/root", "c:/root/sub"], ["c:/root/sub", "c:/root b", "c:/root"], ["c:/日本", "c:/z", "c:/root0"]])
def test_in_any_tree_matches_source_tree_condition(db, prefixes):
    _register(db, *NAMES)
    cur = db.read_conn.cursor()
    expected = set()
    for prefix in prefixes:
        condition, args = source_tree_condition(prefix)
        expected.update(source for (source,) in cur.execute(f"SELECT source FROM sources WHERE {condition}", args))
    cur.close()
    contains = in_any_tree(prefixes)
    assert {name for name in NAMES if contains(name)} == expected


def test_outermost_trees_drops_nested_and_duplicate_prefixes():
    assert outermost_trees(["a/b", "a b", "a", "a/b/c", "a/", "ab"]) == ["a b", "a", "ab"]


def test_delete_by_paths_does_not_hold_deleted_peers(db, queued):
    doomed = [f"d{i:04d}" for i in range(PEER_CHUNK + 1)]
    _register(db, *doomed, "keep")
    db.peer_finder = same_hash_finder

    db.delete_sources(doomed)

    assert queued[-1] == {"duplicate": {"keep"}}


def test_rename_onto_existing_keeps_overwritten_path_as_peer(db, queued):
    _register(db, "a", "b", "c")
    db.peer_finder = same_hash_finder

    db.rename_paths([("a", "b")])

    assert queued[-1] == {"duplicate": {"a", "b", "c"}}
    assert _status(db, "b", "duplicate") == "pending"
    assert _status(db, "c", "duplicate") == "pending"


def test_rename_calls_peers_with_old_then_new_paths(db):
    _register(db, "a")
    finder = RecordingFinder()
    db.peer_finder = finder

    db.rename_paths([("a", "b")])

    assert finder.calls == [{"a": "h1"}, {"b": "h1"}]


def test_rename_onto_existing_requeues_overwritten_peers(db):
    _register(db, "a", file_hash="h1")
    _register(db, "b", file_hash="h2")
    finder = RecordingFinder()
    db.peer_finder = finder

    db.rename_paths([("a", "b")])

    assert finder.calls == [{"a": "h1", "b": "h2"}, {"b": "h1"}]


def test_update_source_hashes_returns_only_changed_sources(db):
    _register(db, "a", "b", "c", file_hash="h1")
    finder = RecordingFinder()
    db.peer_finder = finder

    changed = db.update_source_hashes([("a", "full1", "full_hash", "h1"), ("b", "h1", "full_hash", "h1"), ("missing", "full2", "full_hash", "h1")])

    assert changed == ["a"]
    assert finder.calls == [{"a": "h1"}, {"a": "full1"}]


def test_sources_are_passed_in_chunks_of_900(db):
    finder = RecordingFinder()
    db.peer_finder = finder

    _register(db, *(f"s{i:04d}" for i in range(PEER_CHUNK + 1)))

    assert max(len(call) for call in finder.calls) == PEER_CHUNK
    assert sum(len(call) for call in finder.calls) == 2 * (PEER_CHUNK + 1)


def test_no_finder_changes_nothing(db):
    _register(db, "a", "b")
    _register(db, "a", file_hash="h2")
    db.update_source_hashes([("b", "full1", "full_hash", "h1")])
    db.rename_paths([("a", "c")])
    db.delete_sources(["b"])
    db.delete_source_trees(["c"])

    cur = db.read_conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM collection_status").fetchone()[0] == 0
    cur.close()


def test_pending_rows_from_peers_are_reported(db):
    _register(db, "a", "b", "c")
    db.mark_collected(["a"], "duplicate")
    db.peer_finder = RecordingFinder({"duplicate": {"a"}})
    seen = []
    db.on_pending_added = seen.append

    db.delete_sources(["c"])

    assert seen == [{"duplicate": 1}]
