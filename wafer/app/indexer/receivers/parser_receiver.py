from __future__ import annotations

import time
from typing import Any

from ....core.logs import AppLogger
from ....core.profiling import profiler
from ....plugin.parser.handler import parser_resolver
from ....plugin.key_filter import KeyFilter
from ._batch_utils import BATCH_SIZE, FLUSH_DELAY, ResultBuffer, run_after, try_float
from ..db_writer import DatabaseWriter
from ..runtime.progress_aggregator import ProgressAggregator
from ..runtime.scheduler import TaskScheduler
from ..runtime.task import Task, TaskPriority

_UNSET = object()


def trigger_parser_pending(
    source_keys: dict[str, set[str]],
    writer: DatabaseWriter,
    request_dispatch=None,
):
    if not source_keys:
        return
    all_keys = set().union(*source_keys.values())
    matched = parser_resolver.parsers_for_keys(all_keys)
    if not matched:
        return
    dispatched = False
    for name in matched:
        trigger = set(parser_resolver.trigger_keys(name))
        filtered = [s for s, keys in source_keys.items() if keys & trigger]
        if not filtered:
            continue
        status_name = parser_resolver.status_name(name)
        writer.insert_pending(filtered, [status_name])
        dispatched = True
    if dispatched and request_dispatch:
        request_dispatch()


def _write_batched(writer: DatabaseWriter, data: dict[str, Any]):
    cs = data["collector_status"]
    meta = data["meta_info_entries"]
    tags = data["tag_entries"]
    delete = data["delete_entries"]
    total = max(len(cs), len(meta), len(tags))
    if total <= BATCH_SIZE:
        writer.upsert_parser_results(meta, tags, cs, delete)
        return
    for i in range(0, total, BATCH_SIZE):
        writer.upsert_parser_results(
            meta[i : i + BATCH_SIZE],
            tags[i : i + BATCH_SIZE],
            cs[i : i + BATCH_SIZE],
            delete[i : i + BATCH_SIZE] if i < len(delete) else [],
        )


def _merge_parsed(entries: list[dict[str, Any]]) -> dict[str, Any]:
    meta_info_entries: list[tuple] = []
    tag_entries: list[tuple] = []
    delete_entries: list[tuple] = []
    hash_updates: list[tuple[str, str]] = []
    source_keys: dict[str, set[str]] = {}
    collector_status_map: dict[tuple[str, str], tuple] = {}
    for e in entries:
        meta_info_entries.extend(e["meta_info_entries"])
        tag_entries.extend(e["tag_entries"])
        delete_entries.extend(e["delete_entries"])
        hash_updates.extend(e["hash_updates"])
        for source, keys in e["source_keys"].items():
            source_keys.setdefault(source, set()).update(keys)
        for cs in e["collector_status"]:
            cs_key = (cs[0], cs[1])
            prev = collector_status_map.get(cs_key)
            if prev is None or cs[2] == "ok":
                collector_status_map[cs_key] = cs
    return {
        "meta_info_entries": meta_info_entries,
        "tag_entries": tag_entries,
        "delete_entries": delete_entries,
        "hash_updates": hash_updates,
        "source_keys": source_keys,
        "collector_status": list(collector_status_map.values()),
    }


