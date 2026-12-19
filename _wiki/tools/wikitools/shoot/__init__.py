"""Shoots the debug Wafer and composes every picture and clip of the wiki: `scripts/wiki.py shoot [page...]`.
Each pages/<id>.py names its media (SHOTS), takes its shots (capture) and composes them into media/ (compose)."""

import hashlib
import importlib
import re
from pathlib import Path
from types import ModuleType

import numpy as np
from PIL import Image

from debug import profile_setup
from wikitools.shoot import compose, photos
from wikitools.shoot.app import PROFILE, App
from wikitools.shoot.compose import CHANGED_PIXELS, changed_pixels

PAGES = ("intro", "structure", "menu", "extensions", "folders", "view", "panel-grid", "readme")
INDEX_TIMEOUT = 1800.0


def load_page(name: str) -> ModuleType:
    return importlib.import_module(f"wikitools.shoot.pages.{name}")


def media_files(name: str) -> list[Path]:
    pattern = re.compile(rf"{re.escape(name)}(-light)?(@2x)?\.(webp|png|mp4)")
    return sorted(p for p in compose.MEDIA.iterdir() if pattern.fullmatch(p.name)) if compose.MEDIA.is_dir() else []


def look(path: Path) -> tuple:
    """What a media file shows: the pixels of a picture, the bytes of a clip."""
    if path.suffix == ".mp4":
        return ("clip", hashlib.sha256(path.read_bytes()).hexdigest())
    with Image.open(path) as image:
        return ("picture", image.size, np.asarray(image.convert("RGBA"), dtype=np.int16))


def differs(a: tuple | None, b: tuple | None) -> bool:
    if a is None or b is None or a[0] != b[0] or a[1] != b[1]:
        return True
    return a[0] == "picture" and changed_pixels(a[2], b[2]) > CHANGED_PIXELS


def snapshot(names: list[str]) -> dict[str, dict[str, tuple]]:
    return {name: {p.name: look(p) for p in media_files(name)} for name in names}


def run(pages: list[str] | None = None, capture: bool = True) -> list[str]:
    """Shoots (unless capture is False) and composes the pages, all when None; returns the media whose pixels changed."""
    modules = [load_page(name) for name in pages or PAGES]
    names = [name for module in modules for name in module.SHOTS]
    before = snapshot(names)
    if capture:
        compose.SHOTS.mkdir(parents=True, exist_ok=True)
        profile_setup.stop_profile(PROFILE)
        photos.prepare()
        with App.launch() as app:
            app.idle(INDEX_TIMEOUT)
            for module in modules:
                module.capture(app)
    compose.MEDIA.mkdir(parents=True, exist_ok=True)
    for module in modules:
        module.compose()
    after = snapshot(names)
    return [name for name in names if before[name].keys() != after[name].keys() or any(differs(before[name][f], after[name][f]) for f in after[name])]
