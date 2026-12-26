"""SortPlugin: the menu of the Search's sort button, over the files it sorts."""

import importlib

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.pages.search import search_tools

filters = importlib.import_module("wikitools.shoot.pages.kind-filter")

SHOTS = ["kind_sort"]
SIZE = (560, 380)  # CSS px of the picture: the menu is taller than the one of the filters


def capture(app: App) -> None:
    """The menu of the sort button open: shots/ks.png."""
    if "ks" in app.taken:
        return
    filters.window(app, 36, SIZE)
    app.to_right_edge()  # the menu opens leftward against the screen's edge, inside the picture
    scenes.state(app, "ks", scenes.open_popup(app, "ks_menu", scenes.MENU, scenes.middle(search_tools(app.geo())[-3])))
    scenes.shut(app)
    app.size(*scenes.OUTER)


def compose() -> None:
    filters.menu_still("ks", "kind_sort", SIZE)
