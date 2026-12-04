import itertools

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.binding.mouse.store import MouseBindingStore
from wafer.qt.commands.binding.mouse.types import ClickType, ModifierKey, MouseActionKey, MouseButton
from wafer.qt.commands.command.core import CommandMeta, CommandRegistry, DropAcceptRegistry, register_command_defs
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.commands.command.state import CommandOptionStore

Press = QtCore.QEvent.Type.MouseButtonPress
Release = QtCore.QEvent.Type.MouseButtonRelease
DblClick = QtCore.QEvent.Type.MouseButtonDblClick
Move = QtCore.QEvent.Type.MouseMove
LMB = QtCore.Qt.MouseButton.LeftButton
RMB = QtCore.Qt.MouseButton.RightButton
MMB = QtCore.Qt.MouseButton.MiddleButton
NO_BTN = QtCore.Qt.MouseButton.NoButton
NO_MOD = QtCore.Qt.KeyboardModifier.NoModifier
CTRL = QtCore.Qt.KeyboardModifier.ControlModifier
SHIFT = QtCore.Qt.KeyboardModifier.ShiftModifier
SCOPE = "T1MouseScope"

_stamps = itertools.count(1_600_000_000)


class _Bound(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self, scope=SCOPE, parent=None, *, use_existing_events=False, enable_drops=False):
        super().__init__(parent)
        self.own_events = []
        self.resize(200, 200)
        self.init_command_binding(scope, enable_drops=enable_drops, use_existing_events=use_existing_events)

    def mousePressEvent(self, event):
        self.own_events.append("press")
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        self.own_events.append("wheel")
        super().wheelEvent(event)


