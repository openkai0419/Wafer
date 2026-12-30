"""CollectorPlugin: the MetaViewer on a clip, what the color and ffmpeg plugins collected marked by a ] along its right edge;
and the collectors of Per-Database Assignment in the Plugin Manager's Collectors tab, with two databases."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import DATABASE, App
from wikitools.shoot.compose import annotate, around, crop, load, record
from wikitools.shoot.pages import folders, metadata
from wikitools.shoot.photos import PHOTOS

SHOTS = ["kind_collector", "kind_collector_databases"]
CLIP = PHOTOS / "2024 Coast" / "clip_4.mp4"  # a video: the color and ffmpeg plugins both collect from it
SECTIONS = ("color", "ffmpeg")  # the sections of the MetaViewer the plugins fill, as they stand below file and source
INSET = 3  # how far a ] keeps in from the top and bottom of its section, CSS px
SECOND = folders.NEW_DB  # a second database, so that the picture shows a column for each
SKIPPED = 1  # the collector left out of SECOND: the row of its check box from the top
PANEL = "FloatingWindow"


def capture(app: App) -> None:
    collected(app)
    databases(app)


def collected(app: App) -> None:
    """The MetaViewer on CLIP with its source section folded, so that the plugins' sections stand whole in sight
    (shots/collected.png); then unfolded, as it was."""
    if "collected" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(metadata.LAYOUT, "justified", 90)
    app.clear_query()
    app.open(CLIP, wait=2.5)
    app.idle()
    fold_source(app, True)
    try:
        app.shot("collected")
    finally:
        fold_source(app, False)


def fold_source(app: App, folded: bool) -> None:
    source = metadata.cards(app)[1]
    if (source[3] < metadata.FOLDED) != folded:
        metadata.toggle(app, source)


def databases(app: App) -> None:
    """The Collectors tab with SECOND beside the photos' database, one collector left out of SECOND (shots/kc_1.png). The
    check is reverted, not saved, and SECOND deleted: the profile then is as it was."""
    if "kc_1" in app.taken:
        return
    if folders.db_names() != [DATABASE]:
        raise RuntimeError(f"the profile has other databases: {', '.join(folders.db_names())}")
    app.at_scale(2.0)
    try:
        add_database(app)
        metadata.collectors_tab(app, "kc")
        metadata.click_in(app, column(record("kc_1"), SECOND)[SKIPPED])
        metadata.floating(app, "kc_1")
        metadata.click_in(app, record("kc_1")["cancel_btn"][0])
    finally:
        scenes.shut_window(app, "Plugin Manager", "setting.plugin_manager")
        remove_database(app)


def add_database(app: App) -> None:
    app.mouse("MainWindow", *scenes.middle(folders.db_parts(app.geo())[0]))
    if not scenes.wait_menu(app):
        raise RuntimeError("the + of databases asked nothing")
    app.op("modal_input", field="Please enter text...", value=SECOND)
    app.op("modal_click", text="Create")
    if not folders.wait_names(sorted([DATABASE, SECOND])):
        raise RuntimeError(f"Create made no {SECOND}: {folders.db_names()}")
    time.sleep(2)
    app.idle(database=None)


def remove_database(app: App) -> None:
    app.close_menus()
    if SECOND in folders.db_names():
        app.go("db.set_database", name=SECOND)
        time.sleep(2)
        app.mouse("MainWindow", *scenes.middle(folders.db_parts(app.geo())[1]))
        if scenes.wait_menu(app):
            app.op("modal_click", text="Delete")
    if not folders.wait_names([DATABASE]):
        raise RuntimeError(f"{SECOND} is left in the profile: {folders.db_names()}")
    time.sleep(2)
    app.idle()


def column(data: dict, database: str) -> list[list]:
    """The check boxes of `database` in Per-Database Assignment's Collectors, top to bottom."""
    _, y, _, h = collectors_box(data)
    name = next(b for b in data["QLabel"] if b[4] == database and y <= b[1] < y + h)
    boxes = (b for b in data["QCheckBox"] if name[0] <= b[0] + b[2] / 2 < name[0] + name[2] and y <= b[1] < y + h)
    return sorted(boxes, key=lambda b: b[1])


def assignment(data: dict) -> list:
    return next(b for b in data["section_header"] if b[4] == metadata.ASSIGNMENT)


def collectors_box(data: dict) -> list:
    """The box Collectors below Per-Database Assignment (the one above it holds the defaults of new databases)."""
    return min((b for b in data["QGroupBox"] if b[1] > assignment(data)[1]), key=lambda b: b[1])[:4]


def compose() -> None:
    marked()
    assigned()


def marked() -> None:
    data = record("collected")
    im, (_, oy) = around(load("collected"), data["MetaViewerWidget"][0][:4])
    rows = sorted(data[metadata.CARD], key=lambda b: b[1])[-len(SECTIONS) :]
    end = im.height / 2

    def draw(note, box, brace):
        for n, row in enumerate(rows, 1):
            top = row[1] - oy
            brace(n, "right", im.width / 2, top + INSET, min(top + row[3], end) - INSET)

    annotate(im, "kind_collector", 700, draw)


def assigned() -> None:
    data = record("kc_1")
    head, (x, y, w, h) = assignment(data), collectors_box(data)
    crop(load("kc_1"), "kind_collector_databases", (x, head[1], w, y + h - head[1]))
