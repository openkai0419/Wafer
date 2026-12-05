import sqlite3
from unittest.mock import ANY, MagicMock, call

import pytest

from wafer.app.indexer.dispatch.plugin_dispatcher import SentBatch
from wafer.app.indexer.receivers._batch_utils import ROWS_PER_WRITE
from wafer.app.indexer.runtime import progress_aggregator
from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
from wafer.app.indexer.receivers.parser_receiver import (
    ParserReceiver,
    parser_pending,
    _parse_batch,
)
from wafer.plugin.parser.handler import parser_resolver
from wafer.plugin.parser.base import BaseParser, ParserResult


class _FakeParserA(BaseParser):
    NAME = "_test_det_a"
    PRIORITY = 10
    TRIGGER_KEYS = ("exif.Comment",)

    def process(self, path, file_info, metadata):
        return ParserResult(source=path, status=True)


class _FakeParserB(BaseParser):
    NAME = "_test_det_b"
    PRIORITY = 10
    TRIGGER_KEYS = ("wd14.general",)

    def process(self, path, file_info, metadata):
        return ParserResult(source=path, status=True)


class _Node:
    def send(self, *args, **kwargs):
        pass


@pytest.fixture
def aggregator(monkeypatch):
    monkeypatch.setattr(progress_aggregator, "FINISH_DELAY", 3600.0)
    agg = ProgressAggregator("db", _Node())
    yield agg
    agg._cancel_timer()


def _ticket_receiver_pair(aggregator, receiver_cls, writer, size=1):
    ticket = aggregator.open("batch", size)
    receiver = receiver_cls(MagicMock(), writer, aggregator, on_batch_done=lambda *a: SentBatch(0.0, 0.0, ticket))
    return receiver, ticket


@pytest.fixture(autouse=True)
def _register():
    prev_plugins = dict(parser_resolver.registry._plugins)
    prev_instances = dict(parser_resolver.registry._instances)
    parser_resolver.registry._plugins.clear()
    parser_resolver.registry._instances.clear()
    parser_resolver.registry.register(_FakeParserA)
    parser_resolver.registry.register(_FakeParserB)
    yield
    parser_resolver.registry._plugins.clear()
    parser_resolver.registry._instances.clear()
    parser_resolver.registry._plugins.update(prev_plugins)
    parser_resolver.registry._instances.update(prev_instances)


def test_parser_pending_of_no_sources_is_empty():
    assert parser_pending({}) == {}


def test_parser_pending_filters_sources_by_key():
    source_keys = {
        "/a.png": {"exif.Comment", "exif.Width"},
        "/b.png": {"exif.Width"},
        "/c.png": {"exif.Comment"},
    }
    assert parser_pending(source_keys) == {"_test_det_a": ["/a.png", "/c.png"]}


def test_parser_pending_of_multiple_parsers():
    source_keys = {
        "/a.png": {"exif.Comment"},
        "/b.png": {"wd14.general"},
        "/c.png": {"exif.Comment", "wd14.general"},
    }
    assert parser_pending(source_keys) == {"_test_det_a": ["/a.png", "/c.png"], "_test_det_b": ["/b.png", "/c.png"]}


def test_parser_pending_skips_excluded_pairs():
    source_keys = {"/a.png": {"exif.Comment"}, "/b.png": {"exif.Comment"}}
    assert parser_pending(source_keys, exclude={("/a.png", "_test_det_a")}) == {"_test_det_a": ["/b.png"]}


def test_parse_batch_source_keys_from_meta_info():
    results = [
        {"source": "/a.png", "parser": "exif", "status": True, "meta_info": {"Comment": "val", "Width": "100"}},
        {"source": "/b.png", "parser": "exif", "status": True, "meta_info": {"Height": "200"}},
    ]
    parsed = _parse_batch(results)
    assert parsed["source_keys"] == {
        "/a.png": {"exif.Comment", "exif.Width"},
        "/b.png": {"exif.Height"},
    }


def test_parse_batch_tags_and_source_keys_are_keyed_by_source():
    results = [
        {"source": "/a.png", "parser": "wd14", "status": True, "tags": {"general": "cat"}},
    ]
    parsed = _parse_batch(results)
    assert parsed["tag_entries"] == [("/a.png", "wd14.general", "cat", None)]
    assert parsed["source_keys"] == {"/a.png": {"wd14.general"}}


