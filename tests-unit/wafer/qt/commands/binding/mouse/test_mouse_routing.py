import gc
import itertools
import weakref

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

    def contextMenuEvent(self, event):
        self.own_events.append("context")
        super().contextMenuEvent(event)


class _Unbound(QtWidgets.QWidget, CommandBindingMixin):
    pass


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
        return self.adopt(_Bound(scope, **kw))

    def adopt(self, widget):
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
    def bind_scoped(mapping):
        data = {}
        for (scope, key), cid in mapping.items():
            data.setdefault(key, {})[scope] = CommandPayload(cid)
        MouseBindingStore.instance().set_all(data)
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


ALL_CLICKS = {
    _key(MouseButton.LEFT, ClickType.SINGLE): "L",
    _key(MouseButton.RIGHT, ClickType.SINGLE): "R",
    _key(MouseButton.MIDDLE, ClickType.SINGLE): "M",
    _key(MouseButton.LEFT, ClickType.SINGLE, (MouseButton.RIGHT,)): "L+R",
    _key(MouseButton.RIGHT, ClickType.SINGLE, (MouseButton.LEFT,)): "R+L",
    _key(MouseButton.LEFT, ClickType.DOUBLE): "LL",
    _key(MouseButton.RIGHT, ClickType.DOUBLE): "RR",
}


def _press(button, buttons=None):
    return (Press, button, button if buttons is None else buttons)


def _release(button, buttons=NO_BTN):
    return (Release, button, buttons)


@pytest.mark.parametrize(
    ("steps", "expected"),
    [
        pytest.param([_press(LMB), _release(LMB)], ["L"], id="left_click"),
        pytest.param([_press(RMB), _release(RMB)], ["R"], id="right_click"),
        pytest.param([_press(MMB), _release(MMB)], ["M"], id="middle_click"),
        pytest.param([_press(RMB), _press(LMB, LMB | RMB), _release(LMB, RMB), _release(RMB)], ["L+R"], id="right_hold_left_click"),
        pytest.param([_press(LMB), _press(RMB, LMB | RMB), _release(RMB, LMB), _release(LMB)], ["R+L"], id="left_hold_right_click"),
        pytest.param([_press(RMB), _press(LMB, LMB | RMB), _release(RMB, LMB), _release(LMB)], ["R+L"], id="right_hold_left_press_right_released_first"),
        pytest.param([_press(LMB), _press(RMB, LMB | RMB), _release(LMB, RMB), _release(RMB)], ["L+R"], id="left_hold_right_press_left_released_first"),
        pytest.param([_press(RMB), _release(RMB), _press(LMB), _release(LMB)], ["R", "L"], id="right_then_left"),
        pytest.param([_press(LMB), _release(LMB), _press(RMB), _release(RMB)], ["L", "R"], id="left_then_right"),
        pytest.param([_press(LMB), _release(LMB)] * 3, ["L", "L", "L"], id="three_left_clicks"),
    ],
)
def test_button_sequences_run_the_matching_click_and_leave_nothing_behind(mouse, steps, expected):
    mouse.commands(*ALL_CLICKS.values())
    mouse.bind(ALL_CLICKS)
    w = mouse.widget()

    for kind, button, buttons in steps:
        mouse.mouse(w, kind, button, buttons)
    assert mouse.ids() == expected

    mouse.runs.clear()
    mouse.click(w, LMB)
    mouse.click(w, RMB)
    assert mouse.ids() == ["L", "R"]


def test_unbound_button_combinations_change_nothing(mouse):
    mouse.commands("L")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "L"})
    w = mouse.widget()

    mouse.click(w, RMB)
    mouse.mouse(w, Press, RMB, RMB)
    mouse.mouse(w, Press, LMB, LMB | RMB)
    mouse.mouse(w, Release, LMB, RMB)
    mouse.mouse(w, Release, RMB, NO_BTN)
    assert mouse.ids() == []

    mouse.click(w, LMB)
    assert mouse.ids() == ["L"]


