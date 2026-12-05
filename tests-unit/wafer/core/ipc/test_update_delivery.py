import threading
import time

import pytest

from wafer.core.ipc import node as node_module
from wafer.core.ipc.broker import Broker
from wafer.core.ipc.node import COALESCE_INTERVAL, Node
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


def test_coalesced_sends_go_out_at_most_once_per_interval_and_the_first_at_once(pair):
    sender, received = pair
    started = time.monotonic()
    sender.send("progress", "first", dst="viewer", coalesce=True)
    assert wait_until(lambda: received["progress"] == ["first"], timeout=COALESCE_INTERVAL * 0.9)

    while time.monotonic() - started < COALESCE_INTERVAL * 5:
        sender.send("progress", "later", dst="viewer", coalesce=True)
        time.sleep(0.001)

    assert wait_until(lambda: received["progress"][-1] == "later", timeout=COALESCE_INTERVAL * 3)
    assert len(received["progress"]) <= 1 + 5 + 2


def test_plain_sends_all_arrive_in_order(pair, flush_ipc):
    sender, received = pair
    for i in range(100):
        sender.send("update", i, dst="viewer")
    flush_ipc(sender)
    assert wait_until(lambda: len(received["update"]) == 100)
    assert received["update"] == list(range(100))


def test_a_full_send_queue_warns_once_per_interval(monkeypatch):
    warnings = []
    monkeypatch.setattr(node_module.AppLogger, "warning", lambda text, exc=None: warnings.append(text))
    node = Node("indexer")

    for i in range(NODE_QUEUE_MAX + 5):
        node.send("update", i, lazy=True)

    assert len(warnings) == 1
    assert "dropped 1 unsent message(s)" in warnings[0]
    node._waker.close()
