from __future__ import annotations
import collections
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
    Priority,
    Waker,
    close_socket,
    drain_queue,
    is_own_peer,
    port_file_for,
    remove_broker_port,
    resolve_profile,
    try_put,
    tune_socket,
    write_broker_port,
)
from .message import Message

DROP_WARN_INTERVAL = 10.0
PRUNED_PEER_REVIVE_WINDOW = BROKER_LOST_TIMEOUT


class _PeerInfo:
    __slots__ = ("db_set", "last_seen", "node_id", "role", "session_id")

    def __init__(self, role: str, db_set: set[str], node_id: str, session_id: str = ""):
        self.role = role
        self.db_set = db_set
        self.node_id = node_id
        self.session_id = session_id
        self.last_seen = time.monotonic()


_CoalesceKey = tuple[str, str, str]
_CoalesceValue = tuple[list[bytes], tuple[bytes, bytes]]


class _CoalescingQueue:
    def __init__(self, maxsize: int):
        self.maxsize = maxsize
        self._dq: collections.deque[_CoalesceKey] = collections.deque()
        self._map: dict[_CoalesceKey, _CoalesceValue] = {}
        self._lock = threading.Lock()

    def put(self, key: _CoalesceKey, value: _CoalesceValue) -> None:
        with self._lock:
            if key in self._map:
                self._map[key] = value
                return
            if len(self._dq) >= self.maxsize:
                old = self._dq.popleft()
                self._map.pop(old, None)
            self._dq.append(key)
            self._map[key] = value

    def drain(self) -> list[tuple[_CoalesceKey, _CoalesceValue]]:
        with self._lock:
            out: list[tuple[_CoalesceKey, _CoalesceValue]] = []
            while self._dq:
                k = self._dq.popleft()
                v = self._map.pop(k, None)
                if v is not None:
                    out.append((k, v))
            return out


