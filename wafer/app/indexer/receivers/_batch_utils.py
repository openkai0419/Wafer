from __future__ import annotations

import threading
import time
from typing import Any
from collections.abc import Callable, Iterator
from datetime import UTC

from ....core.logs import AppLogger

ROWS_PER_WRITE = 5000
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


def merge_source_keys(into: dict[str, set[str]], source_keys: dict[str, set[str]]):
    for source, keys in source_keys.items():
        into.setdefault(source, set()).update(keys)


def result_rows(result: dict) -> int:
    return 1 + sum(len(values) for values in (result.get("meta_info"), result.get("tags")) if isinstance(values, dict))


def chunks_by_source(results: list[dict], rows_per_chunk: int = ROWS_PER_WRITE) -> Iterator[list[dict]]:
    groups: dict[object, list[dict]] = {}
    for r in results:
        source = r.get("source")
        groups.setdefault(source if isinstance(source, str) else id(r), []).append(r)
    chunk: list[dict] = []
    rows = 0
    for group in groups.values():
        group_rows = sum(map(result_rows, group))
        if chunk and rows + group_rows > rows_per_chunk:
            yield chunk
            chunk, rows = [], 0
        chunk.extend(group)
        rows += group_rows
    if chunk:
        yield chunk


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

    def parse(self, messages: list[list[dict]]) -> Iterator[dict]:
        message_of = {id(r): i for i, results in enumerate(messages) for r in results}
        for chunk in chunks_by_source(latest_results(messages, self._plugin_field)):
            try:
                yield self._parse(chunk)
            except Exception:
                by_message: dict[int, list[dict]] = {}
                for r in chunk:
                    by_message.setdefault(message_of[id(r)], []).append(r)
                yield self._parse([r for i in sorted(by_message) for r in self._parsable(by_message[i])])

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
