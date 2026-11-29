from __future__ import annotations
import contextlib
import json
import socket
import threading
import time
from pathlib import Path
from queue import Empty, Full, Queue
from typing import Any

import zmq

from ..logs import debug_non_recursive
from ..common.paths import profile_data_root, resolve_data_path
from ..common.profile import current_profile, same_profile


class Priority:
    HIGH = 0
    MID = 1
    LOW = 2


HEARTBEAT_INTERVAL = 1
HEARTBEAT_TIMEOUT = 3
NODE_TIMEOUT = 5
BROKER_IDLE_POLL_MS = 1000
DEFAULT_PORT = 57556
EPHEMERAL_PORT_MIN = 49152
EPHEMERAL_PORT_END = 65536
BROKER_QUEUE_MAX = 1000
NODE_QUEUE_MAX = 200
RECONNECT_FORCE_INTERVAL = 5.0
BROKER_LOST_TIMEOUT = 20
ZMQ_SNDTIMEO_MS = 800
ZMQ_RCVTIMEO_MS = 800
PORT_FILE_REPLACE_RETRIES = 20
PORT_FILE_REPLACE_RETRY_SEC = 0.05
APP_ID = "wafer"

_PORT_FILE = Path(resolve_data_path("ipc/broker.json"))
CURRENT_PROFILE = object()


def resolve_profile(profile: str | None | object) -> str | None:
    return current_profile() if profile is CURRENT_PROFILE else profile


def peer_identity(payload: dict) -> tuple[Any, Any]:
    if "app" not in payload:
        return APP_ID, ""
    return payload.get("app"), payload.get("profile")


def is_own_peer(payload: dict, profile: str | None) -> bool:
    app, peer_profile = peer_identity(payload)
    return app == APP_ID and isinstance(peer_profile, str) and same_profile(peer_profile, profile)


def port_file_for(profile: str | None) -> Path:
    if same_profile(profile, current_profile()):
        return _PORT_FILE
    return profile_data_root(profile) / "ipc" / "broker.json"


def tune_socket(sock: zmq.Socket) -> None:
    for opt, val in ((zmq.SNDTIMEO, ZMQ_SNDTIMEO_MS), (zmq.RCVTIMEO, ZMQ_RCVTIMEO_MS)):
        try:
            sock.setsockopt(opt, val)
        except Exception as e:
            from ..logs import AppLogger

            AppLogger.debug(f"tune_socket setsockopt failed: {e}")


def close_socket(sock: zmq.Socket) -> None:
    try:
        sock.setsockopt(zmq.LINGER, 0)
    except Exception as e:
        from ..logs import AppLogger

        AppLogger.debug(f"close_socket LINGER failed: {e}")
    try:
        sock.close()
    except Exception as e:
        from ..logs import AppLogger

        AppLogger.debug(f"close_socket close failed: {e}")


def try_put(q: Queue, item: Any, label: str = "") -> None:
    try:
        q.put_nowait(item)
    except Full:
        with contextlib.suppress(Empty):
            q.get_nowait()
        try:
            q.put_nowait(item)
        except Full:
            return
        debug_non_recursive(f"zmq queue eviction: {label} (size={q.maxsize})")


def drain_queue(q: Queue, sentinel: object) -> tuple[list[Any], bool]:
    out: list[Any] = []
    seen = False
    while True:
        try:
            x = q.get_nowait()
        except Empty:
            break
        if x is sentinel:
            seen = True
            break
        out.append(x)
    return out, seen


class Waker:
    def __init__(self):
        self._reader, self._writer = socket.socketpair()
        self._reader.setblocking(False)
        self._writer.setblocking(False)
        self._lock = threading.Lock()
        self._signalled = False
        self._closed = False

    def fileno(self) -> int:
        return self._reader.fileno()

    def wake(self) -> None:
        with self._lock:
            if self._signalled or self._closed:
                return
            self._signalled = True
            try:
                self._writer.send(b"\x00")
            except OSError as e:
                self._signalled = False
                debug_non_recursive(f"waker could not signal the IO loop: {e}")

    def clear(self) -> None:
        with self._lock:
            if not self._signalled or self._closed:
                return
            try:
                while self._reader.recv(64):
                    pass
            except BlockingIOError:
                pass
            except OSError as e:
                debug_non_recursive(f"waker could not drain its signal: {e}")
            self._signalled = False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._reader.close()
            self._writer.close()


def write_broker_port(port: int, *, port_file: Path | None = None):
    path = port_file if port_file is not None else _PORT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"port": port}))
    for _ in range(PORT_FILE_REPLACE_RETRIES):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            time.sleep(PORT_FILE_REPLACE_RETRY_SEC)
    tmp.replace(path)


_unreadable_port_files: set[Path] = set()


def _note_unreadable(path: Path, error: OSError) -> None:
    if path in _unreadable_port_files:
        return
    _unreadable_port_files.add(path)
    from ..logs import AppLogger

    AppLogger.debug(f"{path} cannot be read yet, so the broker port is not available yet: {error}")


def _note_readable(path: Path) -> None:
    _unreadable_port_files.discard(path)


def read_broker_port(timeout: float = 5.0, *, port_file: Path | None = None) -> int | None:
    path = port_file if port_file is not None else _PORT_FILE
    end = time.time() + timeout
    while True:
        try:
            data = json.loads(path.read_text())
            port = int(data["port"])
            _note_readable(path)
            return port
        except (FileNotFoundError, json.JSONDecodeError, KeyError, ValueError):
            pass
        except OSError as e:
            _note_unreadable(path, e)
        if time.time() > end:
            return None
        time.sleep(0.1)


def port_file_stamp(port_file: Path) -> tuple[int, bytes] | None:
    try:
        stamp = port_file.stat().st_mtime_ns, port_file.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as e:
        _note_unreadable(port_file, e)
        return None
    _note_readable(port_file)
    return stamp


def remove_broker_port(*, port_file: Path | None = None):
    path = port_file if port_file is not None else _PORT_FILE
    try:
        path.unlink(missing_ok=True)
    except Exception as e:
        from ..logs import AppLogger

        AppLogger.debug(f"remove_broker_port failed: {e}")
