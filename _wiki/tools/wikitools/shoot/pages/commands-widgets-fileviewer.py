"""Widgets > FileViewer: a photo in the FileViewer fitted whole and filling it (Toggle Fit Mode), and the FileViewer showing the
photo selected in the GridViewer and the next one side by side (Image Spread)."""

import time

from wafer.core.store.workspace import UIPreset
from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, around, crop, load, record, scene
from wikitools.shoot.photos import photo

SHOTS = ["fit_mode", "image_spread"]
H, V = scenes.H, scenes.V
SIDE = split(V, (24, 300), "Search", "GridViewer")
FIT_LAYOUT = split(H, (150, 300, 200), "Folder Tree", SIDE, "FileViewer")
SPREAD_LAYOUT = split(H, (150, 510), "Folder Tree", split(V, (24, 250), "Search", split(H, (200, 310), "GridViewer", "FileViewer")))
FIT_PICTURE = (200, 250)  # CSS px of the FileViewer: upright, so that a wide photo leaves room above and below
SPREAD_PICTURE = (510, 236)  # of the GridViewer and the FileViewer beside it
GAP = 24  # CSS px between the two FileViewers
MOUNTAIN = 1099  # a wide photo, its subject in the middle: filling the FileViewer cuts off only its sides
HUSKY = 1563  # an upright photo, the next one by name upright too
ROW_HEIGHT = 90
VIEWER = "ContentViewerWidget"
PRESET = "wiki-shoot-image-viewer"


def capture(app: App) -> None:
    if "image_spread" in app.taken:
        return
    app.at_scale(2.0)
    try:
        look(app)
        fits(app)
        spread(app)
    finally:
        look(app)


def look(app: App, fit: str = "contain", pages: int = 1) -> None:
    """How the FileViewer shows images, set (not toggled: the profile keeps it from one run to the next)."""
    state = {"fit_mode": fit, "image_spread_pages": pages, "image_spread_direction": "right-to-left", "image_spread_match_size": True}
    app.store().save_preset(UIPreset(preset_id=PRESET, name=PRESET, component_states={"viewer_plugin.image": state}))
    app.go("ui_preset.apply", preset_id=PRESET, restore_window_state=False)
    time.sleep(1.5)
    app.idle()


def fits(app: App) -> None:
    arrange(app, FIT_LAYOUT, MOUNTAIN, viewer_part, FIT_PICTURE)
    for fit in ("contain", "cover"):
        look(app, fit)
        app.go("imgv.fit_in_view")  # a restored fit mode shows from the next image on
        app.shot(f"fit_{fit}")
    look(app)


def spread(app: App) -> None:
    arrange(app, SPREAD_LAYOUT, HUSKY, spread_part, SPREAD_PICTURE)
    look(app, pages=2)
    app.shot("image_spread")


def arrange(app: App, layout: dict, n: int, part, size: tuple[int, int]) -> None:
    app.size(*scenes.OUTER)
    scenes.scope(app, layout, n, every_folder=False)
    app.layout(layout, "justified", ROW_HEIGHT)
    scenes.fit(app, part, size)
    app.open(photo(n), select_folder=False, scroll_grid=True)
    app.idle()


def viewer_part(g: dict) -> tuple:
    return tuple(g[VIEWER][0][:4])


def spread_part(g: dict) -> tuple:
    (x, y, _, h), (vx, _, vw, _) = g["GridView"][0][:4], g[VIEWER][0][:4]
    return x, y, vx + vw - x, h


def compose() -> None:
    both = [around(load(name), viewer_part(record(name)))[0] for name in ("fit_contain", "fit_cover")]
    w, h = FIT_PICTURE
    scene("fit_mode", 2 * w + GAP + 2 * G, h + 2 * G, [(im, G + k * (w + GAP), G) for k, im in enumerate(both)])
    crop(load("image_spread"), "image_spread", spread_part(record("image_spread")))
