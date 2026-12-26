"""Searching and filtering: folders chosen in the Folder Tree, a word typed into the Search narrowing the GridViewer, LIKE
chosen in the options of its gear, the keys to search in chosen below its Filter, three filters put together and the menu of a
filter's row, the files sorted through the sort button, the search saved through the Toolbar's Filter."""

import time
from pathlib import Path

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import CALL_TIMEOUT, App, split, widgets
from wikitools.shoot.compose import G, KEY_INK, Layers, Move, Script, THEMES, around, key_cap, list_row, load, mat, menu, mouse_film, popup_over, record, scene
from wikitools.shoot.photos import photo
from wafer.core.store.workspace import QueryPreset

SHOTS = ["search_folder", "search_text", "search_combine", "search_disable", "search_sort", "search_preset", "search_gear"]
H, V = scenes.H, scenes.V
WORD = "photo_12"  # typed after KEY is chosen: the photos named photo_12.. of every folder
TYPED = [WORD[:n] for n in range(len(WORD) + 1)]
FILM = (678, 430)  # CSS px of the Search, the Folder Tree and the GridViewer in the film: the text column less its mat
FILM_LAYOUT = split(V, (24, 500), "Search", split(H, (170, 508), "Folder Tree", "GridViewer"))
FILM_PANELS = ("SearchContainer", "LazyFolderTreeView", "GridView")
SIDE_FILM = (678, 470)  # CSS px of the films whose popups drop below the Search: the list of keys is tall
SIDE_LAYOUT = split(H, (200, 478), "Folder Tree", split(V, (24, 406), "Search", "GridViewer"))  # no Toolbar: its Filter would stand beside the Search's
TOOLBAR_LAYOUT = split(H, (200, 478), split(V, (54, 376), "Toolbar", "Folder Tree"), split(V, (24, 406), "Search", "GridViewer"))
SIDE_PANELS = ("WorkspaceToolbarWidget", "IconButtonBar", "LazyFolderTreeView", "SearchContainer", "GridView")
FPS, FIRST, PER_KEY, LAST = 30, 1.4, 0.16, 2.2  # s the empty field shows, each letter, the result
FOLDER_X = 60  # CSS px into the Folder Tree where its rows are clicked, on the folders' names
FOLDER_STEPS = (("", "", ()), ("2025 Flowers", "", ("2025 Flowers",)), ("2024 Coast", "Ctrl", ("2025 Flowers", "2024 Coast")))  # (folder clicked, modifiers, folders chosen after)
FOLDER_ROWS = {"2024 Coast": 51, "2025 Flowers": 111}  # CSS y in the Folder Tree: the photo folder at 11, open, a row every 20 below
MOVE, RING, REST, KEY_LIT = 0.6, 0.18, 1.4, 0.24  # s the mouse moves to a folder, the ring of its click spreads, the result shows, Ctrl is lit round its click
POPUP_REST, STEP_REST = 0.4, 0.8  # s a popup shows before the mouse goes to its item, a step's result shows
COMBINED = [
    {"filter": "text", "params": {"keywords": "2024"}},
    {"filter": "text", "op": "OR", "params": {"keywords": "Animals"}},
    {"filter": "text", "op": "NOT", "params": {"keywords": "Food"}},
]
OFF = [*COMBINED[:2], {**COMBINED[2], "enabled": False}]  # the last filter turned off through the menu of its row
FLOW_LAYOUT = split(V, (90, 434), "Search", split(H, (170, 508), "Folder Tree", "GridViewer"))  # room for three rows
ADD_MENU, OP_LIST = scenes.MENU, scenes.COMBO_LIST  # the menu of the +, the list of a combo box (a row's join, GLOB or LIKE)
OPS = ("AND", "OR", "NOT")  # the list of a row's join, top to bottom
LIST_GAP, GEAR_MARGIN = 20, 12  # CSS px between the gear's options and the list of their box laid at their right; of the
# window kept round the options
KEY, DEFAULT_KEY = "name", "path"  # the key the film of the keys chooses; the one the Search looks in by default, put back after
SORT_BY, ORDER = "Size", "Ascending"  # the sort the film of sorting chooses, and the order: Descending is checked already
SAVED = (("Flowers", [{"filter": "text", "params": {"keywords": "Flowers"}}]), ("2024 Coast", [{"filter": "text", "params": {"keywords": "Coast"}}]))
NEW_PRESET = "Filter 1"  # the name Save current gives the first search it saves
KEY_POPUP, SECTION_POPUP, GEAR_POPUP = "_KeySelectorPopup", "_SectionPopup", "_TextFilterPopup"
ROW_SLACK = 6  # CSS px: buttons whose middles lie this close stand in one row
PRESET_DEPTH = 16  # the Toolbar's buttons and the rows of the saved searches sit deep
TOAST = 3.5  # s an info toast stays, and a little more
MAX_KEYS = 20  # keys the box above the list of keys may hold when the shoot empties it


