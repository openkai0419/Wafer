import pytest
from unittest.mock import MagicMock, patch

from wafer.qt.commands.command.core import (
    CommandMeta,
    CommandParam,
    CommandRegistry,
    CommandBase,
    DropAcceptRegistry,
    create_command_from_meta,
    register_command_defs,
    validate_command_args,
    _build_args,
    call_with_matching_args,
)
from wafer.qt.commands.command.context import CommandContext
from wafer.qt.commands.command.state import CommandOptionStore


@pytest.fixture(autouse=True)
def _isolate_registry():
    reg = CommandRegistry.instance()
    prev = dict(reg._commands)
    yield
    reg._commands = prev


@pytest.fixture(autouse=True)
def _isolate_drop_accept():
    dar = DropAcceptRegistry.instance()
    prev = {k: list(v) for k, v in dar._acceptors.items()}
    dar._acceptors = {}
    yield
    dar._acceptors = prev


@pytest.fixture(autouse=True)
def _isolate_option_store(tmp_path):
    prev_inst = CommandOptionStore._instance
    prev_path = CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore.configure(tmp_path / "opts.json")
    yield
    CommandOptionStore._instance = prev_inst
    CommandOptionStore._default_path = prev_path


class TestDropAcceptRegistry:
    def test_register_and_resolve(self):
        acceptor = lambda event: True
        DropAcceptRegistry.instance().register("GridView", acceptor)
        result = DropAcceptRegistry.instance().resolve("GridView")
        assert acceptor in result

    def test_resolve_falls_back_to_global(self):
        acceptor = lambda event: True
        DropAcceptRegistry.instance().register("*", acceptor)
        result = DropAcceptRegistry.instance().resolve("GridView")
        assert acceptor in result

    def test_resolve_widget_specific_before_global(self):
        a1 = lambda event: True
        a2 = lambda event: False
        dar = DropAcceptRegistry.instance()
        dar.register("GridView", a1)
        dar.register("*", a2)
        result = dar.resolve("GridView")
        assert list(result).index(a1) < list(result).index(a2)

    def test_resolve_global_only(self):
        a = lambda event: True
        DropAcceptRegistry.instance().register("*", a)
        result = DropAcceptRegistry.instance().resolve("*")
        assert a in result

    def test_resolve_empty(self):
        result = DropAcceptRegistry.instance().resolve("Unknown")
        assert len(result) == 0

    def test_resolve_none_scope_falls_to_global(self):
        a = lambda event: True
        DropAcceptRegistry.instance().register("*", a)
        result = DropAcceptRegistry.instance().resolve(None)
        assert a in result

    def test_register_duplicate_ignored(self):
        a = lambda event: True
        dar = DropAcceptRegistry.instance()
        dar.register("GridView", a)
        dar.register("GridView", a)
        result = dar.resolve("GridView")
        assert len(result) == 1

    def test_register_empty_scope_raises(self):
        with pytest.raises(ValueError, match="widget_scope is required"):
            DropAcceptRegistry.instance().register("", lambda e: True)

    def test_register_non_callable_raises(self):
        with pytest.raises(ValueError, match="acceptor must be callable"):
            DropAcceptRegistry.instance().register("GridView", "not callable")

    def test_resolve_puts_the_scope_first_then_the_global_ones_without_repeats(self):
        a, b, c = (lambda event: True), (lambda event: True), (lambda event: True)
        dar = DropAcceptRegistry.instance()
        dar.register("GridView", a)
        dar.register("GridView", b)
        dar.register("*", c)
        dar.register("*", a)
        assert dar.resolve("GridView") == (a, b, c)
        assert dar.resolve("Other") == (c, a)
        assert dar.resolve("*") == (c, a)
        assert dar.resolve("") == (c, a)
        assert dar.resolve(None) == (c, a)

    def test_no_duplicates_in_merged_result(self):
        a = lambda event: True
        dar = DropAcceptRegistry.instance()
        dar.register("GridView", a)
        dar.register("*", a)
        result = dar.resolve("GridView")
        assert len(result) == 1


