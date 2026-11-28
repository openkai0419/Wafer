import pytest

from wafer.app.indexer.db_writer import DatabaseWriter
from wafer.core.db.db_utils import build_basic_entries
from wafer.core.common.paths import normalize_path
from wafer.core.common.virtual_paths import build_virtual_path
from wafer.plugin.parser.base import BaseParserPlugin, ParserResult
from wafer.plugin.parser.handler import ParserResolver


@pytest.fixture
def writer(tmp_path):
    db_path = tmp_path / "test.db"
    w = DatabaseWriter(db_path)
    w.start()
    w.initialize()
    yield w
    w.close()


def test_infer_moved_sources_matches_delete_create_by_signature(writer, tmp_path):
    old_path = tmp_path / "old.jpg"
    new_dir = tmp_path / "sub"
    new_dir.mkdir()
    new_path = new_dir / "old.jpg"
    old_path.write_bytes(b"same-content" * 128)
    old_norm = normalize_path(str(old_path))
    info = {old_norm: (old_path.stat().st_mtime, old_path.stat().st_size, old_path.stat().st_ctime)}
    source_entries, file_entries = build_basic_entries([old_norm], info, {old_norm: 1.0}, 1.0)
    writer.upsert_sources(source_entries, file_entries)
    old_path.rename(new_path)

    pairs = writer.infer_moved_sources([str(old_path)], [str(new_path)])

    assert pairs == [(old_norm, normalize_path(str(new_path)))]


def test_infer_moved_sources_skips_ambiguous_duplicates(writer, tmp_path):
    old_a = tmp_path / "a.jpg"
    old_b = tmp_path / "b.jpg"
    new_a = tmp_path / "new_a.jpg"
    new_b = tmp_path / "new_b.jpg"
    for path in (old_a, old_b):
        path.write_bytes(b"same-content" * 128)
    old_norms = [normalize_path(str(old_a)), normalize_path(str(old_b))]
    info = {normalize_path(str(path)): (path.stat().st_mtime, path.stat().st_size, path.stat().st_ctime) for path in (old_a, old_b)}
    source_entries, file_entries = build_basic_entries(old_norms, info, {path: 1.0 for path in old_norms}, 1.0)
    writer.upsert_sources(source_entries, file_entries)
    old_a.rename(new_a)
    old_b.rename(new_b)

    pairs = writer.infer_moved_sources([str(old_a), str(old_b)], [str(new_a), str(new_b)])

    assert pairs == []


def test_zip_collection_deletes_stale_child_rows(writer):
    source = "/a.zip"
    old_child = build_virtual_path(source, "old.png")
    keep_child = build_virtual_path(source, "keep.png")
    writer.upsert_sources([(source, "hash_zip", 100, 1.0)], [(source, source, 1.0)])
    writer.upsert_results(
        [(old_child, source, "old.png", 1.0, "zip"), (keep_child, source, "keep.png", 1.0, "zip")],
        [],
        [],
        [(source, "zip", "ok", 2.0)],
    )
    writer.upsert_results(
        [(keep_child, source, "keep.png", 2.0, "zip")],
        [],
        [],
        [(source, "zip", "ok", 3.0)],
    )

    cur = writer.db.get_reader_cursor()
    cur.execute("SELECT path FROM files WHERE source = ? ORDER BY path", (source,))
    paths = [row[0] for row in cur.fetchall()]
    cur.close()
    assert paths == [source, keep_child]


def test_zip_collection_empty_result_deletes_child_rows(writer):
    source = "/a.zip"
    child = build_virtual_path(source, "old.png")
    writer.upsert_sources([(source, "hash_zip", 100, 1.0)], [(source, source, 1.0)])
    writer.upsert_results(
        [(child, source, "old.png", 1.0, "zip")],
        [],
        [],
        [(source, "zip", "ok", 2.0)],
    )
    writer.upsert_results([], [], [], [(source, "zip", "ok", 3.0)])

    cur = writer.db.get_reader_cursor()
    cur.execute("SELECT path FROM files WHERE source = ? ORDER BY path", (source,))
    paths = [row[0] for row in cur.fetchall()]
    cur.close()
    assert paths == [source]


def test_zip_collection_fail_does_not_delete_child_rows(writer):
    source = "/a.zip"
    child = build_virtual_path(source, "old.png")
    writer.upsert_sources([(source, "hash_zip", 100, 1.0)], [(source, source, 1.0)])
    writer.upsert_results(
        [(child, source, "old.png", 1.0, "zip")],
        [],
        [],
        [(source, "zip", "ok", 2.0)],
    )
    writer.upsert_results([], [], [], [(source, "zip", "fail", 3.0)])

    cur = writer.db.get_reader_cursor()
    cur.execute("SELECT path FROM files WHERE source = ? ORDER BY path", (source,))
    paths = [row[0] for row in cur.fetchall()]
    cur.close()
    assert paths == [source, child]


class PeerlessParser(BaseParserPlugin):
    NAME = "peerless"

    def process(self, path, file_info, metadata):
        return ParserResult(source=path, status=True)


