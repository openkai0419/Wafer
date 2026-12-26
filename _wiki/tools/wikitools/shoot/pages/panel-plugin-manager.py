"""The Plugin Manager panel as it is, its parts numbered. The page shares its other pictures with kind-viewer and
kind-collector."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, record

SHOTS = ["pm_screen"]
SPLIT = "qt_tabwidget_tabbar"  # the bar of Collectors and Order: the cards end above it


def capture(app: App) -> None:
    scenes.plugin_manager(app)


def compose() -> None:
    im, data = load("plugin_manager"), record("plugin_manager")
    height = im.height / 2
    bar = data[SPLIT][0]
    restart = data["restart_btn"][0]

    def draw(note, box, brace):
        brace(1, "left", 0, 6, bar[1] - 12)
        brace(2, "left", 0, bar[1], restart[1] - 10)
        brace(3, "left", 0, restart[1], height - 4)

    annotate(im, "pm_screen", 970, draw)
