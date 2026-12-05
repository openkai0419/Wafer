import pytest
from PySide6 import QtCore, QtGui

from wafer.qt.commands.bridge import Command, Context, UI
from wafer.qt.commands.command import option_dialog
from wafer.qt.commands.command.core import CommandMeta, CommandParam, CommandRegistry, register_command_defs
from wafer.qt.commands.command.require import require, require_v
from wafer.qt.commands.command.state import CommandOptionStore


@pytest.fixture(autouse=True)
def _isolate(tmp_path):
    reg = CommandRegistry.instance()
    prev_commands = dict(reg._commands)
    prev_store = CommandOptionStore._instance, CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore.configure(tmp_path / "opts.json")
    yield
    CommandOptionStore._instance, CommandOptionStore._default_path = prev_store
    reg._commands = prev_commands


def _register(cid, func, *params, **kw):
    register_command_defs([CommandMeta(id=cid, display=cid, func=func, params=list(params), **kw)])


def _event():
    p = QtCore.QPointF(5, 5)
    return QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, p, p, QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier)


class _FakeDialog:
    opened = []
    values = None

    def __init__(self, *args, **kwargs):
        self.execute_callback = kwargs["execute_callback"]
        _FakeDialog.opened.append(next(arg.meta.id for arg in args if hasattr(arg, "meta")))

    def exec(self):
        if _FakeDialog.values is None:
            return 0
        self.execute_callback(dict(_FakeDialog.values))
        return 1


@pytest.fixture
def dialog(monkeypatch):
    _FakeDialog.opened = []
    _FakeDialog.values = None
    monkeypatch.setattr(option_dialog, "CommandOptionsDialog", _FakeDialog)
    return _FakeDialog


def test_invoke_fills_each_param_from_saved_then_default_then_kwargs():
    got = []
    _register("t1.exec.args", lambda a, b, c: got.append((a, b, c)), CommandParam(name="a", value=1), CommandParam(name="b", value=2), CommandParam(name="c", value=3))
    Command.set_args("t1.exec.args", {"a": 10, "b": 20})

    Command.invoke("t1.exec.args", b=200)

    assert got == [(10, 200, 3)]


def test_invoke_with_a_missing_required_param_opens_the_options_dialog_instead_of_running(dialog):
    got = []
    _register("t1.exec.required", lambda target: got.append(target), CommandParam(name="target", value="", required=True))

    assert Command.invoke("t1.exec.required") is None

    assert dialog.opened == ["t1.exec.required"]
    assert got == []


def test_a_value_from_the_required_dialog_runs_once_and_only_persisted_params_are_saved(dialog):
    got = []
    _register(
        "t1.exec.ask",
        lambda target, remember: got.append((target, remember)),
        CommandParam(name="target", value="", required=True, persist=False),
        CommandParam(name="remember", value=False),
    )
    dialog.values = {"target": "F:/a.png", "remember": True}

    Command.invoke("t1.exec.ask")

    assert got == [("F:/a.png", True)]
    assert Command.get_args("t1.exec.ask") == {"target": "", "remember": True}


def test_invoke_runs_without_a_dialog_when_kwargs_satisfy_the_required_param(dialog):
    got = []
    _register("t1.exec.given", lambda target: got.append(target), CommandParam(name="target", value="", required=True))

    Command.invoke("t1.exec.given", target="x")

    assert got == ["x"]
    assert dialog.opened == []


@pytest.mark.parametrize(
    ("args", "error"),
    [
        ({"mode": "c", "n": 5}, ValueError),
        ({"mode": "a", "n": 0}, ValueError),
        ({"mode": "a", "n": 11}, ValueError),
        ({"mode": "a", "n": "5"}, TypeError),
        ({"mode": "a"}, ValueError),
        ({"mode": "a", "n": 5, "zzz": 1}, ValueError),
    ],
)
def test_run_validates_every_param(args, error):
    got = []
    _register("t1.exec.run", lambda mode, n: got.append((mode, n)), CommandParam(name="mode", value=["a", "b"]), CommandParam(name="n", value=5, min_value=1, max_value=10))

    with pytest.raises(error):
        Command.run("t1.exec.run", args)

    assert got == []


def test_run_uses_the_given_args_and_does_not_save_them():
    got = []
    _register("t1.exec.run", lambda mode, n: got.append((mode, n)), CommandParam(name="mode", value=["a", "b"]), CommandParam(name="n", value=5, min_value=1, max_value=10))
    Command.set_args("t1.exec.run", {"n": 7})

    Command.run("t1.exec.run", {"mode": "b", "n": 10})

    assert got == [("b", 10)]
    assert Command.get_args("t1.exec.run") == {"mode": "a", "n": 7}


