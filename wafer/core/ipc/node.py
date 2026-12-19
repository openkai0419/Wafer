from __future__ import annotations
import math
import os
import time
import threading
from collections import Counter, defaultdict, deque
from pathlib import Path
from queue import Empty, Queue
from typing import Any
from collections.abc import Callable

import zmq

from ..common.profile import TOOLS_PROFILE, current_profile, same_profile
from ..logs import AppLogger
from .transport import (
    APP_ID,
    CURRENT_PROFILE,
    HEARTBEAT_INTERVAL,
    NODE_QUEUE_MAX,
    NODE_TIMEOUT,
    RECONNECT_FORCE_INTERVAL,
    ZMQ_SNDTIMEO_MS,
    Waker,
    close_socket,
    drain_queue,
    is_own_peer,
    port_file_stamp,
    port_file_for,
    port_in,
    resolve_profile,
    try_put,
)
from .message import Message
from .outbox import OutboxStore, read_outbox_of, remove_outbox_batch_from, scan_all_outbox

_OUTBOX_POLL = 30.0
LAZY_WAKE_AT = NODE_QUEUE_MAX // 2
DROP_WARN_INTERVAL = 10.0
LEAVE_LINGER_MS = 500
NOT_CONNECTED = "while it was not connected to the Tray (Broker), which may be restarting"
BROKER_SLOW = "because it sends faster than the Broker takes them"

_Frames = tuple[bytes, bytes]
_CoalesceKey = tuple[str, str, str]


