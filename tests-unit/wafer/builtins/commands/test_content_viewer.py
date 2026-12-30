from unittest.mock import MagicMock, patch

from PySide6 import QtCore

from wafer.builtins.commands.content_viewer import (
    _nav_direction,
    navigate_file_by_mouse_position,
    next_file,
    prev_file,
    toggle_slideshow,
)


class DummyCtx:
    def __init__(self, viewer, *, widget=None, global_pos=None):
        self._viewer = viewer
        self._widget = widget
        self.global_pos = global_pos

    def get(self, key, default=None):
        return default

    def get_instance(self, name, default=None):
        if name == "FileViewerController":
            return self._viewer
        return default


def _make_viewer():
    viewer = MagicMock()
    viewer.navigate_next = MagicMock()
    viewer.navigate_prev = MagicMock()
    return viewer


class _WidgetStub:
    def __init__(self, rect, local_pos):
        self._rect = rect
        self._local_pos = local_pos

    def rect(self):
        return self._rect

    def mapFromGlobal(self, global_pos):
        return self._local_pos


def real_controller(qtbot, items):
    from wafer.app.viewer.preview.content_viewer import ContentViewerWidget
    from wafer.app.viewer.preview.file_model import FileViewModel
    from wafer.app.viewer.preview.file_viewer import FileViewerController
    from wafer.app.viewer.preview.meta_panel import MetaViewerWidget

    model = FileViewModel()
    content, meta = ContentViewerWidget(), MetaViewerWidget()
    qtbot.addWidget(content)
    qtbot.addWidget(meta)
    model.set_items(items, None)
    model.set_current_index(0)
    return FileViewerController(model, content, meta), model


def test_next_and_prev_move_by_step_and_loop(qtbot):
    controller, model = real_controller(qtbot, ["a", "b", "c", "d", "e"])
    ctx = DummyCtx(controller)

    next_file(ctx, step=2)
    assert model.current_index() == 2

    prev_file(ctx, step=3, loop=True)
    assert model.current_index() == 4


def test_nav_direction_defaults_to_left_right_axis():
    center = QtCore.QPoint(50, 50)
    assert _nav_direction(QtCore.QPoint(90, 60), center) == "next"
    assert _nav_direction(QtCore.QPoint(10, 45), center) == "prev"
    assert _nav_direction(QtCore.QPoint(55, 95), center) == "next"
    assert _nav_direction(QtCore.QPoint(48, 5), center) == "prev"


def test_nav_direction_supports_axis_aliases_and_invert():
    center = QtCore.QPoint(50, 50)
    assert _nav_direction(QtCore.QPoint(10, 90), center, axis="left/right") == "prev"
    assert _nav_direction(QtCore.QPoint(10, 90), center, axis="up/down") == "next"
    assert _nav_direction(QtCore.QPoint(10, 90), center, axis="horizontal") == "prev"
    assert _nav_direction(QtCore.QPoint(10, 90), center, axis="vertical") == "next"
    assert _nav_direction(QtCore.QPoint(20, 90), center, axis="dominant") == "next"
    assert _nav_direction(QtCore.QPoint(90, 60), center, invert=True) == "prev"


def test_navigate_file_by_mouse_position_invokes_next_and_prev_commands():
    viewer = _make_viewer()
    right_widget = _WidgetStub(QtCore.QRect(0, 0, 100, 100), QtCore.QPoint(90, 40))
    left_widget = _WidgetStub(QtCore.QRect(0, 0, 100, 100), QtCore.QPoint(10, 40))

    right_ctx = DummyCtx(viewer, widget=right_widget, global_pos=QtCore.QPoint(0, 0))
    left_ctx = DummyCtx(viewer, widget=left_widget, global_pos=QtCore.QPoint(0, 0))
    with patch("wafer.builtins.commands.content_viewer.BridgeCommand.invoke") as mock_invoke:
        navigate_file_by_mouse_position(right_ctx)
        mock_invoke.assert_called_once_with("fv.next_file", ctx=right_ctx)

        mock_invoke.reset_mock()
        navigate_file_by_mouse_position(left_ctx)
        mock_invoke.assert_called_once_with("fv.prev_file", ctx=left_ctx)

    viewer.navigate_next.assert_not_called()
    viewer.navigate_prev.assert_not_called()