class Broker:
    def __init__(self, port: int | None = None, *, profile: str | None | object = CURRENT_PROFILE):
        self.profile = resolve_profile(profile)
        self._port_file = port_file_for(self.profile)
        self._ctx = zmq.Context.instance()
        self._router = self._ctx.socket(zmq.ROUTER)
        tune_socket(self._router)
        try:
            self._router.setsockopt(zmq.ROUTER_MANDATORY, 1)
        except (zmq.ZMQError, AttributeError):
            pass

        self.port = self._bind(port)

        self._stop = threading.Event()
        self._direct_q: Queue = Queue(maxsize=BROKER_QUEUE_MAX)
        self._high_q: Queue = Queue(maxsize=BROKER_QUEUE_MAX)
        self._mid_q: Queue = Queue(maxsize=BROKER_QUEUE_MAX)
        self._low_q: Queue = Queue(maxsize=BROKER_QUEUE_MAX)
        self._broadcast_q = _CoalescingQueue(maxsize=BROKER_QUEUE_MAX)
        self._waker = Waker()
        self._sentinel = object()

        self._peers: dict[bytes, _PeerInfo] = {}
        self._by_role: dict[str, set[bytes]] = {}
        self._by_node_id: dict[str, bytes] = {}
        self._pruned: dict[bytes, tuple[_PeerInfo, float]] = {}
        self._refused: set[bytes] = set()
        self._drops: dict[bytes, tuple[int, float | None]] = {}
        self._lock = threading.RLock()
        self._viewer_ids: dict[bytes, int] = {}
        self._restore_debounce: threading.Timer | None = None
        self._restore_debounce_lock = threading.Lock()
        self._restore_debounce_sec: float = 1.0
        self._restore_webui_kept = False
        self._workspace_store_factory: Any = None

        self._io_thread = threading.Thread(target=self._io_loop, daemon=True)
        self._prune_thread = threading.Thread(target=self._reaper_loop, daemon=True)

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
        self._prune_thread.start()

    def stop(self):
        AppLogger.debug("Broker stopping")
        self._stop.set()
        self._cancel_restore_debounce(wait=True)
        try_put(self._direct_q, self._sentinel, "broker.stop")
        self._waker.wake()
        self._io_thread.join(timeout=2.0)
        self._prune_thread.join(timeout=2.0)
        if not self._io_thread.is_alive():
            self._waker.close()
        close_socket(self._router)
        remove_broker_port(port_file=self._port_file)

    def dispatch(self, msg: Message):
        targets = self._resolve_targets(msg, sender_ident=None)
        frames = msg.to_frames()
        for ident in targets:
            try_put(self._direct_q, (ident, frames), f"broker.dispatch:{msg.topic}")
        if targets:
            self._waker.wake()

    def peer_counts(self) -> dict[str, int]:
        with self._lock:
            return {role: len(idents) for role, idents in self._by_role.items() if idents}

    def _register_peer(self, ident: bytes, role: str, db_set: set[str], node_id: str, session_id: str = "") -> int | None:
        with self._lock:
            old = self._peers.get(ident)
            pruned = self._pruned.pop(ident, None)
            if old:
                self._by_role.get(old.role, set()).discard(ident)
                self._by_node_id.pop(old.node_id, None)
            previous = old or (pruned[0] if pruned else None)
            if previous and previous.role != role:
                self._viewer_ids.pop(ident, None)
            peer = _PeerInfo(role, db_set, node_id, session_id)
            self._peers[ident] = peer
            self._by_role.setdefault(role, set()).add(ident)
            self._by_node_id[node_id] = ident
            viewer_id = None
            if role == "viewer":
                if ident in self._viewer_ids:
                    viewer_id = self._viewer_ids[ident]
                else:
                    used = set(self._viewer_ids.values())
                    vid = 1
                    while vid in used:
                        vid += 1
                    self._viewer_ids[ident] = vid
                    viewer_id = vid
                self._on_viewer_connected(session_id)
            elif role == "webui" and session_id:
                self._on_webui_connected()
            AppLogger.debug(f"peer added: {node_id} role={role} db={db_set} session={session_id}")
            return viewer_id

    def _unregister_peer(self, ident: bytes):
        with self._lock:
            peer = self._peers.pop(ident, None)
            if not peer:
                return
            AppLogger.debug(f"peer removed: {peer.node_id}")
            self._by_role.get(peer.role, set()).discard(ident)
            self._by_node_id.pop(peer.node_id, None)
            self._viewer_ids.pop(ident, None)
            unreported, _ = self._drops.pop(ident, (0, None))
            if unreported:
                AppLogger.warning(f"broker: dropped {unreported} message(s) to {peer.node_id} before it went away")
            if peer.role == "viewer" or (peer.role == "webui" and peer.session_id):
                self._on_restorable_peer_disconnected()

    def _prune_stale_peers(self, now: float):
        with self._lock:
            for ident in [i for i, (_, pruned_at) in self._pruned.items() if now - pruned_at > PRUNED_PEER_REVIVE_WINDOW]:
                self._forget_pruned(ident)
            for ident in [i for i, peer in self._peers.items() if now - peer.last_seen > HEARTBEAT_TIMEOUT]:
                peer = self._peers[ident]
                viewer_id = self._viewer_ids.get(ident)
                AppLogger.debug(f"pruning stale peer: {peer.node_id}")
                self._unregister_peer(ident)
                if viewer_id is not None:
                    self._viewer_ids[ident] = viewer_id
                self._pruned[ident] = (peer, now)

    def _forget_pruned(self, ident: bytes):
        with self._lock:
            if self._pruned.pop(ident, None) and ident not in self._peers:
                self._viewer_ids.pop(ident, None)

    def _is_registered_or_revived(self, ident: bytes) -> bool:
        with self._lock:
            if ident in self._peers:
                return True
            entry = self._pruned.get(ident)
            if entry is None:
                return False
            peer, pruned_at = entry
            if time.monotonic() - pruned_at > PRUNED_PEER_REVIVE_WINDOW:
                self._forget_pruned(ident)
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
                candidates = set(self._peers.keys())
            elif msg.destination in self._by_role:
                candidates = set(self._by_role[msg.destination])
            else:
                return []

            if sender_ident:
                candidates.discard(sender_ident)

            if msg.db:
                candidates = {i for i in candidates if not self._peers[i].db_set or msg.db in self._peers[i].db_set}

            return list(candidates)

    def _route_msg(self, ident: bytes, msg: Message):
        topic = msg.topic

        if topic == "mgmt.register":
            payload = msg.payload if isinstance(msg.payload, dict) else {}
            if not is_own_peer(payload, self.profile):
                self._refuse(ident, msg, payload)
                return
            with self._lock:
                self._refused.discard(ident)
            role = payload.get("role", "")
            db_raw = payload.get("db", "")
            session_id = payload.get("session_id", "")
            node_id = msg.source
            if isinstance(db_raw, list):
                db_set = set(db_raw)
            elif db_raw:
                db_set = {db_raw}
            else:
                db_set = set()
            viewer_id = self._register_peer(ident, role, db_set, node_id, session_id)
            reply_payload = {"status": "ok", "node_id": node_id, "app": APP_ID, "profile": self.profile or ""}
            if viewer_id is not None:
                reply_payload["viewer_id"] = viewer_id
            reply = msg.reply(reply_payload, topic="mgmt.registered")
            try_put(self._direct_q, (ident, reply.to_frames()), "broker.registered")
            AppLogger.debug(f"registered: {node_id} role={role} db={db_set}")
            return

        if topic == "mgmt.unregister":
            with self._lock:
                self._forget_pruned(ident)
                self._unregister_peer(ident)
            return

        if topic == "mgmt.heartbeat":
            if not self._is_registered_or_revived(ident):
                reply = msg.reply(None, topic="mgmt.not_registered")
                try_put(self._direct_q, (ident, reply.to_frames()), "broker.not_registered")
                return
            self._refresh_peer(ident)
            pong = msg.reply(None, topic="mgmt.pong")
            try_put(self._direct_q, (ident, pong.to_frames()), "broker.pong")
            return

        if topic == "mgmt.get_count":
            counts = self.peer_counts()
            reply = msg.reply(counts, topic="mgmt.count_reply")
            try_put(self._direct_q, (ident, reply.to_frames()), "broker.count_reply")
            return

        if not self._is_registered_or_revived(ident):
            debug_non_recursive(f"broker: dropped {topic} from unregistered {msg.source}")
            reply = Message.build("mgmt.not_registered", src="broker", dst=msg.source)
            try_put(self._direct_q, (ident, reply.to_frames()), "broker.not_registered")
            return

        exclude = ident if topic != "dev.log" else None
        targets = self._resolve_targets(msg, sender_ident=exclude)
        if not targets:
            return

        frames = msg.to_frames()

        if msg.request_id:
            for t in targets:
                try_put(self._direct_q, (t, frames), f"broker.request:{topic}")
            return

        if msg.coalesce:
            key = (msg.topic, msg.destination, msg.db)
            self._broadcast_q.put(key, (targets, frames))
        elif msg.priority == Priority.HIGH:
            for t in targets:
                try_put(self._high_q, (t, frames), f"broker.high:{topic}")
        elif msg.priority == Priority.LOW:
            for t in targets:
                try_put(self._low_q, (t, frames), f"broker.low:{topic}")
        else:
            for t in targets:
                try_put(self._mid_q, (t, frames), f"broker.mid:{topic}")

    def _refuse(self, ident: bytes, msg: Message, payload: dict):
        with self._lock:
            first = ident not in self._refused
            self._refused.add(ident)
        if first:
            AppLogger.warning(
                f"refused {msg.source}: it is app={payload.get('app')!r} profile={payload.get('profile')!r}, "
                f"this broker serves app={APP_ID!r} profile={self.profile or ''!r}; it belongs to another Wafer"
            )
        reply = msg.reply({"status": "rejected", "app": APP_ID, "profile": self.profile or ""}, topic="mgmt.rejected")
        try_put(self._direct_q, (ident, reply.to_frames()), "broker.rejected")

    def _deliver_batch(self, items):
        for ident, frames in items:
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

    def _drain_broadcasts(self) -> list[tuple[bytes, list[bytes]]]:
        return [(t, frames) for _key, (targets, frames) in self._broadcast_q.drain() for t in targets]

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

            if events.get(self._router) == zmq.POLLIN:
                while True:
                    try:
                        frames = self._router.recv_multipart(flags=zmq.NOBLOCK, copy=False)
                    except (zmq.Again, zmq.ZMQError):
                        break
                    if len(frames) < 3:
                        continue
                    ident = bytes(frames[0])
                    msg = Message.from_frames([bytes(f) for f in frames[1:]])
                    if msg:
                        self._route_msg(ident, msg)

            batch, sentinel = drain_queue(self._direct_q, self._sentinel)
            self._deliver_batch(batch)
            if sentinel:
                break

            for q in (self._high_q, self._mid_q):
                items, _ = drain_queue(q, self._sentinel)
                self._deliver_batch(items)

            self._deliver_batch(self._drain_broadcasts())

            low_items, _ = drain_queue(self._low_q, self._sentinel)
            self._deliver_batch(low_items)

    def _reaper_loop(self):
        while not self._stop.is_set():
            now = time.monotonic()
            self._prune_stale_peers(now)
            self._report_drops(now)
            self._stop.wait(1)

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

    def _record_restore_webui(self, store, value: bool):
        if not self._restore_webui_kept and store.get_restore_webui() != value:
            store.set_restore_webui(value)

    def _on_webui_connected(self):
        try:
            self._record_restore_webui(self._get_workspace_store(), True)
        except Exception as e:
            AppLogger.warning(f"_on_webui_connected failed: {e}", exc=e)

    def _on_viewer_connected(self, session_id: str):
        if not session_id:
            return
        try:
            store = self._get_workspace_store()
            restore = store.get_restore_slot_ids()
            if session_id not in restore:
                restore.append(session_id)
                store.set_restore_slot_ids(restore)
            active = store.get_active_slot_ids()
            if session_id not in active:
                active.append(session_id)
                store.set_active_slot_ids(active)
        except Exception as e:
            AppLogger.warning(f"_on_viewer_connected failed: {e}", exc=e)

    def _on_restorable_peer_disconnected(self):
        if self._stop.is_set():
            return
        self._cancel_restore_debounce()
        with self._restore_debounce_lock:
            if self._stop.is_set():
                return
            timer = threading.Timer(self._restore_debounce_sec, self._debounce_fire)
            timer.daemon = True
            self._restore_debounce = timer
            timer.start()

    def _cancel_restore_debounce(self, wait: bool = False):
        with self._restore_debounce_lock:
            timer = self._restore_debounce
            self._restore_debounce = None
        if timer is None:
            return
        timer.cancel()
        if wait and timer.is_alive() and timer is not threading.current_thread():
            timer.join(timeout=self._restore_debounce_sec + 1.0)

    def _debounce_fire(self):
        with self._restore_debounce_lock:
            if self._restore_debounce is threading.current_thread():
                self._restore_debounce = None
        if self._stop.is_set():
            return
        try:
            active = self.active_viewer_slot_ids()
            webui_connected = self.is_webui_connected()
            if self._stop.is_set():
                return
            store = self._get_workspace_store()
            if self._stop.is_set():
                return
            store.set_active_slot_ids(active)
            if self._stop.is_set():
                return
            if active:
                store.set_restore_slot_ids(list(active))
            if active or webui_connected:
                self._record_restore_webui(store, webui_connected)
        except Exception as e:
            AppLogger.warning(f"_debounce_fire failed: {e}", exc=e)
