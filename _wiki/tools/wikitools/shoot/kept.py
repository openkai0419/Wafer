"""The shooting profile kept in files while shots change it: its plugin settings and its databases. They are put back after the
shots (plugins_switched), only when the shots fail (plugins_restored_on_failure), or by the next shoot when this one is killed
(put_back_leftover)."""

import json
import shutil
from collections.abc import Iterator
from configparser import ConfigParser
from contextlib import contextmanager
from pathlib import Path

from debug import profile_setup
from wafer.core.common.paths import profile_data_root
from wafer.core.logs import AppLogger

from wikitools.shoot import photos, scenes
from wikitools.shoot.app import DATABASE, PROFILE, App

KEPT = photos.ROOT / "kept"  # the profile's own files while the shots are taken
PARTIAL = photos.ROOT / "kept-partial"  # KEPT while it is being filled or deleted
SECTION, OVERRIDES = "plugins", "enabled_overrides"  # where the plugin settings name the plugins turned on or off


@contextmanager
def plugins_switched(app: App, switched: dict[str, bool]) -> Iterator[None]:
    """Wafer with the plugins `switched` ("<kind>:<class>", loader.qualify_plugin_name) on or off; then the profile as it was,
    and Wafer started again."""
    app.stop()
    keep()
    try:
        switch_plugins(switched)
        app.start(app.scale)
        app.idle()
        yield
    finally:
        app.stop()
        put_back()
        app.start(app.scale)
        app.idle()


@contextmanager
def plugins_restored_on_failure(app: App) -> Iterator[None]:
    """Shots that change the plugin settings in the Plugin Manager and set them back at their end. If they stop half way, the
    profile is put back while Wafer is stopped, and Wafer started again: later shots and runs see the plugins as before."""
    scenes.shut_window(app, "Plugin Manager", "setting.plugin_manager")
    app.stop()
    keep()
    try:
        app.start(app.scale)
        app.idle()
        yield
    except BaseException:
        AppLogger.warning("[wiki] the shots stopped half way; the plugin settings are written back as they were")
        app.stop()
        put_back()
        app.start(app.scale)
        raise
    discard()


def ini() -> Path:
    return profile_data_root(PROFILE) / scenes.PLUGIN_INI


def folders() -> tuple[Path, Path]:
    """Where the profile keeps the databases: the collected data, the settings."""
    root = profile_data_root(PROFILE)
    return root / "data", profile_setup.settings_db_path(root, DATABASE).parent


def keep() -> None:
    """Copies the profile's files to KEPT, which is there only while it holds them all (Wafer stopped)."""
    shutil.rmtree(PARTIAL, ignore_errors=True)
    PARTIAL.mkdir(parents=True)
    if ini().is_file():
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
    kept_ini = KEPT / ini().name
    if kept_ini.is_file():
        shutil.copy2(kept_ini, ini())
    else:
        ini().unlink(missing_ok=True)
    discard()


def discard() -> None:
    shutil.rmtree(PARTIAL, ignore_errors=True)
    KEPT.rename(PARTIAL)
    shutil.rmtree(PARTIAL)


def switch_plugins(switched: dict[str, bool]) -> None:
    config = ConfigParser(interpolation=None)
    config.read(ini(), encoding="utf-8-sig")
    if not config.has_section(SECTION):
        config.add_section(SECTION)
    config.set(SECTION, OVERRIDES, json.dumps({**json.loads(config.get(SECTION, OVERRIDES, fallback="{}")), **switched}))
    with ini().open("w", encoding="utf-8") as f:
        config.write(f)
