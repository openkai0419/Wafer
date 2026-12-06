import msvcrt
import os
import shutil
import time
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from extensions.duplicate.duplicate import SAME_NAME, TAG, DuplicateParser
from extensions.duplicate.full_hash import FULL_HASH_LENGTH, FullHashParser
from extensions.mapping.parser import MappingParser
from wafer.core.db.file_db import FileDB, read_pending_sources
from wafer.app.indexer.dispatch.plugin_dispatcher import SentBatch
from wafer.app.indexer.receivers import parser_receiver
from wafer.app.indexer.receivers.collector_receiver import _parse_batch as parse_collector_batch
from wafer.app.indexer.receivers.parser_receiver import ParserReceiver, parser_pending
from wafer.app.parser.worker import result_dicts
from wafer.core.common.hashes import HASH_FAILED, read_full_hash
from wafer.core.common.paths import normalize_path
from wafer.core.db.db_utils import build_basic_entries
from wafer.plugin.parser.handler import ParserResolver

PARSERS = (DuplicateParser, FullHashParser, MappingParser)
TAG_KEY = f"{DuplicateParser.NAME}.{TAG}"
SAME_NAME_KEY = f"{DuplicateParser.NAME}.{SAME_NAME}"
BOTH = {TAG, SAME_NAME}
PAYLOAD = b"same payload" * 500
DRAIN_ROUNDS = 10


@pytest.fixture
def indexer(tmp_path, monkeypatch):
    import wafer.core.common.paths as paths

    db_path = tmp_path / "duplicate.db"
    monkeypatch.setattr(paths, "data_db_path", lambda name: str(db_path))
    resolver = ParserResolver()
    for cls in PARSERS:
        resolver.registry.register(cls)
    monkeypatch.setattr(parser_receiver, "parser_resolver", resolver)
    monkeypatch.setattr(parser_receiver, "FLUSH_DELAY", 0)
    writer = FileDB(db_path)
    writer.start()
    writer.initialize_database()
    writer.peer_finder = resolver.peer_finder([cls.NAME for cls in PARSERS])
    batches: dict[str, SentBatch] = {}
    receiver = ParserReceiver(MagicMock(), writer, MagicMock(), on_batch_done=lambda parser, batch_id, paused: batches.pop(batch_id, None))
    yield SimpleNamespace(writer=writer, receiver=receiver, batches=batches)
    writer.close()


@pytest.fixture
def flagger(indexer):
    plugin = DuplicateParser()
    plugin.db_name = "duplicate"
    yield plugin
    plugin.shutdown()


@pytest.fixture
def hasher():
    return FullHashParser()


@pytest.fixture
def mapper(indexer):
    plugin = MappingParser()
    plugin.db_name = "duplicate"
    yield plugin
    plugin.shutdown()


