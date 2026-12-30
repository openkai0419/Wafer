from extensions.animated.viewer import AnimatedViewerPlugin


def test_ui_state_round_trips_through_a_new_viewer(qtbot):
    first, second = AnimatedViewerPlugin(), AnimatedViewerPlugin()
    for plugin in (first, second):
        qtbot.addWidget(plugin.widget)
    first.restore_ui_state({"fit_mode": True})
    second.restore_ui_state(first.save_ui_state())
    assert second.save_ui_state() == {"fit_mode": True}
