import sqlite3
from unittest.mock import MagicMock

import pytest

from wafer.app.indexer.receivers import collector_receiver
from wafer.app.indexer.dispatch.plugin_dispatcher import SentBatch
from wafer.app.indexer.runtime import progress_aggregator
from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
from wafer.app.indexer.receivers.collector_receiver import (
    CollectorReceiver,
    _parse_batch,
)
from wafer.app.indexer.receivers._batch_utils import ROWS_PER_WRITE
from wafer.core.common.virtual_paths import build_virtual_path
from wafer.plugin.collector.base import CollectorResult
from wafer.plugin.parser.base import BaseParser, ParserResult
from wafer.plugin.parser.handler import parser_resolver


class _StubMsg:
    def __init__(self, payload):
        self.payload = payload


@pytest.fixture
def no_flush_delay(monkeypatch):
    monkeypatch.setattr(collector_receiver, "FLUSH_DELAY", 0)


def _make_receiver():
    scheduler = MagicMock()
    writer = MagicMock()
    writer.upsert_results.return_value = 0
    progress = MagicMock()
    receiver = CollectorReceiver(scheduler, writer, progress)
    return receiver, scheduler, writer, progress


def _flush_one(receiver, scheduler, result):
    receiver.handle_result(_StubMsg({"collector": "zip", "results": [result]}))
    scheduler.submit.call_args[0][0].run()


def test_archive_children_written_are_a_file_update(no_flush_delay):
    receiver, scheduler, _, progress = _make_receiver()
    _flush_one(receiver, scheduler, {"source": "/z.zip", "path": build_virtual_path("/z.zip", "a.png"), "status": True})
    assert [c.args[0] for c in progress.send_event.call_args_list] == ["files.updated", "meta.updated"]


def test_archive_children_removed_are_a_file_update(no_flush_delay):
    receiver, scheduler, writer, progress = _make_receiver()
    writer.upsert_results.return_value = 2
    _flush_one(receiver, scheduler, {"source": "/z.zip", "status": True})
    assert [c.args[0] for c in progress.send_event.call_args_list] == ["files.updated", "meta.updated"]


def test_plain_metadata_is_only_a_metadata_update(no_flush_delay):
    receiver, scheduler, _, progress = _make_receiver()
    _flush_one(receiver, scheduler, {"source": "/a.png", "status": True, "meta_info": {"w": 1}})
    assert [c.args[0] for c in progress.send_event.call_args_list] == ["meta.updated"]


def test_flush_writes_each_source_whole_in_chunks_of_rows(no_flush_delay):
    receiver, scheduler, writer, progress = _make_receiver()
    half = ROWS_PER_WRITE // 2
    results = [{"source": f"/{name}.png", "status": True, "meta_info": {f"k{i}": i for i in range(half)}} for name in "abc"]
    receiver.handle_result(_StubMsg({"collector": "exif", "results": results}))
    scheduler.submit.call_args[0][0].run()

    calls = writer.upsert_results.call_args_list
    assert [sorted({cs[0] for cs in c.args[3]}) for c in calls] == [["/a.png"], ["/b.png"], ["/c.png"]]
    assert [len(c.args[1]) for c in calls] == [half] * 3
    assert all(c.kwargs == {"pending": {}} for c in calls)
    assert [c.args[0] for c in progress.send_event.call_args_list] == ["meta.updated"]


def test_flush_reports_children_removed_by_any_chunk(no_flush_delay):
    receiver, scheduler, writer, progress = _make_receiver()
    writer.upsert_results.side_effect = [0, 1]
    results = [{"source": f"/{name}.zip", "status": True, "meta_info": {f"k{i}": i for i in range(ROWS_PER_WRITE)}} for name in "ab"]
    receiver.handle_result(_StubMsg({"collector": "zip", "results": results}))
    scheduler.submit.call_args[0][0].run()
    assert writer.upsert_results.call_count == 2
    assert [c.args[0] for c in progress.send_event.call_args_list] == ["files.updated", "meta.updated"]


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


def test_handle_result_invalid_payload():
    receiver, scheduler, _, _ = _make_receiver()
    msg = _StubMsg("not_a_dict")
    assert receiver.handle_result(msg) is True
    assert not scheduler.submit.called


def test_handle_result_submits_flush_task(no_flush_delay):
    receiver, scheduler, _, _ = _make_receiver()
    results = [{"source": f"p{i}", "status": True} for i in range(5)]
    msg = _StubMsg({"collector": "exif", "results": results})
    receiver.handle_result(msg)
    assert scheduler.submit.called
    task = scheduler.submit.call_args[0][0]
    assert task.name == "flush_collection_results"


