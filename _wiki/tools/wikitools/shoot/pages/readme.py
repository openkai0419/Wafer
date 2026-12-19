"""The README picture: the whole Viewer with its title bar, toolbar and search on top, grid and viewer below, tree and details on the right."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import MEDIA
from wikitools.shoot.frame import viewer
from wikitools.shoot.photos import photo

SHOTS = ["wafer_screenshot"]
OUTER = (1936, 1039)  # the Viewer window on the screen at 1x, frame included
PAGE_WIDTH = 960  # CSS px; the picture is written at 2x, 1920 px wide
MAIN_W, TREE_W = 1662, 258  # widths of the grid-and-viewer part and of the tree column, px
ROW_HEIGHT = 190


def capture(app: App) -> None:
    app.at_scale(1.0)
    app.size(*OUTER)
    height = app.geo()["MainWindow"][0][3]
    top = split(scenes.H, (282, 1380), "Toolbar", "Search")
    below = split(scenes.H, (1004, 658), "GridViewer", "FileViewer")
    tree = split(scenes.H, (MAIN_W, TREE_W), split(scenes.V, (78, height - 78), top, below), split(scenes.V, (462, height - 462), "Folder Tree", "MetaViewer"))
    app.layout(tree, dormant=False)
    app.clear_query()
    app.open(photo(40))  # a portrait photo, which fills the FileViewer
    app.go("grid.layout_justified")
    app.go("grid.set_scale", height=ROW_HEIGHT)
    app.query([{"filter": "text", "params": {}}, {"filter": "text", "op": "AND", "params": {}}])
    app.top()
    time.sleep(2)
    app.idle()
    app.shot("wafer_screenshot")


def compose() -> None:
    MEDIA.mkdir(parents=True, exist_ok=True)
    viewer("wafer_screenshot", PAGE_WIDTH).save(MEDIA / "wafer_screenshot.png", optimize=True)
