"""The Log panel with what the shoot just did in it: its parts numbered, and the warnings alone."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import DATABASE, App
from wikitools.shoot.compose import annotate, crop, load, record

SHOTS = ["log_screen", "log_filter"]
TITLE, COMMAND, PANEL = "Log", "panel.toggle_log", "FloatingWindow"
DEPTH = 20
SIZE = (1356, 700)  # the panel's window on the screen, frame included
BAD_NAMES = (DATABASE, "2026/12")  # names a new database can not have: one is taken, the other holds a letter Windows refuses
LEVELS = ("ALL", "DEBUG", "INFO", "WARNING", "ERROR")  # the list of the Level box in the debug Wafer
SETTLE = 0.8  # s from a click to its shot


def level(app: App, name: str) -> None:
    """The Level box set to `name`, by the keys: the rows of its list are no widgets."""
    x, y, w, h = min(record("log_open")["QComboBox"], key=lambda b: b[0])[:4]
    app.mouse(PANEL, *scenes.middle([x, y, w, h]))
    time.sleep(scenes.OPENED)
    app.key("Escape")
    time.sleep(0.5)
    app.key("Home")
    for _ in range(LEVELS.index(name)):
        time.sleep(0.5)
        app.key("Down")
    time.sleep(0.5)


def capture(app: App) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, "justified", 90)
    app.idle()
    scenes.show_window(app, TITLE, COMMAND)
    try:
        app.size_window(TITLE, *SIZE)
        time.sleep(1)
        app.shot("log_open", PANEL, depth=DEPTH)
        level(app, "INFO")  # where Wafer starts; the debug Wafer starts at DEBUG
        app.op("click", target="Clear")
        app.clear_query()
        app.go("qry.search", force=True)
        time.sleep(1)
        for name in BAD_NAMES:
            app.go("db.add_database")
            if not scenes.wait_menu(app):
                raise RuntimeError("db.add_database asked nothing")
            app.op("modal_input", field="Please enter text...", value=name)
            app.op("modal_click", text="Create")
            time.sleep(1)
        app.go("file.recollect.db.rescan")
        time.sleep(6)
        app.idle()
        app.shot("log_0", PANEL, depth=DEPTH)
        scenes.shut_window(app, TITLE, COMMAND)  # shown again, its boxes take the keys; after the questions they do not
        scenes.show_window(app, TITLE, COMMAND)
        time.sleep(1)
        level(app, "WARNING")
        app.shot("log_1", PANEL, depth=DEPTH)
    finally:
        app.close_menus()
        scenes.shut_window(app, TITLE, COMMAND)


def compose() -> None:
    im, data = load("log_0"), record("log_0")
    boxes = sorted(data["QComboBox"], key=lambda b: b[0])
    follow, clear = data["QCheckBox"][0], data["QPushButton"][0]
    tabs = data["QTabBar"][0] if "QTabBar" in data else data["qt_tabwidget_tabbar"][0]

    def draw(note, box, brace):
        first, last = data["QLabel"][0], boxes[-1]
        brace(1, "top", 0, first[0], last[0] + last[2])
        brace(2, "top", 0, follow[0], follow[0] + follow[2] - 4)
        brace(3, "top", 0, clear[0], clear[0] + clear[2])
        brace(4, "left", 0, tabs[1] + 1, tabs[1] + tabs[3] - 1)

    annotate(im, "log_screen", 930, draw)
    crop(load("log_1"), "log_filter", record("log_1")["LogPanel"][0][:4])
