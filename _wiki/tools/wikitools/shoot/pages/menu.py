"""Using the menu: the menu opened by its button; Widgets opened in it and Plugin Manager chosen; the options of an item
opened by the button at the right end of its item, changed and executed: the files behind it sorted again."""

import math
import time

import numpy as np

from wafer.core.logs import AppLogger
from wikitools.shoot import scenes
from wikitools.shoot.app import ORDER, App
from wikitools.shoot.compose import Layers, Script, annotate, changed_pixels, load, menu, mouse_film, popup_over, record
from wikitools.shoot.photos import photo

SHOTS = ["menu", "menu_choose", "menu_options"]
CORNER = (520, 280)  # the top left of the window the picture shows, CSS px
MENU_AT = (28, 56)  # where the menu stands in the window, CSS px
OPTIONS_PATH, OPTIONS_ITEM = ("Query",), "Cycle Sort By"  # the item whose options the film opens, in a menu short and narrow
# enough for the film to fit the text column (Widgets > GridViewer runs over the window's height)
OPTIONS_TITLE = f"{OPTIONS_ITEM} Options"
OPTIONS_DIALOG = "CommandOptionsDialog"
CLICK_TRIES = 3
OPTION = "reverse"  # the option of OPTIONS_ITEM the film turns on
SORT_FROM = "modified"  # the sort the film starts from: OPTION steps back to name. From name it would step back to path,
# which sorts the files of one folder as name does, and nothing would seem to happen
SORTED_AGAIN = 0.05  # the least part of the window that changes when the files are sorted again
INDICATOR = 8  # CSS px from the left of a check box to the middle of its square
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu or window just opened, a step's result, the result
FILM_MARGIN = 24  # CSS px of the window kept right of and below the menus a film shows


def capture(app: App) -> None:
    if "menu_root" not in app.taken:
        standard(app)
        app.shot("m_button")
        app.mouse("MainWindow", *scenes.MENU_BUTTON)
        if not scenes.wait_menu(app):
            raise RuntimeError("the menu button opened no menu")
        app.shot("menu_root", scenes.MENU)
        app.close_menus()
    choosing(app)
    options_steps(app)


def standard(app: App) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, dormant=False)
    app.clear_query()
    app.open(photo(18))
    app.idle()


def submenu(app: App, name: str, text: str) -> list[list]:
    """The item `text` of the menu on top opened: its submenu as a layer (scenes.popups)."""
    before = app.open_windows()
    app.op("modal_click", text=text)
    time.sleep(1.2)
    top = (app.op("modal_state") or {}).get("title")
    opened = []
    for _ in range(2) if top == text else ():
        try:
            opened = scenes.popups(app, name, scenes.MENU, before)
            break
        except OSError as e:  # a window that shuts while the windows are printed (seen once; cause unknown)
            AppLogger.warning(f"[wiki] {name}: {e}; printing the menus again")
            time.sleep(0.5)
    if len(opened) != 1:
        app.close_menus()
        raise RuntimeError(f"{name}: {text} opened {len(opened)} menus; the menu on top is {top!r}")
    return opened


def choosing(app: App) -> None:
    """The window (shots/mc_0.png), the menu its button opens (mc_1), Widgets opened in it (mc_2), and the Plugin Manager its
    item opens (mc_pm), shut again."""
    if "mc_pm" in app.taken:
        return
    standard(app)
    scenes.shut_window(app, "Plugin Manager", "setting.plugin_manager")
    scenes.state(app, "mc_0")
    root = scenes.open_popup(app, "mc_root", scenes.MENU, scenes.MENU_BUTTON)
    scenes.state(app, "mc_1", root)
    widgets = submenu(app, "mc_w", "Widgets")
    scenes.state(app, "mc_2", root, widgets)
    row = scenes.middle(scenes.menu_item(widgets[0][0], "Plugin Manager"))  # a row of the menu, not an action
    try:
        for _ in range(CLICK_TRIES):  # now and then a click on the row opens nothing (cause unknown)
            app.mouse(scenes.MENU, *row)
            time.sleep(3)
            app.idle()
            if app.titled("Plugin Manager"):
                break
            AppLogger.warning("[wiki] mc_pm: the click on Plugin Manager opened nothing; clicking again")
        else:
            app.close_menus()
            raise RuntimeError(f"mc_pm: {CLICK_TRIES} clicks on Plugin Manager opened nothing")
        app.size_window("Plugin Manager", *scenes.PLUGIN_MANAGER)
        app.shot("mc_pm", "FloatingWindow", depth=scenes.PLUGIN_DEPTH)
    finally:
        scenes.shut_window(app, "Plugin Manager", "setting.plugin_manager")


