"""Shots of what a plugin that is off at first collects: Wafer runs a while with that plugin on and a folder of the shoot as
its only source folder, so that a slow collector reads a few files; then the profile is as it was, its collected data too.
For a source folder beside the photos, or a plugin turned off, see sources."""

import json
import os
import shutil
import sqlite3
import time
from collections.abc import Iterator, Sequence
from configparser import ConfigParser
from contextlib import closing, contextmanager
from pathlib import Path

from debug import profile_setup
from wafer.core.common.paths import profile_data_root
from wafer.core.db.setting_db import SettingDB

from wikitools.shoot import photos, scenes
from wikitools.shoot.app import DATABASE, PROFILE, App, split
from wikitools.shoot.compose import G, around, load, record, scene
from wikitools.shoot.pages import metadata

KEPT = photos.ROOT / "kept"  # the profile's own files while the shots are taken
PARTIAL = photos.ROOT / "kept-partial"  # KEPT while it is being filled or deleted
SECTION, OVERRIDES = "plugins", "enabled_overrides"  # where the plugin settings name the plugins turned on or off
COLLECT_TIMEOUT = 900.0  # s for the first files: a model loads
END_NOTCHES = 20  # of the wheel, past the last row of any section
PANEL_TOP, GAP = 6, 16  # CSS px from the top of the window to its panels; between the file and its section
LAYOUT = split(scenes.H, (150, 380, 440), "Folder Tree", split(scenes.V, (24, 596), "Search", "GridViewer"), split(scenes.V, (210, 410), "FileViewer", "MetaViewer"))
OFFLINE = "HF_HUB_OFFLINE"  # a model that is not there is an error, never a download


@contextmanager
def only(app: App, folder: Path | None, plugins: Sequence[str] = (), collectors: Sequence[str] = ()) -> Iterator[None]:
    """Wafer with `folder`, which the caller filled, as its only source folder (None: the photos, as ever), `plugins`
    ("<kind>:<class>") turned on and `collectors` collecting too, once they are done; at the end the folder is deleted."""
    offline = os.environ.get(OFFLINE)
    app.stop()
    keep()
    try:
        change(folder, plugins, collectors)
        os.environ[OFFLINE] = "1"
        app.start(app.scale)
        app.idle(COLLECT_TIMEOUT)
        yield
    finally:
        app.stop()
        if offline is None:
            os.environ.pop(OFFLINE, None)
        else:
            os.environ[OFFLINE] = offline
        put_back()
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        app.start(app.scale)
        app.idle()


def ini() -> Path:
    return profile_data_root(PROFILE) / scenes.PLUGIN_INI


def folders() -> tuple[Path, Path]:
    """Where the profile keeps the databases: the collected data, the settings."""
    root = profile_data_root(PROFILE)
    return root / "data", profile_setup.settings_db_path(root, DATABASE).parent


def keep() -> None:
    """Copies the profile's files to KEPT, which is there only while it holds them all."""
    shutil.rmtree(PARTIAL, ignore_errors=True)
    PARTIAL.mkdir(parents=True)
    shutil.copy2(ini(), PARTIAL / ini().name)
    for folder in folders():
        (PARTIAL / folder.name).mkdir()
        for file in folder.glob(f"{DATABASE}.db*"):
            shutil.copy2(file, PARTIAL / folder.name / file.name)
    PARTIAL.rename(KEPT)


def put_back_leftover() -> None:
    """The profile as it was before the shots of a shoot that was killed while it kept the profile's files (Wafer stopped)."""
    if KEPT.exists():
        put_back()


def put_back() -> None:
    for folder in folders():
        for file in folder.glob(f"{DATABASE}.db*"):
            file.unlink()
        for file in (KEPT / folder.name).iterdir():
            shutil.copy2(file, folder / file.name)
    shutil.copy2(KEPT / ini().name, ini())
    shutil.rmtree(PARTIAL, ignore_errors=True)
    KEPT.rename(PARTIAL)
    shutil.rmtree(PARTIAL)


