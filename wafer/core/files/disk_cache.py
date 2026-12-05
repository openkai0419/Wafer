from __future__ import annotations

import hashlib
import os
import tempfile
import threading
import time
from pathlib import Path
from collections.abc import Callable

from ..logs import AppLogger

TOUCH_INTERVAL_SECONDS = 3600.0


class DiskCache:
    def __init__(
        self,
        root: str | os.PathLike,
        *,
        size_limit_bytes: int,
        sweep_interval_seconds: float = 300.0,
    ):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.size_limit_bytes = size_limit_bytes
        self.sweep_interval_seconds = sweep_interval_seconds
        self._sweep_lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def path_for(self, key: str, suffix: str = "") -> Path:
        digest = hashlib.blake2b(key.encode("utf-8"), digest_size=20).hexdigest()
        return self.root / digest[:2] / f"{digest}{suffix}"

    def get_or_create(self, key: str, produce: Callable[[str], bool], suffix: str = "") -> Path | None:
        target = self.path_for(key, suffix)
        try:
            last_used = os.stat(target).st_mtime
        except FileNotFoundError:
            last_used = None
        if last_used is not None:
            if time.time() - last_used >= TOUCH_INTERVAL_SECONDS:
                _touch(target)
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        os.close(fd)
        try:
            if not produce(tmp):
                return None
            os.replace(tmp, target)
            tmp = ""
        finally:
            if tmp and os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError as e:
                    AppLogger.warning(f"[disk_cache] temp cleanup failed: {tmp} ({e})")
        _touch(target)
        self._maybe_sweep()
        return target

    def _maybe_sweep(self) -> None:
        now = time.monotonic()
        with self._sweep_lock:
            if now - self._last_sweep < self.sweep_interval_seconds:
                return
            self._last_sweep = now
        self.sweep()

    def sweep(self) -> int:
        entries = list(self._cached_files())
        total = sum(size for _, size, _ in entries)
        removed = 0
        if total > self.size_limit_bytes:
            entries.sort(key=lambda e: e[0])
            for _, size, path in entries:
                if total <= self.size_limit_bytes:
                    break
                if _unlink(path):
                    total -= size
                    removed += 1
        if removed:
            AppLogger.debug(f"[disk_cache] {self.root.name}: swept {removed} entries")
        return removed

    def _cached_files(self):
        pending = [self.root]
        while pending:
            directory = pending.pop()
            try:
                with os.scandir(directory) as it:
                    for entry in it:
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(entry.path)
                        elif not entry.name.endswith(".tmp"):
                            try:
                                st = entry.stat(follow_symlinks=False)
                            except OSError as e:
                                AppLogger.warning(f"[disk_cache] stat failed: {entry.path} ({e})")
                                continue
                            yield st.st_mtime, st.st_size, entry.path
            except OSError as e:
                AppLogger.warning(f"[disk_cache] walk error under {self.root}: {e}")


def _touch(path: Path) -> None:
    try:
        now = time.time()
        os.utime(path, (now, now))
    except OSError as e:
        AppLogger.warning(f"[disk_cache] touch failed: {path} ({e})")


def _unlink(path: str) -> int:
    try:
        os.unlink(path)
        return 1
    except FileNotFoundError:
        return 1
    except OSError as e:
        AppLogger.warning(f"[disk_cache] unlink failed: {path} ({e})")
        return 0