def capture(app: App) -> None:
    folders(app)
    flow(app)
    turned_off(app)
    case(app)
    keys(app)
    sorting(app)
    saving(app)


def bounds(boxes: list) -> tuple:
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top


def film_part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in FILM_PANELS])


def side_part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in SIDE_PANELS if name in g])


def film_window(app: App) -> None:
    """The Search above the Folder Tree and the GridViewer, as large as a film, every folder chosen."""
    every_folder(app, FILM_LAYOUT, film_part, FILM)


def every_folder(app: App, layout: dict, part, size: tuple[int, int]) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(layout, "justified", 80)
    app.clear_query()
    app.open(photo(26), show_viewer=False, wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    scenes.fit(app, part, size)


def side_window(app: App, toolbar: bool = False) -> None:
    """The Folder Tree (the Toolbar above it, if asked) beside the Search above the GridViewer, as large as a side film,
    every folder chosen."""
    every_folder(app, TOOLBAR_LAYOUT if toolbar else SIDE_LAYOUT, side_part, SIDE_FILM)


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


def search_tools(g: dict) -> list[list]:
    """The tool buttons of the Search's last row, left to right: sort, add, remove."""
    x, y, w, h = g["SearchContainer"][0][:4]
    inside = [b for b in g.get("QToolButton", []) if x <= b[0] and b[0] + b[2] <= x + w and y <= b[1] and b[1] + b[3] <= y + h]
    low = max(b[1] + b[3] / 2 for b in inside)
    return sorted((b for b in inside if abs(b[1] + b[3] / 2 - low) < ROW_SLACK), key=lambda b: b[0])


def gear(g: dict) -> list:
    """The gear of the Search's first row, right of its Filter."""
    combo = g["CheckableCombo"][0]
    return min((b for b in g["QToolButton"] if b[0] >= combo[0] + combo[2] and abs(b[1] - combo[1]) < ROW_SLACK), key=lambda b: b[0])


def field(g: dict) -> list:
    """The text field of the Search's last row."""
    x, y, w, h = g["SearchContainer"][0][:4]
    return max((b for b in g["QLineEdit"] if x <= b[0] < x + w and y <= b[1] < y + h), key=lambda b: b[1])


def text_row(op: str | None, keywords: str) -> dict:
    return {"filter": "text", **({"op": op} if op else {}), "params": {"keywords": keywords}}


def flow_steps() -> list[tuple[str, list[dict], str | None]]:
    """The film of putting conditions together, as (shot, filters, popup opened from it): a row added through the + and its
    menu, Animals typed into it and OR chosen; another row, Food and NOT. The film then removes the two rows with their x."""
    first, animals, food = text_row(None, "2024"), "Animals", "Food"
    steps = [("flow_0", [first], "add"), ("flow_1", [first, text_row("AND", "")], None)]
    steps += [(f"flow_a{k}", [first, text_row("AND", animals[:k])], "op" if k == len(animals) else None) for k in range(1, len(animals) + 1)]
    second = text_row("OR", animals)
    steps += [("flow_or", [first, second], "add"), ("flow_2", [first, second, text_row("AND", "")], None)]
    steps += [(f"flow_f{k}", [first, second, text_row("AND", food[:k])], "op" if k == len(food) else None) for k in range(1, len(food) + 1)]
    return [*steps, ("flow_not", [first, second, text_row("NOT", food)], None)]


OFF_STEPS = [("off_0", COMBINED, "menu"), ("off_1", OFF, "menu")]  # the last row turned off through the menu of its x, then on


def flow_window(app: App) -> None:
    """The Search with room for three rows above the Folder Tree and the GridViewer, as large as a film, every folder chosen."""
    every_folder(app, FLOW_LAYOUT, film_part, FILM)


def op_combos(g: dict) -> list[list]:
    """The AND, OR and NOT boxes of the Search's rows, top to bottom."""
    x, y, w, h = g["SearchContainer"][0][:4]
    return sorted((b for b in g.get("QComboBox", []) if x <= b[0] < x + w and y <= b[1] < y + h), key=lambda b: b[1])


def popup_click(g: dict, popup: str) -> tuple[tuple[int, int], str, str]:
    """Where the click that opens `popup` falls (CSS px of the window), which button, and the class of the window it opens."""
    if popup == "op":
        return scenes.middle(op_combos(g)[-1]), "left", OP_LIST
    return scenes.middle(search_tools(g)[-2 if popup == "add" else -1]), "left" if popup == "add" else "right", ADD_MENU


def shoot_steps(app: App, steps: list[tuple[str, list[dict], str | None]]) -> None:
    """Each step's filters set, then the window shot (scenes.state: shots/<step>.png), with the popup the step opens if any."""
    for name, bars, popup in steps:
        app.query(bars)
        app.top()
        if popup is None:
            scenes.state(app, name)
            continue
        click, button, window = popup_click(app.geo(), popup)
        opened = scenes.open_popup(app, f"{name}_pop", window, click, button)
        scenes.state(app, name, opened)
        app.key("Escape")
        time.sleep(0.5)
        app.close_menus()


def flow(app: App) -> None:
    """The steps of flow_steps() under the Search, every folder chosen."""
    steps = flow_steps()
    if steps[-1][0] in app.taken:
        return
    flow_window(app)
    shoot_steps(app, steps)
    app.clear_query()


def turned_off(app: App) -> None:
    """The menu of the last row's x with the row on, then with it off: shots/off_<k>.png."""
    if "off_1" in app.taken:
        return
    flow_window(app)
    app.to_right_edge()  # the menu of the x would hang off the film's right; against the screen's edge it opens leftward
    shoot_steps(app, OFF_STEPS)
    app.size(*scenes.OUTER)
    app.clear_query()


def mode_bars(mode: str, words: str = "") -> list[dict]:
    return [{"filter": "text", "params": {"keywords": words, "query_mode": mode}}]


def case(app: App) -> None:
    """The gear's options opened (shots/case_1.png), then the list of its box opened over them (case_2)."""
    if "case_2" in app.taken:
        return
    side_window(app)
    app.query(mode_bars("GLOB"))
    app.top()
    options = scenes.open_popup(app, "case_gear", GEAR_POPUP, scenes.middle(gear(app.geo())))
    scenes.state(app, "case_1", options)
    combo = record(options[0][0])["QComboBox"][0]
    listing = scenes.open_popup(app, "case_list", OP_LIST, scenes.middle(combo), target=GEAR_POPUP)
    scenes.state(app, "case_2", options, listing)
    scenes.shut(app, 2)
    app.clear_query()


def key_row(shot: str, key: str) -> list:
    """The row of `key` in the list of keys of a shot of its popup."""
    rows = record(shot).get("QTreeItem", [])
    row = next((b for b in rows if any(column.startswith(f"{key} (") for column in b[4].split("\t"))), None)
    if row is None:
        raise RuntimeError(f"{shot}: the list of keys shows no {key!r}: {[b[4] for b in rows]}")
    return row


def key_box(shot: str) -> list[tuple[str, list]]:
    """The keys in the box above the list of keys of a shot of its popup, each with its remove button."""
    data = record(shot)

    def in_row(box: list, item: list) -> bool:
        return item[1] <= box[1] < item[1] + item[3]

    return [(next(lb[4] for lb in data["QLabel"] if lb[4] and in_row(lb, item)), next(b for b in data["QToolButton"] if in_row(b, item))) for item in data.get("_ActiveKeyItem", [])]


def empty_key_box(app: App) -> None:
    """Takes every key but DEFAULT_KEY out of the box above the list of keys. The box lives in the profile apart from the
    search, so a key the last shoot added would stand there before the click that adds it."""
    before = app.open_windows()
    opened = scenes.open_popup(app, "keys_x", KEY_POPUP, scenes.middle(app.geo()["CheckableCombo"][0]))
    for _ in range(MAX_KEYS):
        extra = [button for text, button in key_box(opened[0][0]) if not text.startswith(f"{DEFAULT_KEY} (")]
        if not extra:
            break
        app.mouse(KEY_POPUP, *scenes.middle(extra[0]))
        time.sleep(scenes.OPENED)
        opened = scenes.popups(app, "keys_x", KEY_POPUP, before)
    else:
        scenes.shut(app)
        raise RuntimeError(f"keys: the box above the list of keys kept {[text for text, _ in key_box(opened[0][0])]}")
    scenes.shut(app)
    time.sleep(1)


def keys(app: App) -> None:
    """The list of keys below the Search's Filter (shots/keys_1.png), KEY clicked in it and added (keys_2), DEFAULT_KEY
    unchecked (keys_3), the list shut (keys_4), then WORD typed one letter more in each shot (keys_t<k>); then the Search
    looks in DEFAULT_KEY again. The box above the list holds DEFAULT_KEY alone before and after."""
    if f"keys_t{len(TYPED) - 1}" in app.taken:
        return
    side_window(app)
    app.query([{"filter": "text", "params": {"keys": [DEFAULT_KEY], "keywords": ""}}])
    empty_key_box(app)
    try:
        shoot_keys(app)
    finally:
        empty_key_box(app)
        app.query([{"filter": "text", "params": {"keys": [DEFAULT_KEY], "keywords": ""}}], search=False)
        app.clear_query()


def shoot_keys(app: App) -> None:
    app.query([{"filter": "text", "params": {"keys": [DEFAULT_KEY], "keywords": ""}}])
    app.top()
    scenes.state(app, "keys_0")
    before = app.open_windows()
    opened = scenes.open_popup(app, "keys_a", KEY_POPUP, scenes.middle(app.geo()["CheckableCombo"][0]))
    scenes.state(app, "keys_1", opened)
    row = key_row(opened[0][0], KEY)
    app.mouse(KEY_POPUP, row[0] + row[2] // 3, row[1] + row[3] // 2)
    time.sleep(scenes.OPENED)  # 1 s is too short for the list to add the key
    added = scenes.popups(app, "keys_b", KEY_POPUP, before)
    if not any(text.startswith(f"{KEY} (") for text, _ in key_box(added[0][0])):
        app.close_menus()
        raise RuntimeError(f"keys: its row did not add {KEY!r}; the box holds {[text for text, _ in key_box(added[0][0])]}")
    scenes.state(app, "keys_2", added)
    item = next(b for b in record(added[0][0])["_ActiveKeyItem"] if any(lb[4].startswith(f"{DEFAULT_KEY} (") and b[1] <= lb[1] < b[1] + b[3] for lb in record(added[0][0])["QLabel"]))
    app.mouse(KEY_POPUP, item[0] + item[2] // 3, item[1] + item[3] // 2)
    time.sleep(scenes.OPENED)
    scenes.state(app, "keys_3", scenes.popups(app, "keys_c", KEY_POPUP, before))
    scenes.shut(app)
    time.sleep(1)
    scenes.state(app, "keys_4")
    for k, text in enumerate(TYPED[1:], 1):
        app.query([{"filter": "text", "params": {"keys": [KEY], "keywords": text}}])
        app.top()
        scenes.state(app, f"keys_t{k}")


def sorting(app: App) -> None:
    """The menu of the sort button (shots/sort_1.png), the files after SORT_BY (sort_2), the menu again (sort_3), the files
    after ORDER (sort_4). The window stands against the screen's right edge, so the menu opens leftward inside it."""
    if "sort_4" in app.taken:
        return
    side_window(app)
    app.to_right_edge()
    app.query([{"filter": "text", "params": {}}])
    app.top()
    scenes.state(app, "sort_0")
    for k, item in ((1, SORT_BY), (3, ORDER)):
        opened = scenes.open_popup(app, f"sort_m{k}", scenes.MENU, scenes.middle(search_tools(app.geo())[-3]))
        scenes.state(app, f"sort_{k}", opened)
        app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(opened[0][0], item)))
        time.sleep(3)
        app.idle()
        app.top()
        scenes.state(app, f"sort_{k + 1}")
    app.size(*scenes.OUTER)
    app.clear_query()


def toolbar_filter(app: App) -> list:
    window = next(n for n in app.tree(depth=PRESET_DEPTH) if n["class"] == "MainWindow")
    return next(b for b in widgets(window)["_SectionButton"] if b[4] == "Filter")


def saving(app: App) -> None:
    """The saved searches below the Toolbar's Filter, the SAVED ones alone (shots/preset_1.png), then Save current clicked
    (preset_2) and the popup shut (preset_3). The profile's own saved searches are put back afterwards."""
    if "preset_3" in app.taken:
        return
    side_window(app, toolbar=True)
    app.query(SAVED[0][1])
    app.top()
    store = app.store()
    kept = store.list_presets(QueryPreset)
    for preset in kept:
        store.delete_preset(QueryPreset, preset.preset_id)
    for k, (name, bars) in enumerate(SAVED):
        store.save_preset(QueryPreset(preset_id=f"wiki-saved-{k}", name=name, bars=bars, sort_by="name", ascending=True))
    try:
        scenes.state(app, "preset_0", depth=PRESET_DEPTH)
        before = app.open_windows()
        opened = scenes.open_popup(app, "preset_a", SECTION_POPUP, scenes.middle(toolbar_filter(app)))
        scenes.state(app, "preset_1", opened, depth=PRESET_DEPTH)
        save = next(b for b in record(opened[0][0])["QPushButton"] if b[4] == "Save current")
        app.mouse(SECTION_POPUP, *scenes.middle(save))
        time.sleep(TOAST)  # the toast that tells of the save is a window of its own: gone, the popup alone stays open
        names = [p.name for p in store.list_presets(QueryPreset)]
        if NEW_PRESET not in names:
            raise RuntimeError(f"Save current saved no {NEW_PRESET!r}; the saved searches are {names}")
        scenes.state(app, "preset_2", scenes.popups(app, "preset_b", SECTION_POPUP, before), depth=PRESET_DEPTH)
        scenes.shut(app)
        time.sleep(1)
        scenes.state(app, "preset_3", depth=PRESET_DEPTH)
    finally:
        app.close_menus()
        for preset in store.list_presets(QueryPreset):
            store.delete_preset(QueryPreset, preset.preset_id)
        for preset in kept:
            store.save_preset(preset)
    app.clear_query()


def compose() -> None:
    folder_film()
    flow_film()
    off_film()
    gear_still()
    keys_film()
    sort_film()
    preset_film()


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
    plan = [Move(0, rest, rest, FIRST)]
    here = rest
    for k, (x, y, ctrl) in enumerate(clicks, 1):
        to = spot(x, y)
        plan += [Move(k - 1, here, to, MOVE, lit=ctrl), Move(k - 1, to, to, RING, click=True, lit=ctrl), Move(k, to, to, REST if k < len(clicks) else LAST)]
        here = to
    caps = {theme: {lit: key_cap("Ctrl", lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}

    def ctrl_key(frame, theme, move, j, m):  # Ctrl lights while its click spreads and just before
        cap = caps[theme][move.lit and (move.click or j >= m - round(KEY_LIT * FPS))]
        frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM[1] + 13) * 2), cap)

    mouse_film("search_folder", lambda theme: [mat(im, theme) for im, _ in shots], plan, FPS, ctrl_key)