def _write(path, payload=PAYLOAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _rewrite(path, payload):
    modified = path.stat().st_mtime + 10
    path.write_bytes(payload)
    os.utime(path, (modified, modified))


def _source(path):
    return normalize_path(str(path))


def _queue_parsers(indexer, source_keys):
    for name, sources in parser_pending(source_keys).items():
        indexer.writer.insert_pending(sources, [name])


def _register(indexer, paths, file_hash=None, trigger=True):
    file_info = {}
    for path in paths:
        stat_result = path.stat()
        file_info[_source(path)] = (stat_result.st_mtime, stat_result.st_size, stat_result.st_ctime)
    source_entries, file_entries = build_basic_entries(list(file_info), file_info, {}, time.time())
    if file_hash:
        source_entries = [(source, file_hash, *rest) for source, _, *rest in source_entries]
    indexer.writer.upsert_sources(source_entries, file_entries)
    if trigger:
        _queue_parsers(indexer, {source: {"file_hash"} for source in file_info})
    return list(file_info)


def _delete(indexer, path):
    path.unlink()
    indexer.writer.delete_sources([_source(path)])


def _rename(indexer, path, new_path):
    os.replace(path, new_path)
    indexer.writer.rename_paths([(_source(path), _source(new_path))])
    return new_path


def _read(indexer, sql, params=()):
    cur = indexer.writer.read_conn.cursor()
    try:
        return cur.execute(sql, params).fetchall()
    finally:
        cur.close()


def _file_info(indexer, source):
    return _read(indexer, "SELECT s.modified, s.size, h.file_hash FROM sources s JOIN hashes h ON h.id = s.hash_id WHERE s.source = ?", (source,))[0]


def _hash_of(indexer, source):
    return _file_info(indexer, source)[2]


def _status(indexer, source, parser):
    return _read(
        indexer, "SELECT cs.status FROM collection_status cs JOIN sources s ON s.id = cs.source_id JOIN collectors c ON c.id = cs.collector_id WHERE s.source = ? AND c.name = ?", (source, parser)
    )[0][0]


def _requeued(indexer, parser):
    return sorted(source for source, *_ in read_pending_sources(indexer.writer.read_conn, parser, 5000))


def _dispatch(indexer, plugin, sources):
    indexer.writer.mark_dispatched(sources, plugin.NAME)
    file_info = {source: _file_info(indexer, source) for source in sources}
    batch_id = uuid.uuid4().hex
    indexer.batches[batch_id] = SentBatch(0.0, 0.0, None, {source: info[2] for source, info in file_info.items()})
    return {"parser": plugin.NAME, "batch": batch_id, "results": result_dicts(plugin.process_batch(sources, file_info, {source: {} for source in sources}))}


def _deliver(indexer, *payloads):
    for payload in payloads:
        indexer.receiver.handle_result(SimpleNamespace(payload=payload))
    indexer.receiver._flush()


def _run_parser(indexer, plugin, sources):
    indexer.writer.insert_pending(sources, [plugin.NAME])
    _deliver(indexer, _dispatch(indexer, plugin, sources))


def _drain(indexer, *plugins):
    for _ in range(DRAIN_ROUNDS):
        ran = False
        for plugin in plugins:
            if sources := _requeued(indexer, plugin.NAME):
                _deliver(indexer, _dispatch(indexer, plugin, sources))
                ran = True
        if not ran:
            return
    pytest.fail(f"{[plugin.NAME for plugin in plugins]} kept re-queueing after {DRAIN_ROUNDS} rounds")


def _flags(indexer):
    duplicated = {source for (source,) in _read(indexer, "SELECT s.source FROM tags t JOIN keys k ON k.id = t.key_id JOIN sources s ON s.hash_id = t.hash_id WHERE k.key = ?", (TAG_KEY,))}
    same_named = {path for (path,) in _read(indexer, "SELECT f.path FROM meta_info m JOIN keys k ON k.id = m.key_id JOIN files f ON f.id = m.file_id WHERE k.key = ?", (SAME_NAME_KEY,))}
    return {source: {flag for flag, flagged in ((TAG, duplicated), (SAME_NAME, same_named)) if source in flagged} for (source,) in _read(indexer, "SELECT source FROM sources")}


def test_same_name_marks_only_same_named_copies(indexer, flagger, tmp_path):
    a, b, c = _register(indexer, [_write(tmp_path / "A" / "x.png"), _write(tmp_path / "B" / "x.png"), _write(tmp_path / "C" / "y.png")])

    _drain(indexer, flagger)

    assert _flags(indexer) == {a: BOTH, b: BOTH, c: {TAG}}


def test_same_name_appears_on_both_when_second_is_added_later(indexer, flagger, tmp_path):
    [a] = _register(indexer, [_write(tmp_path / "A" / "x.png")])
    _drain(indexer, flagger)
    assert _flags(indexer) == {a: set()}

    [b] = _register(indexer, [_write(tmp_path / "B" / "x.png")])
    _drain(indexer, flagger)

    assert _flags(indexer) == {a: BOTH, b: BOTH}


def test_rename_away_clears_same_name_on_both(indexer, flagger, tmp_path):
    a, _ = _register(indexer, [_write(tmp_path / "A" / "x.png"), second := _write(tmp_path / "B" / "x.png")])
    _drain(indexer, flagger)

    renamed = _source(_rename(indexer, second, tmp_path / "B" / "z.png"))
    _drain(indexer, flagger)

    assert _flags(indexer) == {a: {TAG}, renamed: {TAG}}


def test_rename_back_case_insensitive_marks_both(indexer, flagger, tmp_path):
    a, _ = _register(indexer, [_write(tmp_path / "A" / "x.png"), second := _write(tmp_path / "B" / "x.png")])
    _drain(indexer, flagger)
    away = _rename(indexer, second, tmp_path / "B" / "z.png")
    _drain(indexer, flagger)
    assert _flags(indexer) == {a: {TAG}, _source(away): {TAG}}

    back = _source(_rename(indexer, away, tmp_path / "B" / "X.PNG"))
    _drain(indexer, flagger)

    assert _flags(indexer) == {a: BOTH, back: BOTH}


def test_content_change_clears_marks_of_former_peer(indexer, flagger, tmp_path):
    a, b = _register(indexer, [_write(tmp_path / "A" / "x.png"), second := _write(tmp_path / "B" / "x.png")])
    _drain(indexer, flagger)
    assert _flags(indexer) == {a: BOTH, b: BOTH}

    _rewrite(second, b"other payload" * 500)
    _register(indexer, [second])
    _drain(indexer, flagger)

    assert _flags(indexer) == {a: set(), b: set()}


def test_delete_clears_marks_of_remaining_file(indexer, flagger, tmp_path):
    a, _ = _register(indexer, [_write(tmp_path / "A" / "x.png"), second := _write(tmp_path / "B" / "x.png")])
    _drain(indexer, flagger)

    _delete(indexer, second)
    assert _requeued(indexer, DuplicateParser.NAME) == [a], "the surviving file must be re-queued through peers"
    _drain(indexer, flagger)

    assert _flags(indexer) == {a: set()}


def test_copy_then_delete_while_in_flight_ends_unmarked(indexer, flagger, tmp_path):
    original = _write(tmp_path / "A" / "x.png")
    _register(indexer, [original])
    _drain(indexer, flagger)
    copy = tmp_path / "B" / "x.png"
    copy.parent.mkdir()
    shutil.copyfile(original, copy)
    [b] = _register(indexer, [copy])

    in_flight = _dispatch(indexer, flagger, _requeued(indexer, DuplicateParser.NAME))
    _delete(indexer, original)
    _deliver(indexer, in_flight)
    assert _status(indexer, b, DuplicateParser.NAME) == "pending"
    _drain(indexer, flagger)

    assert _flags(indexer) == {b: set()}
    assert _status(indexer, b, DuplicateParser.NAME) == "ok"


def test_stale_and_fresh_results_in_one_flush_end_marked(indexer, flagger, tmp_path):
    [a] = _register(indexer, [_write(tmp_path / "A" / "x.png")])
    stale = _dispatch(indexer, flagger, [a])
    [b] = _register(indexer, [_write(tmp_path / "B" / "x.png")])
    assert _requeued(indexer, DuplicateParser.NAME) == [a, b]
    fresh = _dispatch(indexer, flagger, [a])

    _deliver(indexer, stale, fresh)
    assert _flags(indexer)[a] == BOTH
    _drain(indexer, flagger)

    assert _flags(indexer) == {a: BOTH, b: BOTH}


def test_failed_hash_clears_own_same_name_and_fails(indexer, flagger, tmp_path):
    a, b = _register(indexer, [_write(tmp_path / "A" / "x.png"), second := _write(tmp_path / "B" / "x.png")])
    _drain(indexer, flagger)
    assert _flags(indexer) == {a: BOTH, b: BOTH}

    size = second.stat().st_size
    with open(second, "r+b") as handle:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, size)
        try:
            _register(indexer, [second])
        finally:
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, size)
    assert _hash_of(indexer, b) == HASH_FAILED
    _drain(indexer, flagger)

    assert SAME_NAME not in _flags(indexer)[b]
    assert _status(indexer, b, DuplicateParser.NAME) == "fail"
    assert _flags(indexer)[a] == set()