def change(folder: Path | None, plugins: Sequence[str], collectors: Sequence[str]) -> None:
    config = ConfigParser(interpolation=None)
    config.read(ini(), encoding="utf-8")
    config.set(SECTION, OVERRIDES, json.dumps({**json.loads(config.get(SECTION, OVERRIDES, fallback="{}")), **dict.fromkeys(plugins, True)}))
    with ini().open("w", encoding="utf-8") as f:
        config.write(f)
    settings = SettingDB(str(profile_setup.settings_db_path(profile_data_root(PROFILE), DATABASE)))
    if folder:
        for root in settings.get_all_parent_folders():
            settings.remove_parent_folder(root)
        if not settings.add_parent_folder(str(folder)):
            raise RuntimeError(f"could not add {folder}")
    settings.set_setting(scenes.COLLECTORS, sorted({*(settings.get_setting(scenes.COLLECTORS) or ()), *collectors}))


def lone(folder: Path, photo: Path) -> Path:
    """`folder` anew with a copy of `photo` as its one file, which it returns."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return Path(shutil.copy2(photo, folder / photo.name))


def sections(file: Path) -> list[str]:
    """The names of the sections the MetaViewer has for `file`, top to bottom: its tags by plugin, then its metadata."""
    with closing(sqlite3.connect(f"file:{(folders()[0] / f'{DATABASE}.db').as_posix()}?mode=ro", uri=True)) as db:
        of_file = "FROM files JOIN sources ON sources.id = files.source_id JOIN {table} ON {link} JOIN keys ON keys.id = {table}.key_id WHERE files.name = ?"
        tags, metas = (
            sorted({key.partition(".")[0] for (key,) in db.execute("SELECT keys.key " + of_file.format(table=table, link=link), (file.name,)) if "." in key})
            for table, link in (("tags", "tags.hash_id = sources.hash_id"), ("meta_info", "meta_info.file_id = files.id"))
        )
    return ["file", "source", *tags, *metas]


def section(app: App, name: str, file: Path, shown: str, *, to_end: bool = False) -> None:
    """The MetaViewer on `file`, every section but the one `shown` folded, so that it has room for all it holds, and with
    `to_end` its rows scrolled to the last: shots/<name>.png, whose record names its box "section"; then all unfolded,
    as they were. By clicks alone, so inside only(); where helper() runs, see sources.section_shot."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT, "justified", 90)
    app.clear_query()
    app.open(file, wait=2.5)
    app.idle()
    names = sections(file)
    if len(metadata.cards(app)) != len(names):
        raise RuntimeError(f"the MetaViewer has {len(metadata.cards(app))} sections, not {names}")
    at = names.index(shown)
    others = [k for k in range(len(names)) if k != at]
    for k in others:
        metadata.toggle(app, metadata.cards(app)[k])
    try:
        x, y, w, h = metadata.cards(app)[at][:4]
        if to_end:
            app.op("wheel", target="MainWindow", dy=-END_NOTCHES, x=x + w // 2, y=y + h // 2)
            time.sleep(1)
        app.shot(name, section=(x, y, w, h))
    finally:
        for k in reversed(others):
            metadata.toggle(app, metadata.cards(app)[k])


def section_still(name: str, shot: str) -> None:
    """The section of section()'s shot alone."""
    part, _ = around(load(shot), record(shot)["section"])
    scene(name, part.width // 2 + 2 * G, part.height // 2 + 2 * G, [(part, G, G)])


def collected_still(name: str, shot: str) -> None:
    """The file in the FileViewer above the section of section()'s shot, which a plugin filled."""
    data, im = record(shot), load(shot)
    x, y, w, h = data["section"]
    part, _ = around(im, (x, y, w, h))
    viewer, _ = around(im, (x, PANEL_TOP, w, data["MetaViewerWidget"][0][1] - 2 * PANEL_TOP))
    top = G + viewer.height // 2 + GAP
    scene(name, w + 2 * G, top + h + G, [(viewer, G, G), (part, G, top)])