class SameHashParser(PeerlessParser):
    NAME = "same_hash"

    @classmethod
    def peers(cls, cursor, sources):
        placeholders = ",".join("?" * len(sources))
        rows = cursor.execute(
            f"SELECT s.source FROM sources s JOIN sources t ON t.file_hash = s.file_hash WHERE t.source IN ({placeholders})",
            sources,
        ).fetchall()
        return [source for (source,) in rows]


@pytest.fixture
def resolver(monkeypatch):
    r = ParserResolver()
    for cls in (PeerlessParser, SameHashParser):
        r.registry.register(cls)
    monkeypatch.setattr("wafer.app.indexer.db_writer.parser_resolver", r)
    return r


def _statuses(writer):
    cur = writer.db.get_reader_cursor()
    rows = cur.execute("SELECT source, collector, status FROM collection_status ORDER BY source, collector").fetchall()
    cur.close()
    return rows


def test_set_parsers_only_enabled_parsers_find_peers(writer, resolver):
    writer.set_parsers(["peerless", "same_hash"])
    assert writer.db.peer_finder is not None
    writer.set_parsers(["peerless"])
    assert writer.db.peer_finder is None


def test_delete_sources_requeues_peers_only_for_their_parser(writer, resolver):
    writer.set_parsers(["peerless", "same_hash"])
    writer.upsert_sources(
        [("src1", "shared", 10, 1.0), ("src2", "shared", 10, 1.0), ("src3", "other", 10, 1.0)],
        [("src1", "src1", 1.0), ("src2", "src2", 1.0), ("src3", "src3", 1.0)],
    )
    writer.upsert_results([], [], [], [(s, p, "ok", 1.0) for s in ("src1", "src3") for p in ("peerless", "same_hash")])

    assert writer.delete_sources(["src2"]) is None

    assert _statuses(writer) == [
        ("src1", "peerless", "ok"),
        ("src1", "same_hash", "pending"),
        ("src3", "peerless", "ok"),
        ("src3", "same_hash", "ok"),
    ]


def test_writer_reports_rows_peers_turn_pending(writer, resolver):
    writer.set_parsers(["peerless", "same_hash"])
    writer.upsert_sources(
        [("src1", "shared", 10, 1.0), ("src2", "shared", 10, 1.0), ("src3", "shared", 10, 1.0)],
        [("src1", "src1", 1.0), ("src2", "src2", 1.0), ("src3", "src3", 1.0)],
    )
    writer.upsert_results([], [], [], [("src1", "same_hash", "ok", 1.0), ("src2", "same_hash", "pending", None)])
    seen = []
    writer.watch_pending(seen.append)

    writer.delete_sources(["src3"])

    assert seen == [{"same_hash": 1}]


def test_delete_without_peers_does_not_requeue_sources_sharing_the_hash(writer):
    writer.upsert_sources(
        [("src1", "shared", 10, 1.0), ("src2", "shared", 10, 1.0)],
        [("src1", "src1", 1.0), ("src2", "src2", 1.0)],
    )

    writer.delete_sources(["src2"])
    writer.delete_source_trees(["src1"])

    assert _statuses(writer) == []


def test_infer_moved_sources_matches_full_hash_sources(writer, tmp_path):
    from wafer.core.common.hashes import full_hash

    old_path = tmp_path / "old.jpg"
    other = tmp_path / "other.jpg"
    new_dir = tmp_path / "sub"
    new_dir.mkdir()
    new_path = new_dir / "old.jpg"
    old_path.write_bytes(b"same-content" * 128)
    other.write_bytes(b"x" * 10)
    old_norm = normalize_path(str(old_path))
    writer.upsert_sources([(old_norm, full_hash(str(old_path)), old_path.stat().st_size, 1.0)], [(old_norm, old_norm, 1.0)])
    old_path.rename(new_path)

    pairs = writer.infer_moved_sources([str(old_path)], [str(new_path), str(other)])

    assert pairs == [(old_norm, normalize_path(str(new_path)))]


def _add_source(writer, name):
    writer.upsert_sources([(name, f"h{name}", 1, 1.0)], [(f"c:/{name}.jpg", name, None)])


def test_writer_reports_new_pending_rows_but_not_stale_resets(writer):
    _add_source(writer, "a")
    seen = []
    writer.watch_pending(seen.append)
    writer.insert_pending(["a"], ["exif"])
    writer.mark_dispatched(["a"], "exif")
    writer.reset_stale(["exif"])
    writer.unmark_dispatched(["a"], "exif")
    assert seen == [{"exif": 1}]


def test_writer_reports_reset_collection_pending_rows(writer):
    _add_source(writer, "a")
    writer.insert_pending(["a"], ["exif"])
    writer.mark_dispatched(["a"], "exif")
    writer.mark_collected(["a"], "exif")
    seen = []
    writer.watch_pending(seen.append)
    result = writer.reset_collection("exif")
    assert result[3] == {"exif": 1}
    assert seen == [{"exif": 1}]
    writer.reset_collection("exif")
    assert seen == [{"exif": 1}]


def test_writer_without_a_listener_still_inserts(writer):
    _add_source(writer, "a")
    writer.insert_pending(["a"], ["exif"])
    assert writer.db.get_pending_sources("exif")[0][0] == "a"
