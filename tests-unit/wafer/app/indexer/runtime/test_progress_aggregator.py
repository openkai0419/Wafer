import threading
import time

import pytest

from wafer.app.indexer.runtime import progress_aggregator
from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator


class _StubNode:
    def __init__(self):
        self.sent = []

    def send(self, *a, coalesce=False, **kw):
        self.sent.append(("send_coalesced" if coalesce else "send", a, {"dst": "ALL", **kw}))


def _progress_sent(node):
    return [args[1] for _, args, _ in node.sent if args[0] == "progress"]


def _last_progress(node):
    sent = _progress_sent(node)
    return sent[-1] if sent else None


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


@pytest.fixture
def fast_finish(monkeypatch):
    monkeypatch.setattr(progress_aggregator, "FINISH_DELAY", 0.05)


def _values(p):
    return (p.done, p.total)


def test_closing_every_ticket_finishes_after_the_delay(fast_finish):
    node = _StubNode()
    p = ProgressAggregator("db", node)
    t = p.open("scan", 5)
    t.advance(2)
    assert _last_progress(node) == {"done": 2, "total": 5}
    t.close()
    assert _wait_until(lambda: _last_progress(node) == {"done": 5, "total": 5})
    assert _wait_until(lambda: _values(p) == (0, 0))


def test_a_ticket_opened_while_waiting_continues_the_same_run(fast_finish):
    node = _StubNode()
    p = ProgressAggregator("db", node)
    t1 = p.open("a", 3)
    t1.close()
    timer = p._timer
    p.open("b", 2)
    timer.join(5)
    assert not timer.is_alive()
    assert p._timer is None
    assert _values(p) == (3, 5)
    assert {"done": 5, "total": 5} not in _progress_sent(node)


def test_nothing_is_sent_while_waiting_to_finish(monkeypatch):
    monkeypatch.setattr(progress_aggregator, "FINISH_DELAY", 0.2)
    node = _StubNode()
    p = ProgressAggregator("db", node)
    t = p.open("a", 3)
    t.advance(1)
    before = len(node.sent)
    t.close()
    assert len(node.sent) == before
    assert _wait_until(lambda: _last_progress(node) == {"done": 3, "total": 3})


@pytest.mark.parametrize(("totals", "lines"), [((3, 2), 1), ((0,), 0)])
def test_a_finished_run_logs_one_line_only_when_it_had_work(fast_finish, monkeypatch, totals, lines):
    infos = []
    monkeypatch.setattr(progress_aggregator.AppLogger, "info", lambda msg, *a, **k: infos.append(msg))
    node = _StubNode()
    p = ProgressAggregator("db", node)
    for ticket in [p.open(f"t{i}", total) for i, total in enumerate(totals)]:
        ticket.close()

    assert _wait_until(lambda: p._timer is None and not p._open)
    assert _wait_until(lambda: len(infos) >= lines)
    assert len(infos) == lines
    assert all(f"{sum(totals)} items" in line for line in infos)


def test_advance_never_passes_the_ticket_total():
    p = ProgressAggregator("db", _StubNode())
    t = p.open("x", 2)
    t.advance(5)
    assert p.done == 2


def test_close_twice_counts_once(fast_finish):
    p = ProgressAggregator("db", _StubNode())
    keep = p.open("keep", 10)
    t = p.open("x", 4)
    t.close()
    t.close()
    t.advance(3)
    t.add(5)
    assert _values(p) == (4, 14)
    keep.close()


def test_with_statement_closes_the_ticket(fast_finish):
    p = ProgressAggregator("db", _StubNode())
    with p.open("x", 3) as t:
        assert not t.closed
    assert t.closed


def test_split_moves_unfinished_work_without_changing_the_totals():
    p = ProgressAggregator("db", _StubNode())
    parent = p.open("apply", 10)
    child = parent.split(4)
    assert _values(p) == (0, 10)
    parent.close()
    assert p.done == 6
    child.close()
    assert p.done == 10


def test_split_beyond_the_remainder_adds_the_shortfall():
    p = ProgressAggregator("db", _StubNode())
    parent = p.open("q", 3)
    parent.split(5)
    assert p.total == 5


def test_split_of_a_closed_parent_opens_a_new_ticket():
    p = ProgressAggregator("db", _StubNode())
    keep = p.open("keep", 1)
    parent = p.open("q", 2)
    parent.close()
    child = parent.split(3, name="again")
    assert child.name == "again"
    assert p.total == 6
    child.close()
    assert p.done == 5
    keep.close()


def test_pending_counts_only_tracked_status_names():
    p = ProgressAggregator("db", _StubNode())
    p.track_pending(["exif"])
    p.add_pending({"exif": 4, "disabled": 9})
    assert p.total == 4


def test_take_pending_splits_from_the_queue_and_close_pending_finishes_the_rest():
    p = ProgressAggregator("db", _StubNode())
    p.track_pending(["exif"])
    p.add_pending({"exif": 5})
    b = p.take_pending("exif", 2)
    assert b.name == "batch:exif"
    assert p.total == 5
    p.close_pending("exif", p.pending_generation("exif"))
    assert p.done == 3
    b.close()
    assert p.done == 5


