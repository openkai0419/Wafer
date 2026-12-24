"""Searching and filtering: folders chosen in the Folder Tree, a word typed into the Search narrowing the GridViewer, the list
of the keys to search in, three filters put together and the menu of a filter's row, the menu of the sort button, the saved
searches of the Toolbar's Filter."""

import time
from pathlib import Path

from wikitools.shoot import scenes
from wikitools.shoot.app import CALL_TIMEOUT, App, split
from wikitools.shoot.compose import G, KEY_INK, THEMES, annotate, around, click_ring, cursor, key_cap, load, mat, menu, popup_over, poster, record, video
from wikitools.shoot.photos import photo
from wafer.core.store.workspace import QueryPreset

SHOTS = ["search_folder", "search_text", "search_keys", "search_combine", "search_row_menu", "search_sort", "search_preset", "search_gear"]
H, V = scenes.H, scenes.V
WORD = "Flowers"  # the folder 2025 Flowers; a capital F stands nowhere else in the photos' paths
TYPED = [WORD[:n] for n in range(len(WORD) + 1)]
FILM = (678, 430)  # CSS px of the Search, the Folder Tree and the GridViewer in the film: the text column less its mat
FILM_LAYOUT = split(V, (24, 500), "Search", split(H, (170, 508), "Folder Tree", "GridViewer"))
FILM_PANELS = ("SearchContainer", "LazyFolderTreeView", "GridView")
FPS, FIRST, PER_KEY, LAST = 30, 1.4, 0.16, 2.2  # s the empty field shows, each letter, the result
FOLDER_X = 60  # CSS px into the Folder Tree where its rows are clicked, on the folders' names
FOLDER_STEPS = (("", "", ()), ("2025 Flowers", "", ("2025 Flowers",)), ("2024 Coast", "Ctrl", ("2025 Flowers", "2024 Coast")))  # (folder clicked, modifiers, folders chosen after)
FOLDER_ROWS = {"2024 Coast": 51, "2025 Flowers": 111}  # CSS y in the Folder Tree: the photo folder at 11, open, a row every 20 below
MOVE, RING, REST, KEY_LIT = 0.6, 0.18, 1.4, 0.24  # s the mouse moves to a folder, the ring of its click spreads, the result shows, Ctrl is lit round its click
ROWS = split(H, (201, 454, 303), split(V, (54, 556), "Toolbar", "Folder Tree"), split(V, (84, 526), "Search", "GridViewer"), split(V, (303, 307), "FileViewer", "MetaViewer"))
COMBINED = [
    {"filter": "text", "params": {"keywords": "2024"}},
    {"filter": "text", "op": "OR", "params": {"keywords": "Animals"}},
    {"filter": "text", "op": "NOT", "params": {"keywords": "Food"}},
]
OFF = [*COMBINED[:2], {**COMBINED[2], "enabled": False}]  # the last filter turned off through the menu of its row
KEY = "name"  # the key the list of keys shows chosen
DEFAULT_KEY = "path"  # the key the Search looks in by default; put back after the shot, as the profile keeps the choice
FLOWERS = 1022  # a photo of 2025 Flowers: the Folder Tree beside the saved searches shows the folder of the first one
SAVED = (("Flowers", [{"filter": "text", "params": {"keywords": "Flowers"}}]), ("2024 Coast", [{"filter": "text", "params": {"keywords": "Coast"}}]))
KEY_POPUP, SECTION_POPUP, GEAR_POPUP = "_KeySelectorPopup", "_SectionPopup", "_TextFilterPopup"
ROW_SLACK = 6  # CSS px: buttons whose middles lie this close stand in one row
PRESET_DEPTH = 16  # the rows of the saved searches sit deep in the Toolbar's popup


def capture(app: App) -> None:
    folders(app)
    typing(app)
    combined(app)
    keys(app)
    sort_menu(app)
    gear_options(app)
    presets(app)


def bounds(boxes: list) -> tuple:
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top


def film_part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in FILM_PANELS])


