from __future__ import annotations

import time
from typing import Any

from ....plugin.key_filter import KeyFilter
from ....core.logs import AppLogger
from ....core.profiling import profiler
from ._batch_utils import BATCH_SIZE, FLUSH_DELAY, ResultBuffer, run_after, try_float
from ..db_writer import DatabaseWriter
from ..runtime.progress_aggregator import ProgressAggregator
from ..runtime.scheduler import TaskScheduler
from ..runtime.task import Task, TaskPriority

_UNSET = object()


def _write_batched(writer: DatabaseWriter, data: dict[str, Any]):
    cs = data["collector_status"]
    img = data["image_entries"]
    meta = data["meta_info_entries"]
    tags = data["tag_entries"]
    total = max(len(cs), len(img), len(meta), len(tags))
    if total <= BATCH_SIZE:
        writer.upsert_results(img, meta, tags, cs)
        return
    for i in range(0, total, BATCH_SIZE):
        writer.upsert_results(
            img[i : i + BATCH_SIZE],
            meta[i : i + BATCH_SIZE],
            tags[i : i + BATCH_SIZE],
            cs[i : i + BATCH_SIZE],
            cleanup=False,
        )
    writer.cleanup_source_extensions(img, cs)


def _merge_parsed(entries: list[dict[str, Any]]) -> dict[str, Any]:
    image_entries: list[tuple] = []
    meta_info_entries: list[tuple] = []
    tag_entries: list[tuple] = []
    source_keys: dict[str, set[str]] = {}
    collector_status_map: dict[tuple[str, str], tuple] = {}
    for e in entries:
        image_entries.extend(e["image_entries"])
        meta_info_entries.extend(e["meta_info_entries"])
        tag_entries.extend(e["tag_entries"])
        for source, keys in e["source_keys"].items():
            source_keys.setdefault(source, set()).update(keys)
        for cs in e["collector_status"]:
            cs_key = (cs[0], cs[1])
            prev = collector_status_map.get(cs_key)
            if prev is None or cs[2] == "ok":
                collector_status_map[cs_key] = cs
    return {
        "image_entries": image_entries,
        "meta_info_entries": meta_info_entries,
        "tag_entries": tag_entries,
        "source_keys": source_keys,
        "collector_status": list(collector_status_map.values()),
    }


class CollectorReceiver:
    def __init__(self, scheduler: TaskScheduler, writer: DatabaseWriter, progress: ProgressAggregator, on_batch_done=None):
        self._scheduler = scheduler
        self._on_batch_done = on_batch_done
        self._writer = writer
        self._progress = progress
        self._buffer = ResultBuffer(_merge_parsed)
        self._parser_request_dispatch = None
        self._parser_writer = None

    def set_parser_dispatch(self, request_dispatch, writer):
        self._parser_request_dispatch = request_dispatch
        self._parser_writer = writer

    def handle_result(self, msg) -> bool:
        payload = msg.payload
        if not isinstance(payload, dict):
            AppLogger.warning(f"collect.result: invalid payload type: {type(payload)}")
            return True
        collector = payload.get("collector", "")
        ticket = None
        if self._on_batch_done:
            ticket = self._on_batch_done(collector, payload.get("batch"), payload.get("paused", []))
        results = payload.get("results", [])
        if not results:
            if ticket is not None:
                ticket.close()
        else:
            try:
                for r in results:
                    r.setdefault("collector", collector)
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
                "flush_collection_results",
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
            _write_batched(self._writer, data)
            self._progress.send_event("update")
            AppLogger.debug(f"[Receiver] Flushed {count} results")
            if self._parser_writer:
                from .parser_receiver import trigger_parser_pending

                trigger_parser_pending(data["source_keys"], self._parser_writer, self._parser_request_dispatch)
        finally:
            for ticket in tickets:
                ticket.close()
        if self._buffer.has_pending():
            self._schedule_flush()


def _parse_batch(results: list[dict[str, Any]]) -> dict[str, Any]:
    image_entries: list[tuple] = []
    meta_info_entries: list[tuple] = []
    tag_entries: list[tuple] = []
    source_keys: dict[str, set[str]] = {}
    collector_status_map: dict[tuple[str, str], tuple] = {}
    predicate_cache: dict[str, Any] = {}
    now = time.time()

    for r in results:
        source = r.get("source")
        path = r.get("path", source)
        name = r.get("name") or None
        aspect = r.get("aspect")
        meta_info = r.get("meta_info", {})
        tags = r.get("tags", {})
        status = r.get("status", False)
        collector = r.get("collector", "")

        if status is not None:
            s_status = "ok" if status else "fail"
            cs_key = (source, collector)
            if cs_key not in collector_status_map or s_status == "ok":
                collector_status_map[cs_key] = (source, collector, s_status, now)

        if status is None or status:
            prefix = f"{collector}." if collector else ""
            keep = predicate_cache.get(collector, _UNSET)
            if keep is _UNSET:
                keep = KeyFilter.predicate(collector) if collector else None
                predicate_cache[collector] = keep
            if aspect or (path != source) or name:
                source_extension = collector if path != source else None
                image_entries.append((path, source, name, aspect, source_extension))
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

    return {
        "image_entries": image_entries,
        "meta_info_entries": meta_info_entries,
        "tag_entries": tag_entries,
        "source_keys": source_keys,
        "collector_status": list(collector_status_map.values()),
    }
