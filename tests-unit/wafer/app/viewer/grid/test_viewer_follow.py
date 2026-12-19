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


def scroll_by_hand(gv):
    gv._primary_bar().setValue(gv._primary_bar().value() + 200)


def test_scrolling_the_grid_holds_the_follow(gv, model, follower, clock):
    follower.set_enabled(True)
    scroll_by_hand(gv)
    held = gv._primary_bar().value()
    clock[0] += 2.9

    model.set_current_index(21)

    assert not running(gv)
    assert gv._primary_bar().value() == held


def test_changing_the_selection_holds_the_follow(gv, model, follower, clock):
    follower.set_enabled(True)
    gv.items.set_selected([2])
    clock[0] += 2.9

    model.set_current_index(21)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_the_next_change_after_the_idle_time_follows(gv, model, follower, clock):
    follower.set_enabled(True)
    scroll_by_hand(gv)
    clock[0] += 3.0

    model.set_current_index(21)

    assert settle(gv) == centered(gv, 21)


def test_it_does_not_move_by_itself_after_the_idle_time(gv, model, qtbot, follower, clock):
    follower.set_enabled(True)
    scroll_by_hand(gv)
    held = gv._primary_bar().value()
    model.set_current_index(21)
    clock[0] += 5.0

    qtbot.wait(50)

    assert not running(gv)
    assert gv._primary_bar().value() == held


def test_a_change_skipped_by_an_operation_is_not_caught_up_later(gv, model, qtbot, follower, clock):
    follower.set_enabled(True)
    gv.items.set_selected([2])
    gv.invalidate()
    model.set_current_index(21)
    clock[0] += 5.0

    gv._on_layout_ready(_tiles(40, 4))
    qtbot.wait(50)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_an_operation_drops_a_pending_catch_up(gv, model, qtbot, follower, clock):
    follower.set_enabled(True)
    gv.invalidate()
    model.set_current_index(21)
    assert follower.behind
    gv.items.set_selected([2])
    clock[0] += 5.0

    gv._on_layout_ready(_tiles(40, 4))
    qtbot.wait(50)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_turning_it_on_right_after_an_operation_still_moves(gv, model, follower, clock):
    model.set_current_index(21)
    gv.items.set_selected([2])

    follower.set_enabled(True)

    assert settle(gv) == centered(gv, 21) != 0


def test_a_file_command_run_from_the_grid_still_follows(gv, model, follower, clock):
    from wafer.qt.commands.command.payload import CommandPayload

    follower.set_enabled(True)
    with patch("wafer.qt.commands.bridge.Command.invoke", side_effect=lambda *a, **k: model.set_current_index(21)):
        gv.exec_command(CommandPayload("fv.next_file", {}), source="key")

    assert settle(gv) == centered(gv, 21) != 0


def test_scroll_bar_and_selection_count_as_operations(gv, qtbot):
    with qtbot.waitSignal(gv.operated, timeout=500):
        gv._primary_bar().triggerAction(QtWidgets.QAbstractSlider.SliderSingleStepAdd)
    with qtbot.waitSignal(gv.operated, timeout=500):
        gv.items.set_selected([3])


def test_scroll_bar_counts_after_the_orientation_changes(gv, qtbot):
    gv.set_orientation(2)
    gv.set_orientation(0)
    gv._on_layout_ready(_tiles(40, 4))

    with qtbot.waitSignal(gv.operated, timeout=500):
        scroll_by_hand(gv)


def test_the_grid_moving_itself_is_not_an_operation(gv, model, qtbot, follower):
    gv.items.set_selected([5])
    follower.set_enabled(True)
    with qtbot.assertNotEmitted(gv.operated, wait=50):
        model.set_current_index(21)
        qtbot.waitUntil(lambda: gv._primary_bar().value() != 0)
        assert settle(gv) == centered(gv, 21)
        gv.invalidate()
        gv._on_layout_ready(_tiles(40, 3))
        gv.set_paths(PATHS[:30], PATHS[:30], [1.0] * 30)
        gv._on_layout_ready(_tiles(30, 3))
        before = gv._primary_bar().value()
        gv.start_auto_scroll(speed=30)
        gv._auto_scroll_anim.setCurrentTime(gv._auto_scroll_anim.duration() // 2)
        assert gv._primary_bar().value() != before
        gv.stop_auto_scroll()
    gv.items.set_selected([1])
    with qtbot.assertNotEmitted(gv.operated, wait=50):
        gv.set_paths([], [], [])


def test_a_range_shrinking_under_the_position_is_not_an_operation(gv, qtbot):
    bar = gv._primary_bar()
    bar.setValue(bar.maximum())
    with qtbot.assertNotEmitted(gv.operated, wait=50):
        bar.setRange(bar.minimum(), bar.maximum() // 2)
    assert bar.value() == bar.maximum()


def test_auto_scroll_looping_back_is_not_an_operation(gv, qtbot):
    gv.start_auto_scroll(speed=30, loop=True)
    anim = gv._auto_scroll_anim
    with qtbot.assertNotEmitted(gv.operated, wait=50):
        anim.setCurrentTime(anim.duration())
        assert gv.is_scrolling()
    gv.stop_auto_scroll()


def test_a_row_move_replacing_the_follow_is_an_operation(gv, model, qtbot, follower):
    follower.set_enabled(True)
    model.set_current_index(21)
    assert running(gv)

    with qtbot.waitSignal(gv.operated, timeout=1000):
        gv.scroll_to_next_row(animated=True)
        settle(gv)


def test_the_grid_does_not_follow_during_a_rect_select_drag(gv, model, follower, clock):
    from wafer.builtins.commands.grid import GridViewDragCommands

    follower.set_enabled(True)
    GridViewDragCommands._rect_select_start(gv, "replace", QtCore.QPoint(10, 10))
    clock[0] += 10.0

    model.set_current_index(21)

    assert not running(gv)
    assert gv._primary_bar().value() == 0


def test_resizing_a_grid_that_fit_is_not_an_operation(gv, qtbot):
    gv.set_paths(PATHS[:4], PATHS[:4], [1.0] * 4)
    gv._on_layout_ready(_tiles(4, 4))
    QtWidgets.QApplication.processEvents()

    with qtbot.assertNotEmitted(gv.operated, wait=50):
        gv.resize(800, 120)
        QtWidgets.QApplication.processEvents()