class StepFilm(Layers):
    """The pictures of a film made of steps (flow_steps(), OFF_STEPS): each step's window, and for a step that opens a popup,
    the window with it (keyed <step>+)."""

    def __init__(self, steps: list[tuple[str, list[dict], str | None]]):
        super().__init__(steps[0][0], film_part(record(steps[0][0])), FILM)
        for name, _, popup in steps:
            self.add(name, popups=False)
            if popup:
                self.add(name, f"{name}+")

    def opener(self, name: str, popup: str) -> tuple[int, int]:
        """Where the click that opens the step's popup falls."""
        (x, y), _, _ = popup_click(record(name), popup)
        return self.spot(x, y)

    def remover(self, name: str) -> tuple[int, int]:
        return self.middle(search_tools(record(name))[-1])

    def field(self, name: str) -> tuple[int, int]:
        """The middle of the text field of the step's last row."""
        return self.middle(field(record(name)))

    def item(self, name: str, text: str) -> tuple[int, int]:
        """The middle of an item of the step's popup: a menu's action by its text, or a row of the list of joins."""
        if text in OPS:
            return self.inside(name, list_row(record(name)["layers"][0][0], OPS, text))
        return self.inside(name, scenes.menu_item(record(name)["layers"][0][0], text))


class StepScript(Script):
    """A Script over a StepFilm, its frames named by step."""

    def __init__(self, film: StepFilm, rest: tuple[int, int]):
        super().__init__(rest, MOVE, RING)
        self.film = film

    def frame_of(self, key: str) -> int:
        return self.film.frame_of(key)

    def choose(self, name: str, popup: str, item: str) -> None:
        """A click opens the step's popup, then a click on its item."""
        self.click(self.frame_of(name), self.film.opener(name, popup))
        self.hold(self.frame_of(f"{name}+"), POPUP_REST)
        self.click(self.frame_of(f"{name}+"), self.film.item(name, item))

    def type(self, names: list[str]) -> None:
        """A click in the last row's field, then the letters of each step."""
        self.click(self.frame_of(names[0]), self.film.field(names[0]))
        for name in names:
            self.hold(self.frame_of(name), PER_KEY)


