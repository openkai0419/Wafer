import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.commands.binding.key import shortcutmanager as sm_mod
from wafer.qt.commands.binding.key.sequence import KeySequence
from wafer.qt.commands.binding.key.shortcutmanager import ShortcutManager
from wafer.qt.commands.command.payload import CommandPayload


@pytest.fixture(params=["focus", "cursor"])
def bound_widget(request, qtbot, monkeypatch):
    prev_mode = ShortcutManager.scope_mode()
    ShortcutManager.set_scope_mode(request.param)
    ShortcutManager()
    manager = ShortcutManager._global
    window = QtWidgets.QWidget()
    qtbot.addWidget(window)
    widget = QtWidgets.QWidget(window)
    widget.setFocusPolicy(QtCore.Qt.StrongFocus)
    other = QtWidgets.QLabel("toast", window)
    window.show()
    window.activateWindow()
    widget.setFocus()
    qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is widget)
    manager.set_bindings(widget, {KeySequence(["K"]): CommandPayload("test.k", {})})
    manager._reset_states()
    monkeypatch.setattr(sm_mod, "is_text_entry_focused", lambda: False)
    runs = []
    if request.param == "cursor":
        monkeypatch.setattr(manager, "_resolve_target_widget_id_cursor", lambda: id(widget))
    monkeypatch.setattr(manager, "_exec", lambda wid, payload, event=None: runs.append(payload.id))
    yield manager, window, widget, other, runs
    manager._keymap.pop(id(widget), None)
    manager._widget_refs.pop(id(widget), None)
    manager._invalidate_targets_cache()
    manager._reset_states()
    ShortcutManager.set_scope_mode(prev_mode)


def _press_release(manager, widget, between=None):
    manager.eventFilter(widget, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_K, QtCore.Qt.NoModifier))
    if between is not None:
        between()
    manager.eventFilter(widget, QtGui.QKeyEvent(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_K, QtCore.Qt.NoModifier))


def test_single_key_fires_on_release(bound_widget):
    manager, _, widget, _, runs = bound_widget
    _press_release(manager, widget)
    assert runs == ["test.k"]


def test_an_unrelated_widget_hiding_keeps_the_pressed_key(bound_widget):
    manager, _, widget, other, runs = bound_widget
    _press_release(manager, widget, lambda: manager.eventFilter(other, QtCore.QEvent(QtCore.QEvent.Hide)))
    assert runs == ["test.k"]


def test_the_binding_window_hiding_drops_the_pressed_key(bound_widget):
    manager, window, widget, _, runs = bound_widget
    _press_release(manager, widget, lambda: manager.eventFilter(window, QtCore.QEvent(QtCore.QEvent.Hide)))
    assert runs == []


def test_hide_and_focus_out_do_not_call_widget_at(bound_widget, monkeypatch):
    manager, window, widget, other, runs = bound_widget
    calls = []
    monkeypatch.setattr(QtWidgets.QApplication, "widgetAt", staticmethod(lambda *a: calls.append(a)))
    manager.eventFilter(other, QtCore.QEvent(QtCore.QEvent.FocusOut))
    manager.eventFilter(window, QtCore.QEvent(QtCore.QEvent.Hide))
    assert calls == []


def _key(manager, widget, event_type, key, stamp):
    e = QtGui.QKeyEvent(event_type, key, QtCore.Qt.NoModifier)
    e.setTimestamp(stamp)
    manager.eventFilter(widget, e)


def test_another_bound_widget_hiding_mid_chord_keeps_the_chord(bound_widget):
    manager, window, widget, _, runs = bound_widget
    sibling = QtWidgets.QWidget(window)
    manager.set_bindings(sibling, {KeySequence(["Q"]): CommandPayload("test.q", {})})
    manager.set_bindings(widget, {KeySequence(["Z", "Right"]): CommandPayload("chord", {}), KeySequence(["Right"]): CommandPayload("single", {})})
    manager._reset_states()
    _key(manager, widget, QtCore.QEvent.KeyPress, QtCore.Qt.Key_Z, 1)
    manager.eventFilter(sibling, QtCore.QEvent(QtCore.QEvent.Hide))
    _key(manager, widget, QtCore.QEvent.KeyPress, QtCore.Qt.Key_Right, 2)
    _key(manager, widget, QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Right, 3)
    _key(manager, widget, QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Z, 4)
    assert runs == ["chord"]
    manager._keymap.pop(id(sibling), None)
    manager._widget_refs.pop(id(sibling), None)


def test_hide_after_a_bound_widget_is_destroyed_keeps_held_keys(bound_widget):
    manager, window, widget, other, runs = bound_widget
    doomed = QtWidgets.QWidget(window)
    manager.set_bindings(doomed, {KeySequence(["Q"]): CommandPayload("test.q", {})})
    wid = id(doomed)
    doomed.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    _press_release(manager, widget, lambda: manager.eventFilter(other, QtCore.QEvent(QtCore.QEvent.Hide)))
    assert runs == ["test.k"]
    manager._keymap.pop(wid, None)
    manager._widget_refs.pop(wid, None)
    manager._invalidate_targets_cache()