class TestRegisterCommandDefs:
    def test_register_basic_command(self):
        meta = CommandMeta(id="test.basic", display="Basic", func=lambda ctx: "ok")
        register_command_defs([meta])
        assert CommandRegistry.instance().has_command("test.basic")

    def test_drag_category_without_callbacks_raises(self):
        meta = CommandMeta(id="test.drag_bad", display="Bad", category="drag", func=lambda ctx: None)
        with pytest.raises(ValueError, match="missing drag_callbacks"):
            register_command_defs([meta])

    def test_drop_category_without_callbacks_raises(self):
        meta = CommandMeta(id="test.drop_bad", display="Bad", category="drop", func=lambda ctx: None)
        with pytest.raises(ValueError, match="missing drop_callbacks"):
            register_command_defs([meta])

    def test_drag_with_func_raises(self):
        meta = CommandMeta(
            id="test.drag_func",
            display="Bad",
            category="drag",
            drag_callbacks={"start": lambda ctx: None},
            func=lambda ctx: None,
        )
        with pytest.raises(ValueError, match="uses func"):
            register_command_defs([meta])

    def test_drop_with_func_raises(self):
        meta = CommandMeta(
            id="test.drop_func",
            display="Bad",
            category="drop",
            drop_callbacks={"drop": lambda ctx: None},
            func=lambda ctx: None,
        )
        with pytest.raises(ValueError, match="uses func"):
            register_command_defs([meta])

    def test_drag_with_callbacks_ok(self):
        meta = CommandMeta(
            id="test.drag_ok",
            display="Drag",
            category="drag",
            drag_callbacks={"start": lambda ctx: None, "move": lambda ctx: None},
        )
        register_command_defs([meta])
        assert CommandRegistry.instance().has_command("test.drag_ok")

    def test_drop_with_callbacks_ok(self):
        meta = CommandMeta(
            id="test.drop_ok",
            display="Drop",
            category="drop",
            drop_callbacks={"drop": lambda ctx: None},
        )
        register_command_defs([meta])
        assert CommandRegistry.instance().has_command("test.drop_ok")

    def test_drop_acceptor_registered(self):
        acceptor = lambda event: True
        meta = CommandMeta(
            id="test.drop_acc",
            display="DropAcc",
            category="drop",
            drop_callbacks={"drop": lambda ctx: None},
            drop_acceptor=acceptor,
            target_widgets=["GridView"],
        )
        register_command_defs([meta])
        result = DropAcceptRegistry.instance().resolve("GridView")
        assert acceptor in result

    def test_drop_acceptor_no_target_uses_global(self):
        acceptor = lambda event: True
        meta = CommandMeta(
            id="test.drop_glob",
            display="DropGlob",
            category="drop",
            drop_callbacks={"drop": lambda ctx: None},
            drop_acceptor=acceptor,
        )
        register_command_defs([meta])
        result = DropAcceptRegistry.instance().resolve("*")
        assert acceptor in result


class TestCallWithMatchingArgs:
    def test_basic_call(self):
        def fn(a, b):
            return a + b

        assert call_with_matching_args(fn, {"a": 1, "b": 2}) == 3

    def test_ignores_extra_args(self):
        def fn(a):
            return a

        assert call_with_matching_args(fn, {"a": 1, "extra": 99}) == 1

    def test_with_kwargs(self):
        def fn(a, **kwargs):
            return (a, kwargs)

        result = call_with_matching_args(fn, {"a": 1, "b": 2, "c": 3})
        assert result[0] == 1
        assert result[1] == {"b": 2, "c": 3}

    def test_with_defaults(self):
        def fn(a, b=10):
            return a + b

        assert call_with_matching_args(fn, {"a": 5}) == 15

    def test_none_values(self):
        assert call_with_matching_args(lambda: 42, None) == 42


