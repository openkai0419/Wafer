from wafer.plugin.registry import FilePluginRegistry
from wafer.plugin.grid.base import BaseGridPlugin
from wafer.core.common.virtual_paths import build_virtual_path


class _ZipOwner(BaseGridPlugin):
    NAME = "zip_owner_test"
    EXTENSIONS = (".zip",)
    PRIORITY = 10


class _PngLeaf(BaseGridPlugin):
    NAME = "png_leaf_test"
    EXTENSIONS = (".png",)
    PRIORITY = 10


def test_virtual_path_dispatches_by_the_owner_extension():
    reg = FilePluginRegistry()
    reg.register(_ZipOwner)
    reg.register(_PngLeaf)
    path = build_virtual_path("C:/data/archive.zip", "folder/image.png")
    assert reg.resolve_chain(path) == [_ZipOwner]
    assert reg.resolve(path) is _ZipOwner