def test_handle_result_empty_results():
    receiver, scheduler, _, _ = _make_receiver()
    msg = _StubMsg({"collector": "exif", "results": []})
    receiver.handle_result(msg)
    assert not scheduler.submit.called


def test_each_result_message_ends_one_batch_of_its_collector():
    done = MagicMock()
    receiver = CollectorReceiver(MagicMock(), MagicMock(), MagicMock(), on_batch_done=done)
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [], "paused": ["/a.png"], "batch": "b1"}))
    done.assert_called_once_with("exif", "b1", ["/a.png"])


def test_handle_result_sets_collector_on_results(no_flush_delay):
    receiver, scheduler, writer, _ = _make_receiver()
    results = [{"source": "a", "status": True}]
    msg = _StubMsg({"collector": "test_coll", "results": results})
    receiver.handle_result(msg)
    task = scheduler.submit.call_args[0][0]
    task.run()
    call_args = writer.upsert_results.call_args
    collector_status = call_args[0][3]
    assert any(c[1] == "test_coll" for c in collector_status)


def test_coalescing_multiple_batches(no_flush_delay):
    receiver, scheduler, writer, progress = _make_receiver()
    for i in range(5):
        msg = _StubMsg(
            {
                "collector": "exif",
                "results": [{"source": f"p{i}_{j}", "status": True} for j in range(10)],
            }
        )
        receiver.handle_result(msg)
    assert scheduler.submit.call_count == 1
    task = scheduler.submit.call_args[0][0]
    task.run()
    assert writer.upsert_results.called
    cs_args = writer.upsert_results.call_args[0][3]
    assert len(cs_args) == 50
    progress.send_event.assert_called_once_with("meta.updated")


def test_flush_reschedules_on_pending(no_flush_delay):
    receiver, scheduler, writer, progress = _make_receiver()
    msg = _StubMsg({"collector": "exif", "results": [{"source": "a", "status": True}]})
    receiver.handle_result(msg)
    original_task = scheduler.submit.call_args[0][0]

    def add_during_flush():
        writer.upsert_results.side_effect = None
        msg2 = _StubMsg({"collector": "exif", "results": [{"source": "b", "status": True}]})
        receiver.handle_result(msg2)

    writer.upsert_results.side_effect = lambda *a, **k: add_during_flush()
    original_task.run()
    assert scheduler.submit.call_count == 2
    second_task = scheduler.submit.call_args_list[1][0][0]
    assert second_task.name == "flush_collection_results"


def test_flush_writes_only_the_later_result_for_the_same_source(no_flush_delay):
    receiver, scheduler, writer, _ = _make_receiver()
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [{"source": "a", "status": True, "meta_info": {"k": "old"}}, {"source": "b", "status": True}]}))
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [{"source": "a", "status": False}]}))

    scheduler.submit.call_args[0][0].run()

    _, meta, _, collector_status = writer.upsert_results.call_args[0]
    assert meta == []
    assert sorted(cs[:3] for cs in collector_status) == [("a", "exif", "fail"), ("b", "exif", "ok")]


def test_parse_batch_ok_status():
    results = [
        {
            "source": "src1",
            "path": "src1",
            "name": "test.png",
            "aspect": 1.5,
            "meta_info": {"width": "100"},
            "tags": {"rating": "5"},
            "status": True,
            "collector": "exif",
        }
    ]
    data = _parse_batch(results)
    assert len(data["image_entries"]) == 1
    assert data["image_entries"][0][2] == "test.png"
    assert data["image_entries"][0][3] == 1.5
    assert data["image_entries"][0][4] is None
    meta_keys = [e[1] for e in data["meta_info_entries"]]
    assert "exif.width" in meta_keys
    assert len(data["tag_entries"]) == 1
    assert len(data["collector_status"]) == 1


def test_parse_batch_fail_status():
    results = [{"source": "fail_src", "status": False, "collector": "exif"}]
    data = _parse_batch(results)
    assert data["collector_status"][0][2] == "fail"
    assert data["image_entries"] == []
    assert data["meta_info_entries"] == []
    assert data["tag_entries"] == []


def test_parse_batch_skips_none_meta():
    results = [
        {
            "source": "src",
            "meta_info": {"width": "100", "empty": None},
            "tags": {"good": "yes", "bad": None},
            "status": True,
            "collector": "exif",
        }
    ]
    data = _parse_batch(results)
    meta_keys = [e[1] for e in data["meta_info_entries"]]
    assert "exif.width" in meta_keys
    assert "exif.empty" not in meta_keys
    tag_keys = [e[1] for e in data["tag_entries"]]
    assert "exif.good" in tag_keys
    assert "exif.bad" not in tag_keys