class TestBuildArgs:
    def test_basic(self):
        meta = CommandMeta(id="test.cmd", params=[CommandParam(name="step", value=1)])
        ctx = MagicMock()
        result = _build_args(meta, {"step": 5, "ctx": ctx})
        assert result["step"] == 5
        assert result["ctx"] is ctx

    def test_defaults_used_for_missing(self):
        meta = CommandMeta(id="test.cmd", params=[CommandParam(name="step", value=10)])
        ctx = MagicMock()
        result = _build_args(meta, {"ctx": ctx})
        assert result["step"] == 10

    def test_missing_ctx_raises(self):
        meta = CommandMeta(id="test.cmd", params=[])
        with pytest.raises(ValueError, match="ctx is required"):
            _build_args(meta, {})


class TestCreateCommandFromMeta:
    def test_func_creates_executable_command(self):
        results = []
        meta = CommandMeta(id="test.f", display="F", func=lambda ctx: results.append("called"))
        cls = create_command_from_meta(meta)
        assert issubclass(cls, CommandBase)
        cmd = cls()
        cmd.execute(ctx=MagicMock())
        assert results == ["called"]

    def test_drag_callbacks_dispatched(self):
        results = []
        meta = CommandMeta(
            id="test.drag_cb",
            display="Drag",
            category="drag",
            drag_callbacks={"start": lambda ctx: results.append("start")},
        )
        cls = create_command_from_meta(meta)
        cmd = cls()
        ctx = MagicMock()
        ctx.get.return_value = "start"
        cmd.execute(ctx=ctx)
        assert results == ["start"]

    def test_drag_callbacks_unknown_phase(self):
        meta = CommandMeta(
            id="test.drag_unk",
            display="Drag",
            category="drag",
            drag_callbacks={"start": lambda ctx: None},
        )
        cls = create_command_from_meta(meta)
        cmd = cls()
        ctx = MagicMock()
        ctx.get.return_value = "unknown_phase"
        result = cmd.execute(ctx=ctx)
        assert result is None

    def test_drag_callbacks_no_phase(self):
        meta = CommandMeta(
            id="test.drag_nophase",
            display="Drag",
            category="drag",
            drag_callbacks={"start": lambda ctx: None},
        )
        cls = create_command_from_meta(meta)
        cmd = cls()
        ctx = MagicMock()
        ctx.get.return_value = None
        result = cmd.execute(ctx=ctx)
        assert result is None


class TestCommandMetaValidation:
    def test_hotkey_raises(self):
        with pytest.raises(ValueError, match="hotkey must not be set"):
            CommandMeta(id="test.hk", hotkey="Ctrl+C")

    def test_has_options_true_when_params(self):
        meta = CommandMeta(id="test.opts", params=[CommandParam(name="x", value=1)])
        assert meta.has_options is True

    def test_has_options_false_no_params(self):
        meta = CommandMeta(id="test.nopts")
        assert meta.has_options is False


class TestCommandRegistryCategories:
    def test_get_commands_by_category_excludes_other_categories(self):
        reg = CommandRegistry.instance()
        for cid, category in (("test.c1", "edit"), ("test.c2", "view"), ("test.c3", "edit")):
            reg.register(create_command_from_meta(CommandMeta(id=cid, category=category, func=lambda ctx: None)))
        result = reg.get_commands_by_category("edit")
        assert "test.c1" in result
        assert "test.c3" in result
        assert "test.c2" not in result

    def test_get_commands_by_category_includes_dot_ids(self):
        reg = CommandRegistry.instance()
        reg._commands = {}
        reg.register(create_command_from_meta(CommandMeta(id="filerunner.start", display="Base", category="drop", target_widgets=["GridView"])))
        out = reg.get_commands_by_category("drop", widget_scope="GridView")
        assert "filerunner.start" in out

    def test_get_commands_by_category_with_target(self):
        reg = CommandRegistry.instance()
        m = CommandMeta(id="test.targeted", category="tools", func=lambda ctx: None, target_widgets=["GridView"])
        reg.register(create_command_from_meta(m))
        result = reg.get_commands_by_category("tools", widget_scope="GridView")
        assert "test.targeted" in result

    def test_get_commands_by_category_wrong_scope(self):
        reg = CommandRegistry.instance()
        m = CommandMeta(id="test.wrong_scope", category="tools", func=lambda ctx: None, target_widgets=["GridView"])
        reg.register(create_command_from_meta(m))
        result = reg.get_commands_by_category("tools", widget_scope="ImageView")
        assert "test.wrong_scope" not in result

    def test_get_commands_empty_category(self):
        reg = CommandRegistry.instance()
        result = reg.get_commands_by_category("nonexistent")
        assert result == {}


