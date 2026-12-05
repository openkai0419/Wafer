import math
import threading
import time

import pytest
import zmq

from wafer.core.ipc import broker as broker_module
from wafer.core.ipc.broker import PRUNED_PEER_REVIVE_WINDOW, Broker
from wafer.core.ipc.message import Message
from wafer.core.ipc.transport import APP_ID, BROKER_LOST_TIMEOUT
from wafer.core.store.workspace import WindowSlot, WorkspaceStore


def wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class Peer:
    def __init__(self, broker: Broker, node_id: str):
        self.broker = broker
        self.node_id = node_id
        self.ident = node_id.encode()
        self.sock = zmq.Context.instance().socket(zmq.DEALER)
        self.sock.setsockopt(zmq.IDENTITY, self.ident)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.connect(f"tcp://127.0.0.1:{broker.port}")
        self.inbox: list[Message] = []

    def send(self, topic, payload=None, *, dst="broker", rid=None):
        self.sock.send_multipart(list(Message.build(topic, payload, src=self.node_id, dst=dst, rid=rid).to_frames()))

    def register(self, role, *, db="", session_id=""):
        payload = {"role": role, "db": db, "session_id": session_id, "app": APP_ID, "profile": self.broker.profile or ""}
        self.send("mgmt.register", payload)
        return self.receive("mgmt.registered").payload

    def receive(self, topic, timeout=3.0) -> Message:
        deadline = time.monotonic() + timeout
        while True:
            for i, msg in enumerate(self.inbox):
                if msg.topic == topic:
                    return self.inbox.pop(i)
            remaining = deadline - time.monotonic()
            assert remaining > 0, f"{self.node_id} never received {topic}; got {[m.topic for m in self.inbox]}"
            if self.sock.poll(int(remaining * 1000)):
                self.inbox.append(Message.from_frames([bytes(f) for f in self.sock.recv_multipart()]))

    def flush(self) -> list[str]:
        self.send("mgmt.get_count", rid=f"flush-{time.monotonic_ns()}")
        self.receive("mgmt.count_reply")
        topics = [m.topic for m in self.inbox]
        self.inbox.clear()
        return topics

    def close(self):
        self.sock.close(linger=0)


@pytest.fixture
def broker(tmp_path):
    store_path = str(tmp_path / "workspace.json")
    WorkspaceStore(path=store_path).save_slot(WindowSlot(slot_id="s-a"))
    instance = Broker()
    instance._restore_debounce_sec = 0.05
    instance.set_workspace_store_factory(lambda: WorkspaceStore(path=store_path))
    instance.store = lambda: WorkspaceStore(path=store_path)
    instance.start()
    peers = []

    def connect(node_id):
        peer = Peer(instance, node_id)
        peers.append(peer)
        return peer

    instance.connect = connect
    yield instance
    for peer in peers:
        peer.close()
    instance.stop()


def prune(broker: Broker, peer: Peer, *, pruned_ago=0.0):
    with broker._lock:
        broker._peers[peer.ident].last_seen = -1e9
        broker._prune_stale_peers(time.monotonic() - pruned_ago)
    assert peer.ident not in broker._peers


def settle_workspace(broker: Broker):
    broker._record_workspace(math.inf)


def test_window_is_the_node_broker_lost_timeout():
    assert PRUNED_PEER_REVIVE_WINDOW == BROKER_LOST_TIMEOUT


def test_message_from_pruned_peer_revives_it(broker):
    client = broker.connect("viewer-1")
    worker = broker.connect("collector-wd14")
    client.register("viewer", session_id="s-a")
    worker.register("collector", db="photos", session_id="w-1")
    client.send("service.request", {"action": "preview"}, dst="collector-wd14", rid="r1")
    request = worker.receive("service.request")

    prune(broker, worker)
    assert "collector" not in broker.peer_counts()
    worker.sock.send_multipart(list(request.reply({"tags": ["cat"]}).to_frames()))

    assert client.receive("service.request").payload == {"tags": ["cat"]}
    assert "mgmt.not_registered" not in worker.flush()
    peer = broker._peers[worker.ident]
    assert (peer.role, peer.db_set, peer.node_id, peer.session_id) == ("collector", {"photos"}, "collector-wd14", "w-1")
    assert broker.peer_counts()["collector"] == 1

    client.send("plugin.notify", {"n": 1}, dst="collector-wd14")
    assert worker.receive("plugin.notify").payload == {"n": 1}


