"""Feedback and bug reports: the window Setting > Version Info opens."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, load, scene

SHOTS = ["version"]
WINDOW = "QMessageBox"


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
    scene("version", im.width // 2 + 2 * G, im.height // 2 + 2 * G, [(im, G, G)])