class TestCommandParamEdgeCases:
    def test_empty_name_raises(self):
        with pytest.raises(ValueError, match="name is required"):
            CommandParam(name="", value=1)

    def test_empty_choices_raises(self):
        with pytest.raises(ValueError, match="must not be empty"):
            CommandParam(name="x", value=[])

    def test_callable_value_sets_choices_fn(self):
        fn = lambda: ["a", "b", "c"]
        p = CommandParam(name="x", value=fn)
        assert p.choices_fn is fn
        assert p.choices is None
        assert p.default == ""

    def test_resolve_choices_calls_fn(self):
        p = CommandParam(name="x", value=lambda: ["a", "b"])
        assert p.resolve_choices() == ["a", "b"]

    def test_choices_fn_may_return_value_label_pairs(self):
        p = CommandParam(name="x", value=lambda: [("id1", "Work"), ("id2", "Home")])
        assert p.resolve_choices() == ["id1", "id2"]
        assert p.choice_items() == [("id1", "Work"), ("id2", "Home")]

    def test_plain_choices_label_themselves(self):
        assert CommandParam(name="x", value=lambda: ["a", 2]).choice_items() == [("a", "a"), (2, "2")]
        assert CommandParam(name="x", value=["a", "b"]).choice_items() == [("a", "a"), ("b", "b")]
        assert CommandParam(name="x", value=5).choice_items() is None

    def test_callable_with_explicit_default(self):
        p = CommandParam(name="x", value=lambda: ["a", "b"], default="a")
        assert p.default == "a"
        assert p.type is str

    def test_type_class_not_treated_as_callable(self):
        p = CommandParam(name="x", value=int)
        assert p.choices_fn is None
        assert p.choices is None

    def test_list_value_sets_static_choices(self):
        p = CommandParam(name="mode", value=["a", "b", "c"])
        assert p.choices == ["a", "b", "c"]
        assert p.choices_fn is None
        assert p.resolve_choices() == ["a", "b", "c"]

    def test_scalar_value_no_choices(self):
        p = CommandParam(name="step", value=5)
        assert p.choices is None
        assert p.choices_fn is None
        assert p.resolve_choices() is None

    def test_default_is_first_choice(self):
        p = CommandParam(name="mode", value=["x", "y"])
        assert p.default == "x"