def rest_of(film: Layers) -> tuple[int, int]:
    """Where the mouse waits: low on the right, over the files."""
    return film.spot(film.box[0] + film.box[2] * 0.6, film.box[1] + film.box[3] * 0.7)


def flow_film() -> None:
    """A row added with the + and Text, Animals typed and OR chosen; another row, Food and NOT; then the two rows removed
    with their x, back to the first picture."""
    steps = flow_steps()
    film = StepFilm(steps)
    rest = rest_of(film)
    s = StepScript(film, rest)
    s.hold(s.frame_of("flow_0"), FIRST)
    s.choose("flow_0", "add", "Text")
    s.type(["flow_1", *[n for n, _, _ in steps if n.startswith("flow_a")]])
    s.choose("flow_a7", "op", "OR")
    s.hold(s.frame_of("flow_or"), STEP_REST)
    s.choose("flow_or", "add", "Text")
    s.type(["flow_2", *[n for n, _, _ in steps if n.startswith("flow_f")]])
    s.choose("flow_f4", "op", "NOT")
    s.hold(s.frame_of("flow_not"), LAST)
    s.click(s.frame_of("flow_not"), film.remover("flow_not"))
    s.hold(s.frame_of("flow_or"), STEP_REST)
    s.click(s.frame_of("flow_or"), film.remover("flow_or"))
    s.hold(s.frame_of("flow_0"), STEP_REST)
    s.go(s.frame_of("flow_0"), rest)
    mouse_film("search_combine", film.frames, s.plan, FPS)


