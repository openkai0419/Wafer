"""Feedback and bug reports: the Level of the Log panel set to WARNING."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import annotate, load, record

SHOTS = ["log_level"]
BAR_H = 28  # the row of the Log panel above its tabs, CSS px; the tabs below name processes by their pid
LAYOUT = split(scenes.H, (560, 400), "GridViewer", "Log")  # the Log panel about as wide as it opens on its own


def inside(box: list, outer: list) -> bool:
    return outer[0] <= box[0] and outer[1] <= box[1] and box[0] + box[2] <= outer[0] + outer[2] and box[1] + box[3] <= outer[1] + outer[3]


def bar(data: dict) -> tuple[list, list, list]:
    """The Log panel, its Level box (the leftmost box in it) and its Clear button, in CSS px from the window."""
    (panel,) = data["LogPanel"]
    level = min((b for b in data["QComboBox"] if inside(b, panel)), key=lambda b: b[0])
    (clear,) = [b for b in data["QPushButton"] if inside(b, panel) and b[4] == "Clear"]
    return panel, level, clear


def capture(app: App) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT)
    panel, level, _ = bar(app.geo())
    app.mouse("Log", level[0] - panel[0] + level[2] // 2, level[1] - panel[1] + level[3] // 2)
    if not scenes.wait_menu(app):
        raise RuntimeError("the Level box of the Log panel opened no list")
    app.key("W")
    app.key("Return")
    time.sleep(1)
    app.op("click", target="Clear")
    time.sleep(1)
    app.shot("log_level")


def compose() -> None:
    data = record("log_level")
    s = data["scale"]
    panel, level, clear = bar(data)
    x, y = panel[0], panel[1]
    right = clear[0] + clear[2] + 4 - x
    im = load("log_level").crop((round(x * s), round(y * s), round((x + right) * s), round((y + BAR_H) * s)))
    lx, ly, lw, lh = level[0] - x, level[1] - y, level[2], level[3]

    def draw(note, box):
        box(lx + 1, ly - 1, lw - 2, lh + 2)
        note(None, lx + lw / 2 + 46, BAR_H + 24, (lx + lw / 2 + 2, ly + lh + 12), k=0.85)

    annotate(im, "log_level", 130, draw)
