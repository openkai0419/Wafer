import sys
from unittest.mock import MagicMock

import pytest
from PySide6.QtWidgets import QWidget

from extensions.video.grid import VideoGridPlugin
from extensions.video.widget import MpvCellWidget, MpvGLOverlay

STATE = {"volume": 60, "hover_autoplay": False, "appear_autoplay": True, "select_autoplay": False, "max_selected": 4, "pause_in_background": True}


@pytest.fixture(autouse=True)
def no_cells_yet(monkeypatch):
    mpv = MagicMock()
    mpv.MpvGlGetProcAddressFn = MagicMock(return_value=MagicMock())
    monkeypatch.setitem(sys.modules, "mpv", mpv)
    monkeypatch.setattr(MpvGLOverlay, "_mpv", mpv)
    monkeypatch.setattr(MpvGLOverlay, "_init_attempted", True)
    monkeypatch.setattr(MpvCellWidget, "_slot_manager", None)
    monkeypatch.setattr(MpvCellWidget, "_shared_initialized", False)
    monkeypatch.setattr(MpvCellWidget, "_pending_grid_state", None)


def make_cell(qtbot):
    parent = QWidget()
    qtbot.addWidget(parent)
    return MpvCellWidget(parent)


def test_nothing_restored_and_no_cells_saves_nothing():
    assert VideoGridPlugin().save_ui_state() == {}


def test_ui_state_round_trips_through_the_playback_slots(qtbot):
    cell = make_cell(qtbot)
    VideoGridPlugin().restore_ui_state(STATE)
    assert VideoGridPlugin().save_ui_state() == STATE
    cell.cleanup()


def test_state_restored_before_the_first_cell_applies_when_it_appears(qtbot):
    VideoGridPlugin().restore_ui_state(STATE)
    assert VideoGridPlugin().save_ui_state() == STATE
    cell = make_cell(qtbot)
    assert VideoGridPlugin().save_ui_state() == STATE
    cell.cleanup()
