from __future__ import annotations

from bisect import bisect_left
from enum import Enum
from pathlib import Path

from PySide6 import QtCore

from ....core.common.formatting import natural_key
from ....core.db.query import run_search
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
    inside = sorted({*members, *(p for p in listed if p != source)}, key=lambda p: (natural_key(p), p), reverse=reverse_inside)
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
        self._gather_queue: list[tuple[str, str]] = []
        self._gathered_sources: set[str] = set()
        self._held_steps: list[tuple[int, bool]] = []
        self._open_contained_files_as_list = False
        file_model.pathChanged.connect(self._on_path_changed)

    @property
    def mode(self) -> ListMode:
        return self._mode

    @property
    def open_contained_files_as_list(self) -> bool:
        return self._open_contained_files_as_list

    @property
    def is_gathering(self) -> bool:
        return self._gather_cancel is not None

    def _sync_from_grid(self):
        self._replace_list(self._grid_items.paths, self._grid_items.sources, self._grid_items.path_index)

    def _replace_list(self, paths: list[str], sources: list[str], path_index: dict[str, int] | None = None):
        self._cancel_gather()
        self._file_model.set_items(paths, sources, path_index)

    def set_mode(self, mode: ListMode):
        self._mode = mode

        def replace():
            self._cancel_pending()
            if mode == ListMode.SYNC:
                self._sync_from_grid()

        self._replace_keeping_the_shown_archive(replace)

    def _replace_keeping_the_shown_archive(self, replace):
        current = self._file_model.path()
        source = source_path(current) if current else None
        gathered = source in self._gathered_sources
        replace()
        if gathered and (current in self._file_model.path_index or source in self._file_model.path_index):
            self._request_gather(current)
        self._move_held_steps()

    def set_open_contained_files_as_list(self, enabled: bool):
        enabled = bool(enabled)
        if self._open_contained_files_as_list == enabled:
            return
        self._open_contained_files_as_list = enabled
        if not enabled:
            self._cancel_gather()
            self._move_held_steps()
        elif current := self._file_model.path():
            self._request_gather(current)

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
        if self._mode != ListMode.SYNC:
            return
        self._replace_keeping_the_shown_archive(lambda: self._replace_list(paths, sources, path_index))

    def on_file_set(self, path: str):
        self._held_steps.clear()
        self._set_file_by_mode(path)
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

    def navigate(self, offset: int, loop: bool = False) -> str | None:
        if self.is_gathering:
            self._held_steps.append((offset, loop))
            return None
        return self._file_model.move_current_by(offset, loop)

    def _move_held_steps(self):
        while self._held_steps and not self.is_gathering:
            self._file_model.move_current_by(*self._held_steps.pop(0))

    def _on_path_changed(self, path):
        if path and is_virtual_path(path):
            self._request_gather(path)

    def _request_gather(self, path: str):
        if not self._open_contained_files_as_list or not self._file_model.dbpath or self._dir_cancel is not None:
            return
        source = source_path(path)
        if source in self._gathered_sources:
            return
        self._gathered_sources.add(source)
        self._gather_queue.append((source, path))
        self._start_next_gather()

    def _start_next_gather(self):
        dbpath = self._file_model.dbpath
        if self.is_gathering or not self._gather_queue or not dbpath:
            return
        source, anchor = self._gather_queue.pop(0)
        paths = self._file_model.paths
        sources = self._file_model.sources
        reverse_inside = self._contained_order() == CONTAINED_GROUPED_REVERSED
        cancel = CancelToken()
        self._gather_cancel = cancel

        def task():
            entries = [(SourceChildrenFilter, {"source": source}, None)]
            try:
                result = self._execute(dbpath, entries, NaturalPathSort, True, cancel)
            except Exception as e:
                Notifier.warning(f"Could not gather {display_name(source)}", detail=f"{source}; the list is unchanged", exc=e)
                result = None
            gathered = None if result is None or cancel.is_cancelled() else gather_contained(paths, sources, source, result[0], anchor, reverse_inside)
            if cancel.is_cancelled():
                return
            if gathered is None:
                self._dispatcher.invoke(lambda: self._finish_gather(cancel))
                return
            new_paths, new_sources = gathered
            path_index = index_paths(new_paths)
            self._dispatcher.invoke(lambda: self._on_gathered(cancel, source, anchor, paths, new_paths, new_sources, path_index))

        self._dispatcher.post(task, cancel=cancel)

    def _finish_gather(self, cancel: CancelToken):
        if self._gather_cancel is not cancel:
            return
        self._gather_cancel = None
        self._start_next_gather()
        self._move_held_steps()

    def _on_gathered(self, cancel: CancelToken, source: str, anchor: str, base_paths: list[str], paths: list[str], sources: list[str], path_index: dict[str, int]):
        if self._gather_cancel is not cancel:
            return
        if self._file_model.paths is base_paths:
            self._file_model.set_items(paths, sources, path_index)
        else:
            self._gather_queue.insert(0, (source, anchor))
        self._finish_gather(cancel)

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
                Notifier.warning(f"Could not list {display_name(directory)}", detail=f"{directory}; the list is unchanged", exc=e)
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
        self._replace_list(paths, sources)
        current = self._file_model.path()
        if current:
            self._request_gather(current)

    def _cancel_gather(self):
        if self._gather_cancel is not None:
            self._gather_cancel.cancel()
        self._gather_cancel = None
        self._gather_queue.clear()
        self._gathered_sources.clear()

    def _cancel_pending(self):
        if self._dir_cancel and not self._dir_cancel.is_cancelled():
            self._dir_cancel.cancel()
        self._dir_cancel = None
        self._cancel_gather()
