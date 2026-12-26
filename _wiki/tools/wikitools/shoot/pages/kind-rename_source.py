"""RenamePlugin: the Batch Renamer over a few photos, the menu of its "+" open, where each RenamePlugin is an item."""

import importlib
import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, load, menu, record, scene
from wikitools.shoot.photos import photo

SHOTS = ["kind_rename"]
SIZE = (1200, 640)  # the panel's window on the screen, frame included


def renamer():
    return importlib.import_module("wikitools.shoot.pages.panel-batch-renamer")


def capture(app: App) -> None:
    if "kr_1" in app.taken:
        return
    r = renamer()
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(r.ADD_LAYOUT, "justified", r.GRID_ROW)
    app.clear_query()
    app.open(photo(18), show_viewer=False, wait=2.5)
    app.idle()
    app.mouse("GridView", *r.FIRST_PHOTO)
    app.mouse("GridView", *r.LAST_PHOTO, modifiers="shift")
    time.sleep(1)
    try:
        r.send(app)
        app.size_window(r.TITLE, *SIZE)
        time.sleep(1)
        app.idle()
        r.snap(app, "kr_0")
        layers = scenes.open_popup(app, "kr_m", scenes.MENU, scenes.middle(r.headers("kr_0")[-2]), "left", r.PANEL)
        r.snap(app, "kr_1", layers, settle=False)
    finally:
        app.close_menus()
        scenes.shut_window(app, r.TITLE, "setting.batch_renamer")


def compose() -> None:
    im, data = load("kr_0"), record("kr_1")
    (cx, cy), (name, (x, y, *_), _) = data["client"], data["layers"][0]
    popup, x, y = menu(name), (x - cx) / 2, (y - cy) / 2
    w, h = max(im.width / 2, x + popup.width / 2), max(im.height / 2, y + popup.height / 2)
    scene("kind_rename", round(w + 2 * G), round(h + 2 * G), [(im, G, G), (popup, round(G + x), round(G + y), 12)])