def test_close_pending_keeps_what_was_queued_after_the_empty_read():
    p = ProgressAggregator("db", _StubNode())
    p.track_pending(["exif"])
    p.add_pending({"exif": 2})
    read_at = p.pending_generation("exif")
    p.add_pending({"exif": 600})

    p.close_pending("exif", read_at)
    assert (p.done, p.total) == (0, 602)
    assert [t.name for t in p._open] == ["pending:exif"]

    p.close_pending("exif", p.pending_generation("exif"))
    assert (p.done, p.total) == (602, 602)


def test_take_pending_without_a_queue_opens_the_batch():
    p = ProgressAggregator("db", _StubNode())
    b = p.take_pending("exif", 3)
    assert b.name == "batch:exif"
    assert p.total == 3


def test_report_sends_the_current_values_and_zero_when_idle():
    node = _StubNode()
    p = ProgressAggregator("db", node)
    p.report()
    assert _last_progress(node) == {"done": 0, "total": 0}
    t = p.open("x", 4)
    t.advance(1)
    p.report()
    assert _last_progress(node) == {"done": 1, "total": 4}
    method, args, kwargs = node.sent[-1]
    assert method == "send_coalesced"
    assert (kwargs["dst"], kwargs["db"]) == ("ALL", "db")


def test_no_finished_value_is_sent_while_tickets_are_open():
    node = _StubNode()
    p = ProgressAggregator("db", node)
    a = p.open("a", 1)
    b = p.open("b")
    a.advance(1)
    a.close()
    p.report()
    assert _progress_sent(node) == [{"done": 0, "total": 1}]
    b.add(5)
    assert _last_progress(node) == {"done": 1, "total": 6}
    assert all(m["done"] < m["total"] for m in _progress_sent(node))


def test_stall_warning_waits_for_open_batch_deadlines(monkeypatch):
    warnings = []
    monkeypatch.setattr(progress_aggregator.AppLogger, "warning", lambda msg, *a, **k: warnings.append(msg))
    p = ProgressAggregator("db", _StubNode())
    p.open("scan", 5)
    batch = p.open("batch:exif", 3)
    now = time.monotonic() + progress_aggregator.STALL_SECONDS + 1
    batch.deadline = now + 10
    p.warn_if_stalled(now)
    assert warnings == []
    batch.deadline = now - 1
    p.warn_if_stalled(now)
    p.warn_if_stalled(now)
    assert len(warnings) == 1
    assert "scan" in warnings[0] and "batch:exif" in warnings[0]


def test_stall_warning_repeats_only_after_the_values_change(monkeypatch):
    warnings = []
    monkeypatch.setattr(progress_aggregator.AppLogger, "warning", lambda msg, *a, **k: warnings.append(msg))
    p = ProgressAggregator("db", _StubNode())
    t = p.open("scan", 5)
    now = time.monotonic() + progress_aggregator.STALL_SECONDS + 1
    p.warn_if_stalled(now)
    t.advance(1)
    p.warn_if_stalled(time.monotonic() + 1)
    assert len(warnings) == 1
    p.warn_if_stalled(time.monotonic() + progress_aggregator.STALL_SECONDS + 1)
    assert len(warnings) == 2


def test_thread_safety():
    p = ProgressAggregator("db", _StubNode())
    n = 1000
    barrier = threading.Barrier(2)
    t = p.open("x", n * 2 + 1)

    def adder():
        barrier.wait()
        for _ in range(n):
            t.advance(1)

    t1 = threading.Thread(target=adder)
    t2 = threading.Thread(target=adder)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert _values(p) == (n * 2, n * 2 + 1)


def test_send_event_uses_coalesced():
    node = _StubNode()
    p = ProgressAggregator("testdb", node)
    p.send_event("meta.updated")
    assert len(node.sent) == 1
    method, args, kwargs = node.sent[0]
    assert method == "send_coalesced"
    assert args == ("meta.updated", "")
    assert kwargs["dst"] == "ALL"
    assert kwargs["db"] == "testdb"


def test_progress_reaches_every_role():
    node = _StubNode()
    ProgressAggregator("testdb", node).open("x", 5)
    assert [(args[0], kwargs["dst"]) for _, args, kwargs in node.sent] == [("progress", "ALL")]


def test_send_files_changed_sends_paths_without_coalescing():
    node = _StubNode()
    p = ProgressAggregator("testdb", node)

    p.send_files_changed(modified=["C:/a.png"], removed=("C:/b.png",))
    p.send_files_changed()

    payload = {"modified": ["C:/a.png"], "removed": ["C:/b.png"], "created": []}
    assert node.sent == [
        ("send", ("files.changed", payload), {"dst": "viewer", "db": "testdb"}),
        ("send", ("files.changed", payload), {"dst": "tray", "db": "testdb"}),
    ]


def test_new_files_are_sent_as_created():
    node = _StubNode()
    ProgressAggregator("testdb", node).send_files_changed(created=["C:/new.png"])

    assert [args for _, args, _ in node.sent] == [("files.changed", {"modified": [], "removed": [], "created": ["C:/new.png"]})] * 2


def test_changed_folders_are_sent_to_every_role_without_coalescing():
    node = _StubNode()
    p = ProgressAggregator("testdb", node)

    p.send_folders_changed(["C:/a", "C:/b"])
    p.send_folders_changed([])

    assert node.sent == [("send", ("folderchanged", {"paths": ["C:/a", "C:/b"]}), {"dst": "ALL", "db": "testdb"})]