def test_a_click_with_a_modifier_runs_the_modifier_binding(mouse):
    mouse.commands("L", "ctrl+L")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "L", _key(MouseButton.LEFT, ClickType.SINGLE, (), (ModifierKey.CTRL,)): "ctrl+L"})
    w = mouse.widget()

    mouse.click(w, LMB, mods=CTRL)
    mouse.click(w, LMB)

    assert mouse.ids() == ["ctrl+L", "L"]


def test_a_double_click_falling_back_to_the_single_binding_is_a_fallback_run(mouse):
    mouse.commands("t1.mouse.click")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "t1.mouse.click"})
    w = mouse.widget()

    mouse.double_click(w, LMB)

    assert [ctx._source for _, ctx in mouse.runs] == ["mouse", "mouseFallback"]
    assert all(ctx._widget is w for _, ctx in mouse.runs)


def test_a_release_outside_any_bound_widget_runs_nothing_and_uses_up_a_suppressed_click(mouse):
    mouse.commands("R", "held_wheel")
    mouse.bind({_key(MouseButton.RIGHT, ClickType.SINGLE): "R", _key(MouseButton.NONE, ClickType.WHEEL_DOWN, (MouseButton.RIGHT,)): "held_wheel"})
    w = mouse.widget()

    mouse.mouse(w, Press, RMB, RMB)
    mouse.wheel(w, -120, buttons=RMB)
    mouse.mouse(w, Release, RMB, NO_BTN, (-5000, -5000))
    assert mouse.ids() == ["held_wheel"]

    mouse.click(w, RMB)
    assert mouse.ids() == ["held_wheel", "R"]


def test_held_wheels_run_each_time_and_suppress_the_held_click_once(mouse):
    mouse.commands("R", "held_wheel", "up")
    mouse.bind(
        {
            _key(MouseButton.RIGHT, ClickType.SINGLE): "R",
            _key(MouseButton.NONE, ClickType.WHEEL_UP, (MouseButton.RIGHT,)): "held_wheel",
            _key(MouseButton.NONE, ClickType.WHEEL_UP): "up",
        }
    )
    w = mouse.widget()

    mouse.wheel(w, 120)
    mouse.click(w, RMB)
    assert mouse.ids() == ["up", "R"]

    mouse.runs.clear()
    mouse.mouse(w, Press, RMB, RMB)
    for _ in range(3):
        mouse.wheel(w, 120, buttons=RMB)
    mouse.mouse(w, Release, RMB, NO_BTN)
    assert mouse.ids() == ["held_wheel"] * 3

    mouse.click(w, RMB)
    assert mouse.ids() == ["held_wheel"] * 3 + ["R"]


def test_a_release_over_another_bound_widget_runs_that_widgets_binding(mouse):
    mouse.commands("a", "b")
    left_click = _key(MouseButton.LEFT, ClickType.SINGLE)
    mouse.bind_scoped({("T1A", left_click): "a", ("T1B", left_click): "b"})
    a = mouse.widget("T1A")
    b = mouse.widget("T1B")
    b.move(a.geometry().right() + 100, a.geometry().top())
    mouse.qtbot.waitUntil(lambda: not b.frameGeometry().intersects(a.frameGeometry()))

    over_b = a.mapFromGlobal(b.mapToGlobal(QtCore.QPoint(30, 40)))
    mouse.mouse(a, Press, LMB, LMB)
    mouse.mouse(a, Release, LMB, NO_BTN, (over_b.x(), over_b.y()))

    assert mouse.ids() == ["b"]
    ctx = mouse.runs[0][1]
    assert ctx._widget is b
    assert ctx.pos == QtCore.QPoint(30, 40)


def _drag_command(cid, phases, on_start=None):
    def callback(phase):
        def run(ctx):
            phases.append(phase)
            if phase == "start" and on_start is not None:
                on_start(ctx)

        return run

    register_command_defs([CommandMeta(id=cid, display=cid, category="drag", drag_callbacks={p: callback(p) for p in ("start", "move", "end")})])