def test_func_gets_ctx_and_only_the_declared_params_it_names():
    got = {}

    def named(ctx, a):
        got["named"] = (ctx, a)

    def no_ctx(b):
        got["no_ctx"] = b

    def everything(ctx, **kwargs):
        got["everything"] = (ctx, kwargs)

    params = (CommandParam(name="a", value=1), CommandParam(name="b", value=2))
    _register("t1.exec.named", named, *params)
    _register("t1.exec.no_ctx", no_ctx, *params)
    _register("t1.exec.everything", everything, *params)
    ctx = Context.create_context(None, "*", source="t1")

    for cid in ("t1.exec.named", "t1.exec.no_ctx", "t1.exec.everything"):
        CommandRegistry.instance().execute(cid, ctx=ctx, a=5, zzz=9)

    assert got == {"named": (ctx, 5), "no_ctx": 2, "everything": (ctx, {"a": 5, "b": 2})}


def test_execute_and_invoke_return_what_the_func_returns():
    _register("t1.exec.result", lambda ctx, n: n * 2, CommandParam(name="n", value=1))

    assert CommandRegistry.instance().execute("t1.exec.result", ctx=Context.create_context(None, "*"), n=4) == 8
    assert Command.invoke("t1.exec.result", n=5) == 10


def test_undeclared_kwargs_are_dropped_and_the_func_keeps_its_own_defaults():
    got = []
    _register("t1.exec.defaults", lambda ctx, a, extra="own": got.append((a, extra)), CommandParam(name="a", value=1))

    CommandRegistry.instance().execute("t1.exec.defaults", ctx=Context.create_context(None, "*"), a=2, extra="given")

    assert got == [(2, "own")]


def test_an_error_in_the_func_reaches_the_caller():
    def boom(ctx):
        raise KeyError("boom")

    _register("t1.exec.boom", boom)

    with pytest.raises(KeyError):
        CommandRegistry.instance().execute("t1.exec.boom", ctx=Context.create_context(None, "*"))
    with pytest.raises(KeyError):
        Command.invoke("t1.exec.boom")


def test_a_command_without_a_func_raises_when_run():
    register_command_defs([CommandMeta(id="t1.exec.nofunc", display="No func")])

    with pytest.raises(NotImplementedError):
        CommandRegistry.instance().execute("t1.exec.nofunc", ctx=Context.create_context(None, "*"))


class _Thing:
    pass


def test_require_and_require_v_inject_by_name_next_to_declared_params():
    got = []
    thing = _Thing()
    UI.register_instance("T1Thing", thing)

    @require(found="T1Thing")
    def with_instance(ctx, a, *, found):
        got.append(("instance", a, found))

    @require_v(paths="paths")
    def with_value(ctx, a, *, paths):
        got.append(("value", a, paths))

    _register("t1.exec.require", with_instance, CommandParam(name="a", value=1), CommandParam(name="b", value=2))
    _register("t1.exec.require_v", with_value, CommandParam(name="a", value=1), CommandParam(name="b", value=2))

    Command.invoke("t1.exec.require", a=3)
    Command.invoke("t1.exec.require_v", extras={"paths": ["F:/x.png"]})
    Command.invoke("t1.exec.require_v", extras={"paths": []})

    assert got == [("instance", 3, thing), ("value", 1, ["F:/x.png"])]


def test_drag_and_drop_commands_call_the_callback_of_the_phase():
    calls = []

    def callbacks(name, phases):
        return {p: (lambda ctx, n, p=p: calls.append((name, p, n))) for p in phases}

    register_command_defs(
        [
            CommandMeta(id="t1.exec.drag", display="Drag", category="drag", params=[CommandParam(name="n", value=1)], drag_callbacks=callbacks("drag", ("start", "move", "end"))),
            CommandMeta(id="t1.exec.drop", display="Drop", category="drop", params=[CommandParam(name="n", value=1)], drop_callbacks=callbacks("drop", ("enter", "move", "leave", "drop"))),
        ]
    )
    event = _event()
    reg = CommandRegistry.instance()

    for cid, phases in (("t1.exec.drag", ("start", "move", "end")), ("t1.exec.drop", ("enter", "move", "leave", "drop"))):
        for phase in phases:
            reg.execute(cid, ctx=Context.create_context(None, "*", event=event, extras={"phase": phase}), n=2)
    reg.execute("t1.exec.drag", ctx=Context.create_context(None, "*", event=event, extras={"phase": "nope"}))
    reg.execute("t1.exec.drag", ctx=Context.create_context(None, "*", event=event))

    assert calls == [("drag", p, 2) for p in ("start", "move", "end")] + [("drop", p, 2) for p in ("enter", "move", "leave", "drop")]


@pytest.mark.parametrize("cid", ["t1.exec.drag", "t1.exec.drop"])
def test_drag_and_drop_commands_without_an_event_raise(cid):
    register_command_defs(
        [
            CommandMeta(id="t1.exec.drag", display="Drag", category="drag", drag_callbacks={"start": lambda ctx: None}),
            CommandMeta(id="t1.exec.drop", display="Drop", category="drop", drop_callbacks={"drop": lambda ctx: None}),
        ]
    )

    with pytest.raises(ValueError):
        CommandRegistry.instance().execute(cid, ctx=Context.create_context(None, "*", extras={"phase": "start"}))
