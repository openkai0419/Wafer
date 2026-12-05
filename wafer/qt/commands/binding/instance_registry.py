from __future__ import annotations

from typing import Any
import weakref

from PySide6 import QtCore
from shiboken6 import isValid


class InstanceRegistry:
    _instance: InstanceRegistry | None = None

    def __init__(self):
        self._by_name: dict[str, list[Any]] = {}

    @classmethod
    def instance(cls) -> InstanceRegistry:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def infer_name(self, instance: Any) -> str | None:
        if instance is None:
            return None
        if hasattr(instance, "binding_scope") and callable(instance.binding_scope):
            n = instance.binding_scope()
            if n:
                return str(n)
        n = getattr(instance, "name", None)
        return str(n) if n else None

    def is_valid(self, instance: Any) -> bool:
        if instance is None:
            return False
        if isinstance(instance, QtCore.QObject):
            return isValid(instance)
        return True

    def _wrap(self, obj: Any) -> Any:
        try:
            return weakref.ref(obj)
        except TypeError:
            return obj

    def _unwrap(self, entry: Any) -> Any:
        if isinstance(entry, weakref.ReferenceType):
            return entry()
        return entry

    def register(self, name: str, instance: Any) -> None:
        if not name:
            raise ValueError("name is required")
        if instance is None:
            raise ValueError("instance is required")
        self._by_name.setdefault(str(name), []).append(self._wrap(instance))

    def register_inferred(self, instance: Any) -> None:
        n = self.infer_name(instance)
        if n:
            self.register(n, instance)

    def get_all(self, name: str) -> list[Any]:
        if not name:
            return []
        k = str(name)
        xs = self._by_name.get(k)
        if not xs:
            return []
        out: list[Any] = []
        kept: list[Any] = []
        for entry in xs:
            v = self._unwrap(entry)
            if v is None:
                continue
            if not self.is_valid(v):
                continue
            out.append(v)
            kept.append(entry)
        if len(kept) != len(xs):
            self._by_name[k] = kept
        return out

    def get_one(self, name: str) -> Any:
        xs = self.get_all(name)
        return xs[0] if xs else None

    def get_host_window(self) -> Any:
        return self.get_one("MainWindow") or self.get_one("WebUIWindow")

    def resolve_node(self):
        for name in ("MainWindow", "Tray"):
            inst = self.get_one(name)
            if inst is not None:
                node = getattr(inst, "_node", None)
                if node is not None:
                    return node
        return None
