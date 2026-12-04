import itertools

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.commands.binding.key.sequence import KeySequence
from wafer.qt.commands.binding.key.shortcutmanager import ShortcutManager
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.bridge import UI
from wafer.qt.commands.command.core import CommandMeta, CommandRegistry, register_command_defs
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.commands.command.state import CommandOptionStore

KeyPress = QtCore.QEvent.Type.KeyPress
KeyRelease = QtCore.QEvent.Type.KeyRelease
NO_MOD = QtCore.Qt.KeyboardModifier.NoModifier
CTRL = QtCore.Qt.KeyboardModifier.ControlModifier

_stamps = itertools.count(1_500_000_000)


def _off_stale_ids(base):
    return type(f"_{base.__name__}OffStaleIds", (base,), {"__slots__": tuple(f"_pad{i}" for i in range(40))})


_Child = _off_stale_ids(QtWidgets.QWidget)
_Button = _off_stale_ids(QtWidgets.QPushButton)


class _Bound(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self, scope, parent=None, extras=None):
        super().__init__(parent)
        self.extras = dict(extras or {})
        self.received = []
        self.resize(120, 80)
        self.init_command_binding(scope)

    def extend_context(self, ctx, cmd, event=None, key=None, source=None):
        return dict(self.extras)

    def keyPressEvent(self, event):
        self.received.append(event.key())
        super().keyPressEvent(event)


class _Keys:
    def __init__(self, qtbot, monkeypatch):
        self.qtbot = qtbot
        self.runs = []
        self.windows = []
        self.cursor = QtCore.QPoint(-10_000, -10_000)
        monkeypatch.setattr(QtGui.QCursor, "pos", staticmethod(lambda *a: QtCore.QPoint(self.cursor)))
        monkeypatch.setattr(QtWidgets.QApplication, "widgetAt", staticmethod(self.widget_at))

    def widget_at(self, *args):
        point = args[0] if len(args) == 1 else QtCore.QPoint(*args)
        for window in self.windows:
            local = window.mapFromGlobal(point)
            if window.isVisible() and window.rect().contains(local):
                return window.childAt(local) or window
        return None

    def window(self):
        window = QtWidgets.QWidget()
        window.resize(400, 300)
        self.qtbot.addWidget(window)
        self.windows.append(window)
        return window

    def show(self, window):
        window.show()
        self.qtbot.waitExposed(window)

    def focus(self, widget):
        widget.window().activateWindow()
        widget.setFocus()
        self.qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is widget)

    def point_at(self, widget):
        self.cursor = widget.mapToGlobal(widget.rect().center())

    def commands(self, *ids):
        def recorder(cid):
            return lambda ctx: self.runs.append((cid, ctx))

        register_command_defs([CommandMeta(id=cid, display=cid, func=recorder(cid)) for cid in ids])

    def ids(self):
        return [cid for cid, _ in self.runs]

    @staticmethod
    def reset():
        app = QtWidgets.QApplication.instance()
        QtWidgets.QApplication.sendEvent(app, QtCore.QEvent(QtCore.QEvent.Type.ApplicationDeactivate))

    @staticmethod
    def send(target, kind, key, mods=NO_MOD, *, autorep=False, scan=0):
        event = QtGui.QKeyEvent(kind, key, mods, scan, 0, 0, "", autorep)
        event.setTimestamp(next(_stamps))
        QtWidgets.QApplication.sendEvent(target, event)
        return event

    def tap(self, target, key, mods=NO_MOD, *, scan=0):
        self.send(target, KeyPress, key, mods, scan=scan)
        self.send(target, KeyRelease, key, mods, scan=scan)


@pytest.fixture
def keys(qtbot, monkeypatch, tmp_path):
    reg = CommandRegistry.instance()
    prev_commands = dict(reg._commands)
    prev_store = CommandOptionStore._instance, CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore.configure(tmp_path / "opts.json")
    key_store = KeyBindingStore.instance()
    prev_key_data = key_store.get_all()
    prev_mode = ShortcutManager.scope_mode()
    ShortcutManager.set_scope_mode("cursor")
    helper = _Keys(qtbot, monkeypatch)
    helper.reset()
    yield helper
    helper.reset()
    ShortcutManager.set_scope_mode(prev_mode)
    key_store.set_all(prev_key_data)
    CommandOptionStore._instance, CommandOptionStore._default_path = prev_store
    reg._commands = prev_commands


