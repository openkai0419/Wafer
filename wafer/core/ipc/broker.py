from __future__ import annotations
import threading
import time
from queue import Queue
from typing import Any

import zmq

from ..logs import AppLogger, debug_non_recursive
from .transport import (
    APP_ID,
    BROKER_IDLE_POLL_MS,
    BROKER_LOST_TIMEOUT,
    BROKER_QUEUE_MAX,
    CURRENT_PROFILE,
    DEFAULT_PORT,
    EPHEMERAL_PORT_END,
    EPHEMERAL_PORT_MIN,
    HEARTBEAT_TIMEOUT,
    Waker,
    close_socket,
    drain_queue,
    is_own_peer,
    port_file_for,
    remove_broker_port,
    resolve_profile,
    try_put,
    write_broker_port,
)
from .message import Message

DROP_WARN_INTERVAL = 10.0
PRUNED_PEER_REVIVE_WINDOW = BROKER_LOST_TIMEOUT
HOUSEKEEPING_INTERVAL = 1.0


class _PeerInfo:
    __slots__ = ("db_set", "last_seen", "node_id", "role", "session_id")

    def __init__(self, role: str, db_set: set[str], node_id: str, session_id: str = ""):
        self.role = role
        self.db_set = db_set
        self.node_id = node_id
        self.session_id = session_id
        self.last_seen = time.monotonic()