def test_parse_batch_source_keys_use_source_for_virtual_path():
    results = [
        {"source": "/a.zip", "path": "/a.zip::img.png", "parser": "exif", "status": True, "meta_info": {"Comment": "v"}},
    ]
    parsed = _parse_batch(results)
    assert parsed["meta_info_entries"][0][0] == "/a.zip::img.png"
    assert parsed["source_keys"] == {"/a.zip": {"exif.Comment"}}


def test_parse_batch_source_keys_empty():
    assert _parse_batch([])["source_keys"] == {}


def test_parse_batch_blacklist_filters_meta_and_tags(monkeypatch):
    from wafer.plugin.key_filter import KeyFilter

    monkeypatch.setattr(KeyFilter, "_cache", {"sd": ("blacklist", frozenset({"prompt"}))})
    results = [
        {
            "source": "s",
            "meta_info": {"seed": "1", "prompt": "x"},
            "tags": {"artist": "a", "prompt": "y"},
            "status": True,
            "parser": "sd",
        }
    ]
    data = _parse_batch(results)
    meta_keys = [e[1] for e in data["meta_info_entries"]]
    tag_keys = [e[1] for e in data["tag_entries"]]
    assert "sd.seed" in meta_keys
    assert "sd.prompt" not in meta_keys
    assert "sd.artist" in tag_keys
    assert "sd.prompt" not in tag_keys


def test_parse_batch_collects_update_hash():
    results = [
        {"source": "/a.png", "update_hash": "full1", "status": True, "parser": "full_hash"},
        {"source": "/b.png", "status": True, "parser": "full_hash"},
        {"source": "/c.png", "update_hash": "full3", "status": False, "parser": "full_hash"},
    ]
    data = _parse_batch(results)
    assert data["hash_updates"] == [("/a.png", "full1", "full_hash", None)]


def test_flush_applies_hash_updates_before_writing_and_retriggers():
    from wafer.app.indexer.receivers.parser_receiver import ParserReceiver

    writer = MagicMock()
    writer.update_source_hashes.return_value = ["/a.png"]
    receiver = ParserReceiver(MagicMock(), writer, MagicMock())
    receiver._buffer.append([{"source": "/a.png", "update_hash": "full1", "status": True, "parser": "_test_det_a"}])
    receiver._flush()

    hash_updates = [("/a.png", "full1", "_test_det_a", None)]
    hash_update = call.update_source_hashes(hash_updates, file_hash_parsers=[])
    assert writer.mock_calls.index(hash_update) < writer.mock_calls.index(call.upsert_results([], [], [], [("/a.png", "_test_det_a", "ok", ANY)], [], cleanup=False, pending={}))


def test_flush_notifies_a_metadata_update():
    from wafer.app.indexer.receivers.parser_receiver import ParserReceiver

    progress = MagicMock()
    receiver = ParserReceiver(MagicMock(), MagicMock(), progress)
    receiver._buffer.append([{"source": "/a.png", "status": True, "parser": "_test_det_a"}])
    receiver._flush()

    progress.send_event.assert_called_once_with("meta.updated")


class _FakeHashWriter(BaseParser):
    NAME = "_test_hash_writer"
    TRIGGER_KEYS = ("file_hash",)

    def process(self, path, file_info, metadata):
        return ParserResult(source=path, status=True)


class _FakeHashReader(_FakeHashWriter):
    NAME = "_test_hash_reader"


def test_hash_change_requeues_other_file_hash_parsers_but_not_the_writer(collection_db):
    from types import SimpleNamespace

    parser_resolver.registry.register(_FakeHashWriter)
    parser_resolver.registry.register(_FakeHashReader)
    for source in ("/a.png", "/b.png"):
        collection_db.add_source(source, "p1")
        collection_db.dispatch(source, _FakeHashWriter.NAME)
    sent = SentBatch(sent_at=0.0, deadline=0.0, ticket=None, file_hashes={"/a.png": "p1", "/b.png": "p1"})
    request_dispatch = MagicMock()
    receiver = ParserReceiver(MagicMock(), collection_db.writer, MagicMock(), on_batch_done=lambda *a: sent)
    receiver.set_request_dispatch(request_dispatch)

    results = [{"source": "/a.png", "update_hash": "f" * 64, "status": True}, {"source": "/b.png", "status": True}]
    receiver.handle_result(SimpleNamespace(payload={"parser": _FakeHashWriter.NAME, "batch": "b1", "results": results}))
    receiver._flush()

    assert [collection_db.status("/a.png", name) for name in (_FakeHashWriter.NAME, _FakeHashReader.NAME)] == ["ok", "pending"]
    assert [collection_db.status("/b.png", name) for name in (_FakeHashWriter.NAME, _FakeHashReader.NAME)] == ["ok", None]
    request_dispatch.assert_called_once_with()