def _bound_in_window(keys, scope="T1KeyScope", **kw):
    window = keys.window()
    widget = _Bound(scope, window, **kw)
    return window, widget


def test_cursor_mode_runs_the_parent_binding_over_an_unregistered_child(keys):
    keys.commands("t1.key.k")
    window, parent = _bound_in_window(keys)
    child = _Child(parent)
    child.setGeometry(10, 10, 50, 40)
    parent.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(child)

    keys.tap(child, QtCore.Qt.Key.Key_K)

    assert keys.ids() == ["t1.key.k"]


def test_cursor_mode_ignores_keys_when_the_cursor_is_over_nothing_bound(keys):
    keys.commands("t1.key.k")
    window, parent = _bound_in_window(keys)
    parent.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.cursor = QtCore.QPoint(-10_000, -10_000)

    keys.tap(parent, QtCore.Qt.Key.Key_K)

    assert keys.ids() == []


def test_a_scope_binding_wins_over_star_and_star_covers_other_scopes(keys):
    keys.commands("t1.key.star", "t1.key.scoped")
    KeyBindingStore.instance().set_all({KeySequence(["K"]): {"*": CommandPayload("t1.key.star"), "T1Scoped": CommandPayload("t1.key.scoped")}})
    window = keys.window()
    scoped = _Bound("T1Scoped", window)
    other = _Bound("T1Other", window)
    other.move(200, 0)
    BindingManager.instance().apply_registered()
    keys.show(window)

    keys.point_at(scoped)
    keys.tap(scoped, QtCore.Qt.Key.Key_K)
    keys.point_at(other)
    keys.tap(other, QtCore.Qt.Key.Key_K)

    assert keys.ids() == ["t1.key.scoped", "t1.key.star"]


def test_a_single_key_runs_on_release_and_the_press_reaches_the_widget(keys):
    keys.commands("t1.key.k")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(widget)

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K)
    assert keys.ids() == []
    assert widget.received == [QtCore.Qt.Key.Key_K]

    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K)
    assert keys.ids() == ["t1.key.k"]


def test_a_modifier_combo_runs_on_press_is_consumed_and_its_keys_do_not_fire_on_release(keys):
    keys.commands("t1.key.combo", "t1.key.k", "t1.key.ctrl")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings(
        {
            KeySequence(["Control", "K"]): CommandPayload("t1.key.combo"),
            KeySequence(["K"]): CommandPayload("t1.key.k"),
            KeySequence(["Control"]): CommandPayload("t1.key.ctrl"),
        }
    )
    keys.show(window)
    keys.point_at(widget)

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_Control, CTRL)
    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K, CTRL)
    assert keys.ids() == ["t1.key.combo"]
    assert QtCore.Qt.Key.Key_K not in widget.received

    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K, CTRL)
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_Control)
    assert keys.ids() == ["t1.key.combo"]


def test_a_two_key_chord_runs_on_the_second_press(keys):
    keys.commands("t1.key.chord", "t1.key.right")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings({KeySequence(["Z", "Right"]): CommandPayload("t1.key.chord"), KeySequence(["Right"]): CommandPayload("t1.key.right")})
    keys.show(window)
    keys.point_at(widget)

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_Z)
    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_Right)
    assert keys.ids() == ["t1.key.chord"]
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_Right)
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_Z)

    assert keys.ids() == ["t1.key.chord"]


def test_auto_repeat_events_are_ignored(keys):
    keys.commands("t1.key.k")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(widget)

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K, autorep=True)
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K, autorep=True)
    assert keys.ids() == []

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K)
    for _ in range(3):
        keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K, autorep=True)
        keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K, autorep=True)
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K)

    assert keys.ids() == ["t1.key.k"]


def test_no_command_runs_while_a_text_entry_has_focus(keys):
    keys.commands("t1.key.k", "t1.key.combo")
    window, widget = _bound_in_window(keys)
    edit = QtWidgets.QLineEdit(widget)
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k"), KeySequence(["Control", "K"]): CommandPayload("t1.key.combo")})
    keys.show(window)
    keys.focus(edit)
    keys.point_at(widget)

    keys.tap(edit, QtCore.Qt.Key.Key_K)
    keys.send(edit, KeyPress, QtCore.Qt.Key.Key_Control, CTRL)
    keys.send(edit, KeyPress, QtCore.Qt.Key.Key_K, CTRL)
    keys.send(edit, KeyRelease, QtCore.Qt.Key.Key_K, CTRL)
    keys.send(edit, KeyRelease, QtCore.Qt.Key.Key_Control)

    assert keys.ids() == []


