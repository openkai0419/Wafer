import pytest

from extensions.duplicate.duplicate import SAME_NAME, TAG, DuplicateParser, file_name
from wafer.core.db.file_db import FileDB
from wafer.plugin.parser.base import ReaderClosed

TAG_KEY = f"{DuplicateParser.NAME}.{TAG}"
SAME_NAME_KEY = f"{DuplicateParser.NAME}.{SAME_NAME}"


@pytest.fixture
def parser(tmp_path, monkeypatch):
    import wafer.core.common.paths as paths

    db_path = tmp_path / "dup.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    monkeypatch.setattr(paths, "data_db_path", lambda name: str(db_path))

    plugin = DuplicateParser()
    plugin.db_name = "dup"
    plugin.db = db
    yield plugin
    plugin.shutdown()
    db.close()


def _add_source(db, source, file_hash):
    db.upsert_basic_sources([(source, file_hash, 100, 1.0)], [(source, source, 1.0)])


def test_flags_when_another_source_shares_the_hash(parser):
    _add_source(parser.db, "/a.png", "h1")
    _add_source(parser.db, "/b.png", "h1")
    result = parser.process("/a.png", (1.0, 100, "h1"), {})
    assert result.status is True
    assert result.tags == {TAG: "1"}


def test_no_tag_for_unique_hash(parser):
    _add_source(parser.db, "/a.png", "h1")
    result = parser.process("/a.png", (1.0, 100, "h1"), {})
    assert result.tags is None


def test_duplicate_writes_tag_even_when_already_tagged(parser):
    _add_source(parser.db, "/a.png", "h1")
    _add_source(parser.db, "/b.png", "h1")
    parser.db.upsert_collection_results([], [], [("/a.png", TAG_KEY, "1", 1.0)], [])
    result = parser.process("/a.png", (1.0, 100, "h1"), {})
    assert result.tags == {TAG: "1"}
    assert result.delete_tag_keys is None


def test_removes_flag_when_hash_is_no_longer_shared(parser):
    _add_source(parser.db, "/a.png", "h1")
    parser.db.upsert_collection_results([], [], [("/a.png", TAG_KEY, "1", 1.0)], [])
    result = parser.process("/a.png", (1.0, 100, "h1"), {})
    assert result.delete_tag_keys == [TAG_KEY]
    assert result.tags is None


def test_single_file_deletes_both_marks(parser):
    _add_source(parser.db, "/a.png", "h1")
    result = parser.process("/a.png", (1.0, 100, "h1"), {})
    assert result.delete_tag_keys == [TAG_KEY]
    assert result.delete_meta_keys == [SAME_NAME_KEY]
    assert result.meta_info is None


def test_invalid_hash_returns_cleanup_and_fail(parser):
    results = parser.process_batch(["/a.png"], {"/a.png": (1.0, 100)}, {"/a.png": {}})
    assert [r.status for r in results] == [None, False]
    assert results[0].delete_meta_keys == [SAME_NAME_KEY]
    assert parser.process("/a.png", (1.0, 100), {}).status is False


def test_fails_on_failed_hash_sentinel(parser):
    from wafer.core.common.hashes import HASH_FAILED

    _add_source(parser.db, "/a.png", HASH_FAILED)
    _add_source(parser.db, "/b.png", HASH_FAILED)
    result = parser.process("/a.png", (1.0, 100, HASH_FAILED), {})
    assert result.status is False
    assert result.tags is None


def test_batch_matches_one_by_one(parser):
    _add_source(parser.db, "/a.png", "h1")
    _add_source(parser.db, "/b.png", "h1")
    _add_source(parser.db, "/c.png", "h2")
    _add_source(parser.db, "/d.png", "h3")
    _add_source(parser.db, "/e.png", "h3")
    from wafer.core.common.hashes import HASH_FAILED

    info = {"/a.png": (1.0, 100, "h1"), "/b.png": (1.0, 100, "h1"), "/c.png": (1.0, 100, "h2"), "/x.png": (1.0, 100), "/f.png": (1.0, 100, HASH_FAILED)}
    paths = list(info)
    expected = [r for p in paths for r in parser.process_batch([p], {p: info[p]}, {p: {}})]
    assert parser.process_batch(paths, info, {p: {} for p in paths}) == expected
    assert [(r.source, r.status, r.tags, r.delete_tag_keys) for r in expected] == [
        ("/a.png", True, {TAG: "1"}, None),
        ("/b.png", True, {TAG: "1"}, None),
        ("/c.png", True, None, [TAG_KEY]),
        ("/x.png", None, None, None),
        ("/x.png", False, None, None),
        ("/f.png", None, None, None),
        ("/f.png", False, None, None),
    ]


