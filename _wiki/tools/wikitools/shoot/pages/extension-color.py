"""The color extension: a photo beside the colors collected from it, the film of a color clicked in the MetaViewer, the film
of a color chosen for the Search's Color row and its Tolerance lowered, and the options of that row's gear."""

import math
import time

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, Layers, Script, around, load, mouse_film, record, scene
from wikitools.shoot.pages.search import search_tools
from wikitools.shoot.photos import photo

SHOTS = ["ext_color_collector", "ext_color_swatch", "ext_color_filter", "ext_color_options"]
H, V = scenes.H, scenes.V
FILM = (678, 430)  # CSS px of a film: the text column less its mat
PICK_FILM = (678, 500)  # of the film that opens the picker: it stands whole below the Search
PICKER_AT = (420, 62)  # CSS px of the window: over the files, clear of the row whose color it chooses
FPS, FIRST, MOVE, RING, POPUP_REST, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.4, 0.6, 1.0, 2.0  # s
SEARCH = 60  # CSS px of the Search: room for two rows
META_LAYOUT = split(H, (150, 410, 260), "Folder Tree", split(V, (SEARCH, 366), "Search", "GridViewer"), split(V, (180, 246), "FileViewer", "MetaViewer"))
FILTER_LAYOUT = split(H, (170, 508), "Folder Tree", split(V, (SEARCH, 436), "Search", "GridViewer"))
ROW_HEIGHT = 80
FLOWER, LIZARD = 1846, 1671  # sunflowers below a blue sky; a lizard below a blue sky, whose first color is that blue
SWATCH, COLOR_ROW, SPIN = "_ColorButton", "colorSearchRow", "QDoubleSpinBox"
CARD, FOLDED = "collapsibleCard", 40  # a section of the MetaViewer, folded when it is lower than this (CSS px)
SWATCH_ORDER = "size"
PICKER, PICKER_TITLE, WHEEL = "ColorPickerDialog", "Pick search color", "HueRingSVSquare"
YELLOW = (52 / 360, 0.86, 0.95)  # the hue, saturation and value chosen in the picker
RING_SHARE, RING_LEAST = 0.18, 12  # the ring of the wheel: its share of the radius, its least width (color_picker.py)
GEAR_POPUP = "_ColorSettingsPopup"
TOLERANCE, NUMBER = "10", 70  # typed over the number, which stands this many CSS px from the left of its box
PANEL_TOP = 6  # CSS px from the top of the window to its panels, and between two of them
GAP = 14  # CSS px between the Search's row and the options of its gear


def capture(app: App) -> None:
    swatches(app)
    picking(app)


def every_photo(app: App, layout: dict, n: int, show_viewer: bool) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(layout, "justified", ROW_HEIGHT)
    app.clear_query()
    app.open(photo(n), show_viewer=show_viewer, wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    if show_viewer:
        app.open(photo(n), select_folder=False, wait=2.5)
    app.idle()


def bounds(boxes: list) -> tuple:
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top


def meta_part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in ("SearchContainer", "GridView", "MetaViewerWidget")])


def filter_part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in ("SearchContainer", "LazyFolderTreeView", "GridView")])


def color_card(g: dict) -> list:
    """The section of the MetaViewer that holds the colors."""
    x, y = g[SWATCH][0][:2]
    return next(b for b in g[CARD] if b[0] <= x < b[0] + b[2] and b[1] <= y < b[1] + b[3])


def fold(app: App, folded: list[int]) -> None:
    """Folds every open section of the MetaViewer above the colors, the top one first as the lower ones stand out of the
    window until then, and notes which they were."""
    while True:
        g = app.geo()
        cards = sorted(g[CARD], key=lambda b: b[1])
        k = next(k for k, b in enumerate(cards) if b[3] >= FOLDED)
        if cards[k][1] >= color_card(g)[1]:
            return
        if k in folded:
            raise RuntimeError(f"the section {k} of the MetaViewer did not fold")
        toggle(app, cards[k])
        folded.append(k)


def toggle(app: App, card: list) -> None:
    app.mouse("MainWindow", card[0] + 80, card[1] + 8)
    time.sleep(1)


def swatches(app: App) -> None:
    """The MetaViewer showing the colors of FLOWER (shots/color_flower.png), then those of LIZARD before (swatch_0) and after
    (swatch_1) a click on the first of them."""
    if "swatch_1" in app.taken:
        return
    every_photo(app, META_LAYOUT, FLOWER, True)
    app.go(f"qry.sort_{SWATCH_ORDER}")  # not the order of the other film: they would open on the same photos
    scenes.fit(app, meta_part, FILM)
    folded = []
    try:
        fold(app, folded)
        app.shot("color_flower")
        app.open(photo(LIZARD), select_folder=False, wait=2.5)
        app.top()
        app.shot("swatch_0")
        app.mouse("MainWindow", *scenes.middle(record("swatch_0")[SWATCH][0]))
        searched(app)
        app.shot("swatch_1")
    finally:
        for k in reversed(folded):
            toggle(app, sorted(app.geo()[CARD], key=lambda b: b[1])[k])
        app.clear_query()


