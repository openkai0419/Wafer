"""The Database Manager panel: its Paths tab with the parts numbered, and the Data tab where what one plugin collected is
deleted and collected again. The database the film deletes from is the shooting profile's own, and the film fills it again."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import Dialogs, Script, annotate, load, mouse_film, record

SHOTS = ["dbm_screen", "dbm_recollect"]
TITLE, COMMAND, PANEL = "Database Manager", "setting.database_manager", "FloatingWindow"
QUESTION = "_ApplyConfirmDialog"
DEPTH = 24
SCREEN_SIZE, DATA_SIZE = (1100, 1360), (1356, 1040)  # the panel's window on the screen, frame included
ROW = 1  # exiftool, whose information the film deletes and collects again: the second row by name (a table's cells are no widgets)
TICKS = 24  # shots of the counts while they come back
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.8, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a question just opened, a step's result, the end


def snap(app: App, name: str, settle: bool = True) -> dict:
    app.shot(name, PANEL, settle=settle, depth=DEPTH)
    return record(name)


def click(app: App, box: list) -> None:
    app.mouse(PANEL, *scenes.middle(box))
    time.sleep(0.8)


def tab(data: dict, text: str) -> list:
    return next(b for b in data["QTabBarTab"] if b[4] == text)


def checks(data: dict) -> tuple[list, list]:
    """The Delete and the Recollect box of the row ROW."""
    boxes = sorted(data["QCheckBox"], key=lambda b: (b[1], b[0]))
    return boxes[ROW * 2], boxes[ROW * 2 + 1]


def button(data: dict, text: str) -> list:
    """The button that says `text`: Save and Apply have a name of their own."""
    return next(b for boxes in (data.get("save_btn", []), data.get("cancel_btn", []), data.get("QPushButton", [])) for b in boxes if b[4] == text)


def capture(app: App) -> None:
    if "dbm_done" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.idle()
    scenes.show_window(app, TITLE, COMMAND)
    try:
        app.size_window(TITLE, *SCREEN_SIZE)
        time.sleep(1)
        click(app, tab(snap(app, "dbm_t"), "Paths"))
        snap(app, "dbm_paths")
        app.size_window(TITLE, *DATA_SIZE)
        time.sleep(1)
        click(app, tab(snap(app, "dbm_t"), "Data"))
        time.sleep(2)
        delete, recollect = checks(snap(app, "dbm_0"))
        click(app, delete)
        snap(app, "dbm_1")
        click(app, recollect)
        click(app, button(snap(app, "dbm_2"), "Apply"))
        app.shot("dbm_ask", QUESTION)
        app.op("modal_click", text="Apply")
        for k in range(TICKS):
            time.sleep(1.0)
            snap(app, f"dbm_c{k}", settle=False)
        app.idle(600.0)
        time.sleep(3)
        snap(app, "dbm_done")
        click(app, tab(record("dbm_done"), "Paths"))
    finally:
        app.close_menus()
        scenes.shut_window(app, TITLE, COMMAND)


def compose() -> None:
    screen()
    film()


def screen() -> None:
    im, data = load("dbm_paths"), record("dbm_paths")
    groups = sorted((b for b in data["QGroupBox"]), key=lambda b: b[1])
    save, revert = button(data, "Save"), button(data, "Revert")

    def draw(note, box, brace):
        for n, (x, y, w, h) in enumerate((b[:4] for b in groups), 1):
            brace(n, "left", 0, y + 4, y + h - 2)
        brace(5, "bottom", im.height / 2, save[0], revert[0] + revert[2])

    annotate(im, "dbm_screen", 950, draw)


def film() -> None:
    """Delete and Recollect of the row ROW checked, Apply clicked twice; its counts drop to 0 and come back."""
    w, h = (v // 2 for v in load("dbm_0").size)
    f = Dialogs("dbm_0", (0, 0, w, h), (w, h))
    s = Script(f.spot(w * 0.5, h * 0.8), MOVE, RING)
    delete, recollect = checks(record("dbm_0"))
    for shot, box in (("dbm_0", delete), ("dbm_1", recollect), ("dbm_2", button(record("dbm_2"), "Apply"))):
        frame = f.add(shot)
        s.hold(frame, FIRST if shot == "dbm_0" else STEP)
        s.click(frame, f.middle(box))
    ask = f.add("dbm_2", "dbm_ask")
    s.hold(ask, OPENED)
    s.click(ask, f.point_in("dbm_ask", button(record("dbm_ask"), "Apply")))
    before = None
    for k in range(TICKS):
        counts = load(f"dbm_c{k}").tobytes()
        if counts != before:  # a second in which nothing changed is left out
            s.hold(f.add(f"dbm_c{k}"), 0.5)
        before = counts
    s.hold(f.add("dbm_done"), LAST)
    mouse_film("dbm_recollect", f.frames, s.plan, FPS)
