"""The additional_layout extension: the GridViewer in the two layouts that are off at first, turned on for the shots alone. The
other four are the pictures of panel-grid. Pages whose plugins are off at first turn them on through plugins_on."""

import importlib
import json
from collections.abc import Iterator, Sequence
from configparser import ConfigParser
from contextlib import contextmanager

from wafer.core.common.paths import profile_data_root

from wikitools.shoot import scenes
from wikitools.shoot.app import PROFILE, App
from wikitools.shoot.pages.folders import settings

grid = importlib.import_module("wikitools.shoot.pages.panel-grid")

LAYOUTS = {"optimizedJustified": "OptimizedJustifiedLayout", "ratioPartition": "OrganicPartitionLayout"}
SHOTS = [f"layout_{name}" for name in LAYOUTS]
SECTION, OVERRIDES = "plugins", "enabled_overrides"  # where the profile's plugin settings name the plugins turned on or off


@contextmanager
def plugins_on(app: App, plugins: Sequence[str] = (), collectors: Sequence[str] = ()) -> Iterator[None]:
    """Wafer with `plugins` ("<kind>:<class>") turned on, and `collectors` collecting for the photos' database; then the
    plugin settings as they were, and Wafer started again."""
    ini = profile_data_root(PROFILE) / scenes.PLUGIN_INI
    app.stop()
    saved, database = ini.read_bytes(), settings()
    before = database.get_setting(scenes.COLLECTORS)
    config = ConfigParser(interpolation=None)
    config.read_string(saved.decode("utf-8"))
    config.set(SECTION, OVERRIDES, json.dumps({**json.loads(config.get(SECTION, OVERRIDES, fallback="{}")), **dict.fromkeys(plugins, True)}))
    try:
        with ini.open("w", encoding="utf-8") as f:
            config.write(f)
        database.set_setting(scenes.COLLECTORS, sorted({*(before or ()), *collectors}))
        app.start(app.scale)
        app.idle()
        yield
    finally:
        app.stop()
        ini.write_bytes(saved)
        database.set_setting(scenes.COLLECTORS, before)
        app.start(app.scale)
        app.idle()


def capture(app: App) -> None:
    """The GridViewer of panel-grid's pictures of the layouts: the same window, photos and row height."""
    if SHOTS[-1] in app.taken:
        return
    app.at_scale(2.0)
    with plugins_on(app, [f"layout:{plugin}" for plugin in LAYOUTS.values()]):
        app.size(*scenes.OUTER)
        scenes.scope(app, scenes.STANDARD, 63, every_folder=True)
        for name in LAYOUTS:
            app.layout(grid.GALLERY, name, 130)
            app.top()
            app.shot(f"layout_{name}")
        app.go("grid.layout_justified")


def compose() -> None:
    for name in SHOTS:
        grid.layout(name)
