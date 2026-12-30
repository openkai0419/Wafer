"""DataPlugin: the MetaViewer with the color section of the color extension (1) and the section of exiftool, a plain list (2)."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, around, load, record
from wikitools.shoot.pages import metadata
from wikitools.shoot.photos import photo

SHOTS = ["kind_data"]
COLOR = 2  # the section of the color extension: below file and source, above exiftool, a plain list


def capture(app: App) -> None:
    if "kd" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(metadata.LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photo(metadata.PHOTO), wait=2.5)
    app.idle()
    time.sleep(1)
    app.shot("kd")


def compose() -> None:
    data = record("kd")
    im, (ox, oy) = around(load("kd"), data["MetaViewerWidget"][0][:4])
    cards = sorted(data[metadata.CARD], key=lambda b: b[1])

    def draw(note, box, brace):
        for n, k in ((1, COLOR), (2, COLOR + 1)):
            _, y, _, h = cards[k][:4]
            brace(n, "left", 0, y - oy + 2, min(y - oy + h, im.height / 2) - 4)

    annotate(im, "kind_data", 1000, draw)
