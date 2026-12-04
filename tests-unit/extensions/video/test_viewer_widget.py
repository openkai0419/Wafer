import pytest
from unittest.mock import MagicMock
from PySide6 import QtCore, QtWidgets
from wafer.plugin import ViewerContext


def _context(path: str, *, source: str | None = None, render_path: str | None = None) -> ViewerContext:
    return ViewerContext(path=path, source=source or path, render_path=render_path or path)


@pytest.fixture(autouse=True)
def _patch_mpv_viewer(monkeypatch):
    import sys

    mock = MagicMock()
    monkeypatch.setitem(sys.modules, "mpv", mock)
    from extensions.video.viewer_widget import VideoViewerWidget

    monkeypatch.setattr(VideoViewerWidget, "_mpv_mod", mock)
    monkeypatch.setattr(VideoViewerWidget, "_mpv_checked", True)
    yield mock


@pytest.fixture(autouse=True)
def _patch_binding(monkeypatch):
    monkeypatch.setattr(
        "extensions.video.viewer_widget.ActionKit.UIMixin.init_command_binding",
        lambda self, *a, **kw: None,
    )


class TestVideoViewerWidgetInit:
    def test_creates_player_area(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        assert w._player_area is not None
        assert w._player_area.testAttribute(QtCore.Qt.WidgetAttribute.WA_NativeWindow)
        w.cleanup()

    def test_native_player_does_not_make_neighbour_panels_native(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget

        splitter = QtWidgets.QSplitter()
        neighbour = QtWidgets.QWidget()
        video = VideoViewerWidget()
        splitter.addWidget(neighbour)
        splitter.addWidget(video)
        splitter.show()
        video._control_bar.show()
        assert video._player_area.internalWinId()
        assert video._control_bar.internalWinId()
        assert not video.internalWinId()
        assert not neighbour.internalWinId()
        video.cleanup()
        video.setParent(None)
        splitter.close()

    def test_player_area_paints_black_over_what_was_there(self, qtbot):
        from PySide6 import QtGui
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        area = w._player_area
        area.resize(100, 80)
        image = QtGui.QImage(area.size(), QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor(255, 0, 0))
        area.render(image)
        assert image.pixelColor(50, 40) == QtGui.QColor(0, 0, 0)
        w.cleanup()


class TestVideoViewerWidgetLoad:
    def test_load_starts_pos_timer(self, qtbot, _patch_mpv_viewer):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        _patch_mpv_viewer.MPV.return_value = MagicMock()
        w.load(_context("/test.mp4"))
        assert w._pos_timer.isActive()
        w.cleanup()

    def test_load_uses_render_path_and_context_uses_logical_path(self, qtbot, _patch_mpv_viewer):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        mock_player = MagicMock()
        _patch_mpv_viewer.MPV.return_value = mock_player
        context = _context("/archive.zip::test.mp4", source="/archive.zip", render_path="/cache/test.mp4")

        w.load(context)
        ctx = w.extend_context(None, None)

        mock_player.play.assert_called_once_with("/cache/test.mp4")
        assert ctx == {
            "path": "/archive.zip::test.mp4",
            "paths": ["/archive.zip::test.mp4"],
            "source": "/archive.zip",
            "sources": ["/archive.zip"],
            "render_path": "/cache/test.mp4",
            "render_paths": ["/cache/test.mp4"],
        }
        w.cleanup()


class TestVideoViewerWidgetClear:
    def test_clear_stops_player(self, qtbot, _patch_mpv_viewer):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        mock_player = MagicMock()
        _patch_mpv_viewer.MPV.return_value = mock_player
        w.load(_context("/test.mp4"))
        w.clear()
        mock_player.command.assert_called_with("stop")
        assert w._path is None
        w.cleanup()

    def test_clear_stops_timer(self, qtbot, _patch_mpv_viewer):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        _patch_mpv_viewer.MPV.return_value = MagicMock()
        w.load(_context("/test.mp4"))
        w.clear()
        assert not w._pos_timer.isActive()
        w.cleanup()


class TestVideoViewerWidgetControls:
    def _make_widget(self, qtbot, mock_mpv):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        mock_player = MagicMock()
        mock_player.pause = False
        mock_mpv.MPV.return_value = mock_player
        w.load(_context("/test.mp4"))
        return w, mock_player

    def test_toggle_pause(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.toggle_pause()
        assert player.pause is True
        w.cleanup()

    def test_set_volume(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.set_volume(75)
        assert w._volume == 75
        assert player.volume == 75
        assert w._control_bar.volume_slider.value() == 75
        w.cleanup()

    def test_set_volume_clamps(self, qtbot, _patch_mpv_viewer):
        w, _ = self._make_widget(qtbot, _patch_mpv_viewer)
        w.set_volume(150)
        assert w._volume == 100
        w.set_volume(-10)
        assert w._volume == 0
        w.cleanup()

    def test_toggle_mute(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.toggle_mute()
        assert w.muted is True
        assert player.mute is True
        w.toggle_mute()
        assert w.muted is False
        assert player.mute is False
        w.cleanup()

    def test_volume_change_unmutes(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.toggle_mute()
        assert w.muted is True
        w._on_volume_changed(50)
        assert w.muted is False
        assert player.mute is False
        assert w._volume == 50
        w.cleanup()

    def test_set_speed(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.set_speed(2.0)
        assert w._speed == 2.0
        assert player.speed == 2.0
        w.cleanup()

    def test_set_speed_clamps(self, qtbot, _patch_mpv_viewer):
        w, _ = self._make_widget(qtbot, _patch_mpv_viewer)
        w.set_speed(0.1)
        assert w._speed == 0.25
        w.set_speed(5.0)
        assert w._speed == 3.0
        w.cleanup()

    def test_toggle_fit_mode(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        assert w.cover_mode is False
        w.toggle_fit_mode()
        assert w.cover_mode is True
        assert player.__setitem__.call_args_list[-1] == (("panscan", 1.0),)
        w.cleanup()

    def test_toggle_loop(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        assert w.looping is True
        w.toggle_loop()
        assert w.looping is False
        assert player.__setitem__.call_args_list[-1] == (("loop-file", "no"),)
        w.cleanup()

    def test_background_pauses_when_enabled(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.set_pause_in_background(True)
        player.pause = False
        w._on_app_state_changed(QtCore.Qt.ApplicationState.ApplicationInactive)
        assert player.pause is True
        assert w._paused_by_background is True
        w.cleanup()

    def test_background_does_not_pause_when_disabled(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        assert w.pause_in_background is False
        player.pause = False
        w._on_app_state_changed(QtCore.Qt.ApplicationState.ApplicationInactive)
        assert player.pause is False
        assert w._paused_by_background is False
        w.cleanup()

    def test_foreground_resumes_after_background(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.set_pause_in_background(True)
        player.pause = False
        w._on_app_state_changed(QtCore.Qt.ApplicationState.ApplicationInactive)
        assert player.pause is True
        w._on_app_state_changed(QtCore.Qt.ApplicationState.ApplicationActive)
        assert player.pause is False
        assert w._paused_by_background is False
        w.cleanup()

    def test_foreground_does_not_resume_if_manually_paused(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        player.pause = True
        w._on_app_state_changed(QtCore.Qt.ApplicationState.ApplicationInactive)
        assert w._paused_by_background is False
        w._on_app_state_changed(QtCore.Qt.ApplicationState.ApplicationActive)
        assert player.pause is True
        w.cleanup()


class TestVideoViewerWidgetControlBarVisibility:
    def test_show_controls(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        assert not w._controls_visible
        w._show_controls()
        assert w._controls_visible
        assert not w._control_bar.isHidden()
        w.cleanup()

    def test_hide_controls(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        w._show_controls()
        w._hide_controls()
        assert not w._controls_visible
        assert w._control_bar.isHidden()
        w.cleanup()

    def test_control_enter_stops_hide_timer(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        w._show_controls()
        assert w._hide_timer.isActive()
        w._on_control_enter()
        assert not w._hide_timer.isActive()
        w.cleanup()


class TestVideoViewerWidgetNoPlayer:
    def test_controls_noop_without_player(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        w.toggle_pause()
        w.seek(10)
        w.frame_step()
        w.clear()
        assert w._player is None
        w.cleanup()


class TestVideoControlBar:
    def test_native_window_attribute(self, qtbot):
        from extensions.video.viewer_widget import VideoControlBar

        bar = VideoControlBar()
        assert bar.testAttribute(QtCore.Qt.WidgetAttribute.WA_NativeWindow)


class TestFormatTime:
    def test_zero(self):
        from extensions.video.viewer_widget import _format_time

        assert _format_time(0) == "00:00"

    def test_seconds(self):
        from extensions.video.viewer_widget import _format_time

        assert _format_time(65) == "01:05"

    def test_hours(self):
        from extensions.video.viewer_widget import _format_time

        assert _format_time(3661) == "1:01:01"

    def test_none(self):
        from extensions.video.viewer_widget import _format_time

        assert _format_time(None) == "00:00"


class TestThemeIntegration:
    def test_control_bar_uses_palette_bg(self, qtbot):
        from extensions.video.viewer_widget import VideoControlBar
        from wafer.qt.theme import ThemeManager

        bar = VideoControlBar()
        palette = ThemeManager.instance().palette
        bg = bar.palette().color(QtWidgets.QWidget().backgroundRole())
        from PySide6.QtGui import QColor

        expected = QColor(palette.bg_primary)
        expected.setAlpha(200)
        assert bg.red() == expected.red()
        assert bg.green() == expected.green()
        assert bg.blue() == expected.blue()

    def test_volume_popup_theme_applied(self, qtbot):
        from extensions.video.viewer_widget import VolumePopup
        from wafer.qt.palette import LIGHT

        popup = VolumePopup()
        popup.apply_theme(LIGHT)
        style = popup.styleSheet()
        assert LIGHT.accent in style
        popup.close()

    def test_theme_change_propagates_to_control_bar(self, qtbot):
        from extensions.video.viewer_widget import VideoViewerWidget
        from wafer.qt.theme import ThemeManager
        from wafer.qt.palette import LIGHT, DARK

        w = VideoViewerWidget()
        tm = ThemeManager.instance()
        tm.set_light()
        style = w._control_bar.styleSheet()
        assert LIGHT.accent in style
        tm.set_dark()
        style = w._control_bar.styleSheet()
        assert DARK.accent in style
        w.cleanup()


class TestAutoplayObserver:
    def _make_widget(self, qtbot, mock_mpv):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        mock_player = MagicMock()
        mock_player.pause = False
        mock_player.duration = 10.0
        mock_mpv.MPV.return_value = mock_player
        w.load(_context("/test.mp4"))
        return w, mock_player

    def test_eof_observer_fires_advance_when_not_looping(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = False
        w._on_mpv_eof("eof-reached", True)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 1
        assert w._autoplay_advance is None
        w.cleanup()

    def test_eof_observer_ignored_when_looping(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = True
        w._on_mpv_eof("eof-reached", True)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 0
        assert w._autoplay_advance is not None
        w.cleanup()

    def test_eof_observer_ignored_when_no_advance(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w._autoplay_advance = None
        w.looping = False
        w._on_mpv_eof("eof-reached", True)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        w.cleanup()

    def test_eof_observer_ignored_when_value_false(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = False
        w._on_mpv_eof("eof-reached", False)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 0
        w.cleanup()

    def test_time_pos_wraparound_fires_advance_when_looping(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = True
        player.duration = 10.0
        w._prev_time_pos = 9.0
        w._on_mpv_time_pos("time-pos", 0.5)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 1
        assert w._autoplay_advance is None
        w.cleanup()

    def test_backward_seek_while_looping_does_not_advance(self, qtbot, _patch_mpv_viewer):
        from types import SimpleNamespace

        from PySide6.QtWidgets import QApplication

        from extensions.video.widget import MPV_EVENT_PLAYBACK_RESTART

        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = True
        player.duration = 10.0
        w._on_mpv_time_pos("time-pos", 9.0)
        w.seek_absolute(0.5)
        w._on_mpv_time_pos("time-pos", 9.1)
        w._on_mpv_event(SimpleNamespace(event_id=SimpleNamespace(value=MPV_EVENT_PLAYBACK_RESTART)))
        w._on_mpv_time_pos("time-pos", 0.5)
        w._on_mpv_time_pos("time-pos", 0.6)
        QApplication.processEvents()
        assert called == []
        w._on_mpv_time_pos("time-pos", 9.5)
        w._on_mpv_time_pos("time-pos", 0.1)
        QApplication.processEvents()
        assert called == [True]
        w.cleanup()

    def test_time_pos_no_wraparound_no_advance(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = True
        player.duration = 10.0
        w._prev_time_pos = 3.0
        w._on_mpv_time_pos("time-pos", 4.0)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 0
        assert w._autoplay_advance is not None
        w.cleanup()

    def test_time_pos_not_looping_only_tracks(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w.looping = False
        w._prev_time_pos = 9.0
        w._on_mpv_time_pos("time-pos", 0.5)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 0
        assert w._prev_time_pos == 0.5
        w.cleanup()

    def test_load_resets_prev_time_pos(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w._prev_time_pos = 5.0
        w.load(_context("/test2.mp4"))
        assert w._prev_time_pos is None
        w.cleanup()

    def test_clear_resets_prev_time_pos(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w._prev_time_pos = 5.0
        w.clear()
        assert w._prev_time_pos is None
        w.cleanup()

    def test_fire_autoplay_advance_only_once(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        called = []
        w._autoplay_advance = lambda: called.append(True)
        w._fire_autoplay_advance()
        w._fire_autoplay_advance()
        assert len(called) == 1
        w.cleanup()

    def test_deactivate_clears_autoplay(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w._autoplay_advance = lambda: None
        w.deactivate()
        assert w._autoplay_advance is None
        w.cleanup()

    def test_set_autoplay_advance_fires_immediately_on_eof(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        player.eof_reached = True
        w.looping = False
        called = []
        w.set_autoplay_advance(lambda: called.append(True))
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 1
        assert w._autoplay_advance is None
        w.cleanup()

    def test_set_autoplay_advance_no_fire_when_not_eof(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        player.eof_reached = False
        w.looping = False
        called = []
        w.set_autoplay_advance(lambda: called.append(True))
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 0
        assert w._autoplay_advance is not None
        w.cleanup()

    def test_set_autoplay_advance_no_fire_when_looping(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        player.eof_reached = True
        w.looping = True
        called = []
        w.set_autoplay_advance(lambda: called.append(True))
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        assert len(called) == 0
        assert w._autoplay_advance is not None
        w.cleanup()


class TestVideoViewerWidgetBackgroundSuspend:
    def _make_widget(self, qtbot, mock_mpv, minimized=False):
        from extensions.video.viewer_widget import VideoViewerWidget

        w = VideoViewerWidget()
        w.window = lambda: type("W", (), {"isMinimized": staticmethod(lambda: minimized)})()
        mock_player = MagicMock()
        mock_player.pause = False
        mock_mpv.MPV.return_value = mock_player
        return w, mock_player

    def test_suspend_disables_video_track(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.load(_context("/test.mp4"))
        w._suspend_video()
        assert w._video_suspended is True
        assert player.vid == "no"
        w.cleanup()

    def test_resume_reenables_video_track(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.load(_context("/test.mp4"))
        w._suspend_video()
        w._resume_video()
        assert w._video_suspended is False
        assert player.vid == "auto"
        w.cleanup()

    def test_resume_without_suspend_is_noop(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer)
        w.load(_context("/test.mp4"))
        w._resume_video()
        assert w._video_suspended is False
        w.cleanup()

    def test_hideevent_suspends_when_minimized(self, qtbot, _patch_mpv_viewer):
        from PySide6.QtGui import QHideEvent

        w, player = self._make_widget(qtbot, _patch_mpv_viewer, minimized=True)
        w.load(_context("/test.mp4"))
        w.hideEvent(QHideEvent())
        assert w._video_suspended is True
        assert player.vid == "no"
        w.cleanup()

    def test_hideevent_ignores_non_minimized(self, qtbot, _patch_mpv_viewer):
        from PySide6.QtGui import QHideEvent

        w, player = self._make_widget(qtbot, _patch_mpv_viewer, minimized=False)
        w.load(_context("/test.mp4"))
        w.hideEvent(QHideEvent())
        assert w._video_suspended is False
        w.cleanup()

    def test_showevent_resumes_after_minimized_suspend(self, qtbot, _patch_mpv_viewer):
        from PySide6.QtGui import QHideEvent, QShowEvent

        w, player = self._make_widget(qtbot, _patch_mpv_viewer, minimized=True)
        w.load(_context("/test.mp4"))
        w.hideEvent(QHideEvent())
        w.showEvent(QShowEvent())
        assert w._video_suspended is False
        assert player.vid == "auto"
        w.cleanup()

    def test_load_while_minimized_suspends(self, qtbot, _patch_mpv_viewer):
        w, player = self._make_widget(qtbot, _patch_mpv_viewer, minimized=True)
        w.load(_context("/test.mp4"))
        assert w._video_suspended is True
        assert player.vid == "no"
        w.cleanup()