def _result_filling_a_chunk(source):
    return {"source": source, "parser": "exif", "status": True, "meta_info": {"Comment": "c", **{f"k{i}": i for i in range(ROWS_PER_WRITE - 2)}}}


def test_a_failed_chunk_keeps_the_parser_triggers_and_notices_of_the_chunks_written_before_it(collection_db, monkeypatch):
    for source in ("/a.png", "/b.png"):
        collection_db.add_source(source, f"h{source}")
        collection_db.dispatch(source, "exif")
    upsert_results = collection_db.writer.upsert_results
    writes = []

    def fail_the_second_write(*args, **kwargs):
        writes.append(args)
        if len(writes) == 2:
            raise sqlite3.OperationalError("disk I/O error")
        return upsert_results(*args, **kwargs)

    monkeypatch.setattr(collection_db.writer, "upsert_results", fail_the_second_write)
    progress, request_dispatch = MagicMock(), MagicMock()
    receiver = ParserReceiver(MagicMock(), collection_db.writer, progress)
    receiver.set_request_dispatch(request_dispatch)
    receiver._buffer.append([_result_filling_a_chunk("/a.png"), _result_filling_a_chunk("/b.png")])

    with pytest.raises(sqlite3.OperationalError):
        receiver._flush()

    assert [collection_db.status("/a.png", name) for name in ("exif", "_test_det_a")] == ["ok", "pending"]
    assert [collection_db.status("/b.png", name) for name in ("exif", "_test_det_a")] == ["dispatched", None]
    progress.send_event.assert_called_once_with("meta.updated")
    request_dispatch.assert_called_once_with()


def test_flush_writes_only_the_later_result_for_the_same_source(collection_db, monkeypatch):
    from types import SimpleNamespace

    from wafer.app.indexer.receivers import parser_receiver
    from wafer.app.indexer.receivers.parser_receiver import ParserReceiver

    monkeypatch.setattr(parser_receiver, "FLUSH_DELAY", 0)
    collection_db.add_source("/a.png", "h1")
    collection_db.dispatch("/a.png", "_test_det_a")
    receiver = ParserReceiver(MagicMock(), collection_db.writer, MagicMock())

    for result in (
        {"source": "/a.png", "status": True, "delete_meta_keys": ["_test_det_a.k"]},
        {"source": "/a.png", "status": True, "meta_info": {"k": "1"}},
    ):
        receiver.handle_result(SimpleNamespace(payload={"parser": "_test_det_a", "results": [result]}))
    receiver._flush()

    assert collection_db.meta("/a.png") == {"_test_det_a.k": "1"}
    assert collection_db.status("/a.png", "_test_det_a") == "ok"


def test_parse_batch_delete_entries_are_keyed_by_source():
    results = [
        {"source": "/a.zip", "path": "/a.zip::b.png", "parser": "sd", "status": True, "delete_tag_keys": ["sd.x"]},
    ]
    parsed = _parse_batch(results)
    assert parsed["delete_entries"] == [("/a.zip::b.png", "/a.zip", [], ["sd.x"])]


def test_each_result_message_ends_one_batch_of_its_parser():
    from types import SimpleNamespace

    from wafer.app.indexer.receivers.parser_receiver import ParserReceiver

    done = MagicMock()
    receiver = ParserReceiver(MagicMock(), MagicMock(), MagicMock(), on_batch_done=done)
    receiver.handle_result(SimpleNamespace(payload={"parser": "novelai", "results": [], "paused": ["/a.png"], "batch": "b1"}))
    done.assert_called_once_with("novelai", "b1", ["/a.png"])


def _write(collection_db, *results: ParserResult):
    data = _parse_batch([{**r.to_dict(), "parser": "_test_det_a"} for r in results])
    collection_db.writer.upsert_results([], data["meta_info_entries"], data["tag_entries"], data["collector_status"], data["delete_entries"], cleanup=False)


def test_result_to_dict_keeps_status_none():
    assert ParserResult(source="/a.png", status=None).to_dict() == {"source": "/a.png", "status": None}


