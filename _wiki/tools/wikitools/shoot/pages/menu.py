"""Using the menu: the menu opened by its button, Widgets opened from it, and the options of AutoScroll opened by the button
at the right end of its item."""

import time

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, annotate, load, menu, menus_with_ring, popup_over, record, scene
from wikitools.shoot.photos import photo

SHOTS = ["menu", "menu_choose", "menu_options"]
CORNER = (520, 280)  # the top left of the window the picture shows, CSS px
MENU_AT = (28, 56)  # where the menu stands in the window, CSS px
MANAGER_GROUP = 321 - 4  # the height of the Manager group of the Widgets menu, 2x px
WIDGETS_DROP = 144  # how far the Widgets menu stands below the top of the menu, 2x px
OPTIONS_ITEM = "AutoScroll"  # the item of Widgets > GridViewer whose options the picture opens
OPTIONS_TITLE = f"{OPTIONS_ITEM} Options"
OPTIONS_DIALOG = "CommandOptionsDialog"
ROWS_BELOW = 2  # rows of the GridViewer menu kept below the item
RIM, RIM_RIGHT = 2, 3  # the rim Windows draws round a menu shot, left and top, right and bottom, CSS px (as compose.menu cuts)
NUMBER_ABOVE = 30  # how far above a part its number stands, CSS px
RING = 3  # how far a ring stands out of the button it rings, CSS px; Execute and Save stand 6 px apart, so their rings
# stand out above and below only and keep 2 px in at the sides
NUMBER_ASIDE = 6  # how far left of a ring its number stands, CSS px; the number 1 stands further, over the empty row start
ONE_ASIDE, ONE_ABOVE = 14, 36


def capture(app: App) -> None:
    if "menu_root" not in app.taken:
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(scenes.STANDARD, dormant=False)
        app.clear_query()
        app.open(photo(18))
        app.idle()
        app.shot("m_button")
        app.mouse("MainWindow", *scenes.MENU_BUTTON)
        if not scenes.wait_menu(app):
            raise RuntimeError("the menu button opened no menu")
        app.shot("menu_root", scenes.MENU)
        app.close_menus()
    scenes.main_menu(app, "wmenu", "Widgets", keys=("Right",))
    options_dialog(app)


def item_row(shot: str, text: str) -> tuple[list, list]:
    """The row of the menu item `text` in a menu shot, and the options button at its right end (CSS px boxes)."""
    data = record(shot)
    label = next(b for b in data["QLabel"] if b[4] == text)
    x, y = label[0] + label[2] / 2, label[1] + label[3] / 2
    row = next(b for b in data["commandMenuRow"] if b[0] <= x < b[0] + b[2] and b[1] <= y < b[1] + b[3])
    button = next(b for b in data["QToolButton"] if row[0] <= b[0] < row[0] + row[2] and b[1] <= y < b[1] + b[3])
    return row, button


def options_dialog(app: App) -> None:
    """Widgets > GridViewer as the menus show it (shots/gmenu_<k>.png), then the options of its AutoScroll opened by the button
    at the right end of the item (shots/options.png); cancelled, so nothing is saved."""
    if "options" in app.taken:
        return
    scenes.main_menu(app, "gmenu", "Widgets", "GridViewer", tall=True)
    _, (x, y, w, h, _) = item_row("gmenu_0", OPTIONS_ITEM)
    app.mouse("MainWindow", *scenes.MENU_BUTTON)
    time.sleep(1.2)
    for text in ("Widgets", "GridViewer"):
        app.op("modal_click", text=text)
        time.sleep(1.2)
    top = (app.op("modal_state") or {}).get("title")
    if top != "GridViewer":
        app.close_menus()
        raise RuntimeError(f"options: the menu on top is {top!r}, not 'GridViewer'")
    app.mouse(scenes.MENU, x + w // 2, y + h // 2)
    time.sleep(1.5)
    top = (app.op("modal_state") or {}).get("title")
    if top != OPTIONS_TITLE:
        app.close_menus()
        raise RuntimeError(f"options: {top!r} opened instead of {OPTIONS_TITLE!r}")
    app.shot("options", OPTIONS_DIALOG)
    app.op("modal_click", text="Cancel")
    time.sleep(0.5)
    app.close_menus()


def compose() -> None:
    window = popup_over(load("m_button").crop((0, 0, CORNER[0] * 2, CORNER[1] * 2)), menu("menu_root"), *(v * 2 for v in MENU_AT))

    def draw(note, box):
        ring = (3, 34, 31, 27)
        box(*ring)
        note(None, -50, ring[1] + ring[3] / 2 - 15.5, ring)

    annotate(window, "menu", 400, draw)
    a, b = menu("wmenu_1"), menu("wmenu_0")
    b = b.crop((0, 0, b.width, MANAGER_GROUP))
    pb = (G * 2 + a.width + 12, G * 2 + WIDGETS_DROP)

    size = ((a.width + b.width) // 2 + 6 + 2 * G, (WIDGETS_DROP + b.height) // 2 + 8 + 2 * G)

    def ring(p):
        item = (pb[0] / 2 + 26, pb[1] / 2 + 21, 100, 22)
        pen.loop(p, *item, 230)
        pen.note(p, None, size[0] - G / 2, item[1] + item[3] / 2 - 15.5, item, 231)

    menus_with_ring("menu_choose", [(a, (G * 2, G * 2)), (b, pb)], size, ring, 230)
    options()


def options() -> None:
    """The rows of Widgets > GridViewer from AutoScroll down, in the menu's column, beside the options it opens: its button (1),
    Execute (2), Save (3). The menu is too tall for one column, so AutoScroll heads the second; the band keeps the menu's top."""
    data = record("gmenu_0")
    row, button = item_row("gmenu_0", OPTIONS_ITEM)
    column = sorted((b for b in data["commandMenuRow"] if b[0] == row[0]), key=lambda b: b[1])
    last = column[column.index(row) + ROWS_BELOW]
    left, top = row[0], RIM if row is column[0] else row[1]
    right, bottom = data["StickyMenu"][0][2] - RIM_RIGHT, last[1] + last[3] + RIM
    band = load("gmenu_0").crop((left * 2, top * 2, right * 2, bottom * 2))
    dialog = load("options")
    pushed = {b[4]: b for b in record("options")["QPushButton"]}
    mw, mh, dw, dh = band.width // 2, band.height // 2, dialog.width // 2, dialog.height // 2
    menu_at, dialog_at = (G, G), (G + mw + G, G)
    w, h = dialog_at[0] + dw + G, G + max(mh, dh) + G

    def ring(x, y, bw, bh, side=RING):
        return (x - side, y - RING, bw + 2 * side, bh + 2 * RING)

    def draw(p):
        one = ring(menu_at[0] + button[0] - left, menu_at[1] + button[1] - top, button[2], button[3])
        pen.loop(p, *one, 410)
        pen.note(p, 1, one[0] - ONE_ASIDE, menu_at[1] - ONE_ABOVE, one, 420)
        for n, text in ((2, "Execute"), (3, "Save")):
            x, y, bw, bh, _ = pushed[text]
            box = ring(dialog_at[0] + x, dialog_at[1] + y, bw, bh, side=-2)
            pen.loop(p, *box, 430 + n * 10)
            pen.note(p, n, box[0] - NUMBER_ASIDE, dialog_at[1] + dh + NUMBER_ABOVE - 10, box, 440 + n * 10)

    scene("menu_options", w, h, [(band, *menu_at), (dialog, *dialog_at)], draw, 400)