def test_a_blocked_child_does_not_pass_keys_to_the_parent(keys):
    keys.commands("t1.key.k")
    window, parent = _bound_in_window(keys)
    child = UI.set_block_parent(_Child(parent))
    child.setGeometry(10, 10, 50, 40)
    parent.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)

    keys.point_at(child)
    keys.tap(child, QtCore.Qt.Key.Key_K)
    assert keys.ids() == []

    keys.cursor = parent.mapToGlobal(QtCore.QPoint(100, 70))
    keys.tap(parent, QtCore.Qt.Key.Key_K)
    assert keys.ids() == ["t1.key.k"]


def test_focus_mode_runs_the_binding_of_the_focused_side(keys):
    keys.commands("t1.key.focused", "t1.key.hovered")
    window = keys.window()
    focused = _Bound("T1Focused", window)
    hovered = _Bound("T1Hovered", window)
    hovered.move(200, 0)
    button = _Button("x", focused)
    focused.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.focused")})
    hovered.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.hovered")})
    keys.show(window)
    keys.focus(button)
    keys.point_at(hovered)

    ShortcutManager.set_scope_mode("focus")
    keys.tap(button, QtCore.Qt.Key.Key_K)
    ShortcutManager.set_scope_mode("cursor")
    keys.tap(button, QtCore.Qt.Key.Key_K)

    assert keys.ids() == ["t1.key.focused", "t1.key.hovered"]


def test_a_physical_key_binding_runs_from_the_scan_code(keys):
    keys.commands("t1.key.physical")
    KeyBindingStore.instance().set_all({KeySequence(["SC30"]): {"T1Physical": CommandPayload("t1.key.physical")}})
    window = keys.window()
    widget = _Bound("T1Physical", window)
    keys.show(window)
    keys.point_at(widget)

    keys.tap(widget, QtCore.Qt.Key.Key_B, scan=31)
    assert keys.ids() == []
    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_Q, scan=30)
    assert keys.ids() == []
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_Q, scan=30)

    assert keys.ids() == ["t1.key.physical"]


def test_a_consuming_key_listener_takes_keys_until_it_is_removed(keys):
    keys.commands("t1.key.k")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(widget)
    presses, releases = [], []
    manager = ShortcutManager()
    manager.add_key_listener(widget, on_press=presses.append, on_release=releases.append, consume=True)
    try:
        keys.tap(widget, QtCore.Qt.Key.Key_K)
        assert presses == [QtCore.Qt.Key.Key_K] and releases == [QtCore.Qt.Key.Key_K]
        assert widget.received == []
        assert keys.ids() == []
    finally:
        manager.remove_key_listeners(widget)

    keys.tap(widget, QtCore.Qt.Key.Key_K)
    assert keys.ids() == ["t1.key.k"]
    assert presses == [QtCore.Qt.Key.Key_K]


def test_application_deactivate_drops_a_held_key(keys):
    keys.commands("t1.key.k")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(widget)

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K)
    keys.reset()
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K)
    assert keys.ids() == []

    keys.tap(widget, QtCore.Qt.Key.Key_K)
    assert keys.ids() == ["t1.key.k"]


def test_hiding_the_target_drops_a_held_key(keys):
    keys.commands("t1.key.k")
    window, widget = _bound_in_window(keys)
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(widget)

    keys.send(widget, KeyPress, QtCore.Qt.Key.Key_K)
    window.hide()
    keys.show(window)
    keys.send(widget, KeyRelease, QtCore.Qt.Key.Key_K)
    assert keys.ids() == []

    keys.tap(widget, QtCore.Qt.Key.Key_K)
    assert keys.ids() == ["t1.key.k"]


def test_a_key_command_gets_the_widget_context(keys):
    keys.commands("t1.key.k")
    window, widget = _bound_in_window(keys, extras={"t1_value": 7})
    widget.set_shortcut_bindings({KeySequence(["K"]): CommandPayload("t1.key.k")})
    keys.show(window)
    keys.point_at(widget)

    keys.tap(widget, QtCore.Qt.Key.Key_K)

    [(cid, ctx)] = keys.runs
    assert ctx.get("t1_value") == 7
    assert ctx._source == "key"
    assert ctx._widget is widget
    assert ctx._scope == "T1KeyScope"