def test_a_drag_with_another_button_held_at_the_end_suppresses_that_buttons_click(mouse):
    phases = []
    _drag_command("t1.mouse.drag", phases)
    mouse.commands("R")
    mouse.bind({_key(MouseButton.LEFT, ClickType.DRAG_START): "t1.mouse.drag", _key(MouseButton.RIGHT, ClickType.SINGLE): "R"})
    w = mouse.widget()

    mouse.mouse(w, Press, LMB, LMB, (10, 10))
    mouse.mouse(w, Move, NO_BTN, LMB, (100, 100))
    mouse.mouse(w, Press, RMB, LMB | RMB, (100, 100))
    mouse.mouse(w, Release, LMB, RMB, (100, 100))
    mouse.mouse(w, Release, RMB, NO_BTN, (100, 100))
    assert phases == ["start", "move", "end"]
    assert mouse.ids() == []

    mouse.click(w, RMB)
    assert mouse.ids() == ["R"]


def _end_drag_later(widget):
    QtCore.QTimer.singleShot(0, widget._mouse_dispatcher.end_drag)


def test_a_drag_the_command_ends_gets_no_more_moves_and_no_end(mouse):
    phases = []
    _drag_command("t1.mouse.drag", phases, on_start=lambda ctx: _end_drag_later(ctx._widget))
    mouse.commands("L")
    mouse.bind({_key(MouseButton.LEFT, ClickType.DRAG_START): "t1.mouse.drag", _key(MouseButton.LEFT, ClickType.SINGLE): "L"})
    w = mouse.widget()

    mouse.mouse(w, Press, LMB, LMB, (10, 10))
    mouse.mouse(w, Move, NO_BTN, LMB, (100, 100))
    assert phases == ["start", "move"]
    QtCore.QCoreApplication.processEvents()
    mouse.mouse(w, Move, NO_BTN, LMB, (120, 120))
    mouse.mouse(w, Release, LMB, NO_BTN, (120, 120))

    assert phases == ["start", "move"]
    assert mouse.ids() == []
    mouse.click(w, LMB)
    assert mouse.ids() == ["L"]


def test_a_grid_view_takes_clicks_wheels_and_drags_through_its_viewport(mouse):
    from unittest.mock import MagicMock, patch

    from wafer.app.viewer.grid.grid_view import GridView

    phases = []
    _drag_command("t1.grid.drag", phases)
    mouse.commands("t1.grid.click", "t1.grid.up")
    mouse.bind_scoped(
        {
            ("GridView", _key(MouseButton.LEFT, ClickType.SINGLE)): "t1.grid.click",
            ("GridView", _key(MouseButton.NONE, ClickType.WHEEL_UP)): "t1.grid.up",
            ("GridView", _key(MouseButton.RIGHT, ClickType.DRAG_START)): "t1.grid.drag",
        }
    )
    with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
        grid = mouse.adopt(GridView(MagicMock()))
        grid.resize(300, 300)
        viewport = grid.viewport()

        mouse.click(viewport, LMB)
        mouse.wheel(viewport, 120)
        mouse.mouse(viewport, Press, RMB, RMB, (10, 10))
        mouse.mouse(viewport, Move, NO_BTN, RMB, (80, 80))
        mouse.mouse(viewport, Move, NO_BTN, RMB, (90, 90))
        mouse.mouse(viewport, Release, RMB, NO_BTN, (90, 90))

    assert mouse.ids() == ["t1.grid.click", "t1.grid.up"]
    assert all(ctx._widget is grid for _, ctx in mouse.runs)
    assert phases == ["start", "move", "move", "end"]


def test_events_other_than_mouse_and_drops_reach_a_widget_that_takes_mouse_events(mouse):
    w = mouse.widget()
    w.own_events.clear()

    QtWidgets.QApplication.sendEvent(w, QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, QtCore.QPoint(5, 5), w.mapToGlobal(QtCore.QPoint(5, 5))))

    assert w.own_events == ["context"]


