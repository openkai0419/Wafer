"""Feedback and bug reports: the window Setting > Version Info opens, its Copy button marked."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, record

SHOTS = ["version"]
WINDOW = "AboutDialog"


def capture(app: App) -> None:
    app.at_scale(2.0)
    app.go("help.about")
    if not scenes.wait_menu(app):
        raise RuntimeError("Version Info opened no window")
    time.sleep(0.5)
    app.shot("version", WINDOW)
    app.op("modal_click", text="OK")
    time.sleep(0.5)


def compose() -> None:
    im = load("version")
    (x, y, w, h, _) = next(b for b in record("version")["QPushButton"] if b[4] == "Copy")

    def draw(note, box):
        box(x - 3, y - 3, w + 6, h + 6)
        to = (x + w / 2 - 2, y + h + 12)
        note(None, to[0] - 28, im.height / 2 + 24, to, k=0.85)

    annotate(im, "version", 140, draw)
