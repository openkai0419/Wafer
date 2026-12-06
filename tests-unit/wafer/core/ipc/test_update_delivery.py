import re
import threading
import time
from unittest.mock import patch

import pytest

from wafer.core.ipc import node as node_module
from wafer.core.ipc.broker import Broker
from wafer.core.ipc.message import Message
from wafer.core.ipc.node import Node
from wafer.core.ipc.transport import NODE_QUEUE_MAX


def wait_until(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


@pytest.fixture
def pair():
    broker = Broker()
    broker.start()
    sender = Node("indexer", db="photos")
    sender.start(broker.port)
    receiver = Node("viewer")
    received = {"progress": [], "update": []}
    for topic, got in received.items():
        receiver.subscribe(topic, lambda m, got=got: got.append(m.payload) or True)
    receiver.start(broker.port)
    assert sender.wait_registered(timeout=3.0) and receiver.wait_registered(timeout=3.0)
    yield sender, received
    receiver.stop()
    sender.stop()
    broker.stop()


@pytest.fixture
def busy_python_thread():
    stop = threading.Event()

    def spin():
        n = 0
        while not stop.is_set():
            n += 1

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join()


@pytest.mark.usefixtures("busy_python_thread")
def test_a_coalesced_flood_neither_evicts_plain_messages_nor_loses_the_last_value(pair, monkeypatch):
    warnings = []
    monkeypatch.setattr(node_module.AppLogger, "warning", lambda text, exc=None: warnings.append(text))
    sender, received = pair
    floods = NODE_QUEUE_MAX * 50

    for i in range(floods):
        sender.send("progress", i, dst="viewer", coalesce=True)
        if i % (floods // 10) == 0:
            sender.send("update", i, dst="viewer")

    assert wait_until(lambda: len(received["update"]) == 10 and received["progress"][-1:] == [floods - 1])
    assert received["update"] == list(range(0, floods, floods // 10))
    assert warnings == []


def test_coalesced_sends_go_out_at_once_while_the_broker_keeps_up(pair):
    sender, received = pair
    started = time.monotonic()
    for i in range(10):
        sender.send("progress", i, dst="viewer", coalesce=True)
        assert wait_until(lambda i=i: received["progress"][-1:] == [i], timeout=3.0)

    assert received["progress"] == list(range(10))
    assert time.monotonic() - started < 1.0


def test_an_unsent_coalesced_message_is_replaced_by_the_newer_one_per_topic_destination_and_db(unstarted_node):
    for i in range(3):
        unstarted_node.send("progress", i, dst="viewer", db="photos", coalesce=True)
    unstarted_node.send("progress", "other db", dst="viewer", db="music", coalesce=True)
    unstarted_node.send("files.updated", "other topic", dst="viewer", db="photos", coalesce=True)

    payloads = [Message.from_frames(frames).payload for frames in unstarted_node._take_coalesced()]
    assert payloads == [2, "other db", "other topic"]
    assert unstarted_node._take_coalesced() == []


def test_plain_sends_all_arrive_in_order(pair, flush_ipc):
    sender, received = pair
    for i in range(100):
        sender.send("update", i, dst="viewer")
    flush_ipc(sender)
    assert wait_until(lambda: len(received["update"]) == 100)
    assert received["update"] == list(range(100))


def test_a_log_flood_never_evicts_plain_messages(pair, monkeypatch):
    warnings = []
    monkeypatch.setattr(node_module.AppLogger, "warning", lambda text, exc=None: warnings.append(text))
    sender, received = pair
    floods = NODE_QUEUE_MAX * 50

    for i in range(floods):
        sender.send("progress", i, dst="viewer", lazy=True)
        if i % (floods // 10) == 0:
            sender.send("update", i, dst="viewer")

    assert wait_until(lambda: len(received["update"]) == 10)
    assert received["update"] == list(range(0, floods, floods // 10))
    assert all("message(s)" not in text for text in warnings)


def test_log_lines_still_go_out_while_nothing_else_is_sent(pair):
    sender, received = pair
    for i in range(3):
        sender.send("progress", i, dst="viewer", lazy=True)
    assert wait_until(lambda: received["progress"] == [0, 1, 2], timeout=3 * node_module.HEARTBEAT_INTERVAL)


@pytest.fixture
def warnings(monkeypatch):
    logged = []
    monkeypatch.setattr(node_module.AppLogger, "warning", lambda text, exc=None: logged.append(text))
    return logged


@pytest.fixture
def unstarted_node():
    node = Node("indexer")
    yield node
    node.stop()


def test_a_full_log_queue_drops_only_log_lines(unstarted_node):
    for i in range(NODE_QUEUE_MAX):
        unstarted_node.send("update", i)
    for i in range(NODE_QUEUE_MAX * 3):
        unstarted_node.send("dev.log", i, lazy=True)

    assert unstarted_node._out_q.qsize() == NODE_QUEUE_MAX
    assert Message.from_frames(unstarted_node._out_q.queue[0]).payload == 0


def test_a_full_send_queue_warns_once_per_interval(unstarted_node, warnings):
    for i in range(NODE_QUEUE_MAX + 5):
        unstarted_node.send("dev.log", i, lazy=True)

    assert warnings == [f"IPC: {unstarted_node.node_id} dropped 1 log line(s) while it was not connected to the Tray (Broker), which may be restarting"]


def test_drops_while_registered_blame_the_broker_and_count_messages_and_log_lines_apart(unstarted_node, warnings):
    unstarted_node._registered.set()
    for i in range(NODE_QUEUE_MAX + 3):
        unstarted_node.send("update", i)
    for i in range(NODE_QUEUE_MAX + 2):
        unstarted_node.send("dev.log", i, lazy=True)
    unstarted_node._report_drops(time.monotonic() + node_module.DROP_WARN_INTERVAL)

    assert warnings == [
        f"IPC: {unstarted_node.node_id} dropped 1 message(s) because it sends faster than the Broker takes them",
        f"IPC: {unstarted_node.node_id} dropped 2 message(s) and 2 log line(s) because it sends faster than the Broker takes them",
    ]


def test_drops_of_both_causes_in_one_interval_make_one_warning(unstarted_node, warnings):
    for i in range(NODE_QUEUE_MAX + 2):
        unstarted_node.send("update", i)
    unstarted_node._registered.set()
    unstarted_node.send("update", "late")
    unstarted_node._report_drops(time.monotonic() + node_module.DROP_WARN_INTERVAL)

    assert len(warnings) == 2
    assert warnings[1] == (
        f"IPC: {unstarted_node.node_id} dropped 1 message(s) while it was not connected to the Tray (Broker), which may be restarting; 1 message(s) because it sends faster than the Broker takes them"
    )


def test_drops_counted_from_many_threads_are_all_reported(unstarted_node, warnings):
    threads = [threading.Thread(target=lambda: [unstarted_node._note_drop(lazy=True) for _ in range(5000)]) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    unstarted_node._report_drops(time.monotonic() + node_module.DROP_WARN_INTERVAL)

    assert sum(int(re.search(r"dropped (\d+) log line", text).group(1)) for text in warnings) == 8 * 5000


def test_drops_held_back_by_the_interval_are_reported_once_it_passes_without_another_drop(monkeypatch, warnings):
    monkeypatch.setattr(node_module, "DROP_WARN_INTERVAL", 0.3)
    monkeypatch.setattr(node_module, "HEARTBEAT_INTERVAL", 0.05)
    with patch("wafer.core.ipc.node.port_file_stamp", return_value=None):
        node = Node("collector")
        node.start()
        try:
            for i in range(NODE_QUEUE_MAX + 4):
                node.send("update", i)
            assert len(warnings) == 1
            assert wait_until(lambda: len(warnings) == 2, timeout=3.0)
            assert "dropped 3 message(s)" in warnings[1]
        finally:
            node.stop()