def test_navigate_file_by_mouse_position_honors_invert_and_axis():
    viewer = _make_viewer()
    widget = _WidgetStub(QtCore.QRect(0, 0, 100, 100), QtCore.QPoint(90, 40))

    invert_ctx = DummyCtx(viewer, widget=widget, global_pos=QtCore.QPoint(0, 0))
    normal_ctx = DummyCtx(viewer, widget=widget, global_pos=QtCore.QPoint(0, 0))
    with patch("wafer.builtins.commands.content_viewer.BridgeCommand.invoke") as mock_invoke:
        navigate_file_by_mouse_position(invert_ctx, invert=True)
        mock_invoke.assert_called_once_with("fv.prev_file", ctx=invert_ctx)

        mock_invoke.reset_mock()
        navigate_file_by_mouse_position(normal_ctx)
        mock_invoke.assert_called_once_with("fv.next_file", ctx=normal_ctx)

    widget = _WidgetStub(QtCore.QRect(0, 0, 100, 100), QtCore.QPoint(10, 90))
    horizontal_ctx = DummyCtx(viewer, widget=widget, global_pos=QtCore.QPoint(0, 0))
    vertical_ctx = DummyCtx(viewer, widget=widget, global_pos=QtCore.QPoint(0, 0))
    with patch("wafer.builtins.commands.content_viewer.BridgeCommand.invoke") as mock_invoke:
        navigate_file_by_mouse_position(horizontal_ctx, axis="left/right")
        mock_invoke.assert_called_once_with("fv.prev_file", ctx=horizontal_ctx)

        mock_invoke.reset_mock()
        navigate_file_by_mouse_position(vertical_ctx, axis="up/down")
        mock_invoke.assert_called_once_with("fv.next_file", ctx=vertical_ctx)

    viewer.navigate_next.assert_not_called()
    viewer.navigate_prev.assert_not_called()


def test_navigate_file_by_mouse_position_ignores_legacy_loop_argument():
    viewer = _make_viewer()
    ctx = DummyCtx(viewer, widget=_WidgetStub(QtCore.QRect(0, 0, 100, 100), QtCore.QPoint(90, 40)), global_pos=QtCore.QPoint(0, 0))

    with patch("wafer.builtins.commands.content_viewer.BridgeCommand.invoke") as mock_invoke:
        navigate_file_by_mouse_position(ctx, loop=True)

    mock_invoke.assert_called_once_with("fv.next_file", ctx=ctx)


def test_navigate_file_by_mouse_position_warns_without_widget(monkeypatch):
    viewer = _make_viewer()
    warnings = []

    monkeypatch.setattr("wafer.builtins.commands.content_viewer.Notifier.warning", warnings.append)

    with patch("wafer.builtins.commands.content_viewer.BridgeCommand.invoke") as mock_invoke:
        navigate_file_by_mouse_position(DummyCtx(viewer))

    assert warnings == ["Positional navigation requires a bound widget"]
    mock_invoke.assert_not_called()
    viewer.navigate_next.assert_not_called()
    viewer.navigate_prev.assert_not_called()


class _SlideshowCtx:
    def __init__(self, fv):
        self._fv = fv

    def get(self, key, default=None):
        return default

    def get_instance(self, name, default=None):
        if name == "FileViewerController":
            return self._fv
        return default


def test_toggle_slideshow_starts_autoplay():
    fv = MagicMock()
    fv.autoplay_active = False
    ctx = _SlideshowCtx(fv)
    toggle_slideshow(ctx, interval=5.0, loop=True)
    fv.toggle_autoplay.assert_called_once_with(interval_ms=5000, loop=True)