def test_same_name_is_case_insensitive_and_per_hash(parser):
    for source in ("/A/x.png", "/B/X.PNG", "/C/y.png"):
        _add_source(parser.db, source, "h1")
    paths = ["/A/x.png", "/B/X.PNG", "/C/y.png"]
    results = parser.process_batch(paths, {p: (1.0, 100, "h1") for p in paths}, {p: {} for p in paths})
    assert [r.meta_info for r in results] == [{SAME_NAME: "1"}, {SAME_NAME: "1"}, None]
    assert results[2].delete_meta_keys == [SAME_NAME_KEY]


def test_same_name_under_other_hash_does_not_count(parser):
    _add_source(parser.db, "/A/x.png", "h1")
    _add_source(parser.db, "/B/x.png", "h2")
    result = parser.process("/A/x.png", (1.0, 100, "h1"), {})
    assert result.meta_info is None
    assert result.delete_meta_keys == [SAME_NAME_KEY]


def test_same_name_counts_others_when_path_left_the_group(parser):
    _add_source(parser.db, "/A/x.png", "h2")
    _add_source(parser.db, "/B/x.png", "h1")
    result = parser.process("/A/x.png", (1.0, 100, "h1"), {})
    assert result.meta_info == {SAME_NAME: "1"}
    assert result.tags is None


def test_file_name_takes_part_after_last_slash_casefolded():
    assert file_name("D:/dir/Sub/Ab.PNG") == "ab.png"


def peers_of(parser, sources):
    return parser.read_db(lambda conn: DuplicateParser.peers(conn.cursor(), sources))


def test_peers_returns_whole_hash_group_including_self(parser):
    for source, file_hash in (("/a.png", "h1"), ("/b.png", "h1"), ("/c.png", "h1"), ("/d.png", "h2")):
        _add_source(parser.db, source, file_hash)
    assert sorted(peers_of(parser, ["/a.png"])) == ["/a.png", "/b.png", "/c.png"]
    assert sorted(peers_of(parser, ["/a.png", "/d.png"])) == ["/a.png", "/b.png", "/c.png", "/d.png"]


def test_peers_ignores_failed_hash(parser):
    from wafer.core.common.hashes import HASH_FAILED

    _add_source(parser.db, "/a.png", HASH_FAILED)
    _add_source(parser.db, "/b.png", HASH_FAILED)
    assert peers_of(parser, ["/a.png"]) == []


def test_batch_reads_the_database_once(parser, monkeypatch):
    for i in range(5):
        _add_source(parser.db, f"/{i}.png", f"h{i % 2}")
    calls = []
    original = parser.read_db
    monkeypatch.setattr(parser, "read_db", lambda read: calls.append(1) or original(read))
    paths = [f"/{i}.png" for i in range(5)]
    parser.process_batch(paths, {p: (1.0, 100, f"h{i % 2}") for i, p in enumerate(paths)}, {p: {} for p in paths})
    assert len(calls) == 1


def test_closed_reader_raises_instead_of_reporting_no_duplicates(parser):
    _add_source(parser.db, "/a.png", "h1")
    _add_source(parser.db, "/b.png", "h1")
    parser.query_db("SELECT 1")
    parser.shutdown()
    with pytest.raises(ReaderClosed):
        parser.process_batch(["/a.png", "/b.png"], {"/a.png": (1.0, 100, "h1"), "/b.png": (1.0, 100, "h1")}, {"/a.png": {}, "/b.png": {}})
