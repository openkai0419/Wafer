"""The ExifTool Preview Panel: a photo with a camera's data dropped on it, the panel with its parts numbered, and the film of
an item taken out of the record: Use clicked, Save, and the question's Save.

The file is dropped by the shoot's own plugin (sources.helper). The film's change is saved, so that the panel shows what comes
of it, and then set back."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import Dialogs, Script, annotate, crop, load, mouse_film, record
from wikitools.shoot.photos import ROOT
from wikitools.shoot.sources import camera_photo, helper, rest

SHOTS = ["exiftool_preview", "exiftool_preview_screen", "exiftool_preview_keys"]
TITLE, COMMAND = "ExifTool Preview", "panel.toggle_exiftool_preview"
PANEL, DIALOG = "ExifSettingsWidget", "FilterSaveConfirmDialog"
PHOTO = ROOT / "Dropped" / "bird.jpg"  # not in a source folder: the panel reads any file
SIZE = (1356, 1240)  # screen px of the panel's window
ROW_HEIGHT, HEADER, USE = 30, 24, 14  # CSS px: a row of the table, the row of its titles, the check of Use from the left
ROWS = (2, 4)  # the rows of the table whose Use is clicked
FPS, FIRST, OPENED, STEP, LAST = 30, 1.2, 0.8, 0.8, 2.2  # s


def capture(app: App) -> None:
    if "xp_saved" in app.taken:
        return
    camera_photo(PHOTO, 1970)
    app.at_scale(2.0)
    with helper(app):
        scenes.show_window(app, TITLE, COMMAND)
        try:
            app.size_window(TITLE, *SIZE)
            app.go("shoot.drop", path=str(PHOTO), target=PANEL)
            rest(app, 5)
            app.shot("xp_0", "FloatingWindow")
            for k, row in enumerate(ROWS, 1):
                use(app, row)
                app.shot(f"xp_{k}", "FloatingWindow")
            saving(app)
        finally:
            scenes.shut_window(app, TITLE, COMMAND)


def use_at(shot: str, row: int) -> tuple[int, int]:
    """The check of Use in the row of the table (CSS px of the window)."""
    x, y = tables(shot)[0][:2]
    return round(x + USE), round(y + HEADER + (row + 0.5) * ROW_HEIGHT)


def tables(shot: str) -> list:
    """The table of the file's items and the one of the changed items, from the top."""
    return sorted(record(shot)["QTableWidget"], key=lambda b: b[1])


def use(app: App, row: int) -> None:
    app.mouse(PANEL, *in_panel("xp_0", use_at("xp_0", row)))
    time.sleep(1)


def in_panel(shot: str, at: tuple[int, int]) -> tuple[int, int]:
    x, y = record(shot)[PANEL][0][:2]
    return at[0] - x, at[1] - y


def button(shot: str, text: str) -> list:
    return next(b for b in record(shot)["QPushButton"] if b[4] == text)


def saving(app: App) -> None:
    """The question Save asks (shots/xp_ask.png), answered so that the records stay (Delete existing data off), the panel after
    it (xp_saved), and the items put back the same way, without collecting again."""
    save = in_panel("xp_2", scenes.middle(button("xp_2", "Save")))
    answer(app, save, "Delete existing data", "xp_ask")
    rest(app, 5)  # the notice of the save is gone
    app.shot("xp_saved", "FloatingWindow")
    for row in ROWS:
        use(app, row)
    answer(app, save, "Re-collect")
    rest(app)


def answer(app: App, save: tuple[int, int], off: str, name: str | None = None) -> None:
    app.mouse(PANEL, *save)
    time.sleep(1)
    if name:
        app.shot(name, DIALOG)
    app.op("modal_click", text=off)
    app.op("modal_click", text="Save")
    time.sleep(1)


def compose() -> None:
    panel = record("xp_0")[PANEL][0][:4]
    crop(load("xp_0"), "exiftool_preview", panel)
    parts()
    film(panel)


def parts() -> None:
    im = load("xp_2")
    data = record("xp_2")
    drop = min(data["QLabel"], key=lambda b: b[1])
    shown, edited = tables("xp_2")
    save, revert = button("xp_2", "Save"), button("xp_2", "Revert")

    def draw(note, box, brace):
        right = im.width / 2
        brace(1, "right", right, drop[1], drop[1] + drop[3])
        brace(2, "right", right, shown[1], shown[1] + shown[3])
        brace(3, "right", right, edited[1], edited[1] + edited[3])
        brace(4, "right", right, save[1], revert[1] + revert[3])

    annotate(im, "exiftool_preview_screen", 540, draw)


def film(panel: tuple) -> None:
    layers = Dialogs("xp_0", panel, top=120)
    before = [layers.add(f"xp_{k}") for k in range(len(ROWS) + 1)]
    ask, saved = layers.add("xp_2", "xp_ask"), layers.add("xp_saved")
    script = Script(layers.spot(panel[0] + panel[2] * 0.5, panel[1] + panel[3] * 0.6))
    script.hold(before[0], FIRST)
    for k, row in enumerate(ROWS):
        script.click(before[k], layers.spot(*use_at("xp_0", row)))
        script.hold(before[k + 1], STEP)
    script.click(before[-1], layers.middle(button("xp_2", "Save")))
    script.hold(ask, OPENED)
    script.click(ask, layers.point_in("xp_ask", button("xp_ask", "Save")))
    script.hold(saved, LAST)
    mouse_film("exiftool_preview_keys", layers.frames, script.plan, FPS)