def film_window(app: App) -> None:
    """The Search above the Folder Tree and the GridViewer, as large as a film, every folder chosen."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(FILM_LAYOUT, "justified", 80)
    app.clear_query()
    app.open(photo(26), show_viewer=False, wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    scenes.fit(app, film_part, FILM)


def folders(app: App) -> None:
    """Every folder chosen, then a click on one folder of the Folder Tree, then a Ctrl + click on another:
    shots/folder_<k>.png, each recording where the clicks so far fell (CSS px of the window)."""
    if f"folder_{len(FOLDER_STEPS) - 1}" in app.taken:
        return
    film_window(app)
    clicks = []
    for k, (folder, modifiers, chosen) in enumerate(FOLDER_STEPS):
        if folder:
            clicked = app.mouse("Folder Tree", FOLDER_X, FOLDER_ROWS[folder], modifiers=modifiers)
            time.sleep(2.5)
            app.idle()
            paths = app.session.call("get_property", {"name": "LazyFolderTreeView", "prop": "get_selected_paths"}, None, CALL_TIMEOUT)
            if sorted(Path(path).name for path in paths) != sorted(chosen):
                raise RuntimeError(f"folders: the Folder Tree chose {sorted(Path(path).name for path in paths)}, not {sorted(chosen)}")
            clicks.append([*clicked["window_position"], bool(modifiers)])
        app.top()
        app.shot(f"folder_{k}", clicks=clicks)


def typing(app: App) -> None:
    """The Search above the Folder Tree and the GridViewer, every folder chosen, WORD typed one letter more in each shot:
    shots/type_<k>.png."""
    if f"type_{len(TYPED) - 1}" in app.taken:
        return
    film_window(app)
    for k, text in enumerate(TYPED):
        app.query([{"filter": "text", "params": {"keywords": text}}])
        app.top()
        app.shot(f"type_{k}")
    app.clear_query()


def search_tools(g: dict) -> list[list]:
    """The tool buttons of the Search's last row, left to right: gear, sort, add, remove."""
    x, y, w, h = g["SearchContainer"][0][:4]
    inside = [b for b in g.get("QToolButton", []) if x <= b[0] and b[0] + b[2] <= x + w and y <= b[1] and b[1] + b[3] <= y + h]
    low = max(b[1] + b[3] / 2 for b in inside)
    return sorted((b for b in inside if abs(b[1] + b[3] / 2 - low) < ROW_SLACK), key=lambda b: b[0])


