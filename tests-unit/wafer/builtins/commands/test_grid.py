import pytest

from wafer.builtins.commands.grid import GridViewCommands


class FakeScroll:
    def __init__(self):
        self.running = None

    def is_scrolling(self):
        return self.running is not None

    def start_auto_scroll(self, speed, base_speed, loop=False, query_on_loop=False):
        self.running = (speed, base_speed, loop, query_on_loop)

    def stop_auto_scroll(self):
        self.running = None


class FakeGridView:
    def __init__(self):
        self.parent_scroll = FakeScroll()

    def get_adjusted_scroll_speed(self, base_speed):
        return base_speed * 0.5


class FakeCtx:
    def __init__(self, view):
        self.view = view

    def get_instance(self, name):
        return self.view


class TestToggleAutoscrollCommand:
    def test_starts_with_the_adjusted_speed_and_options(self):
        view = FakeGridView()

        GridViewCommands.toggle_autoscroll(FakeCtx(view), speed=100, loop=True, query_on_loop=True)

        assert view.parent_scroll.running == (50.0, 100, True, True)

    def test_second_toggle_stops_scrolling(self):
        view = FakeGridView()
        ctx = FakeCtx(view)

        GridViewCommands.toggle_autoscroll(ctx, speed=100)
        GridViewCommands.toggle_autoscroll(ctx, speed=100)

        assert not view.parent_scroll.is_scrolling()


class TestKeepPositionCommands:
    @pytest.mark.parametrize("mode", ["center_index", "center_path", "selection"])
    def test_command_sets_the_mode(self, mode):
        from unittest.mock import MagicMock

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


class TestSyncWithFileViewerCommands:
    def test_the_sync_command_turns_following_on_and_off(self, grid_parts):
        from wafer.builtins.commands import grid as grid_mod

        grid_parts.registry.register("ViewerFollower", grid_parts.follower)
        ctx = grid_parts.context_at(0)
        assert not grid_mod.sync_file_viewer_checked()

        GridViewCommands.toggle_sync_file_viewer(ctx)
        assert grid_parts.follower.enabled and grid_mod.sync_file_viewer_checked()

        GridViewCommands.toggle_sync_file_viewer(ctx)
        assert not grid_parts.follower.enabled and not grid_mod.sync_file_viewer_checked()

    def test_the_smooth_command_turns_the_flow_on_and_off(self, grid_parts):
        from wafer.builtins.commands import grid as grid_mod

        grid_parts.registry.register("ViewerFollower", grid_parts.follower)
        ctx = grid_parts.context_at(0)
        assert grid_mod.smooth_slideshow_checked()

        GridViewCommands.toggle_smooth_slideshow_scroll(ctx)
        assert not grid_parts.follower.smooth and not grid_mod.smooth_slideshow_checked()

        GridViewCommands.toggle_smooth_slideshow_scroll(ctx)
        assert grid_parts.follower.smooth and grid_mod.smooth_slideshow_checked()

    def test_without_a_follower_the_toggles_do_nothing(self, grid_parts):
        from wafer.builtins.commands import grid as grid_mod

        ctx = grid_parts.context_at(0)

        GridViewCommands.toggle_sync_file_viewer(ctx)
        GridViewCommands.toggle_smooth_slideshow_scroll(ctx)

        assert not grid_mod.sync_file_viewer_checked()
        assert not grid_mod.smooth_slideshow_checked()
        assert not grid_parts.follower.enabled and grid_parts.follower.smooth

    def test_showing_a_cell_does_not_move_the_grid(self, followed_grid):
        gv = followed_grid.gv
        ctx = followed_grid.context_at(16)
        assert gv.index_at_pos(ctx.pos) == 16

        GridViewCommands.show_at_pos(ctx)

        assert followed_grid.model.path() == "/img/16.png"
        assert followed_grid.position() == 700

    def test_the_grid_follows_a_file_shown_another_way(self, followed_grid):
        followed_grid.model.set_current_index(16)

        assert followed_grid.position() != 700

    def test_a_cell_is_shown_without_a_follower(self, grid_parts):
        grid_parts.gv._primary_bar().setValue(700)
        ctx = grid_parts.context_at(16)

        GridViewCommands.show_at_pos(ctx)

        assert grid_parts.model.path() == "/img/16.png"
        assert grid_parts.position() == 700