class Node:
    def __init__(
        self,
        role: str,
        db: str | list[str] = "",
        *,
        consumer: bool = False,
        outbox_poll: float | None = _OUTBOX_POLL,
        broker_lost_timeout: float | None = None,
        profile: str | None | object = CURRENT_PROFILE,
    ):
        self.role = role
        self.db = db
        self.profile = resolve_profile(profile)
        if self.profile is None and same_profile(current_profile(), TOOLS_PROFILE):
            raise RuntimeError(f"{role}: the {TOOLS_PROFILE} tooling never joins the normal Wafer's broker; pass the debug profile to talk to")
        self._port_file = port_file_for(self.profile)
        self.node_id = f"{role}-{os.getpid()}"
        self.session_id: str = ""
        self._handlers: dict[str, Callable[[Message], bool]] = {}

        self._ctx: zmq.Context | None = None
        self._dealer: zmq.Socket | None = None
        self._current_port: int = 0
        self._connected_stamp: tuple[int, bytes] | None = None
        self._left_foreign_broker = False
        self._left_stamp: tuple[int, bytes] | None = None
        self._last_recv: float = 0.0
        self._last_connect_time: float = 0.0

        self._out_q: Queue = Queue(maxsize=NODE_QUEUE_MAX)
        self._lazy_q: Queue = Queue(maxsize=NODE_QUEUE_MAX)
        self._unsent: deque[_Frames] = deque()
        self._coalesced: dict[_CoalesceKey, _Frames] = {}
        self._coalesce_lock = threading.Lock()
        self._drops: defaultdict[str, Counter[str]] = defaultdict(Counter)
        self._drop_warned_at: float | None = None
        self._drop_lock = threading.Lock()
        self._waker = Waker()
        self._sentinel = object()
        self._pending: dict[str, Queue] = {}
        self._pending_lock = threading.Lock()
        self._stop = threading.Event()
        self._io_thread: threading.Thread | None = None
        self._registered = threading.Event()
        self._broker_lost_timeout = broker_lost_timeout
        self._unregistered_since: float | None = None
        self._broker_lost_callback: Callable[[], None] | None = None
        self._register_warned = False
        self._foreign_broker_warned = False
        self._unreadable_warned = False
        self._undecodable_sources: set[str] = set()
        self._outbox: OutboxStore | None = None
        self._outbox_open_lock = threading.Lock()
        self._outbox_event = threading.Event()
        self._outbox_poll = outbox_poll
        self._outbox_thread: threading.Thread | None = None
        self._outbox_senders: set[str] = set()
        self._outbox_senders_lock = threading.Lock()
        if consumer:
            self._handlers["outbox.notify"] = lambda msg: self._notify_outbox(msg.source) or True
            self._outbox_thread = threading.Thread(target=self._outbox_worker, daemon=True)

    @property
    def is_registered(self) -> bool:
        return self._registered.is_set()

    @property
    def default_db(self) -> str:
        if isinstance(self.db, list):
            return ""
        return self.db

    def subscribe(self, topic: str, handler: Callable[[Message], bool]) -> Node:
        self._handlers[topic] = handler
        return self

    def unsubscribe(self, topic: str) -> Node:
        self._handlers.pop(topic, None)
        return self

    def on_broker_lost(self, callback: Callable[[], None], timeout: float | None = None):
        self._broker_lost_callback = callback
        if timeout is not None:
            self._broker_lost_timeout = timeout

    def start(self, port: int | None = None):
        if self._broker_lost_timeout is not None:
            self._unregistered_since = time.monotonic()
        stamp = None if port is not None else port_file_stamp(self._port_file)
        target_port = port if port is not None else port_in(stamp)
        if target_port:
            self._connect(target_port, stamp)
        else:
            AppLogger.debug(f"no broker announced in {self._port_file} yet, waiting for it (node={self.node_id})")
        self._io_thread = threading.Thread(target=self._io_loop, daemon=True)
        self._io_thread.start()
        if self._outbox_thread:
            self._outbox_thread.start()

    def stop(self):
        self._stop.set()
        self._outbox_event.set()
        self._put_out(self._sentinel)
        if self._io_thread:
            self._io_thread.join(timeout=2.0)
        if not (self._io_thread and self._io_thread.is_alive()):
            self._waker.close()
        if self._outbox_thread and self._outbox_thread.is_alive():
            self._outbox_thread.join(timeout=2.0)
        if self._outbox:
            self._outbox.delete_if_empty()
            self._outbox.close()

    def wait_registered(self, timeout: float = 5.0) -> bool:
        return self._registered.wait(timeout)

    def send(self, topic: str, payload: Any = None, *, dst: str = "ALL", db: str = "", coalesce: bool = False, lazy: bool = False):
        """coalesce: per (topic, dst, db) an unsent one is replaced by the newer one; sent as soon as the Broker takes it (progress, update notices).
        lazy: do not wake the IO thread; the message leaves with the next wake or heartbeat (log forwarding).
        Lazy messages wait in their own queue, so a flood of them drops only lazy ones and never the others."""
        db = db or self.default_db
        frames = Message.build(topic, payload, src=self.node_id, dst=dst, db=db).to_frames()
        if coalesce:
            self._put_coalesced((topic, dst, db), frames)
        else:
            self._put_out(frames, lazy=lazy)

    def reply(self, request: Message, payload: Any = None):
        self._put_out(request.reply(payload).to_frames())

    def _put_coalesced(self, key: _CoalesceKey, frames: _Frames):
        with self._coalesce_lock:
            first = key not in self._coalesced
            self._coalesced[key] = frames
        if first:
            self._waker.wake()

    def _put_out(self, item: Any, *, lazy: bool = False):
        queue = self._lazy_q if lazy else self._out_q
        if try_put(queue, item):
            self._note_drop(lazy=lazy)
        if not lazy or queue.qsize() >= LAZY_WAKE_AT:
            self._waker.wake()

    def _note_drop(self, *, lazy: bool):
        cause = BROKER_SLOW if self._registered.is_set() else NOT_CONNECTED
        with self._drop_lock:
            self._drops[cause]["log line(s)" if lazy else "message(s)"] += 1
        self._report_drops(time.monotonic())

    def _report_drops(self, now: float, *, force: bool = False):
        with self._drop_lock:
            if not self._drops:
                return
            if not force and self._drop_warned_at is not None and now - self._drop_warned_at < DROP_WARN_INTERVAL:
                return
            drops, self._drops = self._drops, defaultdict(Counter)
            self._drop_warned_at = now
        clauses = [" and ".join(f"{count} {kind}" for kind, count in kinds.items()) + f" {cause}" for cause, kinds in drops.items()]
        AppLogger.warning(f"IPC: {self.node_id} dropped {'; '.join(clauses)}")

    def send_reliable(self, topic: str, payload: Any = None, *, dst: str, db: str = ""):
        self._open_outbox().push(topic, payload, dst, db)
        self.send("outbox.notify", dst=dst, db=db)

    def _open_outbox(self) -> OutboxStore:
        with self._outbox_open_lock:
            if self._outbox is None:
                self._outbox = OutboxStore(self.node_id)
            return self._outbox

    def nudge_undelivered(self, topic: str, *, dst: str, db: str = "") -> bool:
        """Wake the consumer again if an earlier send_reliable of this topic is still in the outbox.

        The notify is a plain send, lost while the consumer is not registered.
        """
        if self._outbox is None or not self._outbox.has_pending(topic, dst):
            return False
        self.send("outbox.notify", dst=dst, db=db)
        return True

    def request(self, topic: str, payload: Any = None, *, dst: str = "ALL", db: str = "", timeout: float = 5.0) -> Message | None:
        rid = Message.make_request_id(f"{self.node_id}-")
        q: Queue = Queue(maxsize=1)
        with self._pending_lock:
            self._pending[rid] = q
        try:
            msg = Message.build(topic, payload, src=self.node_id, dst=dst, db=db or self.default_db, rid=rid)
            self._put_out(msg.to_frames())
            try:
                return q.get(timeout=timeout)
            except Empty:
                return None
        finally:
            with self._pending_lock:
                self._pending.pop(rid, None)

    def _call_handler(self, msg: Message) -> bool | None:
        handler = self._handlers.get(msg.topic)
        if not handler:
            return None
        try:
            result = handler(msg)
            if result is not True and result is not False:
                AppLogger.warning(f"handler must return bool: {msg.topic}")
                return None
            return result
        except Exception as e:
            AppLogger.warning(f"handler error: {msg.topic}", exc=e)
            return None

    def _notify_outbox(self, sender: str):
        with self._outbox_senders_lock:
            self._outbox_senders.add(sender)
        self._outbox_event.set()

    def _outbox_worker(self):
        last_full_scan = time.monotonic()
        while not self._stop.is_set():
            self._outbox_event.wait(timeout=self._outbox_poll)
            self._outbox_event.clear()
            if self._stop.is_set():
                break
            with self._outbox_senders_lock:
                senders, self._outbox_senders = self._outbox_senders, set()
            if self._outbox_poll is not None and time.monotonic() - last_full_scan >= self._outbox_poll:
                last_full_scan = time.monotonic()
                self._process_outbox()
            elif senders:
                self._process_outbox(senders)

    def _process_outbox(self, senders: set[str] | None = None):
        dst_filter = {self.node_id, self.role, "ALL"}
        db_filter = self.default_db or None
        if senders is None:
            records = scan_all_outbox(dst_filter=dst_filter, db_filter=db_filter)
        else:
            records = read_outbox_of(senders, dst_filter=dst_filter, db_filter=db_filter)
        done: dict[str, list[int]] = {}
        for rec in records:
            node_id = Path(rec.source_db).stem
            msg = Message.build(rec.topic, rec.payload, src=node_id, dst=rec.dst, db=rec.db)
            if self._call_handler(msg) is True:
                done.setdefault(rec.source_db, []).append(rec.id)
        for db_path, ids in done.items():
            remove_outbox_batch_from(db_path, ids)

    def _create_socket(self) -> zmq.Socket:
        if self._ctx is None:
            self._ctx = zmq.Context()
        sock = self._ctx.socket(zmq.DEALER)
        sock.setsockopt(zmq.SNDTIMEO, ZMQ_SNDTIMEO_MS)
        sock.setsockopt(zmq.IMMEDIATE, 1)
        sock.setsockopt(zmq.RECONNECT_IVL_MAX, 1000)
        sock.setsockopt(zmq.IDENTITY, self.node_id.encode("utf-8"))
        return sock

    def _connect(self, port: int, stamp: tuple[int, bytes] | None = None):
        if self._dealer:
            close_socket(self._dealer)
        self._dealer = self._create_socket()
        self._dealer.connect(f"tcp://127.0.0.1:{port}")
        self._current_port = port
        self._connected_stamp = stamp
        self._left_foreign_broker = False
        self._last_recv = self._last_connect_time = time.monotonic()
        self._registered.clear()

    def _drain_inbound(self):
        dealer = self._dealer
        while dealer is not None and self._dealer is dealer:
            try:
                frames = dealer.recv_multipart(flags=zmq.NOBLOCK)
            except zmq.ZMQError:
                return
            msg = Message.from_frames(frames, with_payload=False)
            if msg is None:
                self._note_unreadable()
                continue
            try:
                msg.payload = Message.decode_payload(frames[1])
            except Exception as e:
                self._note_undecodable(msg, e)
                continue
            self._last_recv = time.monotonic()
            self._handle_received(msg)

    def _note_unreadable(self):
        if self._unreadable_warned:
            return
        self._unreadable_warned = True
        AppLogger.warning(f"IPC: {self.node_id} ignored messages it cannot read; they come from another program or version on port {self._current_port}")

    def _note_undecodable(self, msg: Message, exc: Exception):
        if msg.source in self._undecodable_sources:
            return
        self._undecodable_sources.add(msg.source)
        AppLogger.warning(f"IPC: {self.node_id} ignored {msg.topic} from {msg.source}; its payload cannot be decoded", exc=exc)

    def _ensure_connection(self):
        # A plugin holding the GIL (a model load) stops this thread while messages wait in the socket.
        # Read them first: they prove the broker is alive, and reconnecting would destroy them unread.
        self._drain_inbound()
        if self._registered.is_set():
            if time.monotonic() - self._last_recv < NODE_TIMEOUT:
                return
            AppLogger.warning(f"broker timeout (port={self._current_port}), attempting reconnect")
            self._registered.clear()

        stamp = port_file_stamp(self._port_file)
        if self._left_foreign_broker and stamp == self._left_stamp:
            return
        new_port = port_in(stamp)
        if not new_port:
            return
        if self._dealer is None:
            AppLogger.debug(f"broker announced on port {new_port}, connecting (node={self.node_id})")
            self._connect(new_port, stamp)
        elif new_port != self._current_port:
            AppLogger.debug(f"broker port changed: {self._current_port} -> {new_port}")
            self._connect(new_port, stamp)
        elif time.monotonic() - self._last_connect_time > RECONNECT_FORCE_INTERVAL:
            AppLogger.debug(f"forcing reconnect on same port {new_port}")
            self._connect(new_port, stamp)

    def _send_to_broker(self, topic: str, payload: Any = None) -> bool:
        dealer = self._dealer
        if dealer is None:
            return False
        msg = Message.build(topic, payload, src=self.node_id, dst="broker")
        try:
            dealer.send_multipart(msg.to_frames(), copy=False)
            return True
        except zmq.ZMQError as e:
            AppLogger.debug(f"send_to_broker failed ({topic}): {e}")
            return False

    def _register_payload(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "db": self.db,
            "session_id": self.session_id,
            "app": APP_ID,
            "profile": self.profile or "",
        }

    def _heartbeat_tick(self):
        self._ensure_connection()
        if self._dealer is None:
            return
        if self._registered.is_set():
            self._send_to_broker("mgmt.heartbeat")
        else:
            ok = self._send_to_broker("mgmt.register", self._register_payload())
            if not ok and not self._register_warned:
                AppLogger.warning(f"broker unreachable, retrying registration (node={self.node_id})")
                self._register_warned = True

    def _handle_received(self, msg: Message):
        if msg.request_id:
            with self._pending_lock:
                waiting = self._pending.get(msg.request_id)
            if waiting:
                try_put(waiting, msg)
                return

        if msg.topic in ("mgmt.registered", "mgmt.rejected"):
            payload = msg.payload if isinstance(msg.payload, dict) else {}
            if msg.topic == "mgmt.rejected" or not is_own_peer(payload, self.profile):
                self._leave_foreign_broker(payload)
                return
            self._registered.set()
            self._unregistered_since = None
            self._register_warned = False
            self._foreign_broker_warned = False
            AppLogger.info(f"registered as {self.node_id}")
            return

        if msg.topic == "mgmt.not_registered":
            self._registered.clear()
            return

        self._call_handler(msg)

    def _leave_foreign_broker(self, payload: dict):
        if not self._foreign_broker_warned:
            AppLogger.warning(
                f"{self.node_id}: the broker on port {self._current_port} is app={payload.get('app')!r} profile={payload.get('profile')!r}, "
                f"not this Wafer's (profile={self.profile or '-'}); disconnected until {self._port_file} is rewritten"
            )
            self._foreign_broker_warned = True
        self._registered.clear()
        if self._dealer is not None:
            close_socket(self._dealer)
        self._dealer = None
        self._current_port = 0
        self._left_foreign_broker = True
        self._left_stamp = self._connected_stamp

    def _check_broker_lost(self, now: float) -> bool:
        if self._broker_lost_timeout is None:
            return False
        if self._registered.is_set():
            self._unregistered_since = None
            return False
        if self._unregistered_since is None:
            self._unregistered_since = now
            return False
        if now - self._unregistered_since <= self._broker_lost_timeout:
            return False
        AppLogger.warning(f"broker unreachable for {self._broker_lost_timeout}s, shutting down node {self.node_id}")
        self._stop.set()
        if self._broker_lost_callback:
            try:
                self._broker_lost_callback()
            except Exception as e:
                AppLogger.warning("broker_lost callback failed", exc=e)
        return True

    def _poller_for(self, dealer: zmq.Socket | None, wants_out: bool) -> zmq.Poller:
        poller = zmq.Poller()
        self._waker.register_in(poller)
        if dealer is not None:
            poller.register(dealer, zmq.POLLIN | (zmq.POLLOUT if wants_out else 0))
        return poller

    def _poll(self, poller: zmq.Poller, deadline: float) -> dict:
        wait_ms = self._waker.poll_timeout(math.ceil(max(0.0, deadline - time.monotonic()) * 1000))
        if poller.sockets:
            return dict(poller.poll(wait_ms))
        self._stop.wait(wait_ms / 1000)
        return {}

    def _take_coalesced(self) -> list[_Frames]:
        with self._coalesce_lock:
            taken, self._coalesced = list(self._coalesced.values()), {}
            return taken

    def _io_loop(self):
        dealer: zmq.Socket | None = None
        poller: zmq.Poller | None = None
        polled_for: tuple | None = None
        next_tick = 0.0

        while not self._stop.is_set():
            now = time.monotonic()
            if now >= next_tick:
                try:
                    self._heartbeat_tick()
                except Exception as e:
                    AppLogger.warning(f"node heartbeat failed, retrying next tick (node={self.node_id})", exc=e)
                next_tick = now + HEARTBEAT_INTERVAL
                self._report_drops(now)
                if self._check_broker_lost(now):
                    break
            dealer = self._dealer
            sending = dealer is not None and self._registered.is_set()
            if (dealer, sending and bool(self._unsent)) != polled_for or poller is None:
                polled_for = (dealer, sending and bool(self._unsent))
                poller = self._poller_for(*polled_for)
            try:
                events = self._poll(poller, next_tick)
            except zmq.ZMQError as e:
                AppLogger.warning(f"node _io_loop poll error, exiting: {e}")
                break
            if self._waker.clear():
                poller = None
            if dealer is None:
                continue

            if events.get(dealer, 0) & zmq.POLLIN:
                self._drain_inbound()
            if self._dealer is not dealer or not self._registered.is_set():
                continue
            if self._send_pending(dealer):
                break

        self._leave_broker()
        self._report_drops(time.monotonic(), force=True)
        if self._ctx is not None:
            self._ctx.term()
            self._ctx = None

    def _send_pending(self, dealer: zmq.Socket) -> bool:
        """Send what is waiting; True once stop() asked to leave. A broker that takes no more keeps the rest for POLLOUT."""
        if not self._flush_unsent(dealer):
            return False
        batch, stopping = drain_queue(self._out_q, self._sentinel)
        self._unsent.extend(batch)
        self._unsent.extend(self._take_coalesced())
        self._unsent.extend(drain_queue(self._lazy_q, self._sentinel)[0])
        self._flush_unsent(dealer)
        return stopping

    def _flush_unsent(self, dealer: zmq.Socket) -> bool:
        dropped, error = 0, None
        try:
            while self._unsent:
                try:
                    dealer.send_multipart(self._unsent[0], flags=zmq.NOBLOCK, copy=False)
                except zmq.Again:
                    return False
                except zmq.ZMQError as e:
                    dropped, error = dropped + 1, e
                self._unsent.popleft()
            return True
        finally:
            if error is not None:
                self._report_send_error(dropped, error)

    def _report_send_error(self, dropped: int, error: zmq.ZMQError):
        if error.errno in (zmq.ETERM, zmq.ENOTSOCK):
            AppLogger.debug(f"node send error while stopping, dropped {dropped} message(s): {error}")
        else:
            AppLogger.warning(f"IPC: {self.node_id} send error, {dropped} message(s) dropped: {error}")

    def _leave_broker(self):
        dealer = self._dealer
        if dealer is None:
            return
        if self._registered.is_set():
            batch, _ = drain_queue(self._out_q, self._sentinel)
            self._unsent.extend(batch)
            self._unsent.extend(self._take_coalesced())
            self._unsent.extend(drain_queue(self._lazy_q, self._sentinel)[0])
            if not self._flush_unsent(dealer):
                AppLogger.info(f"node stopping with {len(self._unsent)} message(s) unsent, the broker is not taking them (node={self.node_id})")
        self._send_to_broker("mgmt.unregister")
        close_socket(dealer, linger_ms=LEAVE_LINGER_MS)