def combined(app: App) -> None:
    """Three filters put together under the Search: shots/combined.png. Then the last one turned off and the menu of its row
    opened by a right click on its remove button: shots/row_win.png and shots/row_pop_0.png."""
    if "combined" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(ROWS, "justified", 90)
    app.clear_query()
    app.open(photo(36), show_viewer=False, wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    app.query(COMBINED)
    app.shot("combined")
    app.query(OFF)
    x, y, w, h = search_tools(app.geo())[-1][:4]
    popup_shot(app, "row", scenes.MENU, click=(x + w // 2, y + h // 2), button="right")
    app.clear_query()


def popup_shot(app: App, name: str, window: str, click: tuple[float, float] | None = None, command: str | None = None, depth: int = 12, button: str = "left") -> None:
    """The window (shots/<name>_win.png, with the screen's client origin and the popup's rect) and the popup that a click of
    `button` at `click` or the command opened (shots/<name>_pop_0.png); then the popup is shut."""
    before = app.open_windows()
    if command:
        app.go(command)
    else:
        app.mouse("MainWindow", *click, button=button)
    time.sleep(1.5)
    pops = app.print_popups(f"{name}_pop", window, before)
    if len(pops) != 1:
        app.close_menus()
        raise RuntimeError(f"{name}: {len(pops)} {window} opened instead of 1")
    app.shot(f"{name}_win", client=app.client_origin(), pop=pops, depth=depth)
    app.key("Escape")
    time.sleep(0.5)
    app.close_menus()


def standard(app: App, n: int, bars: list[dict]) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, "justified", 100)
    app.clear_query()
    app.open(photo(n), wait=2.5)
    app.query(bars)


def keys(app: App) -> None:
    """The list of keys opened by the Search's Filter, KEY chosen: shots/keys_win.png and shots/keys_pop_0.png."""
    if "keys_win" in app.taken:
        return
    standard(app, 66, [{"filter": "text", "params": {"keys": [KEY], "keywords": ""}}])
    x, y, w, h = app.geo()["CheckableCombo"][0][:4]
    popup_shot(app, "keys", KEY_POPUP, click=(x + w // 2, y + h // 2))
    app.query([{"filter": "text", "params": {"keys": [DEFAULT_KEY], "keywords": ""}}], search=False)
    app.clear_query()


def gear_options(app: App) -> None:
    """The options of the Search's gear, beside its Filter: shots/gear_win.png and shots/gear_pop_0.png."""
    if "gear_win" in app.taken:
        return
    standard(app, 7, [{"filter": "text", "params": {}}])
    g = app.geo()
    combo = g["CheckableCombo"][0]
    x, y, w, h = min((b for b in g["QToolButton"] if b[0] >= combo[0] + combo[2] and abs(b[1] - combo[1]) < ROW_SLACK), key=lambda b: b[0])[:4]
    popup_shot(app, "gear", GEAR_POPUP, click=(x + w // 2, y + h // 2))


def sort_menu(app: App) -> None:
    """The menu of the Search's sort button: shots/sort_win.png and shots/sort_pop_0.png."""
    if "sort_win" in app.taken:
        return
    standard(app, 7, [{"filter": "text", "params": {}}])
    x, y, w, h = search_tools(app.geo())[-3][:4]
    popup_shot(app, "sort", scenes.MENU, click=(x + w // 2, y + h // 2))


def presets(app: App) -> None:
    """The saved searches of the Toolbar's Filter, the SAVED ones alone: shots/preset_win.png and shots/preset_pop_0.png.
    The profile's own saved searches are put back afterwards."""
    if "preset_win" in app.taken:
        return
    standard(app, FLOWERS, SAVED[0][1])
    store = app.store()
    kept = store.list_presets(QueryPreset)
    for preset in kept:
        store.delete_preset(QueryPreset, preset.preset_id)
    for k, (name, bars) in enumerate(SAVED):
        store.save_preset(QueryPreset(preset_id=f"wiki-saved-{k}", name=name, bars=bars, sort_by="name", ascending=True))
    try:
        popup_shot(app, "preset", SECTION_POPUP, command="ws.show_filter_popup", depth=PRESET_DEPTH)
    finally:
        for k in range(len(SAVED)):
            store.delete_preset(QueryPreset, f"wiki-saved-{k}")
        for preset in kept:
            store.save_preset(preset)
    app.clear_query()


def compose() -> None:
    folder_film()
    typing_film()
    combine_picture()
    row_picture()
    keys_picture()
    sort_picture()
    preset_picture()
    gear_picture()


def folder_film() -> None:
    """The mouse clicks a folder of the Folder Tree, then Ctrl + clicks another; the GridViewer shows their files. The Ctrl
    key below lights round its click."""
    data = record(f"folder_{len(FOLDER_STEPS) - 1}")
    box = film_part(data)
    shots = [around(load(f"folder_{k}"), box, FILM) for k in range(len(FOLDER_STEPS))]
    ox, oy = shots[0][1]
    clicks = data["clicks"]

    def spot(x, y):  # the window's CSS px to 2x px on the mat
        return int((G + x - ox) * 2), int((G + y - oy) * 2)

    rest = spot(clicks[0][0] + 30, clicks[0][1] + 150)
    plan = [(0, rest, rest, None, False, FIRST)]  # (shot, mouse from, mouse to, click ring, Ctrl lit, seconds)
    here = rest
    for k, (x, y, ctrl) in enumerate(clicks, 1):
        to = spot(x, y)
        plan += [(k - 1, here, to, None, ctrl, MOVE), (k - 1, to, to, "ring", ctrl, RING), (k, to, to, None, False, REST if k < len(clicks) else LAST)]
        here = to
    arrow = cursor()
    keys = {theme: {lit: key_cap("Ctrl", lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}
    for theme in THEMES:
        frames = [mat(im, theme) for im, _ in shots]
        with video(f"search_folder{theme}", frames[0].size, fps=FPS) as write:
            n = 0
            for k, p0, p1, ring, ctrl, seconds in plan:
                m = round(seconds * FPS)
                for j in range(m):
                    t = (j + 1) / m
                    e = t * t * (3 - 2 * t)
                    x, y = p0[0] + (p1[0] - p0[0]) * e, p0[1] + (p1[1] - p0[1]) * e
                    frame = frames[k].copy()
                    if ring:
                        r = click_ring(10 + 22 * t)
                        frame.paste(r, (int(x - 100), int(y - 100)), r)
                    frame.paste(arrow, (int(x), int(y)), arrow)
                    lit = ctrl and (ring or j >= m - round(KEY_LIT * FPS))
                    cap = keys[theme][bool(lit)]
                    frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM[1] + 13) * 2), cap)
                    if n == 0:
                        poster(frame, f"search_folder{theme}")
                    write(frame)
                    n += 1


def typing_film() -> None:
    """WORD typed letter by letter into the Search, the GridViewer narrowing below it; then the whole word stays."""
    box = film_part(record("type_0"))
    frames = [around(load(f"type_{k}"), box, FILM)[0] for k in range(len(TYPED))]
    plan = [(0, FIRST)] + [(k, PER_KEY) for k in range(1, len(TYPED) - 1)] + [(len(TYPED) - 1, LAST)]
    for theme in THEMES:
        matted = [mat(f, theme) for f in frames]
        poster(matted[0], f"search_text{theme}")
        with video(f"search_text{theme}", matted[0].size, fps=FPS) as write:
            for k, seconds in plan:
                for _ in range(round(seconds * FPS)):
                    write(matted[k])


def combine_picture() -> None:
    """The Search with three filters: add (1), the two ways each lower row joins the rows above (2), remove (3)."""
    g = record("combined")
    search = g["SearchContainer"][0][:4]
    im, (ox, oy) = around(load("combined"), search)
    tools = search_tools(g)
    add, remove = tools[-2][:4], tools[-1][:4]
    x, y, w, h = search
    joins = sorted((b[:4] for b in g.get("QComboBox", []) if x <= b[0] < x + w and y <= b[1] < y + h), key=lambda b: b[1])
    if len(joins) != 2:
        raise RuntimeError(f"combined: {len(joins)} join boxes in the Search instead of 2")

    def at(b, pad=2):
        return (b[0] - ox - pad, b[1] - oy - pad, b[2] + 2 * pad, b[3] + 2 * pad)

    def draw(note, box):
        rings = [at(b) for b in joins]
        for r in rings:
            box(*r)
        note(2, -36, (rings[0][1] + rings[1][1] + rings[1][3]) / 2 - 15.5, rings)
        one, three = at(add), at(remove)
        box(*one)
        box(*three)
        bottom = im.height / 2
        note(1, one[0] + one[2] / 2 - 22, bottom + 24, one)
        note(3, three[0] + three[2] + 30, bottom + 20, three)

    annotate(im, "search_combine", 510, draw)


def popup_at(g: dict, ox: float, oy: float) -> tuple[float, float]:
    """Where the popup of a with_popup shot starts in its cut, CSS px."""
    (cx, cy), (px, py, _, _) = g["client"], g["pop"][0]
    return (px - cx) / 2 - ox, (py - cy) / 2 - oy


def row_picture() -> None:
    """The Search with its last filter off, greyed, and the menu of that row's remove button, its Enabled ringed."""
    g = record("row_win")
    im, (ox, oy) = with_popup("row", g["SearchContainer"][0][:4], rim=True)
    px, py = popup_at(g, ox, oy)
    enabled = next(b for b in record("row_pop_0")["QAction"] if b[1] > 10)[:4]

    def draw(note, box):
        ring = (px + enabled[0] + 2, py + enabled[1], enabled[2] - 4, enabled[3])
        box(*ring)
        note(None, im.width / 2 + 30, ring[1] + ring[3] / 2 - 8, ring)

    annotate(im, "search_row_menu", 520, draw)


def with_popup(shot: str, part: tuple, rim: bool) -> tuple:
    """The window of `shot` with its popup laid where it stood, cut to `part` (CSS px of the window) and the popup; the cut,
    and the window's CSS px where it starts."""
    data = record(f"{shot}_win")
    (cx, cy), (px, py, _, _) = data["client"], data["pop"][0]
    inset = 4 if rim else 0
    window = load(f"{shot}_win")
    pop = menu(f"{shot}_pop_0") if rim else load(f"{shot}_pop_0")
    x, y = px - cx + inset, py - cy + inset
    popup_over(window, pop, x, y)
    left, top, w, h = part
    right, bottom = max(left + w, (x + pop.width) / 2), max(top + h, (y + pop.height) / 2)
    return around(window, (left, top, right - left, bottom - top))


def keys_picture() -> None:
    """The Search and the list of keys below its Filter: the Filter (1), the keys searched in (2), the keys to add (3)."""
    g = record("keys_win")
    im, (ox, oy) = with_popup("keys", g["SearchContainer"][0][:4], rim=False)
    _, py = popup_at(g, ox, oy)
    pop = record("keys_pop_0")
    button = g["CheckableCombo"][0][:4]
    chosen, catalog = pop["QGroupBox"][0], pop["KeyCatalogTree"][0]

    def draw(note, box, brace):
        one = (button[0] - ox - 2, button[1] - oy - 2, button[2] + 4, button[3] + 4)
        box(*one)
        note(1, -40, one[1] + one[3] / 2 - 15.5, one)
        brace(2, "left", 0, py + chosen[1], py + chosen[1] + chosen[3])
        brace(3, "left", 0, py + catalog[1], py + catalog[1] + catalog[3])

    annotate(im, "search_keys", 525, draw)


def sort_picture() -> None:
    """The Search and the menu of its sort button: the button (1), the sort keys (2), the order (3)."""
    g = record("sort_win")
    im, (ox, oy) = with_popup("sort", g["SearchContainer"][0][:4], rim=True)
    x, y, w, h = search_tools(g)[-3][:4]

    _, py = popup_at(g, ox, oy)
    rows = sorted(record("sort_pop_0")["commandMenuRow"], key=lambda b: b[1])
    sorts, orders = rows[:-2], rows[-2:]

    def draw(note, box, brace):
        ring = (x - ox - 2, y - oy - 2, w + 4, h + 4)
        box(*ring)
        note(1, ring[0] + ring[2] / 2 - 22, -40, ring)
        right = im.width / 2
        brace(2, "right", right, py + sorts[0][1] - 18, py + sorts[-1][1] + sorts[-1][3])
        brace(3, "right", right, py + orders[0][1] - 17, py + orders[-1][1] + orders[-1][3])

    annotate(im, "search_sort", 530, draw)


def gear_picture() -> None:
    """The Search's gear and the options it opens below it, flush with its right edge: the gear (1), GLOB or LIKE (2), AND or
    OR (3), Split by (4), Trim spaces (5)."""
    g, pop = record("gear_win"), record("gear_pop_0")
    (cx, cy), (px, py, _, pb) = g["client"], g["pop"][0]
    left, top = (px - cx) / 2, (py - cy) / 2
    search = g["SearchContainer"][0][:4]
    window = load("gear_win")
    popup_over(window, load("gear_pop_0"), px - cx, py - cy)
    part = (left, search[1], search[0] + search[2] - left, top + (pb - py) / 2 - search[1])
    im, (ox, oy) = around(window, part)
    combo = g["CheckableCombo"][0]
    gear = min((b for b in g["QToolButton"] if b[0] >= combo[0] + combo[2] and abs(b[1] - combo[1]) < ROW_SLACK), key=lambda b: b[0])
    x0, y0 = left - ox, top - oy
    split = next(b for b in pop["QLabel"] if b[4] == "Split by:")
    edit = pop["QLineEdit"][0]
    radios = pop["QRadioButton"]
    parts = [
        pop["QComboBox"][0],
        (radios[0][0], radios[0][1], radios[-1][0] + radios[-1][2] - radios[0][0], radios[0][3]),
        (split[0], edit[1], edit[0] + edit[2] - split[0], edit[3]),
        pop["QCheckBox"][0],
    ]

    def draw(note, box):
        one = (gear[0] - ox - 2, gear[1] - oy - 2, gear[2] + 4, gear[3] + 4)
        box(*one)
        note(1, one[0] + one[2] / 2 - 22, -40, one)
        for n, b in enumerate(parts, start=2):
            r = (x0 + b[0] - 2, y0 + b[1] - 2, b[2] + 4, b[3] + 4)
            box(*r)
            note(n, -40, r[1] + r[3] / 2 - 15.5, r)

    annotate(im, "search_gear", 535, draw)


def preset_picture() -> None:
    """The Toolbar and the saved searches below its Filter: the Filter (1) and Save current (2) ringed."""
    g = record("preset_win")
    bar = g["WorkspaceToolbarWidget"][0][:4]
    im, (ox, oy) = with_popup("preset", bar, rim=False)
    (cx, cy), (px, py, _, _) = g["client"], g["pop"][0]
    pop = record("preset_pop_0")
    button = next(b for b in g["_SectionButton"] if b[4] == "Filter")[:4]
    save = next(b for b in pop["QPushButton"] if b[4] == "Save current")[:4]
    sx, sy = (px - cx) / 2 + save[0] - ox, (py - cy) / 2 + save[1] - oy

    def draw(note, box):
        one = (button[0] - ox - 2, button[1] - oy - 2, button[2] + 4, button[3] + 4)
        box(*one)
        note(1, one[0] - 5, -40, one)
        two = (sx - 2, sy - 2, save[2] + 4, save[3] + 4)
        box(*two)
        note(2, im.width / 2 + 30, two[1] + two[3] / 2 - 15.5, two, side="right")

    annotate(im, "search_preset", 540, draw)