def searched(app: App) -> None:
    time.sleep(3)
    app.idle()
    app.top()


def picking(app: App) -> None:
    """The menu of the + (shots/pick_0.png), the gray row its Color adds (pick_1), the gear's options (pick_gear), the picker
    its square opens with a light yellow chosen in two clicks (pick_p0..2, the picker in picker_0..2), the files after OK
    (pick_2), the number of the Tolerance selected (pick_3), TOLERANCE typed over it (pick_typed) and entered (pick_4). The
    digits are not shot one by one: 1% alone finds no file, and the film would flash empty."""
    if "pick_4" in app.taken:
        return
    every_photo(app, FILTER_LAYOUT, LIZARD, False)
    scenes.fit(app, filter_part, PICK_FILM)
    app.top()
    try:
        choose_color(app, None)  # once unseen: Recent colors then holds the yellow in every shoot, the first one too
        app.clear_query()
        app.go("qry.search", force=True)
        searched(app)
        choose_color(app, "pick")
        spin = record("pick_2")[SPIN][0]
        app.mouse("MainWindow", spin[0] + NUMBER, spin[1] + spin[3] // 2, kind="double")
        time.sleep(1)
        app.key("Ctrl+A", target=SPIN)
        time.sleep(0.5)
        app.shot("pick_3")
        app.op("type_text", target=SPIN, text=TOLERANCE)
        app.shot("pick_typed")
        app.key("Return", target=SPIN)
        searched(app)
        chosen = app.op("get_state")["query"]["bars"][-1]["params"]["colors"][0]["tolerance"]
        if round(chosen * 100) != int(TOLERANCE):
            raise RuntimeError(f"the Tolerance is {chosen:.0%}, not {TOLERANCE}%")
        app.shot("pick_4")
    finally:
        app.close_menus()
        app.clear_query()


def choose_color(app: App, name: str | None) -> None:
    """The + and its Color clicked, then the yellow chosen in the picker; shot as `name`'s steps unless it is None."""
    opened = scenes.open_popup(app, f"{name}_menu", scenes.MENU, scenes.middle(search_tools(app.geo())[-2]))
    if name:
        scenes.state(app, f"{name}_0", opened)
    app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(opened[0][0], "Color")))
    searched(app)
    if name:
        app.shot(f"{name}_1")
        options = scenes.open_popup(app, "color_gear", GEAR_POPUP, scenes.middle(gear(app.geo())))
        scenes.state(app, f"{name}_gear", options)
        scenes.shut(app)
    app.mouse("MainWindow", *scenes.middle(square(app.geo())))
    state = scenes.wait_menu(app)
    if not state or state["title"] != PICKER_TITLE:
        raise RuntimeError(f"the color of the row opened {state and state['title']!r}, not {PICKER_TITLE!r}")
    scenes.place(app, PICKER_TITLE, *PICKER_AT)
    time.sleep(1)
    for k in range(3):
        if k:  # the square first: the color then changes at each click
            app.mouse(WHEEL, *wheel_spots(app.op("widget_tree", root=WHEEL, depth=1)[0]["geometry"][2:])[k - 1])
            time.sleep(1)
        if name:
            scenes.state(app, f"{name}_p{k}", scenes.dialog(app, f"picker_{k}", PICKER))
    app.op("modal_click", text="OK")
    searched(app)
    if name:
        app.shot(f"{name}_2")


def wheel_spots(size: list) -> tuple[tuple[int, int], tuple[int, int]]:
    """Where YELLOW lies on the picker's square and on its ring, in CSS px of the wheel."""
    hue, saturation, value = YELLOW
    cx, cy, outer = size[0] / 2, size[1] / 2, min(size) / 2 - 2
    thick = max(RING_LEAST, outer * RING_SHARE)
    side = (outer - thick) * math.sqrt(2) - 4
    angle, middle = (1 - hue) * 2 * math.pi, outer - thick / 2
    return (round(cx - side / 2 + saturation * side), round(cy - side / 2 + (1 - value) * side)), (round(cx + middle * math.cos(angle)), round(cy - middle * math.sin(angle)))


def row_buttons(g: dict) -> list[list]:
    """The buttons of the row that holds the colors, left to right: its gear, the color's square, its x, the row's tools."""
    y = g[COLOR_ROW][0][1] + g[COLOR_ROW][0][3] / 2
    x0, _, width, _ = g["SearchContainer"][0][:4]
    return sorted((b for b in g["QToolButton"] if b[1] <= y < b[1] + b[3] and x0 <= b[0] < x0 + width), key=lambda b: b[0])


def square(g: dict) -> list:
    left = g[COLOR_ROW][0][0]
    return next(b for b in row_buttons(g) if b[0] >= left)


def gear(g: dict) -> list:
    left = g[COLOR_ROW][0][0]
    return [b for b in row_buttons(g) if b[0] < left][-1]


def compose() -> None:
    collector_still()
    swatch_film()
    filter_film()
    options_still()


