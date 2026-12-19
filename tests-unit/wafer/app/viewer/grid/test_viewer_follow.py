from unittest.mock import MagicMock, patch

import pytest
from PySide6 import QtCore, QtWidgets

from .test_grid_view import _tiles

PATHS = [f"/img/{i}.png" for i in range(40)]


@pytest.fixture
def parts(qtbot):
    from wafer.app.viewer.grid.grid_view import GridView
    from wafer.app.viewer.preview.file_model import FileViewModel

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
        yield gv, model
        gv.stop_scroll_animation()
        gv.close()


@pytest.fixture
def gv(parts):
    return parts[0]


@pytest.fixture
def model(parts):
    return parts[1]


@pytest.fixture
def follower(parts):
    from wafer.app.viewer.grid.viewer_follow import ViewerFollower

    return ViewerFollower(*parts)


def settle(gv):
    anim = gv._scroll_anim
    if anim is not None and anim.state() == QtCore.QAbstractAnimation.Running:
        anim.setCurrentTime(anim.duration())
    return gv._primary_bar().value()


def running(gv):
    return gv._scroll_anim is not None and gv._scroll_anim.state() == QtCore.QAbstractAnimation.Running


def centered(gv, index):
    return min(max(gv.index_scroll_value(index), 0), gv._primary_bar().maximum())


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


def test_the_selection_is_not_changed(gv, model, follower):
    gv.items.set_selected([3])
    follower.set_enabled(True)

    model.set_current_index(21)
    settle(gv)

    assert gv.items.selected_paths() == [PATHS[3]]


@pytest.fixture
def clock(follower):
    now = [100.0]
    follower.clock = lambda: now[0]
    return now


def test_input_on_the_grid_holds_the_follow(gv, model, follower, clock):
    follower.set_enabled(True)
    gv.user_input.emit()
    clock[0] += 2.9

    model.set_current_index(21)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_the_next_change_after_the_idle_time_follows(gv, model, follower, clock):
    follower.set_enabled(True)
    gv.user_input.emit()
    clock[0] += 3.0

    model.set_current_index(21)

    assert settle(gv) == centered(gv, 21) != 0


def test_it_does_not_move_by_itself_after_the_idle_time(gv, model, qtbot, follower, clock):
    follower.set_enabled(True)
    gv.user_input.emit()
    model.set_current_index(21)
    clock[0] += 5.0

    qtbot.wait(50)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_a_change_skipped_by_input_is_not_caught_up_later(gv, model, qtbot, follower, clock):
    follower.set_enabled(True)
    gv.user_input.emit()
    gv.invalidate()
    model.set_current_index(21)
    clock[0] += 5.0

    gv._on_layout_ready(_tiles(40, 4))
    qtbot.wait(50)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_turning_it_on_right_after_input_still_moves(gv, model, follower, clock):
    model.set_current_index(21)
    gv.user_input.emit()

    follower.set_enabled(True)

    assert settle(gv) == centered(gv, 21) != 0


def test_bound_input_counts_as_input(gv, qtbot):
    from wafer.qt.commands.command.payload import CommandPayload

    with patch("wafer.qt.commands.bridge.Command.invoke"), qtbot.waitSignal(gv.user_input, timeout=500):
        gv.exec_command(CommandPayload("grid.scroll_down", {}), source="mouse")


def test_scroll_bar_action_counts_as_input(gv, qtbot):
    with qtbot.waitSignal(gv.user_input, timeout=500):
        gv._primary_bar().triggerAction(QtWidgets.QAbstractSlider.SliderSingleStepAdd)
