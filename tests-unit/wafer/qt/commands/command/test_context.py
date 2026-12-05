from unittest.mock import MagicMock

import pytest
from PySide6 import QtCore

from wafer.qt.commands.command.context import (
    CommandContext,
    Lazy,
    _wheel_steps_from_event,
    _global_pos_from_event,
    _local_pos_from_event,
    _pos_from_global,
)


class TestWheelStepsFromEvent:
    def test_none_event(self):
        assert _wheel_steps_from_event(None) is None

    def test_angle_delta_120_gives_1(self):
        ev = MagicMock()
        delta = MagicMock()
        delta.y.return_value = 120
        ev.angleDelta.return_value = delta
        assert _wheel_steps_from_event(ev) == 1

    def test_negative_angle_delta_gives_positive_steps(self):
        ev = MagicMock()
        delta = MagicMock()
        delta.y.return_value = -360
        ev.angleDelta.return_value = delta
        assert _wheel_steps_from_event(ev) == 3

    def test_zero_angle_falls_through_to_pixel(self):
        ev = MagicMock()
        delta_a = MagicMock()
        delta_a.y.return_value = 0
        ev.angleDelta.return_value = delta_a
        delta_p = MagicMock()
        delta_p.y.return_value = 200
        ev.pixelDelta.return_value = delta_p
        assert _wheel_steps_from_event(ev) == 2

    def test_no_delta_methods(self):
        ev = MagicMock(spec=[])
        assert _wheel_steps_from_event(ev) is None

    def test_angle_delta_small_value_gives_1(self):
        ev = MagicMock()
        delta = MagicMock()
        delta.y.return_value = 30
        ev.angleDelta.return_value = delta
        assert _wheel_steps_from_event(ev) == 1


class TestGlobalPosFromEvent:
    def test_none_event(self):
        assert _global_pos_from_event(None) is None

    def test_event_with_global_position_method(self):
        ev = MagicMock()
        pt = MagicMock()
        pt.toPoint.return_value = (100, 200)
        ev.globalPosition.return_value = pt
        assert _global_pos_from_event(ev) == (100, 200)

    def test_event_with_global_pos_method(self):
        ev = MagicMock(spec=["globalPos"])
        ev.globalPos.return_value = (50, 60)
        assert _global_pos_from_event(ev) == (50, 60)

    def test_event_without_any_method(self):
        ev = MagicMock(spec=[])
        assert _global_pos_from_event(ev) is None


class TestLocalPosFromEvent:
    def test_none_event(self):
        assert _local_pos_from_event(None) is None

    def test_event_with_position_method(self):
        ev = MagicMock()
        pt = MagicMock()
        pt.toPoint.return_value = (10, 20)
        ev.position.return_value = pt
        assert _local_pos_from_event(ev) == (10, 20)

    def test_event_with_pos_method(self):
        ev = MagicMock(spec=["pos"])
        ev.pos.return_value = (30, 40)
        assert _local_pos_from_event(ev) == (30, 40)

    def test_event_without_any_method(self):
        ev = MagicMock(spec=[])
        assert _local_pos_from_event(ev) is None


class TestPosFromGlobal:
    def test_none_widget(self):
        assert _pos_from_global(None, (10, 10)) is None

    def test_none_global_pos(self):
        assert _pos_from_global(MagicMock(), None) is None

    def test_widget_without_map_from_global(self):
        w = MagicMock(spec=[])
        assert _pos_from_global(w, (10, 10)) is None

    def test_widget_with_map_from_global(self):
        w = MagicMock()
        w.mapFromGlobal.return_value = (5, 5)
        assert _pos_from_global(w, (100, 100)) == (5, 5)