class _Mouse:
    def __init__(self, qtbot, monkeypatch):
        self.qtbot = qtbot
        self.runs = []
        self.windows = []
        monkeypatch.setattr(QtWidgets.QApplication, "widgetAt", staticmethod(self.widget_at))

    def widget_at(self, *args):
        point = args[0] if len(args) == 1 else QtCore.QPoint(*args)
        for window in self.windows:
            local = window.mapFromGlobal(point)
            if window.isVisible() and window.rect().contains(local):
                return window.childAt(local) or window
        return None

    def widget(self, scope=SCOPE, **kw):
        widget = _Bound(scope, **kw)
        self.qtbot.addWidget(widget)
        self.windows.append(widget)
        widget.show()
        self.qtbot.waitExposed(widget)
        self.release_leftovers(widget)
        return widget

    def release_leftovers(self, widget):
        outside = (-5000, -5000)
        for button in (LMB, RMB, MMB):
            self.mouse(widget, Press, button, button, outside)
            self.mouse(widget, Release, button, NO_BTN, outside)

    def commands(self, *ids):
        def recorder(cid):
            return lambda ctx: self.runs.append((cid, ctx))

        register_command_defs([CommandMeta(id=cid, display=cid, func=recorder(cid)) for cid in ids])

    def ids(self):
        return [cid for cid, _ in self.runs]

    @staticmethod
    def bind(mapping):
        MouseBindingStore.instance().set_all({key: {SCOPE: CommandPayload(cid)} for key, cid in mapping.items()})
        BindingManager.instance().apply_registered()

    @staticmethod
    def mouse(widget, kind, button, buttons, pos=(50, 50), mods=NO_MOD):
        local = QtCore.QPointF(*pos)
        event = QtGui.QMouseEvent(kind, local, QtCore.QPointF(widget.mapToGlobal(local)), button, buttons, mods)
        event.setTimestamp(next(_stamps))
        QtWidgets.QApplication.sendEvent(widget, event)
        return event

    def click(self, widget, button, pos=(50, 50), mods=NO_MOD):
        self.mouse(widget, Press, button, button, pos, mods)
        self.mouse(widget, Release, button, NO_BTN, pos, mods)

    def double_click(self, widget, button, pos=(50, 50)):
        self.click(widget, button, pos)
        self.mouse(widget, DblClick, button, button, pos)
        self.mouse(widget, Release, button, NO_BTN, pos)

    @staticmethod
    def wheel(widget, angle_y, buttons=NO_BTN, mods=NO_MOD, pos=(50, 50)):
        local = QtCore.QPointF(*pos)
        event = QtGui.QWheelEvent(
            local,
            QtCore.QPointF(widget.mapToGlobal(local)),
            QtCore.QPoint(0, 0),
            QtCore.QPoint(0, angle_y),
            buttons,
            mods,
            QtCore.Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        event.setTimestamp(next(_stamps))
        QtWidgets.QApplication.sendEvent(widget, event)
        return event


@pytest.fixture
def mouse(qtbot, monkeypatch, tmp_path):
    reg = CommandRegistry.instance()
    prev_commands = dict(reg._commands)
    prev_store = CommandOptionStore._instance, CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore.configure(tmp_path / "opts.json")
    acceptors = DropAcceptRegistry.instance()
    prev_acceptors = {k: list(v) for k, v in acceptors._acceptors.items()}
    mouse_store = MouseBindingStore.instance()
    prev_mouse_data = mouse_store.get_all()
    yield _Mouse(qtbot, monkeypatch)
    mouse_store.set_all(prev_mouse_data)
    acceptors._acceptors = prev_acceptors
    CommandOptionStore._instance, CommandOptionStore._default_path = prev_store
    reg._commands = prev_commands


def _key(button, click, held=(), mods=()):
    return MouseActionKey(button, click, held, mods)


def test_a_click_runs_on_release(mouse):
    mouse.commands("t1.mouse.click")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click"})
    w = mouse.widget()

    mouse.mouse(w, Press, LMB, LMB)
    assert mouse.ids() == []
    mouse.mouse(w, Release, LMB, NO_BTN)

    assert mouse.ids() == ["t1.mouse.click"]
    assert mouse.runs[0][1]._source == "mouse"


def test_a_double_click_without_a_double_binding_runs_the_single_binding(mouse):
    mouse.commands("t1.mouse.click")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click"})
    w = mouse.widget()

    mouse.double_click(w, LMB)

    assert mouse.ids() == ["t1.mouse.click", "t1.mouse.click"]


def test_a_double_click_with_a_double_binding_runs_it_after_the_first_click(mouse):
    mouse.commands("t1.mouse.click", "t1.mouse.double")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click", _key(MouseButton.LEFT, ClickType.DOUBLE): "t1.mouse.double"})
    w = mouse.widget()

    mouse.double_click(w, LMB)

    assert mouse.ids() == ["t1.mouse.click", "t1.mouse.double"]


def test_a_held_binding_suppresses_the_next_click_of_the_held_button_once(mouse):
    mouse.commands("t1.mouse.menu", "t1.mouse.held_wheel")
    mouse.bind(
        {
            _key(MouseButton.RIGHT, ClickType.SINGLE): "t1.mouse.menu",
            _key(MouseButton.NONE, ClickType.WHEEL_DOWN, (MouseButton.RIGHT,)): "t1.mouse.held_wheel",
        }
    )
    w = mouse.widget()

    mouse.mouse(w, Press, RMB, RMB)
    mouse.wheel(w, -120, buttons=RMB)
    mouse.mouse(w, Release, RMB, NO_BTN)
    assert mouse.ids() == ["t1.mouse.held_wheel"]

    mouse.click(w, RMB)
    assert mouse.ids() == ["t1.mouse.held_wheel", "t1.mouse.menu"]


def test_one_wheel_event_runs_once_with_its_step_count(mouse):
    mouse.commands("t1.mouse.up", "t1.mouse.down")
    mouse.bind({_key(MouseButton.NONE, ClickType.WHEEL_UP): "t1.mouse.up", _key(MouseButton.NONE, ClickType.WHEEL_DOWN): "t1.mouse.down"})
    w = mouse.widget()

    mouse.wheel(w, 240)
    mouse.wheel(w, -120)

    assert [(cid, ctx.wheel_steps) for cid, ctx in mouse.runs] == [("t1.mouse.up", 2), ("t1.mouse.down", 1)]


def test_ctrl_wheel_resolves_the_binding_with_the_ctrl_modifier(mouse):
    mouse.commands("t1.mouse.up", "t1.mouse.zoom")
    mouse.bind({_key(MouseButton.NONE, ClickType.WHEEL_UP): "t1.mouse.up", _key(MouseButton.NONE, ClickType.WHEEL_UP, (), (ModifierKey.CTRL,)): "t1.mouse.zoom"})
    w = mouse.widget()

    mouse.wheel(w, 120, mods=CTRL)
    mouse.wheel(w, 120)

    assert mouse.ids() == ["t1.mouse.zoom", "t1.mouse.up"]


def test_moving_past_the_threshold_runs_the_drag_command_instead_of_the_click(mouse):
    phases = []
    register_command_defs(
        [
            CommandMeta(
                id="t1.mouse.drag",
                display="Drag",
                category="drag",
                drag_callbacks={phase: (lambda ctx, p=phase: phases.append((p, ctx.get("phase")))) for phase in ("start", "move", "end")},
            )
        ]
    )
    mouse.commands("t1.mouse.click")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click", _key(MouseButton.LEFT, ClickType.DRAG_START): "t1.mouse.drag"})
    w = mouse.widget()

    mouse.mouse(w, Press, LMB, LMB, (10, 10))
    mouse.mouse(w, Move, NO_BTN, LMB, (12, 11))
    assert phases == []
    mouse.mouse(w, Move, NO_BTN, LMB, (100, 100))
    mouse.mouse(w, Move, NO_BTN, LMB, (120, 110))
    mouse.mouse(w, Release, LMB, NO_BTN, (120, 110))

    assert phases == [("start", "start"), ("move", "move"), ("move", "move"), ("end", "end")]
    assert mouse.ids() == []

    mouse.click(w, LMB)
    assert mouse.ids() == ["t1.mouse.click"]


def test_a_moved_press_is_not_a_click_even_without_a_drag_binding(mouse):
    mouse.commands("t1.mouse.click")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click"})
    w = mouse.widget()

    mouse.mouse(w, Press, LMB, LMB, (10, 10))
    mouse.mouse(w, Move, NO_BTN, LMB, (100, 100))
    mouse.mouse(w, Release, LMB, NO_BTN, (100, 100))
    assert mouse.ids() == []

    mouse.click(w, LMB)
    assert mouse.ids() == ["t1.mouse.click"]


@pytest.mark.parametrize(("use_existing_events", "reaches_widget"), [(False, False), (True, True)])
def test_use_existing_events_decides_whether_the_widget_sees_mouse_events(mouse, use_existing_events, reaches_widget):
    mouse.commands("t1.mouse.click", "t1.mouse.up")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click", _key(MouseButton.NONE, ClickType.WHEEL_UP): "t1.mouse.up"})
    w = mouse.widget(use_existing_events=use_existing_events)
    w.own_events.clear()

    mouse.click(w, LMB)
    mouse.wheel(w, 120)
    mouse.wheel(w, -120)

    assert mouse.ids() == ["t1.mouse.click", "t1.mouse.up"]
    assert w.own_events == (["press", "wheel", "wheel"] if reaches_widget else [])


def _drop_commands(mouse, accept):
    calls = []

    def callbacks(name):
        return {phase: (lambda ctx, p=phase: calls.append((name, p))) for phase in ("enter", "move", "leave", "drop")}

    register_command_defs(
        [
            CommandMeta(id="t1.mouse.drop_copy", display="Copy", category="drop", target_widgets=[SCOPE], drop_acceptor=lambda event, scope: accept, drop_callbacks=callbacks("copy")),
            CommandMeta(id="t1.mouse.drop_move", display="Move", category="drop", target_widgets=[SCOPE], drop_callbacks=callbacks("move")),
        ]
    )
    mouse.bind({_key(MouseButton.NONE, ClickType.DROP): "t1.mouse.drop_copy", _key(MouseButton.NONE, ClickType.DROP, (), (ModifierKey.SHIFT,)): "t1.mouse.drop_move"})
    return calls


def _mime():
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(__file__)])
    return mime


