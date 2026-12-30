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


def test_the_animation_loops_from_a_photo_and_follows_the_video_in_the_shots_order(tmp_path, monkeypatch):
    """↓ in the FileViewer goes photo → clip_1 → anim_1, as the shots list by name from the last."""
    source, root = tmp_path / "source", tmp_path / "Photos"
    (source / "mountains").mkdir(parents=True)
    Image.radial_gradient("L").resize((400, 300)).convert("RGB").save(source / "mountains" / photos.ANIMATION_FROM)  # a zoom changes it
    monkeypatch.setattr(photos, "PHOTOS", root)
    photos.place_animation(source)
    made = root / "2025 Mountains" / "anim_1.webp"
    first = made.read_bytes()
    made.unlink()
    photos.place_animation(source)
    assert made.read_bytes() == first
    with Image.open(made) as im:
        assert im.is_animated and im.n_frames > 10 and im.info["loop"] == 0
    names = ["photo_1001.jpg", "clip_1.mp4", made.name]
    assert sorted(names, key=natural_key, reverse=True) == names


def test_a_clip_whose_video_changed_is_copied_again(tmp_path, monkeypatch):
    source, root = tmp_path / "source", tmp_path / "Photos"
    (source / "mountains").mkdir(parents=True)
    monkeypatch.setattr(photos, "PHOTOS", root)
    (source / "mountains" / "fall.mp4").write_bytes(b"video")
    photos.place_videos(source)
    (source / "mountains" / "fall.mp4").write_bytes(b"another video")
    photos.place_videos(source)
    assert (root / "2025 Mountains" / "clip_1.mp4").read_bytes() == b"another video"
