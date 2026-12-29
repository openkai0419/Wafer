"""The additional_layout extension: the GridViewer in the two layouts that are off at first, turned on for the shots alone. The
other four are the pictures of panel-grid."""

import importlib

from wikitools.shoot import kept, scenes
from wikitools.shoot.app import App

grid = importlib.import_module("wikitools.shoot.pages.panel-grid")

LAYOUTS = {"optimizedJustified": "OptimizedJustifiedLayout", "ratioPartition": "OrganicPartitionLayout"}
SHOTS = [f"layout_{name}" for name in LAYOUTS]


def capture(app: App) -> None:
    """The GridViewer of panel-grid's pictures of the layouts: the same window, photos and row height."""
    if SHOTS[-1] in app.taken:
        return
    app.at_scale(2.0)
    with kept.plugins_switched(app, {f"layout:{plugin}": True for plugin in LAYOUTS.values()}):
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