def off_film() -> None:
    """The last row turned off with the Enabled of its x's menu, greyed, then turned on again."""
    film = StepFilm(OFF_STEPS)
    rest = rest_of(film)
    s = StepScript(film, rest)
    s.hold(s.frame_of("off_0"), FIRST)
    s.choose("off_0", "menu", "Enabled")
    s.hold(s.frame_of("off_1"), LAST)
    s.choose("off_1", "menu", "Enabled")
    s.hold(s.frame_of("off_0"), STEP_REST)
    s.go(s.frame_of("off_0"), rest)
    mouse_film("search_disable", film.frames, s.plan, FPS)


def side_film(first: str, shots: list[str]) -> tuple[Layers, Script]:
    """A Layers film of the side window over `shots`, and its Script with the mouse at rest on the first."""
    film = Layers(first, side_part(record(first)), SIDE_FILM)
    for shot in shots:
        film.add(shot)
    s = Script(rest_of(film), MOVE, RING)
    s.hold(film.frame_of(first), FIRST)
    return film, s


def gear_still() -> None:
    """The gear's options over the Search, cut round them, numbered: 1 the list of their box (GLOB, LIKE) laid on the mat at
    their right, 2 AND and OR. The list drops over AND and OR where it opens, so the picture lays it beside the options."""
    window, (ox, oy) = around(load("case_1"), side_part(record("case_1")), SIDE_FILM)
    shot, popup = record("case_1"), record("case_gear_0")
    (cx, cy), (x, y, right, bottom), rim = shot["client"], shot["layers"][0][1], shot["layers"][0][2]  # screen px
    left, top = (x - cx) / 2 - ox, (y - cy) / 2 - oy  # the options' top left in the window's picture, CSS px
    width, height = (right - x) / 2, (bottom - y) / 2
    popup_over(window, menu("case_gear_0") if rim else load("case_gear_0"), round(left * 2) + (4 if rim else 0), round(top * 2) + (4 if rim else 0))
    cut = (left - GEAR_MARGIN, 0, width + 2 * GEAR_MARGIN, top + height + GEAR_MARGIN)  # the options and the Search's row above
    picture = window.crop(tuple(round(v * 2) for v in (cut[0], cut[1], cut[0] + cut[2], cut[1] + cut[3])))
    listing = menu("case_list_0") if record("case_2")["layers"][1][2] else load("case_list_0")
    lw, lh = listing.width / 2, listing.height / 2
    combo, radios = popup["QComboBox"][0], popup["QRadioButton"]
    px, py = G + GEAR_MARGIN, G + top  # the options' top left on the mat
    list_x, list_y = G + cut[2] + LIST_GAP, py + combo[1]
    w, h = round(list_x + lw + G), round(G + cut[3] + G)
    first, last = min(radios, key=lambda b: b[0]), max(radios, key=lambda b: b[0])
    pair = (px + first[0], py + first[1], last[0] + last[2] - first[0], first[3])
    choices = (list_x, list_y, lw, lh)

    def draw(p):
        pen.loop(p, *choices, 611)
        pen.note(p, 1, list_x + lw + 22, list_y - 8, choices, 612)
        pen.loop(p, *pair, 613)
        pen.note(p, 2, G - 30, pair[1] - 4, pair, 614)

    scene("search_gear", w, h, [(picture, G, G), (listing, round(list_x), round(list_y), 8)], draw, 610)


