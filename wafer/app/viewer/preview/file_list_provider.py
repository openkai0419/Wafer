from __future__ import annotations

from bisect import bisect_left
from enum import Enum
from pathlib import Path

from PySide6 import QtCore

from ....core.common.formatting import natural_key
from ....core.db.query import run_search
from ....core.logs import AppLogger
from ....qt.common.dispatcher import Dispatcher, CancelToken
from ....qt.common.notifier import Notifier
from ....qt.common.thread import utility_pool
from ....plugin.query.composer import CONTAINED_GROUPED_REVERSED, CONTAINED_SEPARATE, SearchComposer
from ....builtins.filters import DirectoryFilter, SourceChildrenFilter
from ....builtins.sorts import NaturalPathSort
from ....core.common.virtual_paths import display_name, is_virtual_path, source_path
from .file_model import FileViewModel
from ..grid.items import GridItemModel, index_paths


class ListMode(Enum):
    SYNC = "sync"
    FIX = "fix"
    DIR = "dir"


def gather_contained(
    paths: list[str],
    sources: list[str],
    source: str,
    members: list[str],
    anchor: str,
    reverse_inside: bool,
) -> tuple[list[str], list[str]] | None:
    rows = [i for i, s in enumerate(sources) if s == source]
    listed = [paths[i] for i in rows]
    inside = sorted({*members, *(p for p in listed if p != source)}, key=natural_key, reverse=reverse_inside)
    if not inside:
        return None
    block = [source, *inside] if source in listed else inside
    if listed == block and rows[-1] - rows[0] == len(rows) - 1:
        return None

    anchor_index = next((i for i in rows if paths[i] == anchor), rows[0] if rows else len(paths))
    rest = [i for i, s in enumerate(sources) if s != source]
    at = bisect_left(rest, anchor_index)
    return (
        [*(paths[i] for i in rest[:at]), *block, *(paths[i] for i in rest[at:])],
        [*(sources[i] for i in rest[:at]), *([source] * len(block)), *(sources[i] for i in rest[at:])],
    )


