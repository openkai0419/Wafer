from pathlib import Path

from PIL import Image

from wafer.core.common.paths import normalize_path
from wafer.core.db.file_db import read_pending_sources
from wafer.plugin.collector.handler import collector_resolver
from test_support.scan_harness import ScanHarness


def _save_image(path, fmt):
    Image.new("RGB", (100, 80), color=(255, 0, 0)).save(str(path), format=fmt)


def test_index_mixed_file_types_queues_only_images_for_exiftool(tmp_path):
    mixed_dir = tmp_path / "mixed"
    mixed_dir.mkdir()
    _save_image(mixed_dir / "photo.jpg", "JPEG")
    _save_image(mixed_dir / "icon.png", "PNG")
    _save_image(mixed_dir / "bitmap.bmp", "BMP")
    _save_image(mixed_dir / "web.webp", "WEBP")
    frames = [Image.new("RGB", (80, 60), color=(i * 80, 100, 50)) for i in range(3)]
    frames[0].save(str(mixed_dir / "anim.gif"), save_all=True, append_images=frames[1:], loop=0, duration=100)
    Path(mixed_dir / "readme.txt").write_bytes(b"hello")
    Path(mixed_dir / "data.bin").write_bytes(b"\x00" * 256)
    Path(mixed_dir / "archive.zip").write_bytes(b"PK\x03\x04" + b"\x00" * 50)
    Path(mixed_dir / "song.mp3").write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 50)
    Path(mixed_dir / "video.mp4").write_bytes(b"\x00\x00\x00\x20ftypisom" + b"\x00" * 50)

    with ScanHarness(tmp_path / "test.db", collectors=collector_resolver.summary()) as h:
        h.scan_and_wait(mixed_dir, expected=10)
        assert h.wait_for(lambda: len(read_pending_sources(h.db.read_conn, "exiftool", 5000)) >= 5)

        assert len(h.db.read_conn.execute("SELECT path FROM files").fetchall()) == 10
        assert len(h.db.read_conn.execute("SELECT source FROM sources").fetchall()) == 10

        pending_paths = {row[0] for row in read_pending_sources(h.db.read_conn, "exiftool", 5000)}
        for img_name in ["photo.jpg", "icon.png", "bitmap.bmp", "web.webp", "anim.gif"]:
            assert normalize_path(str(mixed_dir / img_name)) in pending_paths, f"{img_name} should have pending exif"
        for non_img in ["readme.txt", "data.bin", "archive.zip", "song.mp3", "video.mp4"]:
            assert normalize_path(str(mixed_dir / non_img)) not in pending_paths, f"{non_img} should not have pending exif"