def keys_film() -> None:
    """The Filter clicked, KEY clicked in the list below it and added checked, DEFAULT_KEY unchecked, the list shut by the
    Filter; then WORD typed into the field: the GridViewer narrows to the files named so."""
    typed = [f"keys_t{k}" for k in range(1, len(TYPED))]
    film, s = side_film("keys_0", ["keys_0", "keys_1", "keys_2", "keys_3", "keys_4", *typed])
    button = film.middle(record("keys_0")["CheckableCombo"][0])
    s.click(film.frame_of("keys_0"), button)
    s.hold(film.frame_of("keys_1"), POPUP_REST)
    row = key_row("keys_a_0", KEY)
    s.click(film.frame_of("keys_1"), film.inside("keys_1", row, dx=row[2] / 3))
    s.hold(film.frame_of("keys_2"), STEP_REST)
    data = record("keys_b_0")
    item = next(b for b in data["_ActiveKeyItem"] if any(lb[4].startswith(f"{DEFAULT_KEY} (") and b[1] <= lb[1] < b[1] + b[3] for lb in data["QLabel"]))
    s.click(film.frame_of("keys_2"), film.inside("keys_2", item, dx=item[2] / 3))
    s.hold(film.frame_of("keys_3"), LAST)
    s.click(film.frame_of("keys_3"), button)
    s.hold(film.frame_of("keys_4"), STEP_REST)
    s.click(film.frame_of("keys_4"), film.middle(field(record("keys_4"))))
    for shot in typed:
        s.hold(film.frame_of(shot), PER_KEY)
    s.hold(film.frame_of(typed[-1]), LAST)
    s.go(film.frame_of(typed[-1]), rest_of(film))
    mouse_film("search_text", film.frames, s.plan, FPS)