class TestValidateCommandArgsEdgeCases:
    def test_none_value_skips_all_checks(self):
        meta = CommandMeta(
            id="test.none",
            params=[
                CommandParam(name="step", value=1),
                CommandParam(name="mode", value=["a", "b"]),
                CommandParam(name="x", value=50, min_value=0, max_value=100),
            ],
        )
        validate_command_args(meta, {"step": None, "mode": None, "x": None})

    def test_empty_params_empty_args(self):
        meta = CommandMeta(id="test.empty")
        validate_command_args(meta, {}, require_all=True)

    def test_choices_ok(self):
        meta = CommandMeta(id="test.ch_ok", params=[CommandParam(name="mode", value=("a", "b"))])
        validate_command_args(meta, {"mode": "a"})

    def test_partial_ok_without_require_all(self):
        meta = CommandMeta(
            id="test.partial",
            params=[
                CommandParam(name="a", value=1),
                CommandParam(name="b", value=2),
            ],
        )
        validate_command_args(meta, {"a": 5})

    def test_dynamic_choices_skip_validation(self):
        p = CommandParam(name="mode", value=lambda: ["a", "b"])
        meta = CommandMeta(id="test.dyn", params=[p])
        validate_command_args(meta, {"mode": "c"})

    def test_extra_args_raises(self):
        meta = CommandMeta(id="test.extra", params=[CommandParam(name="a", value=1)])
        with pytest.raises(ValueError, match="Unknown args"):
            validate_command_args(meta, {"a": 1, "bogus": 2})

    def test_require_all_missing_raises(self):
        meta = CommandMeta(
            id="test.reqall",
            params=[
                CommandParam(name="a", value=1),
                CommandParam(name="b", value=2),
            ],
        )
        with pytest.raises(ValueError, match="Missing args"):
            validate_command_args(meta, {"a": 5}, require_all=True)

    def test_require_all_ok(self):
        meta = CommandMeta(
            id="test.reqall_ok",
            params=[
                CommandParam(name="a", value=1),
                CommandParam(name="b", value=2),
            ],
        )
        validate_command_args(meta, {"a": 5, "b": 10}, require_all=True)

    def test_type_mismatch_raises(self):
        meta = CommandMeta(id="test.type", params=[CommandParam(name="step", value=1)])
        with pytest.raises(TypeError, match="expected int"):
            validate_command_args(meta, {"step": "wrong"})

    def test_int_to_float_allowed(self):
        meta = CommandMeta(id="test.i2f", params=[CommandParam(name="val", value=1.0)])
        validate_command_args(meta, {"val": 5})

    def test_static_choices_violation_raises(self):
        meta = CommandMeta(id="test.ch", params=[CommandParam(name="mode", value=["a", "b"])])
        with pytest.raises(ValueError, match="not in"):
            validate_command_args(meta, {"mode": "c"})

    def test_min_value_violation_raises(self):
        meta = CommandMeta(id="test.min", params=[CommandParam(name="x", value=50, min_value=10, max_value=100)])
        with pytest.raises(ValueError, match="< min"):
            validate_command_args(meta, {"x": 5})

    def test_max_value_violation_raises(self):
        meta = CommandMeta(id="test.max", params=[CommandParam(name="x", value=50, min_value=10, max_value=100)])
        with pytest.raises(ValueError, match="> max"):
            validate_command_args(meta, {"x": 200})


class TestCommandRegistryExecute:
    def test_execute_success(self):
        reg = CommandRegistry.instance()
        results = []
        meta = CommandMeta(id="test.exec_ok", display="OK", func=lambda ctx: results.append("run"))
        reg.register(create_command_from_meta(meta))
        ctx = CommandContext.build()
        reg.execute("test.exec_ok", ctx=ctx)
        assert results == ["run"]

    def test_execute_not_found_returns_none(self):
        reg = CommandRegistry.instance()
        ctx = CommandContext.build()
        result = reg.execute("nonexistent.cmd", ctx=ctx)
        assert result is None

    def test_execute_logs_warning_for_missing(self):
        with patch("wafer.qt.commands.command.core.AppLogger") as mock_log:
            CommandRegistry.instance().execute("nonexistent_cmd", ctx=MagicMock())
            mock_log.warning.assert_called_once()
            assert "nonexistent_cmd" in mock_log.warning.call_args[0][0]

    def test_execute_no_ctx_raises(self):
        reg = CommandRegistry.instance()
        meta = CommandMeta(id="test.exec_noctx", display="NoCTX", func=lambda ctx: None)
        reg.register(create_command_from_meta(meta))
        with pytest.raises(ValueError, match="ctx is required"):
            reg.execute("test.exec_noctx")

    def test_execute_drag_without_event_raises(self):
        reg = CommandRegistry.instance()
        meta = CommandMeta(
            id="test.exec_drag",
            display="Drag",
            category="drag",
            drag_callbacks={"start": lambda ctx: None},
        )
        reg.register(create_command_from_meta(meta))
        ctx = CommandContext.build()
        ctx.event = None
        with pytest.raises(ValueError, match="requires event"):
            reg.execute("test.exec_drag", ctx=ctx)

    def test_execute_drop_without_event_raises(self):
        reg = CommandRegistry.instance()
        meta = CommandMeta(
            id="test.exec_drop",
            display="Drop",
            category="drop",
            drop_callbacks={"drop": lambda ctx: None},
        )
        reg.register(create_command_from_meta(meta))
        ctx = CommandContext.build()
        ctx.event = None
        with pytest.raises(ValueError, match="requires event"):
            reg.execute("test.exec_drop", ctx=ctx)


