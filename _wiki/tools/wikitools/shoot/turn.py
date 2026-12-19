"""One shoot at a time: the debug Wafer of the wiki and its photo folder are shared by every worktree, and a shoot that starts
stops the debug Wafer it finds running. Each shoot takes its turn on a lock file first and waits while another holds it."""

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from wafer.core.logs import AppLogger
from wafer.core.platform.window_lock import OWNER_READ_SIZE, WindowLock

POLL = 5.0


def owner_of(lock: Path) -> dict | None:
    """The shoot that holds (or last held) `lock`: its pid, checkout and start time."""
    try:
        with open(lock, "rb", buffering=0) as f:
            data = json.loads(f.read(OWNER_READ_SIZE) or "null")
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


@contextmanager
def turn(checkout: Path, lock: Path) -> Iterator[None]:
    """Holds `lock` for the body, waiting first while another shoot holds it (Ctrl + C leaves). The OS lets go of the lock
    when its process ends however it ends, so a shoot that died leaves no turn behind."""
    waiting_for = None
    while (held := WindowLock.acquire_path(str(lock))) is None:
        if (owner := owner_of(lock)) != waiting_for:
            who = f"the shoot of {owner.get('checkout')} (started {owner.get('started')}, pid {owner.get('pid')})" if owner else "another shoot"
            AppLogger.info(f"[wiki] waiting for {who} to end")
            waiting_for = owner
        time.sleep(POLL)
    try:
        os.lseek(held.fd, 0, os.SEEK_SET)
        os.write(held.fd, json.dumps({"pid": os.getpid(), "checkout": str(checkout), "started": time.strftime("%Y-%m-%d %H:%M:%S")}).encode())
        yield
    finally:
        held.release()
