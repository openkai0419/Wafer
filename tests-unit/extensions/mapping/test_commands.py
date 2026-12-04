from unittest.mock import MagicMock

import pytest

from extensions.mapping import commands
from extensions.mapping.commands import MappingGridCommands, MappingViewCommands, ctx_paths
from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.bridge import UI
from wafer.qt.commands.command.context import CommandContext, Lazy


class Ctx(dict):
    def get_instance(self, name, default=None):
        return self.get(f"instance:{name}", default)


def test_ctx_paths_prefers_paths_and_dedups():
    assert ctx_paths(Ctx(paths=["a", "b", "a"], path="z")) == ["a", "b"]
    assert ctx_paths(Ctx(path="z")) == ["z"]
    assert ctx_paths(Ctx()) == []


@pytest.fixture(autouse=True)
def _no_registered_instances(monkeypatch):
    monkeypatch.setattr(InstanceRegistry, "_instance", InstanceRegistry())


def _main_window():
    return UI.register_instance("MainWindow", MagicMock(database_path="db"))


@pytest.fixture
def window():
    return _main_window()


def _ctx(**extras):
    return CommandContext.create(None, "*", extras=extras)


@pytest.mark.parametrize(
    ("extras", "expected"),
    [
        ({"paths": ["a", "b", "a"], "path": "z"}, ["a", "b"]),
        ({"paths": ["a", None, ""]}, ["a"]),
        ({"paths": [], "path": "z"}, ["z"]),
        ({"paths": ("a",), "path": "z"}, ["z"]),
        ({"paths": Lazy(lambda: ["a", "b"])}, ["a", "b"]),
        ({"path": "z"}, ["z"]),
    ],
)
def test_mapping_commands_take_the_paths_from_the_context(monkeypatch, window, extras, expected):
    widget = MagicMock()
    monkeypatch.setattr(commands, "_panel", lambda w: widget)
    commands.mapping_remove(_ctx(**extras))
    commands.mapping_add(_ctx(**extras))
    widget.map_tab.remove_files.assert_called_once_with(expected)
    widget.map_tab.add_files.assert_called_once_with(expected, "db")


def test_set_opens_panel_with_selected_paths(monkeypatch, window):
    widget = MagicMock()
    monkeypatch.setattr(commands, "_panel", lambda w: widget)
    commands.mapping_set(_ctx(paths=["a", "b"]))
    widget.map_tab.set_files.assert_called_once_with(["a", "b"], "db")
    widget.show_map.assert_called_once_with()
    window._layout_manager.ensure_panel_visible.assert_called_once_with("Mapping")


def test_add_and_remove_use_selected_paths(monkeypatch, window):
    widget = MagicMock()
    monkeypatch.setattr(commands, "_panel", lambda w: widget)
    ctx = _ctx(paths=["a"])
    commands.mapping_add(ctx)
    widget.map_tab.add_files.assert_called_once_with(["a"], "db")
    commands.mapping_remove(ctx)
    widget.map_tab.remove_files.assert_called_once_with(["a"])


def test_set_without_paths_does_nothing(monkeypatch, window):
    widget = MagicMock()
    monkeypatch.setattr(commands, "_panel", lambda w: widget)
    commands.mapping_set(_ctx())
    widget.map_tab.set_files.assert_not_called()


def test_set_without_paths_tells_the_user(monkeypatch, window):
    shown = []
    monkeypatch.setattr(commands.Notifier, "info", shown.append)
    monkeypatch.setattr(commands, "_panel", lambda w: MagicMock())
    commands.mapping_set(_ctx())
    assert shown == ["No files selected"]


def test_command_ids():
    grid = {c.path.split("/")[-1] for c in MappingGridCommands.commands() if not isinstance(c, str)}
    view = {c.path for c in MappingViewCommands.commands() if not isinstance(c, str)}
    assert grid == {"mapping.set", "mapping.add", "mapping.remove"}
    assert MappingGridCommands.NAME == "Selection"
    assert MappingViewCommands.NAME == "Widgets/Mapping"
    assert view == {
        "mapping.select_all",
        "mapping.frame_selection",
        "mapping.drill_down",
        "mapping.drill_up",
        "mapping.recompute",
        "mapping.toggle_thumbnails",
        "mapping.image_scale_up",
        "mapping.image_scale_down",
        "mapping.selection_mode",
    }


