from PIL import Image
from wikitools.shoot import photos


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
    assert (root / "2025 Mountains" / "video_1.mp4").read_bytes() == b"video"
