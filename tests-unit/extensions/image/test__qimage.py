from PIL import Image

from extensions.image._qimage import load_image
from test_support.qt_signal_locks import run_child


def test_an_image_whose_content_does_not_match_its_suffix_keeps_its_aspect(qapp, tmp_path):
    path = tmp_path / "png_content.gif"
    Image.new("RGB", (40, 20)).save(path, format="PNG")

    image = load_image(str(path), 64)

    assert (image.width(), image.height()) == (128, 64)


def test_a_broken_file_does_not_wait_for_qt_locks_with_the_gil(tmp_path):
    path = tmp_path / "broken.gif"
    path.write_bytes(b"\0" * 16)

    out = run_child(
        f"""
        from extensions.image._qimage import load_image
        from test_support.qt_signal_locks import call_with_signal_slot_locks_held

        print(call_with_signal_slot_locks_held(lambda: load_image({str(path)!r}, 64)))
        """,
        tmp_path,
    )

    assert out.split() == ["None"]
