from __future__ import annotations
from typing import Any
from pathlib import Path
from PySide6 import QtWidgets
from shiboken6 import isValid
from .mouse.store import MouseBindingStore
from weakref import WeakSet
from PySide6 import QtCore
from .key.store import KeyBindingStore
from .key.sequence import KeySequence
from .store_base import resolve_for_widget


class BindingManager:
    _instance: BindingManager | None = None

    def __init__(self):
        self._paths: tuple[Path, Path] | None = None
        self._store = MouseBindingStore.instance()
        self._key_store = KeyBindingStore.instance()
        self._widgets: WeakSet[QtWidgets.QWidget] = WeakSet()

    @classmethod
    def instance(cls) -> BindingManager:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def configure(cls, mouse_bindings_path: str | Path, key_bindings_path: str | Path) -> BindingManager:
        mgr = cls.instance()
        if mgr._paths is not None:
            raise RuntimeError("binding files are already configured")
        mgr._paths = (Path(mouse_bindings_path), Path(key_bindings_path))
        return mgr

    @classmethod
    def activate(cls) -> BindingManager:
        mgr = cls.instance()
        mgr._store.load_from_file(mgr.mouse_bindings_path())
        mgr._key_store.load_from_file(mgr.key_bindings_path())
        mgr.apply_registered()
        return mgr

    def apply_mouse_bindings(self, widgets: list[QtWidgets.QWidget]) -> None:
        data = self._store.get_all()
        for w in widgets:
            w.set_mouse_bindings(resolve_for_widget(data, w.binding_scope()))

    def apply_key_bindings(self, widgets: list[QtWidgets.QWidget]) -> None:
        data = self._key_store.get_all()
        for w in widgets:
            store_logical: dict[KeySequence, Any] = {}
            store_physical: dict[tuple[str | int, ...], Any] = {}
            for seq, cmd in resolve_for_widget(data, w.binding_scope()).items():
                if self._is_physical_seq(seq):
                    store_physical[seq.to_tuple()] = cmd
                else:
                    store_logical[seq] = cmd
            w.set_shortcut_bindings(store_logical)
            w.set_physical_shortcut_bindings(store_physical)

    def apply_registered(self) -> None:
        from ..command.menu_builder import CommandMenuBuilder

        CommandMenuBuilder.clear_menu_cache()
        ws = list(self._widgets)
        self.apply_mouse_bindings(ws)
        self.apply_key_bindings(ws)

    def register(self, widget: QtWidgets.QWidget) -> None:
        from .instance_registry import InstanceRegistry

        self._widgets.add(widget)
        InstanceRegistry.instance().register_inferred(widget)
        self.apply_mouse_bindings([widget])
        self.apply_key_bindings([widget])

    def scopes(self) -> list[str]:
        return sorted({w.binding_scope() for w in self._widgets if isValid(w)})

    def save(self) -> None:
        self._store.save_to_file(self.mouse_bindings_path())
        self._key_store.save_to_file(self.key_bindings_path())

    def _configured_paths(self) -> tuple[Path, Path]:
        if self._paths is None:
            raise RuntimeError("binding files are not configured: call BindingManager.configure() first")
        return self._paths

    def mouse_bindings_path(self) -> str:
        return str(self._configured_paths()[0])

    def key_bindings_path(self) -> str:
        return str(self._configured_paths()[1])

    def find_registered_ancestor(self, widget: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
        cur = widget
        while cur is not None:
            if cur in self._widgets:
                return cur
            cur = cur.parentWidget()
        return None

    def find_binding_widget_at(self, global_pos: QtCore.QPoint) -> QtWidgets.QWidget | None:
        return self.find_registered_ancestor(QtWidgets.QApplication.widgetAt(global_pos))

    def _is_physical_seq(self, seq: KeySequence) -> bool:
        parts = seq.to_tuple()
        for part in parts:
            name = str(part).upper()
            if not name.startswith("SC") or not name[2:].isdigit():
                return False
        return bool(parts)