def options_steps(app: App) -> None:
    """The files sorted by SORT_FROM: the window (shots/mo_0.png), the menu (mo_1) and each menu of OPTIONS_PATH opened
    (mo_2...), the options of OPTIONS_ITEM opened by the button at the right end of its item, OPTION turned on, and Execute
    clicked: the files sorted again behind the options, the last three shots. Cancelled, so nothing is saved, and the files
    sorted by ORDER again."""
    shown_at = len(OPTIONS_PATH) + 1  # the step that shows OPTIONS_ITEM
    if f"mo_{shown_at + 3}" in app.taken:
        return
    standard(app)
    sort_by(app, SORT_FROM)
    scenes.state(app, "mo_0")
    menus = scenes.open_popup(app, "mo_root", scenes.MENU, scenes.MENU_BUTTON)
    scenes.state(app, "mo_1", menus)
    for k, text in enumerate(OPTIONS_PATH):
        menus = [*menus, *submenu(app, f"mo_m{k}", text)]
        scenes.state(app, f"mo_{k + 2}", menus)
    before = app.open_windows()
    _, button = item_row(menus[-1][0], OPTIONS_ITEM)
    app.mouse(scenes.MENU, *scenes.middle(button))
    time.sleep(1.5)
    top = (app.op("modal_state") or {}).get("title")
    if top != OPTIONS_TITLE:
        app.close_menus()
        raise RuntimeError(f"options: {top!r} opened instead of {OPTIONS_TITLE!r}")
    shown = menus if not before - app.open_windows() else []  # the menus, if they stay open under the options
    scenes.state(app, f"mo_{shown_at + 1}", shown, scenes.dialog(app, "mo_dlg", OPTIONS_DIALOG))
    box = option_box("mo_dlg")
    app.mouse(OPTIONS_DIALOG, box[0] + INDICATOR, box[1] + box[3] // 2)  # the box has no label of its own to name it by
    time.sleep(0.8)
    scenes.state(app, f"mo_{shown_at + 2}", shown, scenes.dialog(app, "mo_on", OPTIONS_DIALOG))
    app.op("modal_click", text="Execute")
    time.sleep(3)
    app.idle()
    scenes.state(app, f"mo_{shown_at + 3}", shown, scenes.dialog(app, "mo_run", OPTIONS_DIALOG))
    app.op("modal_click", text="Cancel")
    time.sleep(0.5)
    app.close_menus()
    sort_by(app, ORDER)
    before, after = (np.asarray(load(f"mo_{k}").convert("RGB"), dtype=np.int16) for k in (shown_at + 2, shown_at + 3))
    if changed_pixels(before, after) < SORTED_AGAIN * before.shape[0] * before.shape[1]:
        raise RuntimeError(f"options: Execute did not sort the files again behind {OPTIONS_TITLE!r}")


def sort_by(app: App, key: str) -> None:
    app.go(f"qry.sort_{key}")
    app.go("qry.search", force=True)
    time.sleep(2.5)
    app.idle()


def menu_shot(level: int) -> str:
    """The shot of the menu at this level of the options' path: 0 the menu itself."""
    return "mo_root_0" if level == 0 else f"mo_m{level - 1}_0"


def item_row(shot: str, text: str) -> tuple[list, list]:
    """The row of the menu item `text` in a menu shot, and the options button at its right end (CSS px boxes)."""
    data = record(shot)
    label = next(b for b in data["QLabel"] if b[4] == text)
    x, y = label[0] + label[2] / 2, label[1] + label[3] / 2
    row = next(b for b in data["commandMenuRow"] if b[0] <= x < b[0] + b[2] and b[1] <= y < b[1] + b[3])
    button = next(b for b in data["QToolButton"] if row[0] <= b[0] < row[0] + row[2] and b[1] <= y < b[1] + b[3])
    return row, button


def compose() -> None:
    window = popup_over(load("m_button").crop((0, 0, CORNER[0] * 2, CORNER[1] * 2)), menu("menu_root"), *(v * 2 for v in MENU_AT))

    def draw(note, box):
        ring = (3, 34, 31, 27)
        box(*ring)
        note(None, -50, ring[1] + ring[3] / 2 - 15.5, ring)

    annotate(window, "menu", 400, draw)
    choose_film()
    options_film()


def film_box(*shots: str) -> tuple[float, float, float, float]:
    """The part of the window from its top left to FILM_MARGIN right of and below the windows the shots recorded (CSS px)."""
    layers = [(record(shot), rect) for shot in shots for _, rect, _ in record(shot)["layers"]]
    right = max((rect[2] - data["client"][0]) / data.get("scale", 2) for data, rect in layers)
    bottom = max((rect[3] - data["client"][1]) / data.get("scale", 2) for data, rect in layers)
    return 0, 0, math.ceil(right + FILM_MARGIN), math.ceil(bottom + FILM_MARGIN)


def choose_film() -> None:
    """The menu button clicked, Widgets pointed at and Plugin Manager clicked in it: the Plugin Manager opens."""
    box = film_box("mc_2")
    film = Layers("mc_0", box, (round(box[2]), round(box[3])))
    s = Script(film.spot(box[2] * 0.6, box[3] * 0.4), MOVE, RING)
    window, menu_open, widgets = film.add("mc_0"), film.add("mc_1"), film.add("mc_2")
    s.hold(window, FIRST)
    s.click(window, film.spot(*scenes.MENU_BUTTON))
    s.hold(menu_open, OPENED)
    s.go(menu_open, film.inside("mc_1", scenes.menu_item("mc_root_0", "Widgets")))
    s.hold(widgets, OPENED)
    s.click(widgets, film.inside("mc_2", scenes.menu_item("mc_w_0", "Plugin Manager"), k=1))
    after = film.add("mc_0", "pm", popups=False, window="mc_pm")
    s.hold(after, LAST)
    mouse_film("menu_choose", film.frames, s.plan, FPS)


def option_box(shot: str) -> list:
    """The check box of OPTION in a shot of the options."""
    data = record(shot)
    label = next(b for b in data["QLabel"] if b[4].lower() == OPTION)
    y = label[1] + label[3] / 2
    return next(b for b in data["QCheckBox"] if b[1] <= y < b[1] + b[3])


def options_film() -> None:
    """The menus of OPTIONS_PATH opened, the button at the right end of OPTIONS_ITEM clicked: its options open; OPTION turned
    on and Execute clicked: the files behind are sorted again (the options stay open)."""
    shown_at = len(OPTIONS_PATH) + 1
    box = film_box(f"mo_{shown_at}", f"mo_{shown_at + 2}")
    film = Layers("mo_0", box, (round(box[2]), round(box[3])))
    s = Script(film.spot(box[2] * 0.6, box[3] * 0.4), MOVE, RING)
    steps = [film.add(f"mo_{k}") for k in range(shown_at + 4)]
    s.hold(steps[0], FIRST)
    s.click(steps[0], film.spot(*scenes.MENU_BUTTON))
    s.hold(steps[1], OPENED)
    for k, text in enumerate(OPTIONS_PATH):
        s.go(steps[k + 1], film.inside(f"mo_{k + 1}", scenes.menu_item(menu_shot(k), text), k=k))
        s.hold(steps[k + 2], OPENED)
    _, button = item_row(menu_shot(len(OPTIONS_PATH)), OPTIONS_ITEM)
    s.click(steps[shown_at], film.inside(f"mo_{shown_at}", button, k=len(OPTIONS_PATH)))
    opened, on = f"mo_{shown_at + 1}", f"mo_{shown_at + 2}"
    dialog = len(record(opened)["layers"]) - 1
    s.hold(steps[shown_at + 1], OPENED)
    s.click(steps[shown_at + 1], film.inside(opened, option_box("mo_dlg"), k=dialog, dx=INDICATOR))
    s.hold(steps[shown_at + 2], STEP)
    execute = next(b for b in record("mo_on")["QPushButton"] if b[4] == "Execute")
    s.click(steps[shown_at + 2], film.inside(on, execute, k=dialog))
    s.hold(steps[shown_at + 3], LAST)
    mouse_film("menu_options", film.frames, s.plan, FPS)
