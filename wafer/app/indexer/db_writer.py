from __future__ import annotations

import os
from pathlib import Path
from collections import defaultdict
from collections.abc import Callable, Sequence

from ...core.db.file_db import FileDB
from ...core.common.hashes import FULL_HASH_LENGTH, HASH_FAILED, fast_signature_hash, full_hash
from ...core.logs import AppLogger
from ...core.common.paths import normalize_path
from ...core.profiling import profiler


class DatabaseWriter:
    def __init__(self, db_path: str | Path):
        self._db = FileDB(db_path)
        self._pending_listener: Callable[[dict[str, int]], None] | None = None

    @property
    def db(self) -> FileDB:
        return self._db

    def watch_pending(self, listener: Callable[[dict[str, int]], None]) -> None:
        self._pending_listener = listener

    def _report_pending(self, counts: dict[str, int]) -> None:
        if counts and self._pending_listener is not None:
            self._pending_listener(counts)

    def start(self):
        self._db.start()

    def close(self):
        self._db.close()

    def initialize(self):
        self._db.initialize_database()

    @profiler.profile
    def delete_sources(self, paths: Sequence[str]):
        impacted = self._db.delete_sources_by_paths(paths)
        self._db.try_checkpoint("PASSIVE")
        self._retrigger_hash_group(impacted)

    @profiler.profile
    def delete_source_trees(self, paths: Sequence[str]):
        impacted = self._db.delete_sources_by_path_prefixes(paths)
        self._db.try_checkpoint("PASSIVE")
        self._retrigger_hash_group(impacted)

    def _retrigger_hash_group(self, sources: Sequence[str]):
        if not sources:
            return
        from .receivers.parser_receiver import trigger_parser_pending

        trigger_parser_pending({source: {"file_hash"} for source in sources}, self)
        AppLogger.debug(f"[DB] Re-triggered file_hash parsers for {len(sources)} sources sharing a deleted hash")

    @profiler.profile
    def rename_paths(self, pairs: Sequence[tuple[str, str]]) -> list[str]:
        missing = self._db.rename_paths(pairs)
        self._db.try_checkpoint("PASSIVE")
        return missing

    @profiler.profile
    def infer_moved_sources(self, deleted_paths: Sequence[str], candidate_paths: Sequence[str]) -> list[tuple[str, str]]:
        old_paths = [normalize_path(path) for path in deleted_paths if path]
        new_paths = [normalize_path(path) for path in candidate_paths if path]
        if not old_paths or not new_paths:
            return []
        old_signatures = self._db.load_source_signatures(old_paths)
        if not old_signatures:
            return []

        old_by_signature: dict[tuple[str, int | None], list[str]] = defaultdict(list)
        full_hash_by_size: dict[int | None, set[bool]] = defaultdict(set)
        for path, (file_hash, size) in old_signatures.items():
            if file_hash and file_hash != HASH_FAILED:
                old_by_signature[(file_hash, size)].append(path)
                full_hash_by_size[size].add(len(file_hash) == FULL_HASH_LENGTH)

        new_by_signature: dict[tuple[str, int | None], list[str]] = defaultdict(list)
        for path in new_paths:
            try:
                stat_result = os.stat(path)
            except OSError:
                continue
            if not os.path.isfile(path):
                continue
            for use_full_hash in full_hash_by_size.get(stat_result.st_size, ()):
                file_hash = full_hash(path) if use_full_hash else fast_signature_hash(path, stat_result.st_size, 256)
                if file_hash and file_hash != HASH_FAILED:
                    new_by_signature[(file_hash, stat_result.st_size)].append(path)

        pairs = self._pair_sources_by_signature(old_by_signature, new_by_signature)
        if pairs:
            AppLogger.debug(f"watcher inferred move: {len(pairs)} files")
        return pairs

    @staticmethod
    def _pair_sources_by_signature(old_by_signature: dict[tuple[str, int | None], list[str]], new_by_signature: dict[tuple[str, int | None], list[str]]) -> list[tuple[str, str]]:
        pairs: list[tuple[str, str]] = []
        for signature, old_group in old_by_signature.items():
            new_group = new_by_signature.get(signature, [])
            if not new_group:
                continue
            pairs.extend(DatabaseWriter._pair_unique_by_name(old_group, new_group))
            used_old = {old for old, _ in pairs}
            used_new = {new for _, new in pairs}
            remaining_old = [path for path in old_group if path not in used_old]
            remaining_new = [path for path in new_group if path not in used_new]
            if len(remaining_old) == 1 and len(remaining_new) == 1:
                pairs.append((remaining_old[0], remaining_new[0]))
        return pairs

    @staticmethod
    def _pair_unique_by_name(old_group: list[str], new_group: list[str]) -> list[tuple[str, str]]:
        old_by_name: dict[str, list[str]] = defaultdict(list)
        new_by_name: dict[str, list[str]] = defaultdict(list)
        for path in old_group:
            old_by_name[Path(path).name].append(path)
        for path in new_group:
            new_by_name[Path(path).name].append(path)
        pairs: list[tuple[str, str]] = []
        for name, old_paths in old_by_name.items():
            new_paths = new_by_name.get(name, [])
            if len(old_paths) == 1 and len(new_paths) == 1:
                pairs.append((old_paths[0], new_paths[0]))
        return pairs

    @profiler.profile
    def upsert_sources(self, source_entries, image_entries, meta_info_entries=()):
        self._db.upsert_basic_sources(source_entries, image_entries, meta_info_entries)
        self._db.try_checkpoint("PASSIVE")

    @profiler.profile
    def update_source_hashes(self, hash_updates: Sequence[tuple[str, str]]) -> list[str]:
        impacted = self._db.update_source_hashes(hash_updates)
        if impacted:
            self._db.try_checkpoint("PASSIVE")
        return impacted

    @profiler.profile
    def upsert_results(self, image_entries, meta_info_entries, tag_entries, collector_status_entries, *, cleanup: bool = True):
        self._db.upsert_collection_results(
            image_entries,
            meta_info_entries,
            tag_entries,
            collector_status_entries,
            cleanup=cleanup,
        )
        self._db.try_checkpoint("PASSIVE")

    @profiler.profile
    def cleanup_source_extensions(self, image_entries, collector_status_entries):
        self._db.cleanup_source_extension_children(image_entries, collector_status_entries)
        self._db.try_checkpoint("PASSIVE")

    @profiler.profile
    def insert_pending(self, sources, collectors):
        self._report_pending(self._db.insert_pending_collection(sources, collectors))

    @profiler.profile
    def mark_dispatched(self, sources, collector):
        self._db.mark_dispatched(sources, collector)

    @profiler.profile
    def unmark_dispatched(self, sources, collector):
        self._db.unmark_dispatched(sources, collector)

    @profiler.profile
    def mark_collected(self, sources, collector):
        self._db.mark_collected(sources, collector)

    @profiler.profile
    def reset_stale(self, collectors, keep=None) -> dict[str, list[str]]:
        return self._db.reset_stale_dispatched(collectors, keep)

    @profiler.profile
    def delete_orphans(self):
        self._db.delete_orphan_records()

    @profiler.profile
    def reset_collection(self, collector: str | None = None, sources=None, prefixes=None, keys=None, *, delete: bool = False, re_collect: bool = True) -> tuple[int, int, int, dict[str, int]]:
        result = self._db.reset_collection(collector, sources, prefixes, keys, delete=delete, re_collect=re_collect)
        self._db.try_checkpoint("PASSIVE")
        self._report_pending(result[3])
        return result

    @profiler.profile
    def delete_all_sources(self) -> int:
        result = self._db.delete_all_sources()
        self._db.try_checkpoint("PASSIVE")
        return result

    @profiler.profile
    def apply_user_kv(self, paths, upserts, deletes, *, scope: str = "tag", lock_only: bool = False, renames=None):
        result = self._db.apply_user_kv(
            paths,
            upserts,
            deletes,
            scope=scope,
            lock_only=lock_only,
            renames=renames,
        )
        self._db.try_checkpoint("PASSIVE")
        return result

    @profiler.profile
    def convert_key_scope(self, key: str, to_scope: str):
        result = self._db.convert_key_scope(key, to_scope)
        self._db.try_checkpoint("PASSIVE")
        return result

    @profiler.profile
    def upsert_parser_results(self, meta_info_entries, tag_entries, collector_status_entries, delete_entries=()):
        self._db.upsert_collection_results(
            [],
            meta_info_entries,
            tag_entries,
            collector_status_entries,
            cleanup=False,
        )
        if delete_entries:
            self._db.delete_meta_and_tags_by_keys(delete_entries)
        self._db.try_checkpoint("PASSIVE")

    @profiler.profile
    def checkpoint(self, mode: str = "PASSIVE"):
        self._db.try_checkpoint(mode)
