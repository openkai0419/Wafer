import itertools

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.commands.binding.mouse.types import ClickType, ModifierKey, MouseActionKey, MouseButton
from wafer.qt.commands.command import failure
from wafer.qt.commands.command.core import CommandMeta, DropAcceptRegistry, register_command_defs
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.common.notifier import Notifier

SCOPE = "DragFailureScope"
LMB = QtCore.Qt.MouseButton.LeftButton
NO_BTN = QtCore.Qt.MouseButton.NoButton
NO_MOD = QtCore.Qt.KeyboardModifier.NoModifier
SHIFT = QtCore.Qt.KeyboardModifier.ShiftModifier
COPY = QtCore.Qt.DropAction.CopyAction

stamps = itertools.count(1_700_000_000)  # the dispatcher takes events of the same time for one event


@pytest.fixture
def notices(monkeypatch):
    shown = []
    monkeypatch.setattr(failure, "noticed_at", {})
    monkeypatch.setattr(Notifier, "on_warning", type(Notifier.on_warning)())
    Notifier.on_warning.connect(shown.append)
    return shown


class Failing:
    """Two commands, on the plain and the Shift binding, whose phases in `bad` raise."""

    def __init__(self, category, phases, click, button):
        self.ran = []
        self.bad = set()

        def callbacks(name):
            def callback(phase):
                def run(ctx):
                    self.ran.append((name, phase))
                    if (name, phase) in self.bad:
                        raise RuntimeError(phase)

                return run

            return {phase: callback(phase) for phase in phases}

        extra = {"drop_acceptor": lambda event: True} if category == "drop" else {}
        register_command_defs(
            [CommandMeta(id=f"test.{name}", display=name, category=category, target_widgets=[SCOPE], **{f"{category}_callbacks": callbacks(name)}, **extra) for name in ("plain", "shifted")]
        )
        self.bindings = {MouseActionKey(button, click, (), mods): CommandPayload(f"test.{name}", {}) for name, mods in (("plain", ()), ("shifted", (ModifierKey.SHIFT,)))}

    def take(self):
        ran, self.ran = [phase for _, phase in self.ran], []
        return ran


@pytest.fixture
def drops(register_commands, binding_files, scoped_host, monkeypatch, notices):
    monkeypatch.setattr(DropAcceptRegistry.instance(), "_acceptors", {})
    failing = Failing("drop", ("enter", "move", "leave", "drop"), ClickType.DROP, MouseButton.NONE)
    failing.widget = scoped_host.add(SCOPE)
    failing.widget.setAcceptDrops(True)
    failing.widget.mouse_bindings = failing.bindings
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(__file__)])

    def send(event):
        QtWidgets.QApplication.sendEvent(failing.widget, event)
        return event.isAccepted()

    failing.enter = lambda mods=NO_MOD: send(QtGui.QDragEnterEvent(QtCore.QPoint(10, 10), COPY, mime, LMB, mods))
    failing.move = lambda mods=NO_MOD: send(QtGui.QDragMoveEvent(QtCore.QPoint(20, 20), COPY, mime, LMB, mods))
    failing.leave = lambda: send(QtGui.QDragLeaveEvent())
    failing.drop = lambda mods=NO_MOD: send(QtGui.QDropEvent(QtCore.QPointF(20, 20), COPY, mime, LMB, mods))
    return failing


@pytest.fixture
def drags(register_commands, binding_files, scoped_host, notices):
    failing = Failing("drag", ("start", "move", "end"), ClickType.DRAG_START, MouseButton.LEFT)
    failing.widget = scoped_host.add(SCOPE)
    failing.widget.mouse_bindings = failing.bindings

    def send(kind, x, button, buttons):
        pos = QtCore.QPointF(x, 10)
        event = QtGui.QMouseEvent(kind, pos, failing.widget.mapToGlobal(pos), button, buttons, NO_MOD)
        event.setTimestamp(next(stamps))
        QtWidgets.QApplication.sendEvent(failing.widget, event)

    def drag():
        send(QtCore.QEvent.Type.MouseButtonPress, 10, LMB, LMB)
        for x in (100, 120, 140):
            send(QtCore.QEvent.Type.MouseMove, x, NO_BTN, LMB)
        send(QtCore.QEvent.Type.MouseButtonRelease, 140, LMB, NO_BTN)
        return failing.take()

    failing.drag = drag
    return failing


def drop_once(drops):
    results = [drops.enter(), drops.move(), drops.drop()]
    return results, drops.take()


def test_a_drop_command_that_fails_on_enter_refuses_the_files(drops, notices):
    drops.bad = {("plain", "enter")}

    assert drops.enter() is False
    assert drops.widget._mouse_dispatcher.external_drag is None
    assert notices == ['Failed to run "plain"']


def test_a_drop_command_that_fails_on_a_move_refuses_the_files_until_they_leave(drops, notices):
    drops.bad = {("plain", "move")}

    assert drops.enter() is True
    assert [drops.move() for _ in range(20)] == [False] * 20
    drops.leave()

    assert drops.take() == ["enter", "move", "leave"]
    assert notices == ['Failed to run "plain"']


@pytest.mark.parametrize("phase", ["leave", "drop"])
def test_a_drop_command_that_fails_at_the_end_leaves_no_drag_behind(drops, notices, phase):
    drops.bad = {("plain", phase)}

    drops.enter()
    drops.move()
    getattr(drops, phase)()

    assert drops.widget._mouse_dispatcher.external_drag is None
    assert notices == ['Failed to run "plain"']


def test_a_failed_drop_is_refused_and_a_drop_without_an_enter_too(drops):
    drops.bad = {("plain", "drop")}

    assert drop_once(drops)[0] == [True, True, False]
    event = QtGui.QDropEvent(QtCore.QPointF(20, 20), COPY, QtCore.QMimeData(), LMB, NO_MOD)
    drops.widget._mouse_dispatcher._handle_drop(event)
    assert event.isAccepted() is False


@pytest.mark.parametrize("phase", ["enter", "move", "leave", "drop"])
def test_the_next_files_after_a_failure_are_taken_as_usual(drops, phase):
    drops.bad = {("plain", phase)}
    if drops.enter():
        drops.move()
        drops.leave() if phase in ("move", "leave") else drops.drop()
    drops.bad = set()
    drops.take()

    assert drop_once(drops) == ([True, True, True], ["enter", "move", "drop"])


def test_changing_to_the_command_of_another_modifier_works_after_a_failed_move(drops):
    drops.bad = {("plain", "move")}
    drops.enter()
    drops.move()

    assert drops.move(SHIFT) is True
    assert drops.drop(SHIFT) is True
    assert drops.ran == [("plain", "enter"), ("plain", "move"), ("plain", "leave"), ("shifted", "enter"), ("shifted", "move"), ("shifted", "drop")]


@pytest.mark.parametrize(
    ("phase", "ran"),
    [
        ("start", ["start"]),
        ("move", ["start", "move", "end"]),
        ("end", ["start", "move", "move", "move", "end"]),
    ],
)
def test_a_drag_command_that_fails_is_noticed_once_and_the_next_drag_runs_as_usual(drags, notices, phase, ran):
    drags.bad = {("plain", phase)}

    assert drags.drag() == ran
    assert drags.widget._mouse_dispatcher.drag is None
    assert notices == ['Failed to run "plain"']

    drags.bad = set()
    assert drags.drag() == ["start", "move", "move", "move", "end"]