class ParserReceiver:
    def __init__(self, scheduler: TaskScheduler, writer: DatabaseWriter, progress: ProgressAggregator, on_batch_done=None):
        self._scheduler = scheduler
        self._on_batch_done = on_batch_done
        self._writer = writer
        self._progress = progress
        self._buffer = ResultBuffer(_merge_parsed)
        self._request_dispatch = None

    def set_request_dispatch(self, fn):
        self._request_dispatch = fn

    def handle_result(self, msg) -> bool:
        payload = msg.payload
        if not isinstance(payload, dict):
            AppLogger.warning(f"parse.result: invalid payload type: {type(payload)}")
            return True
        parser = payload.get("parser", "")
        ticket = None
        if self._on_batch_done:
            ticket = self._on_batch_done(parser, payload.get("batch"), payload.get("paused", []))
        results = payload.get("results", [])
        if not results:
            if ticket is not None:
                ticket.close()
        else:
            try:
                for r in results:
                    r.setdefault("parser", parser)
                parsed = _parse_batch(results)
                need_submit = self._buffer.append(parsed, len(results), ticket)
            except Exception:
                if ticket is not None:
                    ticket.close()
                raise
            if need_submit:
                self._schedule_flush()
        return True

    def _schedule_flush(self):
        run_after(FLUSH_DELAY - self._buffer.time_since_first(), self._submit_flush)

    def _submit_flush(self):
        self._scheduler.submit(
            Task.create(
                "flush_parser_results",
                priority=TaskPriority.COLLECTION,
                run=self._flush,
            )
        )

    @profiler.profile
    def _flush(self):
        data, count, tickets = self._buffer.drain()
        if not data:
            return
        try:
            impacted_sources = self._writer.update_source_hashes(data["hash_updates"])
            _write_batched(self._writer, data)
            self._progress.send_event("update")
            AppLogger.debug(f"[ParserReceiver] Flushed {count} results")

            source_keys = data["source_keys"]
            for source in impacted_sources:
                source_keys.setdefault(source, set()).add("file_hash")
            trigger_parser_pending(source_keys, self._writer, self._request_dispatch)
        finally:
            for ticket in tickets:
                ticket.close()

        if self._buffer.has_pending():
            self._schedule_flush()


def _parse_batch(results: list[dict[str, Any]]) -> dict[str, Any]:
    meta_info_entries: list[tuple] = []
    tag_entries: list[tuple] = []
    delete_entries: list[tuple] = []
    hash_updates: list[tuple[str, str]] = []
    source_keys: dict[str, set[str]] = {}
    collector_status_map: dict[tuple[str, str], tuple] = {}
    predicate_cache: dict[str, Any] = {}
    now = time.time()

    for r in results:
        source = r.get("source")
        path = r.get("path", source)
        update_hash = r.get("update_hash")
        meta_info = r.get("meta_info", {})
        tags = r.get("tags", {})
        delete_meta_keys = r.get("delete_meta_keys")
        delete_tag_keys = r.get("delete_tag_keys")
        status = r.get("status", False)
        parser = r.get("parser", "")

        if status is not None:
            s_status = "ok" if status else "fail"
            cs_key = (source, parser)
            if cs_key not in collector_status_map or s_status == "ok":
                collector_status_map[cs_key] = (source, parser, s_status, now)

        if status is None or status:
            if update_hash and source:
                hash_updates.append((source, update_hash))
            prefix = f"{parser}." if parser else ""
            keep = predicate_cache.get(parser, _UNSET)
            if keep is _UNSET:
                keep = KeyFilter.predicate(parser) if parser else None
                predicate_cache[parser] = keep
            changed_keys = source_keys.setdefault(source, set()) if source else set()
            for k, v in meta_info.items():
                if v is not None and (keep is None or keep(k)):
                    key = f"{prefix}{k}"
                    meta_info_entries.append((path, key, str(v), try_float(v)))
                    changed_keys.add(key)
            if source:
                for k, v in tags.items():
                    if v is not None and (keep is None or keep(k)):
                        key = f"{prefix}{k}"
                        tag_entries.append((source, key, str(v), try_float(v)))
                        changed_keys.add(key)
            if delete_meta_keys or delete_tag_keys:
                delete_entries.append((path, source, delete_meta_keys or [], delete_tag_keys or []))

    return {
        "meta_info_entries": meta_info_entries,
        "tag_entries": tag_entries,
        "delete_entries": delete_entries,
        "hash_updates": hash_updates,
        "source_keys": source_keys,
        "collector_status": list(collector_status_map.values()),
    }
