from __future__ import annotations

from typing import Any
from collections.abc import Callable
from PySide6 import QtCore, QtGui
from .....core.logs import AppLogger

KeySpec = int | str


class KeyListenerRegistry:
    def __init__(self):
        self._press: dict[int, list[Callable[..., None]]] = {}
        self._release: dict[int, list[Callable[..., None]]] = {}

    def add_press(self, wid: int, cb: Callable[..., None]):
        lst = self._press.setdefault(int(wid), [])
        if cb not in lst:
            lst.append(cb)

    def add_release(self, wid: int, cb: Callable[..., None]):
        lst = self._release.setdefault(int(wid), [])
        if cb not in lst:
            lst.append(cb)

    def emit_press(self, wid: int, *args: Any):
        for cb in list(self._press.get(int(wid), []) or []):
            try:
                cb(*args)
            except Exception as e:
                AppLogger.warning(f"key press listener failed: {getattr(cb, '__name__', str(cb))}", exc=e)

    def emit_release(self, wid: int, *args: Any):
        for cb in list(self._release.get(int(wid), []) or []):
            try:
                cb(*args)
            except Exception as e:
                AppLogger.warning(f"key release listener failed: {getattr(cb, '__name__', str(cb))}", exc=e)

    def remove_all(self, wid: int):
        self._press.pop(int(wid), None)
        self._release.pop(int(wid), None)

    def has(self, wid: int) -> bool:
        return wid in self._press or wid in self._release


KEY_NAME_ALIASES = {
    "Ctrl": "Control",
    "Win": "Meta",
    "Cmd": "Meta",
    "Enter": "Return",
    "Esc": "Escape",
    "Del": "Delete",
    "Ins": "Insert",
    "PgUp": "PageUp",
    "PgDown": "PageDown",
}

PRETTY_KEY_NAMES = {
    "Control": "Ctrl",
    "Meta": "Win",
    "Return": "Enter",
    "Escape": "Esc",
    "Delete": "Del",
    "Insert": "Ins",
    "PageUp": "PgUp",
    "PageDown": "PgDown",
    "Space": "Space",
}

_SYMBOL_KEY_NAMES = (
    "Minus",
    "Equal",
    "BracketLeft",
    "BracketRight",
    "Backslash",
    "Semicolon",
    "Apostrophe",
    "Comma",
    "Period",
    "Slash",
    "Plus",
    "Asterisk",
    "At",
    "QuoteLeft",
    "AsciiTilde",
    "Underscore",
    "Ampersand",
    "NumberSign",
    "Dollar",
    "Percent",
    "AsciiCircum",
    "ParenLeft",
    "ParenRight",
    "BraceLeft",
    "BraceRight",
    "Bar",
    "Question",
    "Exclam",
    "Colon",
    "Less",
    "Greater",
)

_K = QtCore.Qt.Key
BINDABLE_KEYS = frozenset(
    [getattr(_K, f"Key_{chr(i)}") for i in range(ord("A"), ord("Z") + 1)]
    + [getattr(_K, f"Key_{i}") for i in range(10)]
    + [k for k in (getattr(_K, f"Key_F{i}", None) for i in range(1, 25)) if k is not None]
    + [_K.Key_Shift, _K.Key_Control, _K.Key_Alt, _K.Key_Meta]
    + [_K.Key_Up, _K.Key_Down, _K.Key_Left, _K.Key_Right, _K.Key_Home, _K.Key_End, _K.Key_PageUp, _K.Key_PageDown, _K.Key_Insert, _K.Key_Delete]
    + [_K.Key_Space, _K.Key_Tab, _K.Key_Return, _K.Key_Enter, _K.Key_Backspace, _K.Key_Escape]
    + [k for k in (getattr(_K, f"Key_{sym}", None) for sym in _SYMBOL_KEY_NAMES) if k is not None]
)


class KeyNameResolver:
    def to_key_code(self, token: KeySpec) -> int:
        if isinstance(token, int):
            return token
        norm = self.normalize_token(str(token))
        return getattr(QtCore.Qt.Key, f"Key_{norm}", 0)

    def normalize_token(self, t: str) -> str:
        return KEY_NAME_ALIASES.get(t, t)

    def is_key_bindable(self, key: int) -> bool:
        return key in BINDABLE_KEYS

    def key_name(self, key: int, pretty: bool = False) -> str:
        name = QtGui.QKeySequence(key).toString()
        if pretty:
            return PRETTY_KEY_NAMES.get(name, name)
        if key in BINDABLE_KEYS and self.to_key_code(name) != key:
            return QtCore.Qt.Key(key).name.removeprefix("Key_")
        return name

    def format_combo(self, combo: tuple[int, ...], pretty: bool = False) -> str:
        return "+".join(self.key_name(k, pretty) for k in combo)
