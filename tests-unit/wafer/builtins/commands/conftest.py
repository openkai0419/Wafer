from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtWidgets

from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.command.context import CommandContext

PATHS = [f"/img/{i}.png" for i in range(40)]


class ModelProvider:
    def __init__(self, model):
        self.model = model

    def on_file_set(self, path):
        self.model.set_path(path)


class GridParts:
    def __init__(self, gv, model, follower, registry):
        self.gv = gv
        self.model = model
        self.follower = follower
        self.registry = registry

    def position(self):
        anim = self.gv._scroll_anim
        if anim is not None and anim.state() == QtCore.QAbstractAnimation.Running:
            anim.setCurrentTime(anim.duration())
        return self.gv._primary_bar().value()

    def context_at(self, index, widget=None, **extras):
        center = self.gv.rects[index].center()
        ctx = CommandContext.create(widget if widget is not None else self.gv, "*", extras=extras or None)
        ctx.pos = QtCore.QPoint(center.x(), center.y() - self.gv._primary_bar().value())
        return ctx


def tiles(n, per_row, height=200, width=800):
    from wafer.plugin.layout.calc import LayoutData

    cell = width // per_row
    rects = [QtCore.QRect(i % per_row * cell, i // per_row * height, cell, height) for i in range(n)]
    return LayoutData(rects, -(-n // per_row) * height, True)


@pytest.fixture
def grid_parts(qtbot, monkeypatch):
    from wafer.app.viewer.grid.grid_view import GridView
    from wafer.app.viewer.grid.viewer_follow import ViewerFollower
    from wafer.app.viewer.preview.file_model import FileViewModel

    registry = InstanceRegistry()
    monkeypatch.setattr(InstanceRegistry, "_instance", registry)
    with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
        gv = GridView(MagicMock())
        qtbot.addWidget(gv)
        gv._pipeline.schedule_render = MagicMock()
        gv._pipeline.request_layout = MagicMock()
        with qtbot.waitSignal(gv.base_height_changed):
            gv.resize(800, 600)
            gv.show()
        gv.set_paths(PATHS, PATHS, [1.0] * 40)
        gv._on_layout_ready(tiles(40, 4))
        QtWidgets.QApplication.processEvents()
        model = FileViewModel()
        model.set_items(PATHS, PATHS)
        follower = ViewerFollower(gv, model)
        registry.register("GridView", gv)
        provider = ModelProvider(model)
        registry.register("FileListProvider", provider)
        parts = GridParts(gv, model, follower, registry)
        parts.provider = provider
        yield parts
        gv.stop_scroll_animation()
        gv.close()


@pytest.fixture
def followed_grid(grid_parts):
    grid_parts.registry.register("ViewerFollower", grid_parts.follower)
    grid_parts.gv._primary_bar().setValue(700)
    grid_parts.follower.set_enabled(True)
    assert grid_parts.position() == 700
    return grid_parts
