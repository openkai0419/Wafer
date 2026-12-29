"""The photo folder of the shooting profile: the Wikimedia Commons photos and videos of .sample/photos/<subject>, sorted into
Photos/<year subject>/photo_<n>.jpg and clip_<n>.mp4, and an animated WebP made from one of the photos. The folder is the only one the profile knows, so no other picture can
appear in a shot."""

import filecmp
import json
import math
import random
import shutil
from pathlib import Path

from PIL import Image, ImageOps

from debug import profile_setup
from wafer.core.common.paths import normalize_path, profile_data_root, scratch_root
from wafer.core.db.setting_db import SettingDB
from wafer.core.logs import AppLogger
from wikitools.shoot.app import DATABASE, PROFILE, REPO

SOURCE = REPO / ".sample" / "photos"
ROOT = scratch_root(PROFILE)
PHOTOS = ROOT / "Photos"
ANIMATION_FROM = "Breathtaking valley.jpg"  # a CC0 photo of the material, drawn near and back as the animated picture
ANIMATION_SIZE, ANIMATION_FRAMES, ANIMATION_MS, ANIMATION_ZOOM = (960, 960), 40, 60, 0.18  # 2.4 s a loop
UNUSED = ROOT / "unused"
PLACED = ROOT / "placed.json"
FOLDERS = {
    "animals": "2023 Animals",
    "coast": "2024 Coast",
    "food": "2024 Food",
    "city": "2025 City",
    "flowers": "2025 Flowers",
    "home": "2025 Home",
    "mountains": "2025 Mountains",
    "sea": "2024 Coast",
    "interiors": "2025 Home",
}
TYPES = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_TYPES = {".mp4"}
FIRST, SIDE, SHUFFLE = 1001, 1600, 9
# The scenes name their photos by these numbers: each stands for one photo of its folder, always the same one.
PICKS = {"2024 Coast": "3 34 22 23 36 20 73 16 31 42 56 39", "2025 Mountains": "4 40 17 50 26 72 18 38 66 69 67 63 28 35 47 60", "2025 City": "7 74", "2025 Home": "1 27 46 24 64 62 71 8 80 53"}


def prepare() -> None:
    place()
    place_videos()
    place_animation()
    register()


def number(path: Path) -> int:
    return int(path.stem.removeprefix("photo_"))


def place(source: Path = SOURCE) -> None:
    """Copies each photo (at most SIDE px) to its folder. placed.json keeps the number of each photo, so that a second run changes
    only what differs; photos that are no longer wanted move to unused/. Nothing is deleted."""
    record = json.loads(PLACED.read_text("utf-8")) if PLACED.exists() else {}
    wanted = {p.relative_to(source).as_posix(): FOLDERS.get(d.name.lower(), d.name) for d in sorted(source.iterdir()) if d.is_dir() for p in sorted(d.rglob("*")) if p.suffix.lower() in TYPES}
    if not wanted:
        raise FileNotFoundError(f"no photos in the folders of {source}")
    new = [k for k in wanted if k not in record]
    start = max(record.values(), default=FIRST - 1) + 1
    numbers = list(range(start, start + len(new)))
    random.Random(SHUFFLE).shuffle(numbers)
    record.update(zip(new, numbers))
    home = {record[k]: folder for k, folder in wanted.items()}
    for p in list(PHOTOS.rglob("photo_*.jpg")):
        folder = home.get(number(p))
        if folder is None:
            move(p, UNUSED / p.name)
        elif p.parent.name != folder:
            move(p, PHOTOS / folder / p.name)
    unreadable = 0
    for k, folder in wanted.items():
        target = PHOTOS / folder / f"photo_{record[k]}.jpg"
        if target.exists():
            continue
        if (UNUSED / target.name).exists():
            move(UNUSED / target.name, target)
            continue
        try:
            image = ImageOps.exif_transpose(Image.open(source / k)).convert("RGB")
        except OSError as e:
            unreadable += 1
            AppLogger.warning(f"[wiki] cannot read the photo {k}: {e}")
            continue
        image.thumbnail((SIDE, SIDE), Image.LANCZOS)
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target, quality=92)
    PLACED.write_text(json.dumps(record, ensure_ascii=False, indent=0), "utf-8")
    counts = {d.name: len(list(d.glob("*.jpg"))) for d in sorted(PHOTOS.iterdir()) if d.is_dir()}
    AppLogger.info(f"[wiki] photos {counts}, unreadable {unreadable}")