@pytest.mark.parametrize(
    ("status", "collection_status", "written"),
    [(True, "ok", True), (False, "fail", False), (None, "dispatched", True)],
)
def test_status_decides_collection_status_and_whether_data_is_written(collection_db, status, collection_status, written):
    collection_db.add_source("/a.png", "h1")
    collection_db.dispatch("/a.png", "_test_det_a")

    _write(collection_db, ParserResult(source="/a.png", status=status, meta_info={"m": "1"}, tags={"t": "2"}))

    assert collection_db.status("/a.png", "_test_det_a") == collection_status
    assert collection_db.meta("/a.png") == ({"_test_det_a.m": "1"} if written else {})
    assert collection_db.tags("h1") == ({"_test_det_a.t": "2"} if written else {})


def test_status_none_writes_another_source_without_touching_its_status(collection_db):
    collection_db.add_source("/a.png", "h1")
    collection_db.add_source("/b.png", "h1")
    collection_db.add_source("/c.png", "h2")
    collection_db.dispatch("/a.png", "_test_det_a")
    collection_db.writer.upsert_results([], [], [], [("/b.png", "_test_det_a", "ok", 1.0)], cleanup=False)

    _write(
        collection_db,
        ParserResult(source="/a.png", status=True, meta_info={"m": "a"}),
        ParserResult(source="/b.png", status=None, meta_info={"m": "b"}),
        ParserResult(source="/c.png", status=None, meta_info={"m": "c"}),
    )

    assert collection_db.status("/a.png", "_test_det_a") == "ok"
    assert collection_db.status("/b.png", "_test_det_a") == "ok"
    assert collection_db.status("/c.png", "_test_det_a") is None
    assert collection_db.meta("/b.png") == {"_test_det_a.m": "b"}
    assert collection_db.meta("/c.png") == {"_test_det_a.m": "c"}


def test_status_none_on_the_requested_path_is_collected_again(collection_db):
    collection_db.add_source("/a.png", "h1")
    collection_db.dispatch("/a.png", "_test_det_a")

    _write(collection_db, ParserResult(source="/a.png", status=None, meta_info={"m": "1"}))
    collection_db.writer.reset_stale(["_test_det_a"])

    assert collection_db.status("/a.png", "_test_det_a") == "pending"


def test_status_none_writes_deletes_and_hash_updates():
    parsed = _parse_batch([{"source": "/a.png", "status": None, "parser": "p", "update_hash": "h2", "delete_tag_keys": ["p.x"]}])
    assert parsed["hash_updates"] == [("/a.png", "h2", "p", None)]
    assert parsed["delete_entries"] == [("/a.png", "/a.png", [], ["p.x"])]
    assert parsed["collector_status"] == []


@pytest.mark.parametrize("settled", [True, False])
def test_settled_result_decides_status_over_status_none_in_the_same_message(settled):
    unsettled = {"source": "/a.png", "status": None, "parser": "p"}
    result = {"source": "/a.png", "status": settled, "parser": "p"}

    for results in ([unsettled, result], [result, unsettled]):
        assert [cs[2] for cs in _parse_batch(results)["collector_status"]] == ["ok" if settled else "fail"]


class _StubMsg:
    def __init__(self, payload):
        self.payload = payload


def _results(n, source="a.zip"):
    return [{"source": source, "path": f"{source}::{i}", "status": True} for i in range(n)]


def _parser_receiver(aggregator, writer):
    writer.update_source_hashes.return_value = []
    return _ticket_receiver_pair(aggregator, ParserReceiver, writer)


def test_ticket_closes_only_after_the_results_are_written(aggregator):
    receiver, ticket = _parser_receiver(aggregator, MagicMock())
    receiver.handle_result(_StubMsg({"parser": "p", "results": _results(1)}))
    assert not ticket.closed
    receiver._flush()
    assert ticket.closed


def test_reply_without_results_closes_at_once(aggregator):
    receiver, ticket = _parser_receiver(aggregator, MagicMock())
    receiver.handle_result(_StubMsg({"parser": "p", "results": [], "paused": ["a"]}))
    assert ticket.closed


def test_many_results_from_one_path_count_once(aggregator):
    receiver, ticket = _parser_receiver(aggregator, MagicMock())
    receiver.handle_result(_StubMsg({"parser": "p", "results": _results(5)}))
    receiver._flush()
    assert (aggregator.done, aggregator.total) == (1, 1)


def test_ticket_closes_when_the_write_raises(aggregator):
    writer = MagicMock()
    writer.upsert_results.side_effect = RuntimeError("boom")
    receiver, ticket = _parser_receiver(aggregator, writer)
    receiver.handle_result(_StubMsg({"parser": "p", "results": _results(1)}))
    with pytest.raises(RuntimeError):
        receiver._flush()
    assert ticket.closed


