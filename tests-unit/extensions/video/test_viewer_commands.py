from types import SimpleNamespace

from extensions.video.viewer_commands import speed_down, speed_up, volume_down, volume_up


def test_volume_and_speed_steps_change_the_viewer(make_video_viewer):
    plugin = make_video_viewer()
    ctx = SimpleNamespace(get_instance=lambda name: plugin.widget)
    plugin.restore_ui_state({"volume": 50, "speed": 1.0})
    volume_up(ctx, step=10)
    speed_up(ctx, step=0.5)
    state = plugin.save_ui_state()
    assert (state["volume"], state["speed"]) == (60, 1.5)
    volume_down(ctx, step=20)
    speed_down(ctx, step=1.0)
    state = plugin.save_ui_state()
    assert (state["volume"], state["speed"]) == (40, 0.5)
