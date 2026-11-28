from datetime import UTC, datetime
from types import SimpleNamespace

from wafer.app.indexer.receivers import _batch_utils
from wafer.app.indexer.receivers._batch_utils import (
    ResultBuffer,
    latest_results,
    try_float,
    try_parse_datetime,
)


def test_try_float_numeric():
    assert try_float(None) is None
    assert try_float(42) == 42.0
    assert try_float(3.14) == 3.14
    assert try_float("123.456") == 123.456
    assert try_float("100") == 100.0


def test_try_float_rejects_non_numeric():
    assert try_float("hello") is None
    assert try_float("") is None
    assert try_float("not-a-date") is None
    assert try_parse_datetime("not-a-date") is None


def test_try_float_parses_datetime_formats():
    cases = {
        "2024:01:15 10:30:45": datetime(2024, 1, 15, 10, 30, 45, tzinfo=UTC),
        "2024-01-15 10:30:45": datetime(2024, 1, 15, 10, 30, 45, tzinfo=UTC),
        "2024:06:01": datetime(2024, 6, 1, tzinfo=UTC),
        "2024-06-01": datetime(2024, 6, 1, tzinfo=UTC),
    }
    for text, expected in cases.items():
        assert try_parse_datetime(text) == expected.timestamp()
        assert try_float(text) == expected.timestamp()


def _result(source, parser="p", **extra):
    return {"source": source, "parser": parser, **extra}


def test_latest_results_drops_older_message_for_same_source_and_plugin():
    a_old = _result("a", status=False)
    a_new = _result("a", status=True)
    x = _result("x")
    assert latest_results([[a_old, x], [a_new]], "parser") == [x, a_new]


def test_latest_results_keeps_every_result_within_a_message():
    a1 = _result("a", status=None)
    a2 = _result("a", status=False)
    assert latest_results([[a1, a2]], "parser") == [a1, a2]


def test_latest_results_keeps_same_source_of_another_plugin():
    a_p = _result("a", "p")
    a_q = _result("a", "q")
    assert latest_results([[a_p], [a_q]], "parser") == [a_p, a_q]


def test_latest_results_keeps_results_without_source():
    blank = {"parser": "p"}
    later_blank = {"parser": "p"}
    assert latest_results([[blank], [later_blank]], "parser") == [blank, later_blank]


def test_latest_results_keeps_a_result_with_unhashable_source_for_the_parse_to_reject():
    a_old, unhashable, a_new = _result("a"), _result(["x"]), _result("a")
    assert latest_results([[a_old], [unhashable, a_new]], "parser") == [unhashable, a_new]


def test_result_buffer_append_drain():
    a_old, b, a_new = _result("a", status=False), _result("b"), _result("a", status=True)
    buf = ResultBuffer(lambda results: {"items": results}, "parser")
    assert buf.append([a_old, b]) is True
    assert buf.append([a_new]) is False
    messages, count, tickets = buf.drain()
    assert count == 3
    assert buf.parse(messages)["items"] == [b, a_new]
    assert tickets == []


def test_result_buffer_drops_only_the_malformed_message_and_keeps_it_as_the_latest():
    def parse(results):
        if any(r.get("bad") for r in results):
            raise ValueError("bad")
        return {"items": results}

    a_old, b, a_bad, c = _result("a"), _result("b"), _result("a", bad=True), _result("c")
    t1, t2, t3 = object(), object(), object()
    buf = ResultBuffer(parse, "parser")
    buf.append([a_old, b], t1)
    buf.append([a_bad], t2)
    buf.append([c], t3)

    messages, count, tickets = buf.drain()

    assert buf.parse(messages)["items"] == [b, c]
    assert count == 4
    assert tickets == [t1, t2, t3]


def test_result_buffer_empty_drain():
    buf = ResultBuffer(lambda results: {}, "parser")
    assert buf.drain() == ([], 0, [])


def test_result_buffer_has_pending():
    buf = ResultBuffer(lambda results: {}, "parser")
    assert buf.has_pending() is False
    buf.append([_result("a")])
    buf.drain()
    assert buf.has_pending() is False
    buf.append([_result("a")])
    with buf._lock:
        buf._flush_scheduled = False
    assert buf.has_pending() is True


def test_result_buffer_time_since_first(monkeypatch):
    clock = {"now": 100.0}
    monkeypatch.setattr(_batch_utils, "time", SimpleNamespace(monotonic=lambda: clock["now"]))
    buf = ResultBuffer(lambda results: {}, "parser")
    assert buf.time_since_first() == 0.0
    buf.append([_result("a")])
    clock["now"] = 100.5
    assert buf.time_since_first() == 0.5


def test_result_buffer_drain_returns_tickets_once():
    buf = ResultBuffer(lambda results: {"n": len(results)}, "parser")
    t1, t2 = object(), object()
    buf.append([_result("a")], t1)
    buf.append([_result("b")])
    buf.append([_result("c")], t2)
    messages, count, tickets = buf.drain()
    assert (buf.parse(messages), count, tickets) == ({"n": 3}, 3, [t1, t2])
    assert buf.drain() == ([], 0, [])