def collector_still() -> None:
    """The photo in the FileViewer above the colors the MetaViewer shows of it."""
    data, im = record("color_flower"), load("color_flower")
    x, y, w, h, _ = color_card(data)
    colors, _ = around(im, (x, y, w, h))
    viewer, _ = around(im, (x, PANEL_TOP, w, data["MetaViewerWidget"][0][1] - 2 * PANEL_TOP))
    vh, gap = viewer.height // 2, 16
    scene("ext_color_collector", w + 2 * G, vh + gap + h + 2 * G, [(viewer, G, G), (colors, G, G + vh + gap)])


def rest_of(film: Layers) -> tuple[int, int]:
    return film.spot(film.box[0] + film.box[2] * 0.45, film.box[1] + film.box[3] * 0.7)


def swatch_film() -> None:
    """The first color of the photo clicked: the files that use it; then the row's x clicked, and every file is back."""
    film = Layers("swatch_0", meta_part(record("swatch_0")), FILM)
    before, after = (film.add(f"swatch_{k}", popups=False) for k in range(2))
    s = Script(rest_of(film), MOVE, RING)
    s.hold(before, FIRST)
    s.click(before, film.middle(record("swatch_0")[SWATCH][0]))
    s.hold(after, LAST + STEP)
    s.click(after, film.middle(search_tools(record("swatch_1"))[-1]))
    s.hold(before, STEP)
    s.go(before, rest_of(film))
    mouse_film("ext_color_swatch", film.frames, s.plan, FPS)


def filter_film() -> None:
    """The + and its Color clicked, the row's square opens the picker, where the yellow is chosen: the files that use it. The
    Tolerance lowered to TOLERANCE: the nearer ones only. The row's x, and every file is back."""
    film = Layers("pick_0", filter_part(record("pick_0")), PICK_FILM)
    s = Script(rest_of(film), MOVE, RING)
    every, listed = film.add("pick_0", popups=False), film.add("pick_0", "menu")
    gray, yellow, chosen, near = (film.add(f"pick_{k}", popups=False) for k in (1, 2, 3, 4))
    typed = film.add("pick_typed", popups=False)
    pickers = [film.add(f"pick_p{k}") for k in range(3)]
    s.hold(every, FIRST)
    s.click(every, film.middle(search_tools(record("pick_0"))[-2]))
    s.hold(listed, POPUP_REST)
    s.click(listed, film.inside("pick_0", scenes.menu_item("pick_menu_0", "Color")))
    s.hold(gray, STEP)
    s.click(gray, film.middle(square(record("pick_1"))))
    s.hold(pickers[0], OPENED)
    wheel = record("picker_0")[WHEEL][0]
    for k, (x, y) in enumerate(wheel_spots(wheel[2:4])):
        s.click(pickers[k], film.inside("pick_p0", [wheel[0] + x, wheel[1] + y, 0, 0]))
        s.hold(pickers[k + 1], OPENED)
    s.click(pickers[2], film.inside("pick_p2", next(b for b in record("picker_2")["QPushButton"] if b[4] == "OK")))
    s.hold(yellow, LAST)
    spin = record("pick_2")[SPIN][0]
    s.click(yellow, film.spot(spin[0] + NUMBER, spin[1] + spin[3] / 2), times=2)
    s.hold(chosen, OPENED)
    s.hold(typed, OPENED)
    s.hold(near, LAST)
    s.click(near, film.middle(search_tools(record("pick_4"))[-1]))
    s.hold(every, STEP)
    s.go(every, rest_of(film))
    mouse_film("ext_color_filter", film.frames, s.plan, FPS)


def options_still() -> None:
    """The Color row of the Search with its gear (1), above the options the gear opens: 2 Match, 3 Palette count, 4 Add color..."""
    shot, popup = record("pick_gear"), record("color_gear_0")
    head, (left, _, width, _) = gear(shot), shot["SearchContainer"][0][:4]
    row, (ox, oy) = around(load("pick_gear"), (left, head[1] - 4, width, head[3] + 8))
    options, at = load("color_gear_0"), G + head[0] - ox
    w, top = row.width // 2, G + row.height // 2 + GAP
    radios = bounds([b[:4] for b in popup["QRadioButton"]])
    spin = popup["QSpinBox"][0][:4]
    add = next(b for b in popup["QPushButton"] if b[4] == "Add color...")[:4]

    def draw(p):
        b = (G + head[0] - ox, G + head[1] - oy, head[2], head[3])
        pen.loop(p, *b, 700)
        pen.note(p, 1, b[0] - 20, b[1] - 34, b, 701, side="top")
        for n, part in enumerate((radios, spin, add), 2):
            b = (at + part[0], top + part[1], part[2], part[3])
            pen.loop(p, *b, 700 + n * 10)
            pen.note(p, n, at + options.width / 2 + 40, b[1] + b[3] / 2 - 10, b, 701 + n * 10, side="right")

    scene("ext_color_options", w + 2 * G, round(top + options.height / 2 + G), [(row, G, G), (options, at, top)], draw, 700)