class TestCommandContextGet:
    def test_get_from_extras(self):
        ctx = CommandContext()
        ctx.extras["path"] = "/some/path"
        assert ctx.get("path") == "/some/path"

    def test_get_public_field(self):
        ctx = CommandContext()
        ctx.wheel_steps = 3
        assert ctx.get("wheel_steps") == 3

    def test_get_private_field_blocked(self):
        ctx = CommandContext()
        ctx._scope = "viewer"
        assert ctx.get("_scope") is None

    def test_get_widget_cache_blocked(self):
        ctx = CommandContext()
        assert ctx.get("_widget_cache") is None

    def test_get_default(self):
        ctx = CommandContext()
        assert ctx.get("missing", "fallback") == "fallback"

    def test_get_event(self):
        ev = MagicMock()
        ctx = CommandContext()
        ctx.event = ev
        assert ctx.get("event") is ev

    def test_get_event_method(self):
        ev = MagicMock()
        ctx = CommandContext()
        ctx.event = ev
        assert ctx.get_event() is ev

    def test_get_event_default(self):
        ctx = CommandContext()
        sentinel = object()
        assert ctx.get_event(sentinel) is sentinel

    def test_extras_take_priority_over_fields(self):
        ctx = CommandContext()
        ctx.wheel_steps = 5
        ctx.extras["wheel_steps"] = 99
        assert ctx.get("wheel_steps") == 99

    def test_lazy_value_is_computed_once_on_first_get(self):
        compute = MagicMock(return_value=["a"])
        ctx = CommandContext().merge({"paths": Lazy(compute)})
        compute.assert_not_called()
        assert ctx.get("paths") == ["a"]
        assert ctx.get("paths") == ["a"]
        compute.assert_called_once()

    @pytest.mark.parametrize("name", ["paths", "sources"])
    def test_a_missing_list_key_is_none(self, name):
        assert CommandContext.create(None, "*").get(name) is None

    @pytest.mark.parametrize("name", ["get", "get_event", "get_instance", "put", "merge", "create", "to_debug_dict"])
    def test_a_method_name_is_not_a_value(self, name):
        assert CommandContext.create(None, "*").get(name, "fallback") == "fallback"

    @pytest.mark.parametrize("name", ["pos", "global_pos", "wheel_steps", "extras", "event", "start_pos", "start_global_pos"])
    def test_every_public_field_resolves(self, name):
        ctx = CommandContext.create(None, "*")
        assert ctx.get(name, "fallback") is getattr(ctx, name)


class TestCommandContextPut:
    def test_put_stores_value(self):
        ctx = CommandContext()
        ctx.put("key", "value")
        assert ctx.get("key") == "value"


LISTED_CASES = [
    ({"many": ["a", "b", "a"], "one": "z"}, ["a", "b"]),
    ({"many": ["a", None, ""]}, ["a"]),
    ({"many": [1, "1"]}, ["1"]),
    ({"many": [], "one": "z"}, ["z"]),
    ({"many": ("a",), "one": "z"}, ["z"]),
    ({"many": [None], "one": "z"}, []),
    ({"many": Lazy(lambda: ["a", "b", "a"])}, ["a", "b"]),
    ({"one": "z"}, ["z"]),
    ({"one": ""}, []),
    ({}, []),
]


def _listed_ctx(values, many, one):
    names = {"many": many, "one": one}
    return CommandContext.create(None, "*", extras={names[k]: v for k, v in values.items()})


class TestCommandContextPathsAndSources:
    @pytest.mark.parametrize(("values", "expected"), LISTED_CASES)
    def test_paths(self, values, expected):
        ctx = _listed_ctx(values, "paths", "path")
        assert ctx.paths() == expected
        assert ctx.sources() == []

    @pytest.mark.parametrize(("values", "expected"), LISTED_CASES)
    def test_sources(self, values, expected):
        ctx = _listed_ctx(values, "sources", "source")
        assert ctx.sources() == expected
        assert ctx.paths() == []

    def test_paths_and_sources_are_read_apart(self):
        ctx = CommandContext.create(None, "*", extras={"path": "p", "paths": ["p", "q"], "source": "s", "sources": ["s", "t"]})
        assert (ctx.paths(), ctx.sources()) == (["p", "q"], ["s", "t"])


