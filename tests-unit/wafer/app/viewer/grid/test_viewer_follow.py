from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtWidgets

from .test_grid_view import _tiles

PATHS = [f"/img/{i}.png" for i in range(40)]


@pytest.fixture
def parts(qtbot):
    from wafer.app.viewer.grid.grid_view import GridView
    from wafer.app.viewer.preview.file_model import FileViewModel
    from wafer.app.viewer.preview.file_viewer import FileViewerController

    with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
        gv = GridView(MagicMock())
        qtbot.addWidget(gv)
        gv._pipeline.schedule_render = MagicMock()
        gv._pipeline.request_layout = MagicMock()
        with qtbot.waitSignal(gv.base_height_changed):
            gv.resize(800, 600)
            gv.show()
        gv.set_paths(PATHS, PATHS, [1.0] * 40)
        gv._on_layout_ready(_tiles(40, 4))
        QtWidgets.QApplication.processEvents()
        gv._primary_bar().setValue(0)
        model = FileViewModel()
        model.set_items(PATHS, PATHS)
        viewer = FileViewerController(model, MagicMock(), MagicMock())
        yield gv, model, viewer
        viewer.stop_autoplay()
        gv.stop_scroll_animation()
        gv.close()


@pytest.fixture
def gv(parts):
    return parts[0]


@pytest.fixture
def model(parts):
    return parts[1]


@pytest.fixture
def viewer(parts):
    return parts[2]


@pytest.fixture
def follower(parts):
    from wafer.app.viewer.grid.viewer_follow import ViewerFollower

    gv, model, viewer = parts
    return ViewerFollower(gv, model, viewer)


def settle(gv):
    anim = gv._scroll_anim
    if anim is not None and anim.state() == QtCore.QAbstractAnimation.Running:
        anim.setCurrentTime(anim.duration())
    return gv._primary_bar().value()


def running(gv):
    return gv._scroll_anim is not None and gv._scroll_anim.state() == QtCore.QAbstractAnimation.Running


def centered(gv, index):
    return gv.clamp_to_scroll_range(gv.index_scroll_value(index))


def test_off_by_default_the_grid_stays(gv, model, follower):
    model.set_current_index(21)

    assert not follower.enabled
    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_moving_to_another_file_centers_it(gv, model, follower):
    follower.set_enabled(True)

    model.set_current_index(21)

    assert settle(gv) == centered(gv, 21) != 0


def test_turning_it_on_goes_to_the_current_file(gv, model, follower):
    model.set_current_index(21)
    assert gv._primary_bar().value() == 0

    follower.set_enabled(True)

    assert settle(gv) == centered(gv, 21)


def test_a_smooth_slideshow_flows_toward_the_next_image(gv, model, viewer, follower):
    model.set_current_index(20)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)

    viewer.slide_shown.emit(2000, 1)

    anim = gv._scroll_anim
    assert anim.endValue() == gv.flow_target(21) != centered(gv, 20)
    assert anim.duration() == 2000
    assert anim.easingCurve().type() == QtCore.QEasingCurve.Linear


def test_a_smooth_slideshow_does_not_jump_on_each_file_change(gv, model, viewer, follower):
    follower.set_enabled(True)
    viewer.start_autoplay(interval_ms=2000)

    model.set_current_index(21)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_a_slideshow_without_smooth_moves_once_per_image(gv, model, viewer, follower):
    follower.set_enabled(True)
    follower.set_smooth(False)
    viewer.start_autoplay(interval_ms=2000)

    model.set_current_index(25)
    assert settle(gv) == centered(gv, 25)
    viewer.slide_shown.emit(2000, 1)

    assert not running(gv)
    assert gv._primary_bar().value() == centered(gv, 25)


def test_a_video_slide_goes_to_its_file_and_waits(gv, model, viewer, follower):
    model.set_current_index(25)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)
    gv._primary_bar().setValue(0)

    viewer.slide_shown.emit(0, 1)

    assert settle(gv) == centered(gv, 25)
    assert gv._scroll_anim.easingCurve().type() != QtCore.QEasingCurve.Linear
    assert not running(gv)


