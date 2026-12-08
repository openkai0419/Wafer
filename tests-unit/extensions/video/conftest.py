import sys
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def viewer_mpv(monkeypatch):
    from extensions.video.viewer_widget import VideoViewerWidget

    mpv = MagicMock()
    monkeypatch.setitem(sys.modules, "mpv", mpv)
    monkeypatch.setattr(VideoViewerWidget, "_mpv_mod", mpv)
    monkeypatch.setattr(VideoViewerWidget, "_mpv_checked", True)
    monkeypatch.setattr("extensions.video.viewer_widget.ActionKit.UIMixin.init_command_binding", lambda self, *a, **kw: None)
    return mpv


@pytest.fixture
def make_video_viewer(qtbot, viewer_mpv):
    from extensions.video.viewer import VideoViewerPlugin

    plugins = []

    def make():
        plugin = VideoViewerPlugin()
        qtbot.addWidget(plugin.widget)
        plugins.append(plugin)
        return plugin

    yield make
    for plugin in plugins:
        plugin.widget.cleanup()
