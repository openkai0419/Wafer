import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.core.logs import AppLogger
from wafer.qt.commands.binding.mouse.types import ClickType, MouseActionKey, MouseButton
from wafer.qt.commands.bridge import ActionKit, Command
from wafer.qt.commands.command import failure
from wafer.qt.commands.command.core import CommandMeta, CommandParam, CommandRegistry
from wafer.qt.commands.command.menu_builder import CommandMenuBuilder
from wafer.qt.commands.command.option_dialog import CommandOptionsDialog
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.common.notifier import Notifier

BOOM = "test.boom"


@pytest.fixture(autouse=True)
def fresh_notices(monkeypatch):
    monkeypatch.setattr(failure, "noticed_at", {})


@pytest.fixture
def boom(register_commands, binding_files):
    def raise_error(ctx, n):
        raise RuntimeError("boom")

    register_commands(CommandMeta(id=BOOM, display="Boom", func=raise_error, params=[CommandParam(name="n", value=1)]))


@pytest.fixture
def notices(monkeypatch):
    shown = []
    monkeypatch.setattr(Notifier, "on_warning", type(Notifier.on_warning)())
    Notifier.on_warning.connect(shown.append)
    return shown


@pytest.fixture
def warnings(monkeypatch):
    logged = []
    monkeypatch.setattr(AppLogger, "warning", staticmethod(lambda text, *, exc=None: logged.append((text, exc))))
    return logged


def from_menu(host):
    CommandMenuBuilder.instance()._execute(BOOM, host)


def from_key(host):
    host.exec_command(CommandPayload(BOOM, {}), source="key")


def from_wheel(host):
    host.mouse_bindings = {MouseActionKey(MouseButton.NONE, ClickType.WHEEL_UP): CommandPayload(BOOM, {})}
    pos = QtCore.QPointF(5, 5)
    event = QtGui.QWheelEvent(pos, host.mapToGlobal(pos), QtCore.QPoint(), QtCore.QPoint(0, 120), QtCore.Qt.NoButton, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)
    host._mouse_dispatcher._handle_wheel(event)


def from_options_dialog(host):
    command = CommandRegistry.instance().get_command(BOOM)
    dialog = CommandOptionsDialog(command, host, execute_callback=lambda opts: Command.run(BOOM, opts))
    next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == "Execute").click()


def from_required_options_dialog(host):
    command = CommandRegistry.instance().get_command(BOOM)
    dialog = CommandOptionsDialog(command, host, execute_callback=lambda opts: Command.run(BOOM, opts), auto_required=True)
    next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == "OK").click()
    assert not dialog.did_save()


@pytest.mark.parametrize("run", [from_menu, from_key, from_wheel, from_options_dialog, from_required_options_dialog])
def test_a_command_that_raises_shows_one_notice_and_logs_the_error_once(run, boom, scoped_host, notices, warnings):
    run(scoped_host.add("viewer"))

    assert notices == ['Failed to run "Boom"']
    [(text, exc)] = warnings
    assert BOOM in text
    assert isinstance(exc, RuntimeError)


def test_a_menu_action_that_raises_shows_its_name(binding_files, scoped_host, notices, warnings):
    def raise_error():
        raise RuntimeError("boom")

    CommandMenuBuilder.instance().execute_action(ActionKit.Action(path="sub/act", display="My Action", func=raise_error), scoped_host.add("viewer"))

    assert notices == ['Failed to run "My Action"']
    assert isinstance(warnings[0][1], RuntimeError)


def test_repeated_failures_of_a_command_are_all_logged_but_noticed_once_while_the_notice_shows(boom, scoped_host, notices, warnings, monkeypatch):
    now = 100.0
    monkeypatch.setattr(failure.time, "monotonic", lambda: now)
    host = scoped_host.add("viewer")

    for _ in range(20):
        from_key(host)

    assert len(notices) == 1
    assert len(warnings) == 20
    assert all(isinstance(exc, RuntimeError) for _, exc in warnings)

    now += failure.NOTICE_SECONDS
    from_key(host)

    assert len(notices) == 2


def test_another_command_that_fails_at_the_same_time_gets_its_own_notice(boom, register_commands, scoped_host, notices, warnings):
    def raise_error():
        raise ValueError("other")

    register_commands(CommandMeta(id="test.other", display="Other", func=raise_error))
    host = scoped_host.add("viewer")

    from_menu(host)
    CommandMenuBuilder.instance()._execute("test.other", host)

    assert notices == ['Failed to run "Boom"', 'Failed to run "Other"']
