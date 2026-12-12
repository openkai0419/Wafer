import time

from PySide6 import QtCore

from ...core.profiling import profiler
from ...core.logs import AppLogger
from ...core.db.query import run_search
from ...plugin.query.composer import CONTAINED_SEPARATE, SearchComposer
from ...qt.common.rate_limit import qt_debounce
from ...qt.common.dispatcher import Dispatcher, CancelToken
from ...qt.common.thread import utility_pool
from ...plugin.query.handler import sort_registry
from ...builtins.filters import TextFilter, DirectoryFilter, ContainedFilesFilter
from ...builtins.sorts import NaturalPathSort
from .grid.items import index_paths


_DEFAULTS = {
    "keywords": "",
    "query_mode": "GLOB",
    "keyword_mode": "AND",
    "sort_by": "none",
    "ascending": True,
    "keyword_separator": ",",
    "trim_keywords": True,
    "include_subfolders": True,
    "include_contained_files": True,
    "contained_order": CONTAINED_SEPARATE,
    "auto_execute": True,
    "auto_execute_on_file_update": True,
    "auto_execute_on_meta_update": True,
}

DATABASE_UPDATING = object()


class SearchService(QtCore.QObject):
    search_started = QtCore.Signal()
    search_finished = QtCore.Signal(object, object, object, object)
    search_failed = QtCore.Signal()
    database_updating = QtCore.Signal()
    params_changed = QtCore.Signal(dict)

    CANCEL_WITHIN_SECONDS = 5.0

    def __init__(self, dbpath_getter, parent=None):
        super().__init__(parent)
        self._dbpath_getter = dbpath_getter
        self._dispatcher = Dispatcher(utility_pool)
        self._composer = SearchComposer()
        self._params = self._load_defaults()
        self._keys = None
        self._directories = None
        self._external_entries = None
        self._entries_builder = None
        self._running = None
        self._rerun_force = None
        self._rerun_by_user = False
        self._requested_force = False
        self._requested_by_user = False
        self._last_snapshot = None

    def _load_defaults(self):
        return dict(_DEFAULTS)

    @property
    def params(self):
        return dict(self._params)

    def get(self, key, default=None):
        return self._params.get(key, default)

    def set_param(self, key, value):
        if self._params.get(key) == value:
            return
        self._params[key] = value
        self.params_changed.emit({key: value})

    def set_params(self, updates):
        changed = {}
        for key, value in updates.items():
            if self._params.get(key) != value:
                self._params[key] = value
                changed[key] = value
        if changed:
            self.params_changed.emit(changed)

    def set_keys(self, keys):
        self._keys = keys

    def set_directories(self, directories):
        self._directories = directories

    def set_filter_entries(self, entries):
        self._external_entries = entries

    def set_entries_builder(self, builder):
        self._entries_builder = builder

    def reset_state(self):
        self._last_snapshot = None
        self._keys = None
        self._directories = None
        self._external_entries = None

    def _query_snapshot(self, entries=None):
        if entries is None:
            entries = self.build_filter_entries()
        entries_key = tuple((cls.NAME, repr(sorted(params.items())), op) for cls, params, op in entries)
        return (
            self._params.get("sort_by", "none"),
            self._params.get("ascending", True),
            self._params.get("contained_order", CONTAINED_SEPARATE),
            entries_key,
        )

    @profiler.profile
    def build_filter_entries(self):
        if self._entries_builder is not None:
            return self._entries_builder()
        if self._external_entries is not None:
            return self._external_entries
        text_params = {
            "keys": self._keys,
            "keywords": self._params.get("keywords", ""),
            "query_mode": self._params.get("query_mode", "GLOB"),
            "keyword_mode": self._params.get("keyword_mode", "AND"),
            "keyword_separator": self._params.get("keyword_separator", ","),
            "trim_keywords": self._params.get("trim_keywords", True),
        }
        entries = []
        entries.append((TextFilter, text_params, None))
        if self._directories:
            dir_params = {
                "directories": self._directories,
                "include_subfolders": self._params.get("include_subfolders", True),
            }
            entries.append((DirectoryFilter, dir_params, None))
        if not self._params.get("include_contained_files", True):
            entries.append((ContainedFilesFilter, {"include": False}, None))
        return entries

    @profiler.profile
    def resolve_sort(self):
        sort_name = self._params.get("sort_by", "none")
        plugin = sort_registry.get(sort_name)
        return plugin or NaturalPathSort

    def execute_if_auto(self):
        if self._params.get("auto_execute", True):
            self.execute()

    def execute(self, force=False, db_updated=False):
        self._requested_force = self._requested_force or force or db_updated
        self._requested_by_user = self._requested_by_user or not db_updated
        self._execute_requested()

    @qt_debounce(150)
    def _execute_requested(self):
        force, by_user = self._requested_force, self._requested_by_user
        self._requested_force = self._requested_by_user = False
        if force or by_user:
            self._search_now(force=force, db_updated=not by_user)

    @profiler.profile
    def _search_now(self, force=False, db_updated=False):
        AppLogger.debug("[RUNNING] SearchService.execute")
        force = force or db_updated
        filter_entries = self.build_filter_entries()
        snapshot = self._query_snapshot(filter_entries)
        running = self._running
        live = running is not None and not running.cancel.is_cancelled()
        other_db = live and running.dbpath != self._dbpath_getter()
        young = live and not db_updated and time.monotonic() - running.started < self.CANCEL_WITHIN_SECONDS
        if not force:
            if live and not other_db and snapshot == running.snapshot:
                return
            if running is None and snapshot == self._last_snapshot:
                return
        if running is None:
            self._start_search(snapshot, filter_entries, self.resolve_sort(), self._params.get("ascending", True), self._params.get("contained_order", CONTAINED_SEPARATE), not db_updated)
            return
        self._rerun_by_user = self._rerun_by_user or not db_updated
        if other_db or young:
            running.cancel.cancel()
            self._rerun_force = True
        else:
            self._rerun_force = bool(self._rerun_force) or force

    @profiler.profile
    def _start_search(self, snapshot, filter_entries, sort_plugin, ascending, contained_order, by_user):
        dbpath = self._dbpath_getter()
        running = _RunningSearch(snapshot, dbpath, by_user)
        self._running = running
        self.search_started.emit()

        def search(engine):
            paths, sources, aspects = self._composer.execute(engine, filter_entries, sort_plugin, ascending, contained_order)
            if engine.updating:
                return DATABASE_UPDATING
            return paths, sources, aspects, index_paths(paths)

        def task():
            result = None
            try:
                if not running.cancel.is_cancelled():
                    result = run_search(dbpath, search, running.cancel.is_cancelled)
            except Exception as e:
                AppLogger.error(f"Search failed: {e}. Run the search again or change the conditions.", exc=e)
            finally:
                self._dispatcher.invoke(lambda: self._on_search_exited(running, result))

        self._dispatcher.post(task, priority=7)

    @profiler.profile
    def _on_search_exited(self, running, result):
        if running is not self._running:
            return
        self._running = None
        if running.dbpath != self._dbpath_getter():
            self._rerun_force = True
            self._rerun_by_user = True
        elif not running.cancel.is_cancelled():
            if result is None:
                self.search_failed.emit()
            elif result is DATABASE_UPDATING:
                self.database_updating.emit()
            else:
                self._last_snapshot = running.snapshot
                log = AppLogger.info if running.by_user else AppLogger.debug
                log(f"Search: {len(result[0]):,} results ({time.monotonic() - running.started:.2f}s)")
                self.search_finished.emit(*result)
        if self._rerun_force is not None:
            force, by_user = self._rerun_force, self._rerun_by_user
            self._rerun_force, self._rerun_by_user = None, False
            self._search_now(force=force, db_updated=not by_user)


class _RunningSearch:
    __slots__ = ("by_user", "cancel", "dbpath", "snapshot", "started")

    def __init__(self, snapshot, dbpath, by_user):
        self.by_user = by_user
        self.cancel = CancelToken()
        self.dbpath = dbpath
        self.snapshot = snapshot
        self.started = time.monotonic()
