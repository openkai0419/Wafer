from __future__ import annotations

import weakref
from typing import Any, cast
from collections.abc import Callable
import shiboken6
from PySide6 import QtCore, QtGui, QtWidgets
from .....core.profiling import profiler
from ...command.payload import CommandPayload
from .....core.common.helpers import widget_prop_bool
from ..common import is_text_entry_focused
from .sequence import KeySequence
from .runtime import KeyNameResolver
from .runtime import KeyListenerRegistry
from .combo import ComboParser, KeyChordSpec
from .chord_state import KeyBindings, KeyChordState

_E = QtCore.QEvent.Type
WATCHED_EVENTS = frozenset({_E.KeyPress, _E.KeyRelease, _E.FocusOut, _E.Hide, _E.ApplicationDeactivate, _E.WindowDeactivate})
DEACTIVATE_EVENTS = frozenset({_E.ApplicationDeactivate, _E.WindowDeactivate})
TARGET_LOSS_EVENTS = frozenset({_E.FocusOut, _E.Hide})


class KeyBindingTarget:
    key_bindings: KeyBindings | None = None
    physical_key_bindings: KeyBindings | None = None


def key_bindings_of(widget: QtWidgets.QWidget) -> KeyBindings | None:
    return widget.key_bindings if isinstance(widget, KeyBindingTarget) else None


def physical_key_bindings_of(widget: QtWidgets.QWidget) -> KeyBindings | None:
    return widget.physical_key_bindings if isinstance(widget, KeyBindingTarget) else None