def sort_film() -> None:
    """The sort button clicked and SORT_BY chosen, the files sorted; the button again and ORDER, the files reversed."""
    film, s = side_film("sort_0", [f"sort_{k}" for k in range(5)])
    button = film.middle(search_tools(record("sort_0"))[-3])
    for k, item in ((1, SORT_BY), (3, ORDER)):
        s.click(film.frame_of(f"sort_{k - 1}"), button)
        s.hold(film.frame_of(f"sort_{k}"), POPUP_REST)
        s.click(film.frame_of(f"sort_{k}"), film.inside(f"sort_{k}", scenes.menu_item(f"sort_m{k}_0", item)))
        s.hold(film.frame_of(f"sort_{k + 1}"), STEP_REST if k == 1 else LAST)
    s.go(film.frame_of("sort_4"), rest_of(film))
    mouse_film("search_sort", film.frames, s.plan, FPS)


def preset_film() -> None:
    """The Toolbar's Filter clicked, Save current clicked: NEW_PRESET joins the saved searches; the Filter shuts them."""
    film, s = side_film("preset_0", [f"preset_{k}" for k in range(4)])
    button = film.middle(next(b for b in record("preset_0")["_SectionButton"] if b[4] == "Filter"))
    s.click(film.frame_of("preset_0"), button)
    s.hold(film.frame_of("preset_1"), POPUP_REST)
    save = next(b for b in record("preset_a_0")["QPushButton"] if b[4] == "Save current")
    s.click(film.frame_of("preset_1"), film.inside("preset_1", save))
    s.hold(film.frame_of("preset_2"), LAST)
    s.click(film.frame_of("preset_2"), button)
    s.hold(film.frame_of("preset_3"), STEP_REST)
    s.go(film.frame_of("preset_3"), rest_of(film))
    mouse_film("search_preset", film.frames, s.plan, FPS)