class TestCommandRegistryAccessors:
    def test_get_command_existing(self):
        reg = CommandRegistry.instance()
        meta = CommandMeta(id="test.accessor1", display="A1", func=lambda ctx: None)
        cls = create_command_from_meta(meta)
        reg.register(cls)
        assert reg.get_command("test.accessor1") is cls

    def test_get_command_missing(self):
        reg = CommandRegistry.instance()
        assert reg.get_command("nonexistent.accessor") is None

    def test_get_all_commands_returns_copy(self):
        reg = CommandRegistry.instance()
        all_cmds = reg.get_all_commands()
        all_cmds["injected"] = None
        assert "injected" not in reg._commands


class TestCommandBaseDispatch:
    def test_dispatch_with_meta(self):
        results = []
        meta = CommandMeta(id="test.disp", params=[CommandParam(name="step", value=1)])

        class TestCmd(CommandBase):
            pass

        TestCmd.meta = meta

        def _execute(self, **kwargs):
            results.append(kwargs.get("step"))
            return kwargs.get("step")

        TestCmd.execute = _execute

        cmd = TestCmd()
        ctx = MagicMock()
        result = cmd.dispatch(step=5, ctx=ctx)
        assert results == [5]
        assert result == 5
        assert cmd._last_kwargs["step"] == 5

    def test_dispatch_without_meta(self):
        class TestCmd(CommandBase):
            meta = None

            def execute(self, **kwargs):
                return kwargs.get("val")

        cmd = TestCmd()
        result = cmd.dispatch(val=42)
        assert result == 42
        assert cmd._last_kwargs == {"val": 42}


class TestRegisteredCommandLookup:
    def test_lookup_gives_the_registered_meta(self):
        meta = CommandMeta(id="test.lookup", display="L", category="edit", func=lambda ctx: None)
        register_command_defs([meta])
        reg = CommandRegistry.instance()
        assert reg.has_command("test.lookup")
        assert not reg.has_command("test.lookup.missing")
        assert reg.get_command("test.lookup").meta is meta
        assert reg.get_all_commands()["test.lookup"].meta is meta
        assert reg.get_commands_by_category("edit")["test.lookup"].meta is meta
        assert reg.get_command("test.lookup.missing") is None

    def test_a_later_registration_replaces_the_meta_and_the_func(self):
        first = CommandMeta(id="test.replace", display="V1", func=lambda ctx: "v1")
        second = CommandMeta(id="test.replace", display="V2", func=lambda ctx: "v2")
        register_command_defs([first])
        register_command_defs([second])
        reg = CommandRegistry.instance()
        assert reg.get_command("test.replace").meta is second
        assert reg.execute("test.replace", ctx=CommandContext.build()) == "v2"


class TestCommandRegistryRegister:
    def test_register_without_id_raises(self):
        class BadCmd(CommandBase):
            meta = CommandMeta(id="")

        with pytest.raises(ValueError, match="Command id is required"):
            CommandRegistry.instance().register(BadCmd)

    def test_register_without_meta_raises(self):
        class BadCmd(CommandBase):
            meta = None

        with pytest.raises(ValueError, match="Command id is required"):
            CommandRegistry.instance().register(BadCmd)

    def test_override_replaces_command(self):
        reg = CommandRegistry.instance()
        m1 = CommandMeta(id="test.override", display="V1", func=lambda ctx: "v1")
        m2 = CommandMeta(id="test.override", display="V2", func=lambda ctx: "v2")
        cls1 = create_command_from_meta(m1)
        cls2 = create_command_from_meta(m2)
        reg.register(cls1)
        reg.register(cls2)
        assert reg.get_command("test.override") is cls2