def test_malformed_result_closes_the_ticket_and_raises(aggregator):
    receiver, ticket = _ticket_receiver_pair(aggregator, ParserReceiver, MagicMock())

    with pytest.raises(Exception):
        receiver.handle_result(_StubMsg({"parser": "novelai", "results": ["not a dict"]}))

    assert ticket.closed


def test_ticket_closes_when_reading_the_buffer_raises(aggregator, monkeypatch):
    monkeypatch.setattr("wafer.app.indexer.receivers._batch_utils.latest_results", MagicMock(side_effect=RuntimeError("boom")))
    receiver, ticket = _parser_receiver(aggregator, MagicMock())
    receiver.handle_result(_StubMsg({"parser": "p", "results": _results(1)}))
    with pytest.raises(RuntimeError):
        receiver._flush()
    assert ticket.closed


@pytest.mark.parametrize("malformed", [{"source": "b", "status": True, "meta_info": None}, {"source": ["x"], "status": True}])
def test_malformed_message_is_dropped_at_flush_and_the_others_are_written(aggregator, caplog, malformed):
    good_ticket, bad_ticket = aggregator.open("batch", 1), aggregator.open("batch", 1)
    tickets = iter([good_ticket, bad_ticket])
    writer = MagicMock()
    writer.update_source_hashes.return_value = []
    receiver = ParserReceiver(MagicMock(), writer, aggregator, on_batch_done=lambda *a: SentBatch(0.0, 0.0, next(tickets)))
    receiver.handle_result(_StubMsg({"parser": "p", "results": [{"source": "a", "status": True}]}))
    receiver.handle_result(_StubMsg({"parser": "p", "results": [malformed]}))

    receiver._flush()

    _, _, _, collector_status, _ = writer.upsert_results.call_args[0]
    assert [cs[:3] for cs in collector_status] == [("a", "p", "ok")]
    assert good_ticket.closed and bad_ticket.closed
    assert "malformed" in caplog.text


@pytest.mark.parametrize("update_hash", [["x"], {"h": 1}, 5])
def test_non_text_update_hash_drops_only_its_message_and_keeps_the_others(collection_db, caplog, update_hash):
    collection_db.add_source("/a.png", "h1")
    collection_db.add_source("/b.png", "h2")
    collection_db.dispatch("/a.png", _FakeHashWriter.NAME)
    collection_db.dispatch("/b.png", "_test_det_a")
    receiver = ParserReceiver(MagicMock(), collection_db.writer, MagicMock())
    receiver._buffer.append([{"source": "/a.png", "status": True, "update_hash": update_hash, "parser": _FakeHashWriter.NAME}])
    receiver._buffer.append([{"source": "/b.png", "status": True, "meta_info": {"k": "v"}, "parser": "_test_det_a"}])

    receiver._flush()

    assert collection_db.meta("/b.png") == {"_test_det_a.k": "v"}
    assert collection_db.status("/b.png", "_test_det_a") == "ok"
    assert collection_db.status("/a.png", _FakeHashWriter.NAME) == "dispatched"
    assert "malformed" in caplog.text


@pytest.mark.parametrize(("sent_hash", "expected"), [("p1", "p2"), ("p2", "f" * 64)])
def test_hash_is_written_only_over_the_hash_the_batch_was_sent_with(collection_db, sent_hash, expected):
    from types import SimpleNamespace

    collection_db.add_source("/a.png", "p1")
    collection_db.dispatch("/a.png", _FakeHashWriter.NAME)
    collection_db.add_source("/a.png", "p2")
    collection_db.writer.upsert_results([], [], [("/a.png", "_test_det_a.t", "x", None)], [], cleanup=False)
    sent = SentBatch(sent_at=0.0, deadline=0.0, ticket=None, file_hashes={"/a.png": sent_hash})
    receiver = ParserReceiver(MagicMock(), collection_db.writer, MagicMock(), on_batch_done=lambda *a: sent)

    receiver.handle_result(SimpleNamespace(payload={"parser": _FakeHashWriter.NAME, "batch": "b1", "results": [{"source": "/a.png", "status": True, "update_hash": "f" * 64}]}))
    receiver._flush()

    assert collection_db._query("SELECT file_hash FROM sources WHERE source = '/a.png'") == [(expected,)]
    assert collection_db.tags(expected) == {"_test_det_a.t": "x"}