def test_image_scale_commands_take_a_ratio():
    metas = {c.path: c for c in MappingViewCommands.commands() if not isinstance(c, str)}
    for path in ("mapping.image_scale_up", "mapping.image_scale_down"):
        (param,) = metas[path].params
        assert (param.name, param.default) == ("ratio", 1.1)


def test_image_scale_commands_change_only_the_current_tab():
    from extensions.mapping.view_settings import TabSettings

    tab, other = TabSettings(), TabSettings()
    ctx = Ctx(map_panel=MagicMock(tab=tab))
    commands.image_scale_up(ctx, ratio=2.0)
    assert tab.image_scale == 2.0
    commands.image_scale_down(ctx, ratio=4.0)
    assert tab.image_scale == 0.5 and other.image_scale == 1.0


def test_view_commands_toggle_the_tab_they_came_from(monkeypatch):
    from types import SimpleNamespace

    from extensions.mapping.view_settings import TabSettings

    panel, other = SimpleNamespace(tab=TabSettings()), SimpleNamespace(tab=TabSettings())
    monkeypatch.setattr(commands, "map_panel", lambda ctx: ctx.get("map_panel", panel))
    ctx = Ctx(map_panel=panel)
    commands.toggle_thumbnails(ctx)
    commands.toggle_selection_mode(ctx)
    assert not panel.tab.thumbnails_shown and panel.tab.selection_mode == "single"
    assert other.tab.thumbnails_shown and other.tab.selection_mode == "group"
    assert not commands._thumbnails_checked() and not commands._group_mode_checked()


def test_panel_commands_target_the_panel_the_command_came_from(monkeypatch):
    from extensions.mapping.panel import MappingPanel

    space, mapping = MagicMock(), MagicMock()
    monkeypatch.setattr(MappingPanel, "instance", classmethod(lambda cls: MagicMock(current_map=lambda: mapping)))
    commands.select_all(Ctx(map_panel=space))
    commands.frame_selection(Ctx(map_panel=space))
    space.map_view.frame_selection.assert_called_once_with()
    commands.recompute(Ctx(map_panel=space))
    space.select_all.assert_called_once_with()
    space.refresh.assert_called_once_with()
    commands.select_all(Ctx())
    mapping.select_all.assert_called_once_with()


def test_drill_commands_only_drive_the_mapping_panel(monkeypatch):
    from extensions.mapping.widget import MappingWidget

    from extensions.mapping.panel import MappingPanel

    mapping = MagicMock(spec=MappingWidget)
    monkeypatch.setattr(MappingPanel, "instance", classmethod(lambda cls: MagicMock(current_map=lambda: mapping)))
    space = MagicMock()
    commands.drill_down(Ctx(map_panel=space))
    commands.drill_up(Ctx(map_panel=space))
    space.drill_down.assert_not_called()
    mapping.drill_down.assert_not_called()
    mapping.drill_up.assert_not_called()
    commands.drill_down(Ctx(map_panel=mapping))
    commands.drill_up(Ctx())
    mapping.drill_down.assert_called_once_with()
    mapping.drill_up.assert_called_once_with()


def test_set_shows_the_files_on_the_map_tab(qtbot, monkeypatch):
    from extensions.mapping.panel import MappingPanel

    panel = MappingPanel()
    qtbot.addWidget(panel)
    panel.show_settings()
    received = []
    monkeypatch.setattr(panel.map_tab, "set_files", lambda paths, db: received.append((paths, db)))
    window = _main_window()
    window._layout_manager.panel_widget.return_value = panel
    commands.mapping_set(_ctx(paths=["c:/a.png"]))
    assert received == [(["c:/a.png"], "db")] and panel.current_map() is panel.map_tab


def test_there_is_no_label_command():
    from extensions.mapping.view_settings import TabSettings

    assert "mapping.toggle_labels" not in {c.path for c in MappingViewCommands.commands() if not isinstance(c, str)}
    assert "labels" not in TabSettings().to_dict()


def test_both_tabs_select_whole_groups_by_default():
    from extensions.mapping.view_settings import TabSettings

    assert TabSettings().selection_mode == "group"
