from __future__ import annotations

import os
import secrets
import stat
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypeVar

from ..logs import AppLogger
from .paths import STAGING_SUFFIX

_IN_USE_TIMEOUT = 1.0
_IN_USE_RETRY = 0.01
MAX_NAME_UNITS = 255

T = TypeVar("T")


def retry_while_in_use(fn: Callable[[], T]) -> T:
    deadline = time.monotonic() + _IN_USE_TIMEOUT
    while True:
        try:
            return fn()
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(_IN_USE_RETRY)


def cut_to_utf16_units(text: str, limit: int) -> str:
    used = 0
    for index, char in enumerate(text):
        used += 2 if ord(char) > 0xFFFF else 1
        if used > limit:
            return text[:index]
    return text


def staging_path(path: str | Path) -> Path:
    target = Path(path)
    tail = f".{secrets.token_hex(4)}{STAGING_SUFFIX}"
    return target.with_name(cut_to_utf16_units(target.name, MAX_NAME_UNITS - len(tail)) + tail)


def unlink_even_if_read_only(path: str | Path) -> None:
    try:
        os.unlink(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE)
        os.unlink(path)


def discard_staged(staged: str | Path) -> None:
    if not os.path.lexists(staged):
        return
    try:
        retry_while_in_use(lambda: unlink_even_if_read_only(staged))
    except OSError as e:
        AppLogger.warning(f"an unfinished file is left at {staged}; delete it once the other program releases it", exc=e)


@contextmanager
def staged_path(path: str | Path, *, overwrite: bool = True) -> Iterator[Path]:
    target = Path(path)
    staged = staging_path(target)
    publish = os.replace if overwrite else os.rename
    try:
        yield staged
        if os.path.lexists(staged):
            retry_while_in_use(lambda: publish(staged, target))
    except BaseException:
        discard_staged(staged)
        raise


def write_bytes_atomic(path: str | Path, data: bytes) -> None:
    _write_atomic(path, data, "wb")


def write_text_atomic(path: str | Path, text: str) -> None:
    _write_atomic(path, text, "w", encoding="utf-8")


def _write_atomic(path: str | Path, data: str | bytes, mode: str, **open_kwargs) -> None:
    os.makedirs(os.path.dirname(os.fspath(path)) or ".", exist_ok=True)
    with staged_path(path) as staged, open(staged, mode, **open_kwargs) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
