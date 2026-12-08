def test_ui_state_round_trips_through_a_new_viewer(make_video_viewer):
    state = {"volume": 60, "muted": True, "speed": 2.0, "fit_mode": True, "loop": False, "pause_in_background": True}
    first, second = make_video_viewer(), make_video_viewer()
    first.restore_ui_state(state)
    second.restore_ui_state(first.save_ui_state())
    assert second.save_ui_state() == state