def test_parse_batch_blacklist_filters_meta_and_tags(monkeypatch):
    from wafer.plugin.key_filter import KeyFilter

    monkeypatch.setattr(KeyFilter, "_cache", {"exif": ("blacklist", frozenset({"secret"}))})
    results = [
        {
            "source": "s",
            "meta_info": {"width": "100", "secret": "x"},
            "tags": {"rating": "5", "secret": "y"},
            "status": True,
            "collector": "exif",
        }
    ]
    data = _parse_batch(results)
    meta_keys = [e[1] for e in data["meta_info_entries"]]
    tag_keys = [e[1] for e in data["tag_entries"]]
    assert "exif.width" in meta_keys
    assert "exif.secret" not in meta_keys
    assert "exif.rating" in tag_keys
    assert "exif.secret" not in tag_keys


def test_parse_batch_multi_path():
    child_a = build_virtual_path("zip.zip", "a.png")
    child_b = build_virtual_path("zip.zip", "b.png")
    results = [
        {"source": "zip.zip", "path": child_a, "name": "a.png", "aspect": 0.75, "size": 10, "modified": 1.5, "status": True, "collector": "zip"},
        {"source": "zip.zip", "path": child_b, "name": "b.png", "aspect": 1.5, "size": 20, "modified": 2.5, "status": True, "collector": "zip"},
    ]
    data = _parse_batch(results)
    assert len(data["image_entries"]) == 2
    assert all(entry[4] == "zip" for entry in data["image_entries"])
    meta = {(path, key): value for path, key, value, _ in data["meta_info_entries"]}
    assert (child_a, "zip.size") not in meta
    assert (child_a, "zip.modified") not in meta
    assert (child_b, "zip.size") not in meta


def test_parse_batch_ok_overrides_fail():
    results = [
        {"source": "src", "status": False, "collector": "exif"},
        {"source": "src", "name": "ok.png", "status": True, "collector": "exif"},
    ]
    data = _parse_batch(results)
    assert data["collector_status"][0][2] == "ok"


def test_parse_batch_tags_are_keyed_by_source():
    results = [
        {
            "source": "src",
            "status": True,
            "tags": {"tags": "1girl, blue_hair, smile"},
            "collector": "wd14",
        }
    ]
    data = _parse_batch(results)
    assert data["tag_entries"] == [("src", "wd14.tags", "1girl, blue_hair, smile", None)]


def test_parse_batch_exif_datetime_value_num():
    results = [
        {
            "source": "img.jpg",
            "meta_info": {"DateTimeOriginal": "2024:01:15 10:30:45"},
            "status": True,
            "collector": "exif",
        }
    ]
    data = _parse_batch(results)
    dt_entry = [e for e in data["meta_info_entries"] if e[1] == "exif.DateTimeOriginal"]
    assert len(dt_entry) == 1
    assert dt_entry[0][2] == "2024:01:15 10:30:45"
    assert isinstance(dt_entry[0][3], float)
    assert dt_entry[0][3] > 0


def test_flush_waits_outside_the_scheduler_lane(monkeypatch):
    import time

    monkeypatch.setattr(collector_receiver, "FLUSH_DELAY", 0.3)
    receiver, scheduler, writer, _ = _make_receiver()
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [{"source": "a", "status": True}]}))
    assert not scheduler.submit.called

    deadline = time.monotonic() + 5.0
    while not scheduler.submit.called and time.monotonic() < deadline:
        time.sleep(0.01)
    assert scheduler.submit.called

    receiver.handle_result(_StubMsg({"collector": "exif", "results": [{"source": "b", "status": True}]}))
    started = time.monotonic()
    scheduler.submit.call_args[0][0].run()
    assert time.monotonic() - started < 0.2
    assert writer.upsert_results.called


def _write(collection_db, *results: CollectorResult):
    data = _parse_batch([{**r.to_dict(), "collector": "_test_coll"} for r in results])
    collection_db.writer.upsert_results(data["image_entries"], data["meta_info_entries"], data["tag_entries"], data["collector_status"])


def test_result_to_dict_keeps_status_none():
    assert CollectorResult(source="/a.png", status=None).to_dict() == {"source": "/a.png", "status": None}


