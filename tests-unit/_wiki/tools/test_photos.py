from PIL import Image
from wafer.core.common.formatting import natural_key
from wikitools.shoot import photos
from wikitools.shoot.app import ORDER


def test_videos_are_copied_apart_from_the_photo_numbers(tmp_path, monkeypatch):
    source, root = tmp_path / "source", tmp_path / "Photos"
    (source / "mountains").mkdir(parents=True)
    for name in ("a.jpg", "b.jpg"):
        Image.new("RGB", (8, 8), (90, 90, 90)).save(source / "mountains" / name)
    monkeypatch.setattr(photos, "PHOTOS", root)
    monkeypatch.setattr(photos, "UNUSED", tmp_path / "unused")
    monkeypatch.setattr(photos, "PLACED", tmp_path / "placed.json")
    photos.place(source)
    before = sorted(p.name for p in root.rglob("photo_*.jpg"))
    (source / "mountains" / "fall.mp4").write_bytes(b"video")
    photos.place(source)
    photos.place_videos(source)
    assert sorted(p.name for p in root.rglob("photo_*.jpg")) == before
    assert (root / "2025 Mountains" / "clip_1.mp4").read_bytes() == b"video"


def test_videos_come_after_every_photo_in_the_shots_order_and_old_names_go(tmp_path, monkeypatch):
    """The shots list by name from the last (photo_2002 first), so a video named after the photos would lead every grid."""
    source, root = tmp_path / "source", tmp_path / "Photos"
    (source / "mountains").mkdir(parents=True)
    (source / "mountains" / "fall.mp4").write_bytes(b"video")
    stale = root / "2025 Mountains" / "video_1.mp4"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"old")
    monkeypatch.setattr(photos, "PHOTOS", root)
    photos.place_videos(source)
    names = ["photo_1001.jpg", "photo_2002.jpg", *(p.name for p in root.rglob("*.mp4"))]
    assert ORDER == "name"
    assert sorted(names, key=natural_key, reverse=True)[-1] == "clip_1.mp4"
    assert not stale.exists()
