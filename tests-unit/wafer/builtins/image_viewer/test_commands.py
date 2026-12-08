import pytest

from wafer.builtins.image_viewer import commands
from wafer.builtins.image_viewer.commands import set_image_spread, toggle_image_spread
from wafer.builtins.image_viewer.viewer import ImageViewer


@pytest.fixture
def image_viewer(qtbot, monkeypatch):
    viewer = ImageViewer()
    monkeypatch.setattr(commands, "_image_viewer", lambda: viewer)
    return viewer


def spread(viewer):
    return viewer.image_spread_pages, viewer.image_spread_direction, viewer.image_spread_match_size


def test_set_image_spread_changes_the_image_viewer(image_viewer):
    set_image_spread(None, pages=4, direction="top-to-bottom")
    assert spread(image_viewer) == (4, "top-to-bottom", True)

    set_image_spread(None, pages=2, direction="left-to-right", match_size=False)
    assert spread(image_viewer) == (2, "left-to-right", False)


def test_toggle_image_spread_enables_with_saved_settings(image_viewer, monkeypatch):
    invoked = []
    monkeypatch.setattr(commands.Command, "invoke", staticmethod(lambda command_id, *a, **k: invoked.append(command_id)))

    toggle_image_spread(None)

    assert invoked == ["imgv.image_spread"]
    assert not image_viewer.image_spread_enabled


def test_toggle_image_spread_disables_to_single_page(image_viewer):
    image_viewer.set_image_spread(pages=3)

    toggle_image_spread(None)

    assert image_viewer.image_spread_pages == 1