@pytest.mark.parametrize(
    ("status", "collection_status", "written"),
    [(True, "ok", True), (False, "fail", False), (None, "dispatched", True)],
)
def test_status_decides_collection_status_and_whether_data_is_written(collection_db, status, collection_status, written):
    collection_db.add_source("/a.png", "h1")
    collection_db.dispatch("/a.png", "_test_coll")

    _write(collection_db, CollectorResult(source="/a.png", status=status, meta_info={"m": "1"}, tags={"t": "2"}))

    assert collection_db.status("/a.png", "_test_coll") == collection_status
    assert collection_db.meta("/a.png") == ({"_test_coll.m": "1"} if written else {})
    assert collection_db.tags("h1") == ({"_test_coll.t": "2"} if written else {})


def test_status_none_writes_another_source_without_touching_its_status(collection_db):
    collection_db.add_source("/a.png", "h1")
    collection_db.add_source("/b.png", "h1")
    collection_db.add_source("/c.png", "h2")
    collection_db.dispatch("/a.png", "_test_coll")
    collection_db.writer.upsert_results([], [], [], [("/b.png", "_test_coll", "fail", 1.0)])

    _write(
        collection_db,
        CollectorResult(source="/a.png", status=True, meta_info={"m": "a"}),
        CollectorResult(source="/b.png", status=None, meta_info={"m": "b"}),
        CollectorResult(source="/c.png", status=None, meta_info={"m": "c"}),
    )

    assert collection_db.status("/a.png", "_test_coll") == "ok"
    assert collection_db.status("/b.png", "_test_coll") == "fail"
    assert collection_db.status("/c.png", "_test_coll") is None
    assert collection_db.meta("/b.png") == {"_test_coll.m": "b"}
    assert collection_db.meta("/c.png") == {"_test_coll.m": "c"}


def test_status_none_on_the_requested_path_is_collected_again(collection_db):
    collection_db.add_source("/a.png", "h1")
    collection_db.dispatch("/a.png", "_test_coll")

    _write(collection_db, CollectorResult(source="/a.png", status=None, meta_info={"m": "1"}))
    collection_db.writer.reset_stale(["_test_coll"])

    assert collection_db.status("/a.png", "_test_coll") == "pending"


def test_status_none_adds_children_without_removing_the_others(collection_db):
    old_child = build_virtual_path("/a.zip", "old.png")
    new_child = build_virtual_path("/a.zip", "new.png")
    collection_db.add_source("/a.zip", "h1")
    _write(collection_db, CollectorResult(source="/a.zip", path=old_child, name="old.png", status=True))

    _write(collection_db, CollectorResult(source="/a.zip", path=new_child, name="new.png", status=None))

    paths = {row[0] for row in collection_db._query("SELECT path FROM files WHERE source = ?", "/a.zip")}
    assert {old_child, new_child} <= paths


@pytest.mark.parametrize("settled", [True, False])
def test_settled_result_decides_status_over_status_none_in_the_same_message(settled):
    unsettled = {"source": "/a.png", "status": None, "collector": "c"}
    result = {"source": "/a.png", "status": settled, "collector": "c"}

    for results in ([unsettled, result], [result, unsettled]):
        assert [cs[2] for cs in _parse_batch(results)["collector_status"]] == ["ok" if settled else "fail"]


def _results(n, source="a.zip"):
    return [{"source": source, "path": f"{source}::{i}", "status": True} for i in range(n)]


def test_ticket_closes_only_after_the_results_are_written(aggregator):
    receiver, ticket = _ticket_receiver_pair(aggregator, CollectorReceiver, MagicMock())
    receiver.handle_result(_StubMsg({"collector": "exif", "results": _results(1)}))
    assert not ticket.closed
    receiver._flush()
    assert ticket.closed


def test_reply_without_results_closes_at_once(aggregator):
    receiver, ticket = _ticket_receiver_pair(aggregator, CollectorReceiver, MagicMock())
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [], "paused": ["a"]}))
    assert ticket.closed


def test_reply_with_missing_ticket_is_harmless():
    receiver = CollectorReceiver(MagicMock(), MagicMock(), MagicMock(), on_batch_done=lambda *a: None)
    receiver.handle_result(_StubMsg({"collector": "exif", "results": []}))


def test_many_results_from_one_path_count_once(aggregator):
    receiver, ticket = _ticket_receiver_pair(aggregator, CollectorReceiver, MagicMock())
    receiver.handle_result(_StubMsg({"collector": "exif", "results": _results(5)}))
    receiver._flush()
    assert (aggregator.done, aggregator.total) == (1, 1)


