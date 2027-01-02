"""Shoots the debug Wafer and composes every picture and clip of the wiki: `scripts/wiki.py shoot [page...]`.
Each pages/<id>.py names its media (SHOTS), takes its shots (capture) and composes them into media/ (compose)."""

import importlib
import io
import re
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType

import numpy as np
from PIL import Image

from wikitools.shoot import compose, kept, photos, sources
from wikitools.shoot.app import App
from wikitools.shoot.compose import CHANGED_PIXELS, changed_pixels

PAGES = ("intro", "structure", "menu", "extensions", "folders", "view", "search", "metadata", "layout", "bindings", "panel-toolbar", "panel-folder-tree", "panel-search", "panel-content-viewer", "panel-meta-viewer", "panel-metadata-filter", "panel-grid", "panel-batch-renamer", "panel-folder-manager", "panel-update", "panel-log", "panel-database-manager", "panel-plugin-manager", "panel-mapping", "panel-ai-tagger-settings", "panel-florence-2-settings", "panel-exiftool-preview", "extension-additional_filters", "extension-additional_layout", "extension-duplicate", "extension-text_generation", "extension-wd14", "extension-florence", "extension-video", "extension-color", "extension-image", "extension-animated", "extension-zip", "extension-exiftool", "extension-ffmpeg", "commands-widgets-fileviewer", "kind-collector", "kind-viewer", "kind-layout", "kind-filter", "kind-sort", "kind-command", "kind-key_value_panel", "kind-rename_source", "kind-panel", "kind-imageloader", "kind-grid", "kind-grid_overlay", "webui-start", "webui-mobile", "webui-browse", "webui-menu", "readme", "dev-plugin", "feedback")
INDEX_TIMEOUT = 1800.0


def load_page(name: str) -> ModuleType:
    return importlib.import_module(f"wikitools.shoot.pages.{name}")


def media_files(name: str) -> list[Path]:
    pattern = re.compile(rf"{re.escape(name)}(-light)?(@2x)?\.(webp|png|mp4)")
    return sorted(p for p in compose.MEDIA.iterdir() if pattern.fullmatch(p.name)) if compose.MEDIA.is_dir() else []


def snapshot(names: list[str]) -> dict[str, dict[str, bytes]]:
    """The bytes of each media file, kept compressed: a full run holds the files, not every picture decoded."""
    return {name: {p.name: p.read_bytes() for p in media_files(name)} for name in names}


def decoded(data: bytes) -> tuple[tuple[int, int], np.ndarray]:
    with Image.open(io.BytesIO(data)) as image:
        return image.size, np.asarray(image.convert("RGBA"), dtype=np.int16)


def differs(path: Path, before: bytes | None) -> bool:
    """Whether the media file shows something else than `before`: the pixels of a picture, the bytes of a clip."""
    if before is None:
        return True
    after = path.read_bytes()
    if after == before:
        return False
    if path.suffix == ".mp4":
        return True
    (size_a, a), (size_b, b) = decoded(before), decoded(after)
    return size_a != size_b or changed_pixels(a, b) > CHANGED_PIXELS


def changed(name: str, before: dict[str, bytes]) -> bool:
    files = media_files(name)
    return {p.name for p in files} != before.keys() or any(differs(p, before[p.name]) for p in files)


def prepare() -> None:
    """The profile and the photos as every shoot starts from them, whatever a shoot that was stopped left (Wafer stopped)."""
    sources.remove_leftover_helper()
    kept.put_back_leftover()
    sources.use_every_exiftool_item()
    photos.prepare()


def run(pages: list[str] | None = None, capture: bool = True) -> list[str]:
    """Shoots (unless capture is False) and composes the pages one by one, all when None, so a shoot that stops keeps the
    media of the pages before; returns the media whose pixels changed."""
    modules = {name: load_page(name) for name in pages or PAGES}
    names = [name for module in modules.values() for name in module.SHOTS]
    before = snapshot(names)
    compose.MEDIA.mkdir(parents=True, exist_ok=True)
    with App.launch(prepare=prepare) if capture else nullcontext() as app:
        if app is not None:
            app.idle(INDEX_TIMEOUT)
        for page, module in modules.items():
            with compose.page_shots(page):
                if app is not None:
                    app.taken.clear()
                    module.capture(app)
                module.compose()
    return [name for name in names if changed(name, before[name])]
