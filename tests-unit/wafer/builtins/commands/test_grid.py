import pytest

from wafer.builtins.commands.grid import (
    ORIENTATION_CHOICES,
    _CMD_IDS,
    _CMD_TO_CHOICE,
    _CHOICE_TO_CMD,
    _CHOICE_TO_INDEX,
)


class TestOrientationMappings:
    def test_mappings_are_consistent_roundtrips(self):
        assert list(_CMD_TO_CHOICE.keys()) == _CMD_IDS
        assert list(_CHOICE_TO_CMD.keys()) == ORIENTATION_CHOICES
        assert len(_CMD_IDS) == len(ORIENTATION_CHOICES)
        for cmd_id in _CMD_IDS:
            assert _CHOICE_TO_CMD[_CMD_TO_CHOICE[cmd_id]] == cmd_id
        for i, choice in enumerate(ORIENTATION_CHOICES):
            assert _CMD_TO_CHOICE[_CHOICE_TO_CMD[choice]] == choice
            assert _CHOICE_TO_INDEX[choice] == i


class TestToggleAutoscrollCommand:
    def test_toggle_autoscroll_passes_speed_and_loop_options(self):
        from unittest.mock import MagicMock, PropertyMock
        from wafer.builtins.commands.grid import GridViewCommands

        ctx = MagicMock()
        view = MagicMock()
        scroll = MagicMock()
        scroll.is_scrolling.return_value = False
        view.get_adjusted_scroll_speed.return_value = 42.0
        type(view).parent_scroll = PropertyMock(return_value=scroll)
        ctx.get_instance.return_value = view

        GridViewCommands.toggle_autoscroll(ctx, speed=100)

        view.get_adjusted_scroll_speed.assert_called_once_with(100)
        scroll.start_auto_scroll.assert_called_once_with(42.0, 100, loop=False, query_on_loop=False)

        scroll.start_auto_scroll.reset_mock()
        GridViewCommands.toggle_autoscroll(ctx, speed=100, loop=True, query_on_loop=True)
        scroll.start_auto_scroll.assert_called_once_with(42.0, 100, loop=True, query_on_loop=True)

    def test_toggle_autoscroll_stops_when_scrolling(self):
        from unittest.mock import MagicMock, PropertyMock
        from wafer.builtins.commands.grid import GridViewCommands

        ctx = MagicMock()
        view = MagicMock()
        scroll = MagicMock()
        scroll.is_scrolling.return_value = True
        type(view).parent_scroll = PropertyMock(return_value=scroll)
        ctx.get_instance.return_value = view

        GridViewCommands.toggle_autoscroll(ctx, speed=100)

        scroll.stop_auto_scroll.assert_called_once()
        scroll.start_auto_scroll.assert_not_called()


class TestRadioCommandsHaveResolvers:
    def test_orientation_commands_have_resolver(self):
        from wafer.builtins.commands.grid import GridViewCommands

        cmds = GridViewCommands.commands()
        ori_cmds = [c for c in cmds if hasattr(c, "path") and "grid.orientation_" in c.path]
        assert len(ori_cmds) == len(_CMD_IDS)
        for c in ori_cmds:
            assert c.checked is not None
            assert c.action_group == "grid_orientation"

    def test_layout_commands_have_resolver(self):
        from wafer.builtins.commands.grid import GridViewCommands

        cmds = GridViewCommands.commands()
        layout_cmds = [c for c in cmds if hasattr(c, "path") and "grid.layout_" in c.path]
        assert len(layout_cmds) >= 2
        for c in layout_cmds:
            assert c.checked is not None
            assert c.action_group == "grid_layout_mode"

    def test_scroll_anchor_commands_have_resolver(self):
        from wafer.builtins.commands.grid import GridViewCommands

        cmds = GridViewCommands.commands()
        anchor_cmds = [c for c in cmds if hasattr(c, "path") and "scroll_anchor_" in c.path]
        assert len(anchor_cmds) == 2
        for c in anchor_cmds:
            assert c.checked is not None
            assert c.action_group == "grid_scroll_anchor"


    def test_keep_position_commands_have_resolver(self):
        from wafer.builtins.commands.grid import GridViewCommands

        cmds = GridViewCommands.commands()
        keep_cmds = {c.path: c for c in cmds if hasattr(c, "path") and "grid.keep_" in c.path}
        assert set(keep_cmds) == {"Keep Position/grid.keep_center_index", "Keep Position/grid.keep_center_path", "Keep Position/grid.keep_selection"}
        for c in keep_cmds.values():
            assert c.checked is not None
            assert c.action_group == "grid_keep_position"
        assert not [c for c in cmds if hasattr(c, "path") and "follow_selection" in c.path]


class TestKeepPositionCommands:
    @pytest.mark.parametrize("mode", ["center_index", "center_path", "selection"])
    def test_command_sets_the_mode(self, mode):
        from unittest.mock import MagicMock
        from wafer.builtins.commands.grid import GridViewCommands

        ctx = MagicMock()
        view = MagicMock()
        ctx.get_instance.return_value = view
        command = next(c for c in GridViewCommands.commands() if hasattr(c, "path") and c.path == f"Keep Position/grid.keep_{mode}")

        command.func(ctx)

        view.set_keep_mode.assert_called_once_with(mode)

    @pytest.mark.parametrize("mode", ["center_index", "center_path", "selection"])
    def test_checked_reads_the_view(self, mode, monkeypatch):
        from unittest.mock import MagicMock
        from wafer.builtins.commands import grid

        view = MagicMock()
        view.keep_mode = mode
        monkeypatch.setattr(grid, "_grid", lambda: view)
        prefix = "Keep Position/grid.keep_"
        checked = {c.path.removeprefix(prefix): c.checked() for c in grid.GridViewCommands.commands() if hasattr(c, "path") and c.path.startswith(prefix)}
        assert checked == {m: m == mode for m in ("center_index", "center_path", "selection")}


class TestWheelScrollCommand:
    @staticmethod
    def _scroll(multiplier, wheel_steps=1, direction="down"):
        from unittest.mock import MagicMock
        from wafer.builtins.commands.grid import GridViewCommands

        bar = MagicMock()
        bar.singleStep.return_value = 20
        bar.value.return_value = 1000
        view = MagicMock()
        view.parent_scroll._primary_bar.return_value = bar
        view.parent_scroll._is_primary_reversed.return_value = False
        ctx = MagicMock()
        ctx.get_instance.return_value = view
        ctx.get.side_effect = lambda key, default=None: wheel_steps if key == "wheel_steps" else default
        getattr(GridViewCommands, f"wheel_scroll_{direction}")(ctx, multiplier=multiplier)
        return bar.setValue.call_args.args[0] - 1000

    def test_fractional_multiplier_is_kept(self):
        assert self._scroll(1.5) == 30
        assert self._scroll(0.5) == 10
        assert self._scroll(0.5, wheel_steps=3, direction="up") == -30