def test_heartbeat_from_pruned_peer_revives_it(broker):
    worker = broker.connect("collector-wd14")
    worker.register("collector", db="photos")
    prune(broker, worker)

    worker.send("mgmt.heartbeat")

    worker.receive("mgmt.pong")
    assert "mgmt.not_registered" not in worker.flush()
    assert broker.peer_counts()["collector"] == 1
    assert broker._peers[worker.ident].db_set == {"photos"}


@pytest.mark.parametrize("left", ["unregistered", "unregistered after the prune", "expired"])
def test_unregistered_or_expired_peer_is_not_revived(broker, monkeypatch, left):
    client = broker.connect("viewer-1")
    worker = broker.connect("collector-wd14")
    client.register("viewer")
    worker.register("collector")
    if left == "unregistered":
        worker.send("mgmt.unregister")
        assert wait_until(lambda: worker.ident not in broker._peers)
    elif left == "unregistered after the prune":
        prune(broker, worker)
        worker.send("mgmt.unregister")
    else:
        monkeypatch.setattr(broker_module, "PRUNED_PEER_REVIVE_WINDOW", 0.5)
        prune(broker, worker, pruned_ago=1.0)

    worker.send("work.done", {"n": 1}, dst="viewer-1")
    worker.receive("mgmt.not_registered")
    worker.send("mgmt.heartbeat")
    worker.receive("mgmt.not_registered")

    assert "work.done" not in client.flush()
    assert worker.ident not in broker._peers
    assert "collector" not in broker.peer_counts()


def test_expired_pruned_peer_is_forgotten_by_the_reaper(broker, monkeypatch):
    worker = broker.connect("viewer-2")
    worker.register("viewer")
    monkeypatch.setattr(broker_module, "PRUNED_PEER_REVIVE_WINDOW", 0.5)
    prune(broker, worker, pruned_ago=1.0)

    with broker._lock:
        broker._prune_stale_peers(time.monotonic())

    assert worker.ident not in broker._pruned


def test_revived_viewer_is_recorded_as_open_again(broker):
    store = broker.store()
    first = broker.connect("viewer-1")
    second = broker.connect("viewer-2")
    first.register("viewer", session_id="s-a")
    second.register("viewer", session_id="s-b")
    assert wait_until(lambda: {"s-a", "s-b"} <= set(store.get_active_slot_ids()))

    prune(broker, first)
    settle_workspace(broker)
    assert "s-a" not in store.get_active_slot_ids()

    first.send("mgmt.heartbeat")
    first.receive("mgmt.pong")

    assert broker.active_viewer_slot_ids().count("s-a") == 1
    assert wait_until(lambda: "s-a" in store.get_active_slot_ids() and "s-a" in store.get_restore_slot_ids())

    first.register("viewer", session_id="s-a")
    assert broker.peer_counts()["viewer"] == 2
    assert broker.active_viewer_slot_ids().count("s-a") == 1


def test_pruned_viewer_registering_again_leaves_the_pruned_list(broker):
    first = broker.connect("viewer-1")
    first.register("viewer", session_id="s-a")
    prune(broker, first)

    first.register("viewer", session_id="s-a")

    assert first.ident not in broker._pruned
    assert broker.peer_counts()["viewer"] == 1


def test_workspace_writes_never_hold_up_routing(broker, monkeypatch):
    store = broker.store()
    writing = threading.Event()
    release = threading.Event()
    real_set = WorkspaceStore.set_active_slot_ids

    def slow_set(self, ids):
        writing.set()
        release.wait(5.0)
        real_set(self, ids)

    monkeypatch.setattr(WorkspaceStore, "set_active_slot_ids", slow_set)
    sender = broker.connect("indexer-1")
    sender.register("indexer")
    viewer = broker.connect("viewer-1")
    viewer.register("viewer", session_id="s-a")
    assert writing.wait(3.0)

    sender.send("files.updated", {"n": 1}, dst="viewer")
    try:
        assert viewer.receive("files.updated", timeout=1.0).payload == {"n": 1}
    finally:
        release.set()
    assert wait_until(lambda: "s-a" in store.get_active_slot_ids())
