import os
import sys
import tempfile
import zipfile
import pytest
from PIL import Image
from wafer.core.platform.thumbnails import FileThumbnailer


@pytest.fixture
def thumbnailer():
    return FileThumbnailer()


def _create_temp_image(width, height, suffix=".png", fmt="PNG"):
    f = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    Image.new("RGB", (width, height)).save(f, format=fmt)
    f.close()
    return f.name


def _create_temp_zip_with_image(width, height):
    tmp_dir = tempfile.mkdtemp()
    img_path = os.path.join(tmp_dir, "image.png")
    Image.new("RGB", (width, height), color="blue").save(img_path, format="PNG")
    zip_path = os.path.join(tmp_dir, "archive.zip")
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.write(img_path, "image.png")
    os.unlink(img_path)
    return zip_path, tmp_dir


def test_get_thumbnail_nonexistent(thumbnailer):
    with pytest.raises(FileNotFoundError):
        thumbnailer.get_thumbnail("/nonexistent/file.jpg")


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows only")
def test_get_thumbnail_keeps_the_aspect_and_frees_the_bitmap(thumbnailer, monkeypatch):
    from ctypes import windll

    from wafer.core.platform import thumbnails

    freed = []
    real_delete = windll.gdi32.DeleteObject
    monkeypatch.setattr(windll.gdi32, "DeleteObject", lambda handle: freed.append(handle) or real_delete(handle))
    path = _create_temp_image(200, 100)
    try:
        result = thumbnailer.get_thumbnail(path, size=64)
        assert result.size[0] == 2 * result.size[1]
        assert thumbnails._get_thumbnail_aspect_ratio(os.path.abspath(path)) == pytest.approx(2.0, abs=0.05)
        assert len(freed) == 2
    finally:
        os.unlink(path)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows only")
def test_get_thumbnail_returns_image(thumbnailer):
    path = _create_temp_image(200, 200)
    try:
        result = thumbnailer.get_thumbnail(path, size=64)
        assert isinstance(result, Image.Image)
        assert result.size[0] > 0 and result.size[1] > 0
    finally:
        os.unlink(path)


def test_get_aspect_ratios_empty():
    assert FileThumbnailer.get_aspect_ratios([]) == {}


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows only")
def test_get_aspect_ratios_image():
    path = _create_temp_image(200, 100)
    try:
        result = FileThumbnailer.get_aspect_ratios([path])
        assert abs(result[path] - 2.0) < 0.01
    finally:
        os.unlink(path)


def test_get_aspect_ratios_nonexistent():
    assert FileThumbnailer.get_aspect_ratios(["/nonexistent/file.png"]) == {}


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows only")
def test_get_aspect_ratios_zip_with_landscape_image():
    zip_path, tmp_dir = _create_temp_zip_with_image(400, 200)
    try:
        result = FileThumbnailer.get_aspect_ratios([zip_path])
        assert zip_path in result
        assert abs(result[zip_path] - 2.0) < 0.1
    finally:
        os.unlink(zip_path)
        os.rmdir(tmp_dir)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows only")
def test_get_aspect_ratios_zip_with_portrait_image():
    zip_path, tmp_dir = _create_temp_zip_with_image(200, 400)
    try:
        result = FileThumbnailer.get_aspect_ratios([zip_path])
        assert zip_path in result
        assert abs(result[zip_path] - 0.5) < 0.1
    finally:
        os.unlink(zip_path)
        os.rmdir(tmp_dir)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Windows only")
def test_get_aspect_ratios_mixed_image_and_zip():
    img_path = _create_temp_image(300, 100)
    zip_path, tmp_dir = _create_temp_zip_with_image(100, 400)
    try:
        result = FileThumbnailer.get_aspect_ratios([img_path, zip_path])
        assert abs(result[img_path] - 3.0) < 0.1
        assert zip_path in result
        assert abs(result[zip_path] - 0.25) < 0.1
    finally:
        os.unlink(img_path)
        os.unlink(zip_path)
        os.rmdir(tmp_dir)