class ShortcutManager(QtCore.QObject):
    _instance: ShortcutManager | None = None
    _scope_mode: str = "cursor"
    BLOCK_PARENT_SHORTCUTS_PROP: str = "block_parent_shortcuts"
    MAX_RECENT_EVENTS = 128

    def __init__(self):
        super().__init__()
        self._key_listeners = KeyListenerRegistry()
        self._consume_key_listener_ids: set[int] = set()
        self._state = KeyChordState(self.MAX_RECENT_EVENTS)
        self._active_target: weakref.ref[QtWidgets.QWidget] | None = None
        self._resolver = KeyNameResolver()
        self._parser = ComboParser(self._resolver)
        self._app_hooked = False

    @classmethod
    def instance(cls) -> ShortcutManager:
        if cls._instance is None:
            cls._instance = cls()
        if not cls._instance._app_hooked:
            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.installEventFilter(cls._instance)
                cls._instance._app_hooked = True
        return cls._instance

    @profiler.profile
    def normalize_bindings(self, bindings: dict[KeySequence, Any]) -> KeyBindings:
        norm: KeyBindings = {}
        for seq, cmd in bindings.items():
            if not seq or not cmd:
                continue
            if not isinstance(seq, KeySequence):
                raise TypeError("Key must be KeySequence")
            try:
                payload = CommandPayload.from_any(cmd)
            except Exception as e:
                raise TypeError("Shortcut payload must be CommandPayload") from e
            combo = self._parser.from_sequence(seq)
            if combo:
                norm[combo] = payload
        return norm

    def normalize_physical_bindings(self, bindings: dict[KeyChordSpec, Any]) -> KeyBindings:
        norm: KeyBindings = {}
        for spec, cmd in bindings.items():
            if not cmd:
                continue
            try:
                payload = CommandPayload.from_any(cmd)
            except Exception as e:
                raise TypeError("payload must be CommandPayload") from e
            if not isinstance(spec, (tuple, list)):
                raise TypeError("scan code spec must be tuple or list")
            combo = self._parser.from_sc_spec(spec)
            if combo:
                norm[combo] = payload
        return norm

    def get_bindings(self, widget: QtWidgets.QWidget) -> dict[str, CommandPayload]:
        return {self._resolver.format_combo(combo, pretty=True): payload for combo, payload in (key_bindings_of(widget) or {}).items()}

    def key_name(self, key: int, pretty: bool = True) -> str:
        return self._resolver.key_name(key, pretty)

    def is_key_bindable(self, key: int) -> bool:
        return self._resolver.is_key_bindable(key)

    def add_key_listener(self, widget: QtWidgets.QWidget, on_press: Callable[[int], None] | None = None, on_release: Callable[[int], None] | None = None, consume: bool = False):
        wid = id(widget)
        if consume:
            self._consume_key_listener_ids.add(wid)
        if on_press:
            self._key_listeners.add_press(wid, on_press)
        if on_release:
            self._key_listeners.add_release(wid, on_release)

    def remove_key_listeners(self, widget: QtWidgets.QWidget):
        wid = id(widget)
        self._key_listeners.remove_all(wid)
        self._consume_key_listener_ids.discard(wid)

    def eventFilter(self, obj: QtCore.QObject, event: QtCore.QEvent) -> bool:
        et = event.type()
        if et not in WATCHED_EVENTS:
            return False
        if et in DEACTIVATE_EVENTS:
            self._reset_states()
            return False
        if et in TARGET_LOSS_EVENTS:
            if self._active_target is not None and self._state.has_pressed() and self._hides_active_target(obj):
                self._reset_states()
            return False
        if not isinstance(obj, QtWidgets.QWidget):
            return False
        e = cast(QtGui.QKeyEvent, event)
        if e.isAutoRepeat():
            return False
        k = int(e.key())
        if k == QtCore.Qt.Key_unknown:
            return False
        target = self._target_widget()
        if target is None:
            return False
        wid = id(target)
        consumes = wid in self._consume_key_listener_ids
        suppress_commands = not consumes and is_text_entry_focused()
        sc = int(e.nativeScanCode())
        if not self._state.is_new((int(et), sc, k, int(e.timestamp()), wid)):
            return False
        if et == _E.KeyPress:
            self._active_target = weakref.ref(target)
            self._key_listeners.emit_press(wid, k)
            if consumes:
                return True
            if suppress_commands:
                return False
            payload = self._state.press(sc, k, e, key_bindings_of(target), physical_key_bindings_of(target))
            if payload is not None:
                self._exec(target, payload, e)
                return True
            return False
        if sc:
            payload = self._state.physical.release(sc, physical_key_bindings_of(target))
            if payload is not None and not suppress_commands:
                self._exec(target, payload, e)
            k = self._state.key_of_scan_code(sc, k)
        self._key_listeners.emit_release(wid, k)
        if consumes:
            return True
        payload = self._state.logical.release(k, key_bindings_of(target))
        if payload is not None and not suppress_commands:
            self._exec(target, payload, e)
        return False

    def _hides_active_target(self, obj: QtCore.QObject) -> bool:
        target = self._active_target() if self._active_target is not None else None
        if target is None or not shiboken6.isValid(target) or not isinstance(obj, QtWidgets.QWidget):
            return False
        return obj is target or obj.isAncestorOf(target)

    def _exec(self, target: QtWidgets.QWidget, payload: CommandPayload, event: QtGui.QKeyEvent):
        target.exec_command(payload, event=event, source="key")

    def _is_key_target(self, widget: QtWidgets.QWidget) -> bool:
        if isinstance(widget, KeyBindingTarget) and (widget.key_bindings is not None or widget.physical_key_bindings is not None):
            return True
        return self._key_listeners.has(id(widget))

    def _key_target_from(self, start: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
        w = start
        while w is not None:
            if self._is_key_target(w):
                return w
            if widget_prop_bool(w, self.BLOCK_PARENT_SHORTCUTS_PROP):
                return None
            w = w.parentWidget()
        return None

    def _target_widget(self) -> QtWidgets.QWidget | None:
        if ShortcutManager._scope_mode != "cursor":
            return self._key_target_from(QtWidgets.QApplication.focusWidget())
        modal = QtWidgets.QApplication.activeModalWidget()
        if modal is not None:
            target = self._key_target_from(QtWidgets.QApplication.focusWidget() or modal)
            if target is not None:
                return target
        return self._key_target_from(QtWidgets.QApplication.widgetAt(QtGui.QCursor.pos()))

    @classmethod
    def set_scope_mode(cls, mode: str):
        m = str(mode).strip().lower()
        if m in ("focus", "cursor"):
            cls._scope_mode = m

    @classmethod
    def scope_mode(cls) -> str:
        return cls._scope_mode

    def _reset_states(self):
        self._active_target = None
        self._state.reset()
