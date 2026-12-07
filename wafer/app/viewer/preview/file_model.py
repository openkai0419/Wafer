from __future__ import annotations

from PySide6 import QtCore

from ....core.common.virtual_paths import source_path
from ....core.profiling import profiler
from ..grid.items import as_list, index_paths


class FileViewModel(QtCore.QObject):
    itemsChanged = QtCore.Signal()
    currentIndexChanged = QtCore.Signal(object)
    pathChanged = QtCore.Signal(object)

    def __init__(self, dbpath_getter=None, parent=None):
        super().__init__(parent)
        self.paths: list[str] = []
        self.sources: list[str] = []
        self._current_index: int | None = None
        self._display_path: str | None = None
        self.path_index: dict[str, int] = {}
        self._dbpath_getter = dbpath_getter

    @property
    def dbpath(self) -> str | None:
        if self._dbpath_getter is not None:
            return self._dbpath_getter()
        return None

    def _normalize_lengths(self):
        n = len(self.paths)
        if len(self.sources) != n:
            self.sources = (self.sources[:n] + [""] * n)[:n]

    @profiler.profile
    def set_items(self, paths: list[str] | None, sources: list[str] | None, path_index: dict[str, int] | None = None):
        self.paths = as_list(paths)
        self.sources = as_list(sources)
        self._normalize_lengths()
        self.path_index = index_paths(self.paths) if path_index is None else path_index
        self._current_index = self.path_index.get(self._display_path)
        self.itemsChanged.emit()
        self.currentIndexChanged.emit(self._current_index)

    def count(self) -> int:
        return len(self.paths)

    def path(self) -> str | None:
        return self._display_path

    def source(self) -> str | None:
        return self.source_at(self._current_index) or (source_path(self._display_path) if self._display_path else None)

    def index_of_path(self, path: str) -> int | None:
        return self.path_index.get(path)

    def path_at(self, index: int | None) -> str | None:
        if index is None:
            return None
        if 0 <= index < len(self.paths):
            return self.paths[index]
        return None

    def source_at(self, index: int | None) -> str | None:
        if index is None:
            return None
        if 0 <= index < len(self.sources) and self.sources[index]:
            return self.sources[index]
        path = self.path_at(index)
        return source_path(path) if path else None

    def _clamp_index(self, index: int | None) -> int | None:
        if index is None:
            return None
        if not self.paths:
            return None
        return max(0, min(index, len(self.paths) - 1))

    def current_index(self) -> int | None:
        return self._current_index

    @profiler.profile
    def set_current_index(self, index: int | None):
        index = self._clamp_index(index)
        if index == self._current_index:
            return
        old_path = self._display_path
        self._current_index = index
        self._display_path = self.path_at(index)
        self.currentIndexChanged.emit(self._current_index)
        if self._display_path != old_path:
            self.pathChanged.emit(self._display_path)

    @profiler.profile
    def set_path(self, path: str | None):
        if not path:
            return
        if path == self._display_path:
            return
        old_path = self._display_path
        self._display_path = path
        idx = self.index_of_path(path)
        if idx is not None:
            self._current_index = idx
        else:
            insert_pos = (self._current_index + 1) if self._current_index is not None else len(self.paths)
            self.paths = [*self.paths[:insert_pos], path, *self.paths[insert_pos:]]
            self.sources = [*self.sources[:insert_pos], source_path(path), *self.sources[insert_pos:]]
            self.path_index = index_paths(self.paths)
            self._current_index = insert_pos
        self.currentIndexChanged.emit(self._current_index)
        if path != old_path:
            self.pathChanged.emit(path)

    def next_index(self, index: int | None = None, step: int = 1, loop: bool = False) -> int | None:
        if not self.paths:
            return None
        if index is None:
            index = self._current_index
        if index is None:
            return 0 if self.paths else None
        nxt = index + max(1, step)
        if nxt < len(self.paths):
            return nxt
        return 0 if loop else len(self.paths) - 1

    def prev_index(self, index: int | None = None, step: int = 1, loop: bool = False) -> int | None:
        if not self.paths:
            return None
        if index is None:
            index = self._current_index
        if index is None:
            return 0 if self.paths else None
        prv = index - max(1, step)
        if prv >= 0:
            return prv
        return len(self.paths) - 1 if loop else 0

    @profiler.profile
    def move_current_next(self, step: int = 1, loop: bool = False) -> str | None:
        i = self.next_index(step=step, loop=loop)
        self.set_current_index(i)
        return self.path_at(i)

    @profiler.profile
    def move_current_prev(self, step: int = 1, loop: bool = False) -> str | None:
        i = self.prev_index(step=step, loop=loop)
        self.set_current_index(i)
        return self.path_at(i)

    def move_current_by(self, offset: int, loop: bool = False) -> str | None:
        if offset < 0:
            return self.move_current_prev(step=-offset, loop=loop)
        return self.move_current_next(step=offset, loop=loop)