def test_a_far_slide_jumps_instead_of_flowing(gv, model, viewer, follower):
    gv._primary_bar().setValue(gv._primary_bar().maximum())
    follower.set_enabled(True)
    viewer.start_autoplay(interval_ms=2000)
    model.set_current_index(0)

    viewer.slide_shown.emit(2000, 1)

    assert gv._scroll_anim.easingCurve().type() != QtCore.QEasingCurve.Linear
    assert settle(gv) == centered(gv, 0)


def test_the_last_slide_does_not_fail(gv, model, viewer, follower):
    model.set_current_index(39)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)

    viewer.slide_shown.emit(2000, 5)

    assert running(gv)
    assert gv._scroll_anim.duration() == 2000
    assert gv._scroll_anim.endValue() == gv.flow_target(39)


def test_stopping_the_slideshow_stops_the_flow(gv, model, viewer, follower):
    model.set_current_index(20)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)
    viewer.slide_shown.emit(2000, 4)
    gv._scroll_anim.setCurrentTime(500)
    assert running(gv)

    viewer.stop_autoplay()

    value = gv._primary_bar().value()
    assert not running(gv)
    assert value != gv.flow_target(24)


def test_turning_it_off_stops_the_flow(gv, model, viewer, follower):
    model.set_current_index(20)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)
    viewer.slide_shown.emit(2000, 4)
    assert running(gv)

    follower.set_enabled(False)

    assert not running(gv)


def test_turning_smooth_off_stops_the_flow(gv, model, viewer, follower):
    model.set_current_index(20)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)
    viewer.slide_shown.emit(2000, 4)
    assert running(gv)

    follower.set_smooth(False)

    assert not running(gv)


@pytest.mark.parametrize(
    "stop",
    [
        lambda viewer, follower: viewer.stop_autoplay(),
        lambda viewer, follower: follower.set_smooth(False),
        lambda viewer, follower: follower.set_enabled(False),
    ],
    ids=["slideshow", "smooth", "sync"],
)
def test_a_single_move_reaches_its_end_when_the_flow_is_stopped(gv, viewer, follower, stop):
    follower.set_enabled(True)
    viewer.start_autoplay(interval_ms=2000)
    gv.scroll_to_index(30, animated=True)
    gv._scroll_anim.setCurrentTime(50)

    stop(viewer, follower)

    assert settle(gv) == centered(gv, 30)


def test_a_file_missing_from_the_grid_is_ignored_silently(gv, model, follower):
    from wafer.core.logs import AppLogger
    from wafer.qt.common.notifier import Notifier

    follower.set_enabled(True)
    spies = [patch.object(Notifier, name) for name in ("info", "warning", "error")]
    spies += [patch.object(AppLogger, name) for name in ("info", "warning", "error", "debug")]
    mocks = [s.start() for s in spies]
    try:
        model.set_path("/elsewhere/missing.png")
    finally:
        for s in spies:
            s.stop()

    assert not any(m.called for m in mocks)
    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_a_file_changed_during_relayout_is_shown_after_it(gv, model, qtbot, follower):
    follower.set_enabled(True)
    gv.invalidate()
    model.set_current_index(21)
    assert not running(gv)

    gv._on_layout_ready(_tiles(40, 4))
    qtbot.waitUntil(lambda: running(gv) or gv._primary_bar().value() != 0)

    assert settle(gv) == centered(gv, 21)


def test_relayout_without_a_file_change_keeps_the_position(gv, model, qtbot, follower):
    model.set_current_index(21)
    follower.set_enabled(True)
    settle(gv)
    gv._primary_bar().setValue(200)

    gv.invalidate()
    gv._on_layout_ready(_tiles(40, 4))
    QtWidgets.QApplication.processEvents()

    assert not running(gv)
    assert gv._primary_bar().value() == 200


def test_a_catch_up_refused_by_auto_scroll_is_not_retried_later(gv, model, follower):
    follower.set_enabled(True)
    gv.start_auto_scroll(speed=30)
    gv.invalidate()
    model.set_current_index(21)
    gv._on_layout_ready(_tiles(40, 4))
    QtWidgets.QApplication.processEvents()
    gv.stop_auto_scroll()
    gv._primary_bar().setValue(200)

    gv.invalidate()
    gv._on_layout_ready(_tiles(40, 4))
    QtWidgets.QApplication.processEvents()

    assert not running(gv)
    assert gv._primary_bar().value() == 200


