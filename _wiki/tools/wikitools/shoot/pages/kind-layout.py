"""LayoutPlugin: the window with the GridViewer in the MultiSpan Tiling layout, the GridViewer marked by a ] along the window's
right edge; and the Layout Order list of the Plugin Manager's Order tab."""

import importlib

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import annotate, record
from wikitools.shoot.frame import TALL
from wikitools.shoot.frame import viewer as framed

filters = importlib.import_module("wikitools.shoot.pages.kind-filter")

SHOTS = ["kind_layout", "kind_layout_order"]
WIDTH = 640  # the window as the section shows it, CSS px
INSET = 3  # how far the ] keeps in from the GridViewer's top and bottom, CSS px
WINDOW = split(scenes.H, (230, 728), split(scenes.V, (54, 556), "Toolbar", "Folder Tree"), split(scenes.V, (24, 580), "Search", "GridViewer"))


def capture(app: App) -> None:
    if "kl" not in app.taken:
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        scenes.scope(app, scenes.STANDARD, 26, every_folder=False)
        app.layout(WINDOW, "multiSpanTiling", 120)
        app.top()
        app.shot("kl")
    filters.order_list(app, "kind_layout_order", "Layout Order")


def compose() -> None:
    whole()
    filters.order_still("kind_layout_order", "Layout Order")


def whole() -> None:
    data = record("kl")
    im = framed("kl", WIDTH)
    k = WIDTH / data["MainWindow"][0][2]  # the shot's CSS px to the picture's
    _, y, _, h = (v * k for v in data["GridView"][0][:4])
    y += round(TALL["viewer"] * k)

    def draw(note, box, brace):
        brace(None, "right", im.width / 2, y + INSET, y + h - INSET)

    annotate(im, "kind_layout", 510, draw)
