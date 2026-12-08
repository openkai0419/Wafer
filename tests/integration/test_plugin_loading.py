import pytest

from wafer.plugin.grid.handler import WIDGET, grid_resolver
from wafer.plugin.viewer.handler import viewer_resolver


def merged_names(path: str) -> list[str]:
    return [cls.NAME for cls, kind in grid_resolver.resolve_merged_chain(path)]


@pytest.mark.parametrize("ext", [".gif", ".webp"])
def test_animated_resolves_before_image(ext):
    names = merged_names(f"test{ext}")
    assert names.index("animated") < names.index("image")


def test_jpg_resolves_image_and_not_animated_or_video():
    names = merged_names("test.jpg")
    assert "image" in names
    assert "animated" not in names
    assert "video" not in names


def test_mp4_resolves_video_and_not_image():
    names = merged_names("test.mp4")
    assert "video" in names
    assert "image" not in names


@pytest.mark.parametrize("ext", [".jpg", ".png", ".gif", ".webp", ".mp4", ".xyz_unknown"])
def test_system_thumbnail_is_last_in_every_chain(ext):
    assert merged_names(f"test{ext}")[-1] == "system_thumbnail"


def test_unknown_extension_resolves_only_catch_all_plugins():
    chain = grid_resolver.resolve_merged_chain("test.xyz_unknown")
    assert [cls for cls, kind in chain if cls.EXTENSIONS != ()] == []


def test_registry_resolve_matches_first_widget_of_merged_chain():
    widget_chain = [cls for cls, kind in grid_resolver.resolve_merged_chain("test.mp4") if kind == WIDGET]
    assert grid_resolver.registry.resolve("test.mp4") == widget_chain[0]


def test_viewer_gif_chain_animated_first():
    names = [p.NAME for p in viewer_resolver.registry.resolve_chain("test.gif")]
    assert names.index("animated") < names.index("image")


@pytest.mark.parametrize("path", ["test.jpg", "test.xyz_unknown"])
def test_viewer_falls_back_to_image_viewer(path):
    assert [p.NAME for p in viewer_resolver.registry.resolve_chain(path)] == ["image"]