def test_full_hash_rewrite_in_flight_ends_with_new_content_hash(indexer, hasher, tmp_path):
    image = _write(tmp_path / "A" / "x.png")
    [source] = _register(indexer, [image])
    in_flight = _dispatch(indexer, hasher, [source])
    [stale_digest] = [result["update_hash"] for result in in_flight["results"]]

    _rewrite(image, b"rewritten payload" * 500)
    _register(indexer, [image])
    rescanned_hash = _hash_of(indexer, source)
    _deliver(indexer, in_flight)
    assert _hash_of(indexer, source) == rescanned_hash
    assert _status(indexer, source, FullHashParser.NAME) == "pending"
    _drain(indexer, hasher)

    assert _hash_of(indexer, source) == read_full_hash(str(image))
    assert _hash_of(indexer, source) != stale_digest


def test_full_hash_stale_result_on_redispatched_row_ends_with_new_content_hash(indexer, hasher, tmp_path):
    image = _write(tmp_path / "A" / "x.png")
    [source] = _register(indexer, [image])
    in_flight = _dispatch(indexer, hasher, [source])
    [stale_digest] = [result["update_hash"] for result in in_flight["results"]]

    _rewrite(image, b"rewritten payload" * 500)
    _register(indexer, [image])
    rescanned_hash = _hash_of(indexer, source)
    redispatched = _dispatch(indexer, hasher, [source])
    _deliver(indexer, in_flight)
    assert _hash_of(indexer, source) == rescanned_hash
    _deliver(indexer, redispatched)
    _drain(indexer, hasher)

    assert _hash_of(indexer, source) == read_full_hash(str(image))
    assert _status(indexer, source, FullHashParser.NAME) == "ok"