def place_videos(source: Path = SOURCE) -> None:
    """Copies each video as it is to its folder as clip_<n>.mp4, numbered apart from the photos so that no photo changes
    number; a video added before another takes its number, so a clip that is not its video's copy is copied again. The shots
    list by name from the last, so a name before "photo" puts the videos after every photo; videos of other names are removed."""
    wanted = sorted(p.relative_to(source) for d in source.iterdir() if d.is_dir() for p in d.rglob("*") if p.suffix.lower() in VIDEO_TYPES)
    targets = {PHOTOS / FOLDERS.get(k.parts[0].lower(), k.parts[0]) / f"clip_{n}{k.suffix.lower()}": k for n, k in enumerate(wanted, 1)}
    for stale in [p for p in PHOTOS.rglob("*") if p.suffix.lower() in VIDEO_TYPES and p not in targets]:
        stale.unlink()
    for target, k in targets.items():
        if not target.exists() or not filecmp.cmp(source / k, target):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / k, target)
    AppLogger.info(f"[wiki] videos {len(wanted)}")


def place_animation(source: Path = SOURCE) -> None:
    """anim_1.webp in the mountains folder: the photo ANIMATION_FROM drawing slowly near and back, looping. No animated
    picture of a free license is in the material, so it is made, the same each time. Its name comes after the video's in the
    shots' order (by name from the last), so ↓ goes photo → video → animation."""
    target = animation()
    if target.exists():
        return
    photo = ImageOps.exif_transpose(Image.open(source / "mountains" / ANIMATION_FROM)).convert("RGB")
    photo.thumbnail(ANIMATION_SIZE, Image.LANCZOS)
    w, h = photo.size
    frames = []
    for i in range(ANIMATION_FRAMES):
        t = i / ANIMATION_FRAMES
        zoom = 1 + ANIMATION_ZOOM * (1 - math.cos(2 * math.pi * t)) / 2
        cw, ch = w / zoom, h / zoom
        box = ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)
        frames.append(photo.resize((w, h), Image.LANCZOS, box=box))
    target.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(target, save_all=True, append_images=frames[1:], duration=ANIMATION_MS, loop=0, quality=85, method=4)


def move(path: Path, to: Path) -> None:
    if to.exists():
        raise FileExistsError(f"{to} exists already")
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(path, to)


def register() -> None:
    """The profile knows the Photos folder and nothing else (no other database, no other folder)."""
    dirs = profile_data_root(PROFILE) / "dirs"
    others = [p.name for p in dirs.glob("*.db") if p.stem != DATABASE] if dirs.is_dir() else []
    if others:
        raise RuntimeError(f"{PROFILE} has other databases ({', '.join(others)}); forget the profile (python -m debug.profile_setup forget {PROFILE}) and shoot again")
    path = profile_setup.settings_db_path(profile_data_root(PROFILE), DATABASE)
    path.parent.mkdir(parents=True, exist_ok=True)
    settings = SettingDB(str(path))
    roots = settings.get_all_folder_settings().source_folders
    for root in roots:
        if normalize_path(root) != normalize_path(PHOTOS):
            settings.remove_parent_folder(root)
    if normalize_path(PHOTOS) not in map(normalize_path, roots) and not settings.add_parent_folder(str(PHOTOS)):
        raise RuntimeError(f"could not register {PHOTOS} in {path}")


def photo(n: int) -> Path:
    """The photo of a scene: photo_<n>.jpg itself, or for a number of PICKS a photo of that folder, always the same one."""
    hit = next(PHOTOS.rglob(f"photo_{n:03d}.jpg"), None)
    if hit:
        return hit
    folder, k = next((d, s.split().index(str(n))) for d, s in PICKS.items() if str(n) in s.split())
    pool = sorted(PHOTOS.glob(f"{folder}/photo_*.jpg"), key=number)
    return pool[(k * 37 + 5) % len(pool)]


def animation() -> Path:
    return PHOTOS / FOLDERS["mountains"] / "anim_1.webp"