class TestCommandContextMerge:
    def test_merge_adds_extras(self):
        ctx = CommandContext()
        ctx.merge({"a": 1, "b": 2})
        assert ctx.get("a") == 1
        assert ctx.get("b") == 2

    def test_merge_overwrites_existing(self):
        ctx = CommandContext()
        ctx.put("a", "old")
        ctx.merge({"a": "new"})
        assert ctx.get("a") == "new"

    def test_merge_none_is_noop(self):
        ctx = CommandContext()
        ctx.put("a", 1)
        result = ctx.merge(None)
        assert result is ctx
        assert ctx.get("a") == 1


class TestCommandContextBuild:
    def test_build_none_scope_becomes_star(self):
        ctx = CommandContext.build(scope=None)
        assert ctx._scope == "*"

    def test_build_with_extras(self):
        ctx = CommandContext.build(extras={"foo": "bar"})
        assert ctx.get("foo") == "bar"

    def test_build_with_none_extras(self):
        ctx = CommandContext.build(extras=None)
        assert ctx.extras == {}

    def test_event_always_set_in_build(self):
        evt = object()
        ctx = CommandContext.build(None, "*", source="mouse", event=evt)
        assert ctx.event is evt


class TestCommandContextCreate:
    def test_create_infers_scope_from_widget(self):
        w = MagicMock()
        w.binding_scope.return_value = "ImageView"
        ctx = CommandContext.create(w)
        assert ctx._scope == "ImageView"

    def test_create_falls_back_to_star_when_no_binding_scope(self):
        w = MagicMock(spec=[])
        ctx = CommandContext.create(w)
        assert ctx._scope == "*"

    def test_create_explicit_scope_overrides_widget(self):
        w = MagicMock()
        w.binding_scope.return_value = "ImageView"
        ctx = CommandContext.create(w, scope="Override")
        assert ctx._scope == "Override"

    def test_create_merges_seed(self):
        seed = CommandContext()
        seed._scope = "viewer"
        seed.extras["seed_key"] = "seed_val"
        ctx = CommandContext.create(extras={"ctx_key": "ctx_val"}, seed=seed)
        assert ctx._scope == "viewer"
        assert ctx.get("seed_key") == "seed_val"
        assert ctx.get("ctx_key") == "ctx_val"

    def test_create_binding_scope_exception_falls_back_to_star(self):
        w = MagicMock()
        w.binding_scope.side_effect = RuntimeError("broken")
        ctx = CommandContext.create(w)
        assert ctx._scope == "*"


class TestMergeSeedEdgeCases:
    def test_merge_seed_none_is_noop(self):
        ctx = CommandContext()
        ctx.pos = (1, 2)
        result = CommandContext.merge_seed(ctx, None)
        assert result is ctx
        assert ctx.pos == (1, 2)

    def test_merge_seed_overrides_fields(self):
        seed = CommandContext()
        seed.pos = QtCore.QPoint(10, 10)
        seed.global_pos = QtCore.QPoint(11, 11)
        seed.start_pos = QtCore.QPoint(12, 12)
        seed.start_global_pos = QtCore.QPoint(13, 13)
        seed.wheel_steps = 3
        seed._scope = "viewer"
        seed.extras.update({"k": "seed", "only_seed": 1})

        ctx = CommandContext()
        ctx.pos = QtCore.QPoint(1, 1)
        ctx.global_pos = QtCore.QPoint(2, 2)
        ctx.start_pos = QtCore.QPoint(3, 3)
        ctx.start_global_pos = QtCore.QPoint(4, 4)
        ctx.wheel_steps = 1
        ctx._scope = "*"
        ctx.extras.update({"k": "ctx", "only_ctx": 2})

        CommandContext.merge_seed(ctx, seed)

        assert ctx.pos == seed.pos
        assert ctx.global_pos == seed.global_pos
        assert ctx.start_pos == seed.start_pos
        assert ctx.start_global_pos == seed.start_global_pos
        assert ctx.wheel_steps == 3
        assert ctx._scope == "viewer"
        assert ctx.get("k") == "seed"
        assert ctx.get("only_seed") == 1
        assert ctx.get("only_ctx") == 2