def test_ticket_closes_when_the_write_raises(aggregator):
    writer = MagicMock()
    writer.upsert_results.side_effect = RuntimeError("boom")
    receiver, ticket = _ticket_receiver_pair(aggregator, CollectorReceiver, writer)
    receiver.handle_result(_StubMsg({"collector": "exif", "results": _results(1)}))
    with pytest.raises(RuntimeError):
        receiver._flush()
    assert ticket.closed


def test_ticket_closes_when_reading_the_buffer_raises(aggregator, monkeypatch):
    monkeypatch.setattr("wafer.app.indexer.receivers._batch_utils.latest_results", MagicMock(side_effect=RuntimeError("boom")))
    receiver, ticket = _ticket_receiver_pair(aggregator, CollectorReceiver, MagicMock())
    receiver.handle_result(_StubMsg({"collector": "exif", "results": _results(1)}))
    with pytest.raises(RuntimeError):
        receiver._flush()
    assert ticket.closed


def test_malformed_result_closes_the_ticket_and_raises(aggregator):
    receiver, ticket = _ticket_receiver_pair(aggregator, CollectorReceiver, MagicMock())

    with pytest.raises(Exception):
        receiver.handle_result(_StubMsg({"collector": "exif", "results": ["not a dict"]}))

    assert ticket.closed


@pytest.mark.parametrize("malformed", [{"source": "b", "status": True, "meta_info": None}, {"source": ["x"], "status": True}])
def test_malformed_message_is_dropped_at_flush_and_the_others_are_written(aggregator, caplog, malformed):
    good_ticket, bad_ticket = aggregator.open("batch", 1), aggregator.open("batch", 1)
    tickets = iter([good_ticket, bad_ticket])
    writer = MagicMock()
    receiver = CollectorReceiver(MagicMock(), writer, aggregator, on_batch_done=lambda *a: SentBatch(0.0, 0.0, next(tickets)))
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [{"source": "a", "status": True}]}))
    receiver.handle_result(_StubMsg({"collector": "exif", "results": [malformed]}))

    receiver._flush()

    _, _, _, collector_status = writer.upsert_results.call_args[0]
    assert [cs[:3] for cs in collector_status] == [("a", "exif", "ok")]
    assert good_ticket.closed and bad_ticket.closed
    assert "malformed" in caplog.text


class _CommentParser(BaseParser):
    NAME = "_test_comment_parser"
    TRIGGER_KEYS = ("exif.Comment",)

    def process(self, path, file_info, metadata):
        return ParserResult(source=path, status=True)


@pytest.fixture
def comment_parser():
    parser_resolver.registry.register(_CommentParser)
    yield _CommentParser.NAME
    parser_resolver.registry._plugins.pop(_CommentParser.NAME, None)
    parser_resolver.registry._instances.pop(_CommentParser.NAME, None)


def _result_filling_a_chunk(source):
    return {"source": source, "collector": "exif", "status": True, "meta_info": {"Comment": "c", **{f"k{i}": i for i in range(ROWS_PER_WRITE - 2)}}}


def _fail_the_second_write(monkeypatch, writer):
    upsert_results = writer.upsert_results
    writes = []

    def write(*args, **kwargs):
        writes.append(args)
        if len(writes) == 2:
            raise sqlite3.OperationalError("disk I/O error")
        return upsert_results(*args, **kwargs)

    monkeypatch.setattr(writer, "upsert_results", write)


def test_a_failed_chunk_keeps_the_parser_triggers_and_notices_of_the_chunks_written_before_it(collection_db, comment_parser, monkeypatch):
    for source in ("/a.png", "/b.png"):
        collection_db.add_source(source, f"h{source}")
        collection_db.dispatch(source, "exif")
    _fail_the_second_write(monkeypatch, collection_db.writer)
    progress, request_dispatch = MagicMock(), MagicMock()
    receiver = CollectorReceiver(MagicMock(), collection_db.writer, progress)
    receiver.set_parser_dispatch(request_dispatch)
    receiver._buffer.append([_result_filling_a_chunk("/a.png"), _result_filling_a_chunk("/b.png")])

    with pytest.raises(sqlite3.OperationalError):
        receiver._flush()

    assert [collection_db.status("/a.png", name) for name in ("exif", comment_parser)] == ["ok", "pending"]
    assert [collection_db.status("/b.png", name) for name in ("exif", comment_parser)] == ["dispatched", None]
    progress.send_event.assert_called_once_with("meta.updated")
    request_dispatch.assert_called_once_with()
