import threading

from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator


class _StubNode:
    def __init__(self):
        self.sent = []

    def send(self, *a, **kw):
        self.sent.append(("send", a, kw))

    def send_coalesced(self, *a, **kw):
        self.sent.append(("send_coalesced", a, kw))


def test_auto_reset_on_completion():
    p = ProgressAggregator("db", _StubNode())
    p.increment(0, 5)
    p.increment(5, 0)
    assert p.current == 0
    assert p.maximum == 0


def test_results_without_a_total_do_not_count_toward_the_next_work():
    p = ProgressAggregator("db", _StubNode())
    p.increment(3, 0)
    p.increment(0, 5)
    assert (p.current, p.maximum) == (0, 5)


def test_explicit_reset():
    p = ProgressAggregator("db", _StubNode())
    p.increment(0, 10)
    p.increment(7, 0)
    p.reset()
    assert p.current == 0
    assert p.maximum == 0


def _last_sent(node):
    return {args[0]: args[1] for _, args, _ in node.sent}


def test_reset_of_unfinished_work_reports_it_finished_so_viewers_stop_the_bar():
    node = _StubNode()
    p = ProgressAggregator("db", node)
    p.increment(0, 10)
    p.increment(3, 0)
    node.sent.clear()

    p.reset()

    assert _last_sent(node) == {"maximum": 10, "progress": 10}


def test_completion_reports_the_maximum_as_progress():
    node = _StubNode()
    p = ProgressAggregator("db", node)
    p.increment(0, 5)
    node.sent.clear()

    p.increment(7, 0)

    assert _last_sent(node) == {"maximum": 5, "progress": 5}


def test_no_send_when_unchanged():
    node = _StubNode()
    p = ProgressAggregator("db", node)
    p.increment(0, 0)
    assert len(node.sent) == 0


def test_send_on_change():
    node = _StubNode()
    p = ProgressAggregator("db", node)
    p.increment(0, 5)
    assert len(node.sent) == 2


def test_thread_safety():
    p = ProgressAggregator("db", _StubNode())
    n = 1000
    barrier = threading.Barrier(2)
    p.increment(0, n * 2 + 1)

    def adder():
        barrier.wait()
        for _ in range(n):
            p.increment(1, 0)

    t1 = threading.Thread(target=adder)
    t2 = threading.Thread(target=adder)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert p.current == n * 2
    assert p.maximum == n * 2 + 1


def test_accumulation_across_phases():
    p = ProgressAggregator("db", _StubNode())
    p.increment(0, 10)
    p.increment(5, 5)
    assert p.current == 5
    assert p.maximum == 15
    p.increment(10, 0)
    assert p.current == 0
    assert p.maximum == 0


def test_send_event_uses_coalesced():
    node = _StubNode()
    p = ProgressAggregator("testdb", node)
    p.send_event("update")
    assert len(node.sent) == 1
    method, args, kwargs = node.sent[0]
    assert method == "send_coalesced"
    assert args == ("update", "")
    assert kwargs["dst"] == "ALL"
    assert kwargs["db"] == "testdb"


def test_progress_reaches_every_role():
    node = _StubNode()
    ProgressAggregator("testdb", node).increment(0, 5)
    assert [(args[0], kwargs["dst"]) for _, args, kwargs in node.sent] == [("maximum", "ALL"), ("progress", "ALL")]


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
