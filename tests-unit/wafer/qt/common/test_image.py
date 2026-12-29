from PySide6 import QtGui
import pytest

from test_support.qt_signal_locks import run_child
from wafer.qt.common import image
from wafer.qt.common.image import suffix_reader


def _save_png(path, width=30, height=20):
    QtGui.QImage(width, height, QtGui.QImage.Format_RGB32).save(str(path))


def test_suffix_reader_reads_the_size_of_an_image(qapp, tmp_path):
    path = tmp_path / "a.png"
    _save_png(path)
    assert suffix_reader(str(path)).size().toTuple() == (30, 20)


def test_suffix_reader_of_a_missing_file_has_no_size(qapp, tmp_path):
    assert not suffix_reader(str(tmp_path / "gone.png")).size().isValid()


@pytest.mark.parametrize(("name", "read"), [("a.PNG", True), ("a.mp4", False)])
def test_only_a_file_qt_has_a_plugin_for_isread_ahead(qapp, tmp_path, monkeypatch, name, read):
    path = tmp_path / name
    path.write_bytes(b"x" * 100)
    ahead = []
    suffix_ahead = image.read_ahead
    monkeypatch.setattr(image, "read_ahead", lambda file: ahead.append(file.name) or suffix_ahead(file))

    reader = suffix_reader(str(path))

    assert not reader.size().isValid()
    assert (reader.error() == QtGui.QImageReader.ImageReaderError.UnsupportedFormatError) is not read
    assert ahead == ([str(path)] if read else [])


def test_the_file_can_be_deleted_once_the_reader_is_gone(qapp, tmp_path):
    path = tmp_path / "a.png"
    _save_png(path)
    suffix_reader(str(path)).size()
    path.unlink()  # Windows refuses while a handle is open
    assert not path.exists()


def test_suffix_reader_does_not_wait_for_qt_locks_with_the_gil(tmp_path):
    _save_png(tmp_path / "a.png")

    out = run_child(
        f"""
        from test_support.qt_signal_locks import call_with_signal_slot_locks_held
        from wafer.qt.common.image import suffix_reader

        path = {str(tmp_path / "a.png")!r}
        print(call_with_signal_slot_locks_held(lambda: suffix_reader(path).size().toTuple()))
        """,
        tmp_path,
    )

    assert out.strip() == "(30, 20)"