def test_a_drop_without_an_enter_runs_the_drop_phase(mouse):
    calls = _drop_commands(mouse, accept=True)
    w = mouse.widget(enable_drops=True)

    drop = QtGui.QDropEvent(QtCore.QPointF(40, 40), QtCore.Qt.DropAction.CopyAction, _mime(), LMB, NO_MOD)
    w._mouse_dispatcher.eventFilter(w, drop)

    assert calls == [("copy", "drop")]
    assert (drop.isAccepted(), drop.dropAction()) == (True, QtCore.Qt.DropAction.CopyAction)


def test_a_drop_bound_to_a_command_without_drop_phases_runs_it_and_refuses_the_drop(mouse):
    calls = _drop_commands(mouse, accept=True)
    mouse.commands("t1.mouse.plain")
    mouse.bind({_key(MouseButton.NONE, ClickType.DROP): "t1.mouse.plain"})
    w = mouse.widget(enable_drops=True)

    drop = QtGui.QDropEvent(QtCore.QPointF(40, 40), QtCore.Qt.DropAction.CopyAction, _mime(), LMB, NO_MOD)
    w._mouse_dispatcher.eventFilter(w, drop)

    assert calls == []
    assert mouse.ids() == ["t1.mouse.plain"]
    assert mouse.runs[0][1]._source == "mouse"
    assert drop.isAccepted() is False


CELL = QtCore.QRect(10, 10, 80, 60)


def _bound_child(window):
    child = _Unbound(window)
    child.setGeometry(CELL)
    child.init_command_binding(SCOPE)
    child.show()
    return child


def _bound_child_reusing_the_id_of_a_destroyed_one(window, use_and_destroy):
    for _ in range(300):
        doomed = _bound_child(window)
        use_and_destroy(doomed)
        dead_id = id(doomed)
        dead = weakref.ref(doomed)
        doomed.setParent(None)
        doomed.deleteLater()
        del doomed
        QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        gc.collect()
        assert dead() is None, "the mouse state keeps the destroyed widget alive"
        candidates = [_Unbound(window) for _ in range(50)]
        reused = next((c for c in candidates if id(c) == dead_id), None)
        for candidate in candidates:
            if candidate is not reused:
                candidate.setParent(None)
        if reused is not None:
            reused.setGeometry(CELL)
            reused.init_command_binding(SCOPE)
            reused.show()
            return reused
    pytest.fail("no widget reused the id of the destroyed one")


def test_a_widget_destroyed_mid_drag_is_freed_and_its_drag_does_not_move_with_a_widget_reusing_its_id(mouse):
    phases = []
    _drag_command("t1.mouse.drag", phases)
    mouse.bind({_key(MouseButton.LEFT, ClickType.DRAG_START): "t1.mouse.drag"})
    window = mouse.adopt(QtWidgets.QWidget())
    window.resize(200, 200)

    def drag_then_destroy(widget):
        mouse.mouse(widget, Press, LMB, LMB, (5, 5))
        mouse.mouse(widget, Move, NO_BTN, LMB, (60, 50))
        assert phases[-2:] == ["start", "move"]

    reused = _bound_child_reusing_the_id_of_a_destroyed_one(window, drag_then_destroy)
    phases.clear()
    mouse.mouse(reused, Move, NO_BTN, LMB, (30, 30))
    mouse.mouse(reused, Release, LMB, NO_BTN, (30, 30))

    assert phases == []


def test_a_double_click_on_a_destroyed_widget_does_not_make_a_click_on_a_widget_reusing_its_id_double(mouse):
    mouse.commands("L", "LL")
    mouse.bind({_key(MouseButton.LEFT, ClickType.SINGLE): "L", _key(MouseButton.LEFT, ClickType.DOUBLE): "LL"})
    window = mouse.adopt(QtWidgets.QWidget())
    window.resize(200, 200)

    def double_press_then_destroy(widget):
        mouse.click(widget, LMB, (20, 20))
        mouse.mouse(widget, DblClick, LMB, LMB, (20, 20))
        assert mouse.ids() == ["L"]
        mouse.runs.clear()

    reused = _bound_child_reusing_the_id_of_a_destroyed_one(window, double_press_then_destroy)
    mouse.click(reused, LMB, (20, 20))

    assert mouse.ids() == ["L"]