def test_a_catch_up_for_a_missing_file_is_not_retried_for_a_paused_change(gv, model, follower):
    follower.set_enabled(True)
    gv.invalidate()
    model.set_path("/elsewhere/missing.png")
    gv._on_layout_ready(_tiles(40, 4))
    QtWidgets.QApplication.processEvents()
    with follower.paused():
        model.set_current_index(21)
    gv._primary_bar().setValue(200)

    gv.invalidate()
    gv._on_layout_ready(_tiles(40, 4))
    QtWidgets.QApplication.processEvents()

    assert not running(gv)
    assert gv._primary_bar().value() == 200


def test_a_hidden_grid_catches_up_when_shown_again(gv, model, qtbot, follower):
    follower.set_enabled(True)
    gv.set_grid_active(False)
    model.set_current_index(21)

    gv.set_grid_active(True)
    qtbot.waitUntil(lambda: running(gv) or gv._primary_bar().value() != 0)

    assert settle(gv) == centered(gv, 21)


def test_turning_it_off_forgets_what_it_missed(gv, model, qtbot, follower):
    follower.set_enabled(True)
    gv.set_grid_active(False)
    model.set_current_index(21)
    follower.set_enabled(False)

    gv.set_grid_active(True)
    QtWidgets.QApplication.processEvents()

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_auto_scroll_is_not_interrupted(gv, model, follower):
    follower.set_enabled(True)
    gv.start_auto_scroll(speed=30)
    assert gv.is_scrolling()
    before = gv._primary_bar().value()

    model.set_current_index(21)

    assert gv.is_scrolling()
    assert not running(gv)
    assert gv._primary_bar().value() == before


def test_paused_ignores_the_change(gv, model, follower):
    follower.set_enabled(True)

    with follower.paused():
        model.set_current_index(21)
    assert not running(gv)
    assert gv._primary_bar().value() == 0

    model.set_current_index(25)
    assert settle(gv) == centered(gv, 25)


def test_a_video_opened_from_the_grid_does_not_move_it(gv, model, viewer, follower):
    follower.set_enabled(True)
    viewer.start_autoplay(interval_ms=2000)

    with follower.paused():
        model.set_current_index(21)
    viewer.slide_shown.emit(0, 1)
    assert settle(gv) == 0

    model.set_current_index(25)
    viewer.slide_shown.emit(0, 1)
    assert settle(gv) == centered(gv, 25)


def test_a_video_opened_from_the_grid_does_not_move_it_after_a_relayout(gv, model, viewer, follower):
    follower.set_enabled(True)
    viewer.start_autoplay(interval_ms=2000)
    with follower.paused():
        model.set_current_index(21)
    gv.invalidate()
    viewer.slide_shown.emit(0, 1)

    gv._on_layout_ready(_tiles(40, 4))
    QtWidgets.QApplication.processEvents()

    assert settle(gv) == 0


def test_a_video_opened_from_the_grid_ends_the_flow_of_the_image_before_it(gv, model, viewer, follower):
    model.set_current_index(20)
    viewer.start_autoplay(interval_ms=2000)
    follower.set_enabled(True)
    settle(gv)
    viewer.slide_shown.emit(2000, 4)
    gv._scroll_anim.setCurrentTime(500)
    here = gv._primary_bar().value()

    with follower.paused():
        model.set_current_index(25)
    viewer.slide_shown.emit(0, 1)

    assert settle(gv) == here


def test_an_image_opened_from_the_grid_flows_on(gv, model, viewer, follower):
    follower.set_enabled(True)
    viewer.start_autoplay(interval_ms=2000)

    with follower.paused():
        model.set_current_index(9)
    viewer.slide_shown.emit(2000, 1)

    assert settle(gv) == gv.flow_target(10) != 0


def test_the_selection_is_not_changed(gv, model, follower):
    gv.items.set_selected([3])
    follower.set_enabled(True)

    model.set_current_index(21)
    settle(gv)

    assert gv.items.selected_paths() == [PATHS[3]]