class Broker:
    """Routes messages between Nodes on its IO thread; a housekeeping thread prunes silent peers and records open windows."""

    def __init__(self, port: int | None = None, *, profile: str | None | object = CURRENT_PROFILE):
        self.profile = resolve_profile(profile)
        self._port_file = port_file_for(self.profile)
        self._ctx = zmq.Context.instance()
        self._router = self._ctx.socket(zmq.ROUTER)
        self._router.setsockopt(zmq.ROUTER_MANDATORY, 1)

        self.port = self._bind(port)

        self._stop = threading.Event()
        self._inject_q: Queue = Queue(maxsize=BROKER_QUEUE_MAX)
        self._waker = Waker()
        self._sentinel = object()

        self._peers: dict[bytes, _PeerInfo] = {}
        self._by_role: dict[str, set[bytes]] = {}
        self._by_node_id: dict[str, bytes] = {}
        self._pruned: dict[bytes, tuple[_PeerInfo, float]] = {}
        self._refused: set[bytes] = set()
        self._unreadable_senders: set[bytes] = set()
        self._drops: dict[bytes, tuple[int, float | None]] = {}
        self._lock = threading.RLock()

        self._joined_sessions: list[str] = []
        self._webui_joined = False
        self._restore_due: float | None = None
        self._restore_debounce_sec: float = 1.0
        self._restore_webui_kept = False
        self._workspace_store_factory: Any = None
        self._record_lock = threading.Lock()
        self._housekeeping_wake = threading.Event()

        self._io_thread = threading.Thread(target=self._io_loop, daemon=True)
        self._housekeeping_thread = threading.Thread(target=self._housekeeping_loop, daemon=True)

    def _bind(self, port: int | None) -> int:
        if self.profile is None:
            bind_port = port or DEFAULT_PORT
            try:
                self._router.bind(f"tcp://127.0.0.1:{bind_port}")
                return bind_port
            except zmq.ZMQError as e:
                AppLogger.debug(f"Broker port {bind_port} unavailable ({e}), binding a free port")
        return self._bind_free_port()

    def _bind_free_port(self) -> int:
        try:
            return self._router.bind_to_random_port("tcp://127.0.0.1", min_port=DEFAULT_PORT + 1, max_port=EPHEMERAL_PORT_END)
        except zmq.ZMQBindError as e:
            AppLogger.debug(f"no free broker port above {DEFAULT_PORT} ({e}), trying below it")
            return self._router.bind_to_random_port("tcp://127.0.0.1", min_port=EPHEMERAL_PORT_MIN, max_port=DEFAULT_PORT)

    def start(self):
        AppLogger.debug(f"Broker bound: tcp://127.0.0.1:{self.port} profile={self.profile or '-'}")
        write_broker_port(self.port, port_file=self._port_file)
        self._io_thread.start()
        self._housekeeping_thread.start()

    def stop(self):
        AppLogger.debug("Broker stopping")
        self._stop.set()
        self._housekeeping_wake.set()
        try_put(self._inject_q, self._sentinel)
        self._waker.wake()
        self._io_thread.join(timeout=2.0)
        self._housekeeping_thread.join(timeout=2.0)
        if not self._io_thread.is_alive():
            self._waker.close()
        close_socket(self._router)
        remove_broker_port(port_file=self._port_file)

    def dispatch(self, msg: Message):
        """Send from this process (the Tray) as if a Node had sent it."""
        targets = self._resolve_targets(msg, sender_ident=None)
        frames = msg.to_frames()
        for ident in targets:
            try_put(self._inject_q, (ident, frames))
        if targets:
            self._waker.wake()

    def peer_counts(self) -> dict[str, int]:
        with self._lock:
            return {role: len(idents) for role, idents in self._by_role.items() if idents}

    def _register_peer(self, ident: bytes, role: str, db_set: set[str], node_id: str, session_id: str = ""):
        with self._lock:
            old = self._peers.get(ident)
            self._pruned.pop(ident, None)
            if old:
                self._by_role.get(old.role, set()).discard(ident)
                self._by_node_id.pop(old.node_id, None)
            self._peers[ident] = _PeerInfo(role, db_set, node_id, session_id)
            self._by_role.setdefault(role, set()).add(ident)
            self._by_node_id[node_id] = ident
            if role == "viewer" and session_id:
                self._joined_sessions.append(session_id)
                self._housekeeping_wake.set()
            elif role == "webui" and session_id:
                self._webui_joined = True
                self._housekeeping_wake.set()
            AppLogger.debug(f"peer added: {node_id} role={role} db={db_set} session={session_id}")

    def _unregister_peer(self, ident: bytes):
        with self._lock:
            peer = self._peers.pop(ident, None)
            if not peer:
                return
            AppLogger.debug(f"peer removed: {peer.node_id}")
            self._by_role.get(peer.role, set()).discard(ident)
            self._by_node_id.pop(peer.node_id, None)
            unreported, _ = self._drops.pop(ident, (0, None))
            if unreported:
                AppLogger.warning(f"broker: dropped {unreported} message(s) to {peer.node_id} before it went away")
            if peer.role == "viewer" or (peer.role == "webui" and peer.session_id):
                self._restore_due = time.monotonic() + self._restore_debounce_sec
                self._housekeeping_wake.set()

    def _prune_stale_peers(self, now: float):
        with self._lock:
            for ident in [i for i, (_, pruned_at) in self._pruned.items() if now - pruned_at > PRUNED_PEER_REVIVE_WINDOW]:
                del self._pruned[ident]
            for ident in [i for i, peer in self._peers.items() if now - peer.last_seen > HEARTBEAT_TIMEOUT]:
                peer = self._peers[ident]
                AppLogger.debug(f"pruning stale peer: {peer.node_id}")
                self._unregister_peer(ident)
                self._pruned[ident] = (peer, now)

    def _is_registered_or_revived(self, ident: bytes) -> bool:
        with self._lock:
            if ident in self._peers:
                return True
            entry = self._pruned.get(ident)
            if entry is None:
                return False
            peer, pruned_at = entry
            if time.monotonic() - pruned_at > PRUNED_PEER_REVIVE_WINDOW:
                del self._pruned[ident]
                return False
            AppLogger.debug(f"revived stale peer: {peer.node_id}")
            self._register_peer(ident, peer.role, peer.db_set, peer.node_id, peer.session_id)
            return True

    def _refresh_peer(self, ident: bytes):
        with self._lock:
            peer = self._peers.get(ident)
            if peer:
                peer.last_seen = time.monotonic()

    def _resolve_targets(self, msg: Message, sender_ident: bytes | None) -> list[bytes]:
        with self._lock:
            if msg.destination in self._by_node_id:
                ident = self._by_node_id[msg.destination]
                return [ident] if ident != sender_ident else []

            if msg.destination == "ALL":
                candidates = set(self._peers)
            elif msg.destination in self._by_role:
                candidates = set(self._by_role[msg.destination])
            else:
                return []

            candidates.discard(sender_ident)
            if msg.db:
                candidates = {i for i in candidates if not self._peers[i].db_set or msg.db in self._peers[i].db_set}
            return list(candidates)

    def _route(self, ident: bytes, frames: list[bytes]):
        msg = Message.from_frames(frames, with_payload=False)
        if msg is None:
            self._note_unreadable(ident)
            return
        topic = msg.topic

        if topic == "mgmt.register":
            self._register(ident, msg, frames[1])
            return

        if topic == "mgmt.unregister":
            with self._lock:
                self._pruned.pop(ident, None)
                self._unregister_peer(ident)
            return

        if topic == "mgmt.heartbeat":
            if not self._is_registered_or_revived(ident):
                self._reply(ident, msg.reply(topic="mgmt.not_registered"))
                return
            self._refresh_peer(ident)
            self._reply(ident, msg.reply(topic="mgmt.pong"))
            return

        if topic == "mgmt.get_count":
            self._reply(ident, msg.reply(self.peer_counts(), topic="mgmt.count_reply"))
            return

        if not self._is_registered_or_revived(ident):
            debug_non_recursive(f"broker: dropped {topic} from unregistered {msg.source}")
            self._reply(ident, Message.build("mgmt.not_registered", src="broker", dst=msg.source))
            return

        for target in self._resolve_targets(msg, sender_ident=ident if topic != "dev.log" else None):
            self._deliver(target, frames)

    def _note_unreadable(self, ident: bytes):
        if ident in self._unreadable_senders:
            return
        self._unreadable_senders.add(ident)
        AppLogger.warning(f"broker: ignored messages it cannot read from {ident!r}; the sender is not this Wafer (another program or version on port {self.port})")

    def _register(self, ident: bytes, msg: Message, payload_frame: bytes):
        try:
            payload = Message.decode_payload(payload_frame)
        except Exception as e:
            AppLogger.debug(f"broker: unreadable register from {msg.source}: {e}")
            return
        payload = payload if isinstance(payload, dict) else {}
        if not is_own_peer(payload, self.profile):
            self._refuse(ident, msg, payload)
            return
        with self._lock:
            self._refused.discard(ident)
        db_raw = payload.get("db", "")
        db_set = set(db_raw) if isinstance(db_raw, list) else ({db_raw} if db_raw else set())
        role = payload.get("role", "")
        self._register_peer(ident, role, db_set, msg.source, payload.get("session_id", ""))
        self._reply(ident, msg.reply({"status": "ok", "node_id": msg.source, "app": APP_ID, "profile": self.profile or ""}, topic="mgmt.registered"))
        AppLogger.debug(f"registered: {msg.source} role={role} db={db_set}")

    def _refuse(self, ident: bytes, msg: Message, payload: dict):
        with self._lock:
            first = ident not in self._refused
            self._refused.add(ident)
        if first:
            AppLogger.warning(
                f"refused {msg.source}: it is app={payload.get('app')!r} profile={payload.get('profile')!r}, "
                f"this broker serves app={APP_ID!r} profile={self.profile or ''!r}; it belongs to another Wafer"
            )
        self._reply(ident, msg.reply({"status": "rejected", "app": APP_ID, "profile": self.profile or ""}, topic="mgmt.rejected"))

    def _reply(self, ident: bytes, msg: Message):
        self._deliver(ident, msg.to_frames())

    def _deliver(self, ident: bytes, frames):
        try:
            self._router.send_multipart([ident, *frames], flags=zmq.NOBLOCK, copy=False)
        except zmq.Again:
            self._note_drop(ident)
        except zmq.ZMQError as e:
            if e.errno != zmq.EHOSTUNREACH:
                AppLogger.debug(f"broker: send error {e}")

    def _note_drop(self, ident: bytes):
        with self._lock:
            registered = ident in self._peers
            if registered:
                count, last_warned = self._drops.get(ident, (0, None))
                self._drops[ident] = (count + 1, last_warned)
        if not registered:
            debug_non_recursive(f"broker: dropped a message to unregistered peer {ident!r}, it is not reading them")
            return
        self._report_drops(time.monotonic(), [ident])

    def _report_drops(self, now: float, idents=None):
        reports = []
        with self._lock:
            for ident in list(self._drops) if idents is None else idents:
                peer = self._peers.get(ident)
                count, last_warned = self._drops.get(ident, (0, None))
                if peer is None or count == 0 or (last_warned is not None and now - last_warned < DROP_WARN_INTERVAL):
                    continue
                self._drops[ident] = (0, now)
                reports.append((peer.node_id, count))
        for node_id, count in reports:
            AppLogger.warning(f"broker: dropped {count} message(s) to {node_id}, it is not reading them (busy or frozen)")

    def _poller(self) -> zmq.Poller:
        poller = zmq.Poller()
        poller.register(self._router, zmq.POLLIN)
        self._waker.register_in(poller)
        return poller

    def _io_loop(self):
        poller = self._poller()

        while not self._stop.is_set():
            try:
                events = dict(poller.poll(self._waker.poll_timeout(BROKER_IDLE_POLL_MS)))
            except zmq.ZMQError as e:
                AppLogger.warning(f"broker _io_loop poll error, exiting: {e}")
                break
            if self._waker.clear():
                poller = self._poller()

            if events.get(self._router, 0) & zmq.POLLIN:
                while True:
                    try:
                        frames = self._router.recv_multipart(flags=zmq.NOBLOCK)
                    except zmq.ZMQError:
                        break
                    if len(frames) >= 3:
                        self._route_or_drop(frames[0], frames[1:])

            injected, stopping = drain_queue(self._inject_q, self._sentinel)
            for ident, frames in injected:
                self._deliver(ident, frames)
            if stopping:
                break

    def _route_or_drop(self, ident: bytes, frames: list[bytes]):
        try:
            self._route(ident, frames)
        except Exception as e:
            AppLogger.warning(f"broker: dropped a message from {ident!r} that could not be routed; the other messages are still routed", exc=e)

    def _housekeeping_loop(self):
        timeout = HOUSEKEEPING_INTERVAL
        while True:
            self._housekeeping_wake.wait(timeout)
            self._housekeeping_wake.clear()
            if self._stop.is_set():
                return
            now = time.monotonic()
            self._prune_stale_peers(now)
            self._report_drops(now)
            self._record_workspace(now)
            with self._lock:
                due = self._restore_due
            timeout = HOUSEKEEPING_INTERVAL if due is None else min(HOUSEKEEPING_INTERVAL, max(0.0, due - time.monotonic()))

    def set_workspace_store_factory(self, factory):
        self._workspace_store_factory = factory

    def _get_workspace_store(self):
        if self._workspace_store_factory:
            return self._workspace_store_factory()
        from ..store.workspace import WorkspaceStore

        return WorkspaceStore.instance()

    def active_viewer_slot_ids(self) -> list[str]:
        with self._lock:
            viewer_idents = self._by_role.get("viewer", set())
            return [self._peers[i].session_id for i in viewer_idents if i in self._peers and self._peers[i].session_id]

    def is_webui_connected(self) -> bool:
        with self._lock:
            return any(self._peers[i].session_id for i in self._by_role.get("webui", set()) if i in self._peers)

    def keep_restore_webui(self):
        self._restore_webui_kept = True

    def _record_workspace(self, now: float):
        """Write the joins and the settled set of open windows to the WorkspaceStore, off the IO thread (a write takes ~0.25 s)."""
        with self._record_lock:
            with self._lock:
                sessions, self._joined_sessions = self._joined_sessions, []
                webui_joined, self._webui_joined = self._webui_joined, False
                settled = self._restore_due is not None and now >= self._restore_due
                if settled:
                    self._restore_due = None
            if not (sessions or webui_joined or settled):
                return
            try:
                store = self._get_workspace_store()
                if sessions:
                    self._record_viewers_joined(store, sessions)
                if webui_joined:
                    self._record_restore_webui(store, True)
                if settled:
                    self._record_open_windows(store)
            except Exception as e:
                AppLogger.warning("recording the open windows for the next start failed", exc=e)

    def _record_viewers_joined(self, store, sessions: list[str]):
        restore = store.get_restore_slot_ids()
        if any(s not in restore for s in sessions):
            store.set_restore_slot_ids(restore + [s for s in dict.fromkeys(sessions) if s not in restore])
        active = store.get_active_slot_ids()
        if any(s not in active for s in sessions):
            store.set_active_slot_ids(active + [s for s in dict.fromkeys(sessions) if s not in active])

    def _record_open_windows(self, store):
        active = self.active_viewer_slot_ids()
        webui_connected = self.is_webui_connected()
        store.set_active_slot_ids(active)
        if active:
            store.set_restore_slot_ids(list(active))
        if active or webui_connected:
            self._record_restore_webui(store, webui_connected)

    def _record_restore_webui(self, store, value: bool):
        if not self._restore_webui_kept and store.get_restore_webui() != value:
            store.set_restore_webui(value)
