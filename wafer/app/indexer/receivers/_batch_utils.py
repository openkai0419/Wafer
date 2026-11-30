from __future__ import annotations

import threading
import time
from typing import Any
from collections.abc import Callable
from datetime import UTC

from ....core.logs import AppLogger

BATCH_SIZE = 900
FLUSH_DELAY = 4.0

_DATETIME_FORMATS = (
    "%Y:%m:%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y:%m:%d",
    "%Y-%m-%d",
)


def try_parse_datetime(s: str):
    from datetime import datetime

    for fmt in _DATETIME_FORMATS:
        try:
            dt = datetime.strptime(s.strip(), fmt)
            return dt.replace(tzinfo=UTC).timestamp()
        except ValueError:
            continue
    return None


def try_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (ValueError, TypeError):
        pass
    if isinstance(v, str):
        ts = try_parse_datetime(v)
        if ts is not None:
            return ts
    return None


def run_after(delay: float, fn: Callable[[], None]):
    if delay <= 0:
        fn()
        return
    timer = threading.Timer(delay, fn)
    timer.daemon = True
    timer.start()


def result_key(result: dict, plugin_field: str) -> tuple | None:
    key = (result.get("source"), result.get(plugin_field))
    try:
        hash(key)
    except TypeError:
        return None
    return key if key[0] else None


def latest_results(messages: list[list[dict]], plugin_field: str) -> list[dict]:
    keys = [[result_key(r, plugin_field) for r in results] for results in messages]
    last_message = {key: i for i, message_keys in enumerate(keys) for key in message_keys if key is not None}
    return [r for i, results in enumerate(messages) for r, key in zip(results, keys[i]) if key is None or last_message[key] == i]


class ResultBuffer:
    def __init__(self, parse: Callable[[list[dict]], dict], plugin_field: str):
        self._parse = parse
        self._plugin_field = plugin_field
        self._lock = threading.Lock()
        self._messages: list[list[dict]] = []
        self._count = 0
        self._tickets: list[Any] = []
        self._flush_scheduled = False
        self._first_append: float = 0.0

    def append(self, results: list[dict], ticket=None) -> bool:
        with self._lock:
            self._messages.append(results)
            self._count += len(results)
            if ticket is not None:
                self._tickets.append(ticket)
            if not self._flush_scheduled:
                self._flush_scheduled = True
                self._first_append = time.monotonic()
                return True
            return False

    def drain(self) -> tuple[list[list[dict]], int, list[Any]]:
        with self._lock:
            messages, count, tickets = self._messages, self._count, self._tickets
            self._messages = []
            self._tickets = []
            self._count = 0
            self._flush_scheduled = False
        return messages, count, tickets

    def parse(self, messages: list[list[dict]]) -> dict:
        latest = latest_results(messages, self._plugin_field)
        try:
            return self._parse(latest)
        except Exception:
            kept = {id(r) for r in latest}
            return self._parse([r for results in messages for r in self._parsable([r for r in results if id(r) in kept])])

    def _parsable(self, results: list[dict]) -> list[dict]:
        try:
            self._parse(results)
        except Exception as e:
            plugin = results[0].get(self._plugin_field) if results else ""
            AppLogger.warning(
                f"[ResultBuffer] Dropped {len(results)} results from {self._plugin_field} '{plugin}': the plugin returned a malformed result ({e}). Those files are collected again later.", exc=e
            )
            return []
        return results

    def time_since_first(self) -> float:
        with self._lock:
            if not self._first_append:
                return 0.0
            return time.monotonic() - self._first_append

    def has_pending(self) -> bool:
        with self._lock:
            if self._count > 0 and not self._flush_scheduled:
                self._flush_scheduled = True
                return True
            return False
