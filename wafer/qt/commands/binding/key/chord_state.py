from __future__ import annotations

from collections import deque

from PySide6 import QtCore, QtGui

from ...command.payload import CommandPayload
from .combo import KeyCombo, modifier_keys_from_qt

KeyBindings = dict[KeyCombo, CommandPayload]

_MODIFIER_KEYS = (int(QtCore.Qt.Key_Control), int(QtCore.Qt.Key_Shift), int(QtCore.Qt.Key_Alt), int(QtCore.Qt.Key_Meta))


class HeldKeys:
    def __init__(self):
        self.order: list[int] = []
        self.fired: set[KeyCombo] = set()
        self.consumed: set[int] = set()

    def press(self, key: int):
        if key not in self.order:
            self.order.append(key)

    def last_two(self) -> KeyCombo | None:
        return tuple(self.order[-2:]) if len(self.order) >= 2 else None

    def fire(self, combo: KeyCombo | None, bindings: KeyBindings | None) -> CommandPayload | None:
        if combo is None or not bindings or combo in self.fired:
            return None
        payload = bindings.get(combo)
        if payload is not None:
            self.fired.add(combo)
            self.consumed.update(combo)
        return payload

    def release(self, key: int, bindings: KeyBindings | None) -> CommandPayload | None:
        held = key in self.order
        payload = self.fire((key,), bindings) if held and key not in self.consumed else None
        if held:
            self.order.remove(key)
        self.fired = {combo for combo in self.fired if all(k in self.order for k in combo)}
        self.consumed.intersection_update(self.order)
        return payload

    def reset(self):
        self.order.clear()
        self.fired.clear()
        self.consumed.clear()


class KeyChordState:
    def __init__(self, max_recent_events: int = 128):
        self.logical = HeldKeys()
        self.physical = HeldKeys()
        self._max_recent_events = max_recent_events
        self._recent: deque[tuple[int, ...]] = deque()
        self._recent_set: set[tuple[int, ...]] = set()
        self._scan_code_keys: dict[int, int] = {}

    def reset(self):
        self.logical.reset()
        self.physical.reset()
        self._recent.clear()
        self._recent_set.clear()
        self._scan_code_keys.clear()

    def has_pressed(self) -> bool:
        return bool(self.logical.order or self.physical.order)

    def is_new(self, stamp: tuple[int, ...]) -> bool:
        if stamp in self._recent_set:
            return False
        self._recent.append(stamp)
        self._recent_set.add(stamp)
        while len(self._recent) > self._max_recent_events:
            self._recent_set.discard(self._recent.popleft())
        return True

    def press(self, sc: int, key: int, event: QtGui.QKeyEvent, logical: KeyBindings | None, physical: KeyBindings | None) -> CommandPayload | None:
        if sc:
            self.physical.press(sc)
            payload = self.physical.fire(self.physical.last_two(), physical)
            if payload is not None:
                return payload
            key = self._scan_code_keys.setdefault(sc, key)
        self.logical.press(key)
        return self.logical.fire(self._logical_combo(event, key), logical)

    def key_of_scan_code(self, sc: int, key: int) -> int:
        return self._scan_code_keys.pop(sc, key)

    def _logical_combo(self, event: QtGui.QKeyEvent, key: int) -> KeyCombo | None:
        if key not in _MODIFIER_KEYS:
            mods = modifier_keys_from_qt(event.modifiers())
            if mods:
                return (mods[0], key)
        return self.logical.last_two()
