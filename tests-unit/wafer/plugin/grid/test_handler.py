import pytest
from PIL import Image
from PySide6 import QtCore

from test_support.qt_signal_locks import run_child
from wafer.plugin.grid.handler import load_thumbnail


@pytest.mark.parametrize("content", ["JPEG", "PNG"])
@pytest.mark.parametrize(("source", "expected"), [((20, 10), (20, 10)), ((200, 100), (64, 32))])
def test_a_thumbnail_is_shrunk_to_fit_but_never_enlarged(tmp_path, content, source, expected):
    path = tmp_path / "image.jpg"
    Image.new("RGB", source).save(path, format=content)

    image = load_thumbnail(str(path), QtCore.QSize(64, 64))

    assert (image.width(), image.height()) == expected


def test_thumbnails_of_files_qt_cannot_read_do_not_wait_for_qt_locks_with_the_gil(tmp_path):
    for name in ("broken.jpg", "broken.mp4"):
        (tmp_path / name).write_bytes(b"\0" * 16)

    out = run_child(
        f"""
        from PySide6 import QtCore
        from test_support.qt_signal_locks import call_with_signal_slot_locks_held
        from wafer.plugin.grid.handler import load_thumbnail
        from wafer.plugin.loader import load_plugins

        load_plugins()
        for name in ("broken.jpg", "broken.mp4"):
            path = {str(tmp_path)!r} + "/" + name
            call_with_signal_slot_locks_held(lambda: load_thumbnail(path, QtCore.QSize(64, 64)))
            print(name)
        """,
        tmp_path,
    )

    assert out.split() == ["broken.jpg", "broken.mp4"]