class FileListProvider(QtCore.QObject):
    GATHER_DELAY_MS = 200

    def __init__(
        self,
        file_model: FileViewModel,
        grid_items: GridItemModel,
        parent=None,
        contained_order=lambda: CONTAINED_SEPARATE,
    ):
        super().__init__(parent)
        self._file_model = file_model
        self._grid_items = grid_items
        self._contained_order = contained_order
        self._mode = ListMode.SYNC
        self._composer = SearchComposer()
        self._dispatcher = Dispatcher(utility_pool)
        self._dir_cancel: CancelToken | None = None
        self._gather_cancel: CancelToken | None = None
        self._gathering_source: str | None = None
        self._gathered_list: list[str] | None = None
        self._gathered_sources: set[str] = set()
        self._open_contained_files_as_list = False
        self._gather_timer = QtCore.QTimer(self)
        self._gather_timer.setSingleShot(True)
        self._gather_timer.timeout.connect(self._gather_current)
        file_model.pathChanged.connect(self._on_path_changed)

    @property
    def mode(self) -> ListMode:
        return self._mode

    @property
    def open_contained_files_as_list(self) -> bool:
        return self._open_contained_files_as_list

    def _sync_from_grid(self):
        self._file_model.set_items(self._grid_items.paths, self._grid_items.sources, self._grid_items.path_index)

    def set_mode(self, mode: ListMode):
        self._cancel_pending()
        self._mode = mode
        if mode == ListMode.SYNC:
            self._sync_from_grid()

    def set_open_contained_files_as_list(self, enabled: bool):
        enabled = bool(enabled)
        if self._open_contained_files_as_list == enabled:
            return
        self._open_contained_files_as_list = enabled
        if not enabled:
            self._cancel_gather()

    def save_ui_state(self) -> dict:
        return {
            "list_mode": self._mode.value,
            "open_contained_files_as_list": self._open_contained_files_as_list,
        }

    def restore_ui_state(self, state: dict) -> None:
        mode = self._mode_from_state(state.get("list_mode"))
        if mode is not None:
            self.set_mode(mode)
        if "open_contained_files_as_list" in state:
            self.set_open_contained_files_as_list(bool(state["open_contained_files_as_list"]))

    def _mode_from_state(self, value) -> ListMode | None:
        if isinstance(value, ListMode):
            return value
        if isinstance(value, str):
            value = value.removeprefix("fv.list_")
            try:
                return ListMode(value)
            except ValueError:
                return None
        return None

    def on_search_results(self, paths: list[str], sources: list[str], path_index: dict[str, int] | None = None):
        if self._mode == ListMode.SYNC:
            self._file_model.set_items(paths, sources, path_index)

    def on_file_set(self, path: str):
        self._set_file_by_mode(path)
        self._gather_timer.stop()
        self._request_gather(path)

    def _set_file_by_mode(self, path: str):
        match self._mode:
            case ListMode.SYNC:
                self._file_model.set_path(path)
            case ListMode.FIX:
                if self._file_model.paths is not self._grid_items.paths:
                    self._sync_from_grid()
                self._file_model.set_path(path)
            case ListMode.DIR:
                self._query_directory(path)
                self._file_model.set_path(path)

    def _on_path_changed(self, path):
        if self._open_contained_files_as_list:
            self._gather_timer.start(self.GATHER_DELAY_MS)

    def _gather_current(self):
        path = self._file_model.path()
        if path and is_virtual_path(path):
            self._request_gather(path)

    def _request_gather(self, path: str):
        dbpath = self._file_model.dbpath
        if not self._open_contained_files_as_list or not dbpath or self._dir_cancel is not None:
            return
        paths = self._file_model.paths
        if paths is not self._gathered_list:
            self._gathered_list = paths
            self._gathered_sources = set()
        source = source_path(path)
        if source in self._gathered_sources:
            return
        self._cancel_gather()
        self._gathered_sources.add(source)
        self._gathering_source = source
        sources = self._file_model.sources
        reverse_inside = self._contained_order() == CONTAINED_GROUPED_REVERSED
        cancel = CancelToken()
        self._gather_cancel = cancel

        def task():
            entries = [(SourceChildrenFilter, {"source": source}, None)]
            try:
                result = self._execute(dbpath, entries, NaturalPathSort, True, cancel)
            except Exception as e:
                AppLogger.warning(f"Could not read the files in {source}; the list is unchanged.", exc=e)
                Notifier.warning(f"Could not gather {display_name(source)}")
                result = None
            gathered = None if result is None or cancel.is_cancelled() else gather_contained(paths, sources, source, result[0], path, reverse_inside)
            if cancel.is_cancelled():
                return
            if gathered is None:
                self._dispatcher.invoke(lambda: self._finish_gather(cancel))
                return
            new_paths, new_sources = gathered
            path_index = index_paths(new_paths)
            self._dispatcher.invoke(lambda: self._on_gathered(paths, new_paths, new_sources, path_index, cancel))

        self._dispatcher.post(task, cancel=cancel)

    def _finish_gather(self, cancel: CancelToken):
        if self._gather_cancel is cancel:
            self._gather_cancel = None
            self._gathering_source = None

    def _on_gathered(self, base_paths: list[str], paths: list[str], sources: list[str], path_index: dict[str, int], cancel: CancelToken):
        self._finish_gather(cancel)
        if cancel.is_cancelled() or self._file_model.paths is not base_paths:
            return
        self._file_model.set_items(paths, sources, path_index)
        self._gathered_list = self._file_model.paths

    def _query_directory(self, path: str):
        self._cancel_pending()
        directory = str(Path(source_path(path)).parent)
        sort_plugin = NaturalPathSort
        ascending = True
        dbpath = self._file_model.dbpath
        if not dbpath:
            return
        cancel = CancelToken()
        self._dir_cancel = cancel

        def task():
            entries = [
                (
                    DirectoryFilter,
                    {
                        "directories": [directory],
                        "include_subfolders": False,
                    },
                    None,
                )
            ]
            try:
                result = self._execute(dbpath, entries, sort_plugin, ascending, cancel)
            except Exception as e:
                AppLogger.warning(f"Could not list the files in {directory}; the list is unchanged.", exc=e)
                Notifier.warning(f"Could not list {display_name(directory)}")
                self._dispatcher.invoke(lambda: self._finish_directory(cancel))
                return
            if not cancel.is_cancelled():
                self._dispatcher.invoke(lambda r=result: self._on_dir_ready(r, cancel))

        self._dispatcher.post(task, cancel=cancel)

    def _finish_directory(self, cancel: CancelToken):
        if self._dir_cancel is cancel:
            self._dir_cancel = None

    def _execute(self, dbpath, entries, sort_plugin, ascending, cancel: CancelToken):
        return run_search(dbpath, lambda engine: self._composer.execute(engine, entries, sort_plugin, ascending), cancel.is_cancelled)

    def _on_dir_ready(self, result, cancel):
        if cancel.is_cancelled():
            return
        self._finish_directory(cancel)
        paths, sources, _ = result
        self._file_model.set_items(paths, sources)
        current = self._file_model.path()
        if current:
            self._request_gather(current)

    def _cancel_gather(self):
        self._gather_timer.stop()
        if self._gather_cancel is not None:
            self._gather_cancel.cancel()
            self._gathered_sources.discard(self._gathering_source)
        self._gather_cancel = None
        self._gathering_source = None

    def _cancel_pending(self):
        if self._dir_cancel and not self._dir_cancel.is_cancelled():
            self._dir_cancel.cancel()
        self._dir_cancel = None
        self._cancel_gather()