def test_an_accepted_drop_switches_commands_when_the_modifier_changes(mouse):
    calls = _drop_commands(mouse, accept=True)
    w = mouse.widget(enable_drops=True)
    mime = _mime()
    copy = QtCore.Qt.DropAction.CopyAction

    enter = QtGui.QDragEnterEvent(QtCore.QPoint(20, 20), copy, mime, LMB, NO_MOD)
    QtWidgets.QApplication.sendEvent(w, enter)
    enter_accepted = enter.isAccepted()
    QtWidgets.QApplication.sendEvent(w, QtGui.QDragMoveEvent(QtCore.QPoint(30, 30), copy, mime, LMB, NO_MOD))
    QtWidgets.QApplication.sendEvent(w, QtGui.QDragMoveEvent(QtCore.QPoint(40, 40), copy, mime, LMB, SHIFT))
    drop = QtGui.QDropEvent(QtCore.QPointF(40, 40), copy, mime, LMB, SHIFT)
    QtWidgets.QApplication.sendEvent(w, drop)
    drop_result = (drop.isAccepted(), drop.dropAction() == QtCore.Qt.DropAction.IgnoreAction)

    assert enter_accepted is True
    assert calls == [("copy", "enter"), ("copy", "move"), ("copy", "leave"), ("move", "enter"), ("move", "move"), ("move", "drop")]
    assert drop_result == (True, True)


def test_a_drop_the_acceptor_refuses_is_ignored(mouse):
    calls = _drop_commands(mouse, accept=False)
    w = mouse.widget(enable_drops=True)

    enter = QtGui.QDragEnterEvent(QtCore.QPoint(20, 20), QtCore.Qt.DropAction.CopyAction, _mime(), LMB, NO_MOD)
    QtWidgets.QApplication.sendEvent(w, enter)
    enter_accepted = enter.isAccepted()
    if enter_accepted:
        QtWidgets.QApplication.sendEvent(w, QtGui.QDragLeaveEvent())

    assert enter_accepted is False
    assert calls == []