def test_full_hash_flushed_before_the_rescan_requeues_it_keeps_the_new_content(indexer, flagger, hasher, tmp_path):
    first, second = _register(indexer, [image := _write(tmp_path / "first.bin"), _write(tmp_path / "second.bin")])
    _drain(indexer, flagger)
    in_flight = _dispatch(indexer, hasher, [first])

    _rewrite(image, b"rewritten payload" * 500)
    _register(indexer, [image], trigger=False)
    rescanned_hash = _hash_of(indexer, first)
    _deliver(indexer, in_flight)
    assert _hash_of(indexer, first) == rescanned_hash

    _queue_parsers(indexer, {first: {"file_hash"}})
    _drain(indexer, hasher, flagger)
    assert _hash_of(indexer, first) == read_full_hash(str(image))
    assert _flags(indexer) == {first: set(), second: set()}


def test_mapping_is_not_requeued_for_hash_siblings(indexer, flagger, hasher, mapper, tmp_path):
    a, b, _ = _register(indexer, [_write(tmp_path / "A" / "x.png"), _write(tmp_path / "B" / "x.png"), third := _write(tmp_path / "C" / "y.png")])
    _drain(indexer, flagger, mapper)

    _delete(indexer, third)
    assert _requeued(indexer, DuplicateParser.NAME) == [a, b]
    assert _requeued(indexer, MappingParser.NAME) == []
    _drain(indexer, flagger)

    _run_parser(indexer, hasher, [a])
    assert _requeued(indexer, DuplicateParser.NAME) == [a, b]
    assert _requeued(indexer, MappingParser.NAME) == [a]
    assert _status(indexer, b, MappingParser.NAME) == "ok"


def test_duplicates_are_flagged_before_and_after_full_hashing(indexer, flagger, hasher, tmp_path):
    first, second, unique = _register(indexer, [_write(tmp_path / "first.bin"), _write(tmp_path / "second.bin"), _write(tmp_path / "unique.bin", b"other payload" * 500)])
    _drain(indexer, flagger)
    assert _flags(indexer) == {first: {TAG}, second: {TAG}, unique: set()}

    _run_parser(indexer, hasher, [first, second, unique])
    assert all(len(_hash_of(indexer, source)) == FULL_HASH_LENGTH for source in (first, second, unique))
    assert _hash_of(indexer, first) == _hash_of(indexer, second)
    assert _flags(indexer) == {first: {TAG}, second: {TAG}, unique: set()}, "tags must follow the file to its new hash"

    _drain(indexer, flagger)
    assert _flags(indexer) == {first: {TAG}, second: {TAG}, unique: set()}


def test_flag_is_removed_when_full_hashing_splits_a_collision(indexer, flagger, hasher, tmp_path):
    first, second = _register(indexer, [_write(tmp_path / "first.bin", b"payload one" * 500), _write(tmp_path / "second.bin", b"payload two" * 500)], file_hash="collided")
    _drain(indexer, flagger)
    assert _flags(indexer) == {first: {TAG}, second: {TAG}}

    _run_parser(indexer, hasher, [first])
    assert _hash_of(indexer, first) != _hash_of(indexer, second)
    assert _requeued(indexer, DuplicateParser.NAME) == sorted([first, second]), "the untouched sibling must be re-queued through peers"

    _drain(indexer, flagger)
    assert _flags(indexer) == {first: set(), second: set()}


def test_collector_tags_survive_full_hash_replacing_hash_in_flight(indexer, hasher, tmp_path):
    [source] = _register(indexer, [_write(tmp_path / "image.bin", b"image payload" * 500)])
    dispatched_hash = _hash_of(indexer, source)

    _run_parser(indexer, hasher, [source])
    assert _hash_of(indexer, source) != dispatched_hash

    data = parse_collector_batch([{"source": source, "status": True, "tags": {"tags": "1girl"}, "collector": "wd14"}])
    indexer.writer.upsert_results([], [], data["tag_entries"], data["collector_status"])

    assert _read(
        indexer,
        "SELECT t.value FROM tags t JOIN keys k ON k.id = t.key_id JOIN sources s ON s.hash_id = t.hash_id WHERE s.source = ? AND k.key = 'wd14.tags'",
        (source,),
    ) == [("1girl",)]
    assert _read(indexer, "SELECT COUNT(*) FROM tags t JOIN hashes h ON h.id = t.hash_id WHERE h.file_hash = ?", (dispatched_hash,)) == [(0,)]
