"""The Batch Renamer panel, over files of its own (TRIP) that the shoot adds and takes away: the panel with its parts numbered,
files sent to it from the GridViewer, a name built from columns, the rename, a replacement, one name typed by hand, rows dragged
and numbered again, two files of one name, and the settings of its look."""

import importlib
import shutil
import time
from collections.abc import Callable
from itertools import pairwise

import numpy as np
from PIL import Image

from debug.mcp_server import DebugError
from wikitools.shoot import photos, scenes
from wikitools.shoot.app import App, split, windows_named
from wikitools.shoot.compose import SHOTS as SHOT_DIR, G, KEY_INK, THEMES, Layers, Move, Script, annotate, crop, key_cap, load, mouse_film, record, scene
from wikitools.shoot.pages.folders import settings

SHOTS = ["renamer_screen", "renamer_add", "renamer_build", "renamer_run", "renamer_replace", "renamer_cell", "renamer_order", "renamer_conflict", "renamer_view"]
PANEL, TITLE = "FloatingWindow", "Batch Renamer"
COLUMN_POPUP = "ColumnSettingsPopup"  # what a click on a column's header opens
DEPTH = 20  # the tables sit about 12 levels below the panel's window
TRIP = photos.ROOT / "Trip"  # a source folder of this page alone
FOLDER = TRIP / "2026 Coast"
FROM, FIRST_NUMBER, COUNT = "2024 Coast", 2041, 8  # its files: photos of this folder, named IMG_2041.jpg and on
SIZE = (1200, 880)  # the panel's window on the screen, frame included: under 678 CSS px, the widest film of the text column
CAMERA, WORD = "IMG", "coast"  # what the film of Replace takes out of the names, and puts in
FIXED_TEXT = "_"  # what Fixed holds on the first use
ALONE_ROW, ALONE = 2, "sunset"  # the name typed by hand
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu just opened, a step's result, the end
PER_KEY = 0.14  # s: each letter typed
SETTLE = 0.6  # s from a click to its shot
NOTICE = 0.8  # s from OK to the shot of its notice, which fades in and goes in 3 s
ADD_LAYOUT = split(scenes.H, (294, 664), "Folder Tree", "GridViewer")
ADD_HEIGHT = 480  # CSS px of the GridViewer the add film shows
GRID_ROW = 110
FIRST_PHOTO, LAST_PHOTO, MENU_SPOT = (80, 60), (560, 180), (110, 80)  # CSS px in the GridViewer: the photos clicked, the right-click
SET_PATH = ("Selection", "Batch Renamer", "Set")
PANEL_AT = (36, 30)  # CSS px from the GridViewer's top left to the panel that opens
KEY_TIME = 0.35  # s a key pressed stays lit
DRAG = (0, 4)  # the row dragged and the one it is dropped below
MENU_TRIES, OPEN_TRIES = 3, 5
HEADER, ROW = 24, 22  # CSS px: a header and a row of the columns' table
ORIGINAL_HEADER, ORIGINAL_ROW = 22, 24  # CSS px, in Original and Result
HEADER_EDGE, LINE_LEVEL, SCROLL_BAR = 3, 90, 30  # headers(): CSS px below the headers' top, the light of a line between them (0-255), the 2x px of the scroll bar on the right


def names() -> list[str]:
    return [f"IMG_{FIRST_NUMBER + k}.jpg" for k in range(COUNT)]


def files() -> None:
    """TRIP as the shoot starts from it: COUNT photos named as a camera does."""
    if TRIP.exists():
        shutil.rmtree(TRIP)
    FOLDER.mkdir(parents=True)
    source = sorted((photos.PHOTOS / FROM).glob("photo_*.jpg"), key=photos.number)[:COUNT]
    for photo, name in zip(source, names(), strict=True):
        shutil.copy2(photo, FOLDER / name)


def capture(app: App) -> None:
    if "run_2" in app.taken:
        return
    app.stop()
    files()
    settings().remove_parent_folder(str(TRIP))  # left by a shoot that was stopped
    if not settings().add_parent_folder(str(TRIP)):
        raise RuntimeError(f"could not add {TRIP}")
    try:
        app.start(app.scale)
        app.idle()
        adding(app)
        replacing(app)
        typing(app)
        looks(app)
        conflicting(app)
        building(app)
        ordering(app)
        running(app)  # last: it renames the files
    finally:  # the Viewer last: the shots may have stopped because it hangs
        settings().remove_parent_folder(str(TRIP))
        shutil.rmtree(TRIP, ignore_errors=True)
        app.close_menus()
        scenes.shut_window(app, TITLE, "setting.batch_renamer")


def snap(app: App, name: str, *layers: list[list], settle: bool = True) -> dict:
    """shots/<name>.png of the panel's window, with the popups that compose.Layers lays over it. settle=False while a field
    has the caret, whose blinking never settles."""
    x, y = windows_named(app.tree(depth=1), PANEL)[0]["geometry"][:2]
    app.shot(name, PANEL, settle=settle, depth=DEPTH, client=[round(x * app.scale), round(y * app.scale)], layers=[layer for group in layers for layer in group])
    return record(name)


def press(app: App, target: str, box: list, wait: float = SETTLE) -> None:
    app.mouse(target, *scenes.middle(box))
    time.sleep(wait)


def views(data: dict) -> dict[str, list]:
    """The three tables of the panel in its record: the columns below, Original and Result above them, left to right."""
    tables = sorted((b[:4] for b in data["SyncedView"]), key=lambda b: (-b[1], b[0]))
    return dict(zip(("columns", "original", "result"), tables, strict=True))


def headers(shot: str) -> list[list]:
    """The headers of the columns in a shot of the panel, left to right, "+" and .ext last: told apart by the lines between
    them, along the headers' top, above their words."""
    x, y, w, _ = views(record(shot))["columns"]
    top = np.asarray(load(shot).convert("L"), dtype=float)[round((y + HEADER_EDGE) * 2)]
    lit = [i for i in range(x * 2, round((x + w) * 2) - SCROLL_BAR) if top[i] > LINE_LEVEL]
    lines = [i for i, before in zip(lit, [-9, *lit]) if i - before > 2]
    return [[a / 2, y, (b - a) / 2, HEADER] for a, b in pairwise(lines)]


def row(shot: str, k: int, column: int = 0) -> list:
    """The cell in the k-th row of a column."""
    x, y, w, h = headers(shot)[column]
    return [x, y + h + ROW * k, w, ROW]


def original_row(shot: str) -> list:
    """The first row of Original."""
    x, y, w, _ = views(record(shot))["original"]
    return [x, y + ORIGINAL_HEADER, w, ORIGINAL_ROW]


def button(shot: str, text: str, kind: str = "QPushButton") -> list:
    found = [b for b in record(shot).get(kind, []) if text in b[4]]
    if len(found) != 1:
        raise RuntimeError(f"{shot}: {len(found)} {kind} say {text!r}, not 1")
    return found[0]


def grid_click(app: App, shot: str, at: tuple[int, int], modifiers: str = "") -> None:
    """A click on the GridViewer, `at` CSS px from its top left, then shots/<shot>.png."""
    app.mouse("GridView", *at, modifiers=modifiers)
    time.sleep(SETTLE)
    app.idle()
    scenes.state(app, shot)


def set_menus(app: App) -> list[list[list]]:
    """The menus from a right-click on a photo to Selection > Batch Renamer, each a layer (scenes.popups); opened again when a
    submenu stays shut, a known flake of the menus (scenes.main_menu)."""
    for left in reversed(range(MENU_TRIES)):
        try:
            menus = [scenes.open_popup(app, "add_m0", scenes.MENU, MENU_SPOT, "right", "GridView")]
            return menus + [scenes.submenu(app, f"add_m{k}", text) for k, text in enumerate(SET_PATH[:-1], 1)]
        except (RuntimeError, DebugError):
            app.close_menus()
            if not left:
                raise


def send(app: App) -> list[list[list]]:
    """The photos selected in the GridViewer sent to the panel anew, by the menus of a right-click as the page says: its
    columns are Name and .ext again, and no row is selected. Returns the menus (set_menus)."""
    menus = set_menus(app)
    press(app, scenes.MENU, scenes.menu_item(menus[-1][0][0], SET_PATH[-1]), 1.5)
    app.close_menus()
    app.idle()
    return menus


def adding(app: App) -> None:
    """The first and the last photo clicked in the GridViewer (shots/add_0.png to add_2), the menus of a right-click opened to
    Selection > Batch Renamer (add_3 to add_5) and Set chosen: the panel opens over the window (add_6)."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(ADD_LAYOUT, "justified", GRID_ROW)
    app.clear_query()
    app.open(FOLDER / names()[0], show_viewer=False, wait=2.5)
    app.go("qry.sort_name")
    app.go("qry.order_asc")
    app.go("qry.search", force=True)
    time.sleep(2.5)
    app.go("grid.clear_selection")
    time.sleep(SETTLE)
    app.idle()
    scenes.state(app, "add_0")
    grid_click(app, "add_1", FIRST_PHOTO)
    grid_click(app, "add_2", LAST_PHOTO, "Shift")
    selected = [path.rsplit("/", 1)[-1] for path in app.op("get_state")["selected"]]
    if sorted(selected) != names():
        raise RuntimeError(f"the two clicks selected {selected}, not {names()}")
    menus = send(app)
    for k in range(len(menus)):  # the window under the menus is the one of add_2, the menus laid over it
        shutil.copy2(SHOT_DIR / "add_2.png", SHOT_DIR / f"add_{3 + k}.png")
        app.record(f"add_{3 + k}", {**record("add_2"), "layers": [layer for menu in menus[: k + 1] for layer in menu]})
    app.size_window(TITLE, *SIZE)
    grid = record("add_0")["GridView"][0]
    scenes.place(app, TITLE, grid[0] + PANEL_AT[0], grid[1] + PANEL_AT[1])
    time.sleep(1)
    app.idle()
    scenes.state(app, "add_6", scenes.dialog(app, "add_panel", PANEL))


def click_header(app: App, shot: str, n: int, name: str, popup: str = COLUMN_POPUP) -> set[int]:
    """The n-th header of `shot` clicked: shots/<name>.png of the panel with the popup it opens, laid as a layer. The windows
    open before it, to take it again as it changes (retake)."""
    for _ in range(OPEN_TRIES):  # now and then the first click opens nothing, or late (seen right after the panel opens and after a drag)
        app.close_menus()
        before = app.open_windows()
        press(app, PANEL, headers(shot)[n], 1)
        if windows_named(app.tree(depth=1), popup):
            break
    retake(app, name, before, popup)
    return before


def retake(app: App, name: str, before: set[int], popup: str = COLUMN_POPUP) -> None:
    popups = scenes.popups(app, f"{name}_p", popup, before)
    if len(popups) != 1:
        raise RuntimeError(f"{name}: {len(popups)} {popup} are open instead of 1")
    snap(app, name, popups, settle=False)


def shut(app: App, name: str) -> None:
    """The popup shut by a click on the first row of Original, which no popup covers: shots/<name>.png with that row alone
    selected, and <name>_was.png before the click, the popup shut."""
    app.close_menus()
    time.sleep(SETTLE)
    snap(app, f"{name}_was")
    press(app, PANEL, original_row(f"{name}_was"))
    app.idle()
    snap(app, name)


def spell(app: App, field: str, text: str, name: str, before: set[int]) -> None:
    """`text` typed into a field of the open popup: shots/<name>_<k>.png after its k-th letter."""
    for k, letter in enumerate(text, 1):
        app.op("type_text", target=field, text=letter)
        time.sleep(SETTLE / 2)
        retake(app, f"{name}_{k}", before)


def add_column(app: App, shot: str, kind: str, name: str) -> None:
    """The "+" of `shot` clicked (shots/<name>_m.png with its menu) and `kind` chosen: shots/<name>.png."""
    before = app.open_windows()
    press(app, PANEL, headers(shot)[-2], 1)
    retake(app, f"{name}_m", before, scenes.MENU)
    press(app, scenes.MENU, scenes.menu_item(f"{name}_m_p_0", kind), 1)
    app.close_menus()
    app.idle()
    snap(app, name)


def replacing(app: App) -> None:
    """Name's header clicked (shots/rep_1.png), its Replace opened (rep_2), CAMERA typed into Find and WORD into Replace."""
    snap(app, "rep_0")
    before = click_header(app, "rep_0", 0, "rep_1")
    press(app, COLUMN_POPUP, button("rep_1_p_0", "Replace", "ToggleButton"))
    retake(app, "rep_2", before)
    spell(app, "Find", CAMERA, "rep_find", before)
    spell(app, "Replace", WORD, "rep_word", before)
    shut(app, "rep_3")


def fields(shot: str) -> list[list]:
    """The fields of a popup's shot, the topmost first."""
    return sorted(record(shot)["QLineEdit"], key=lambda b: b[1])


def typing(app: App) -> None:
    """One cell of Name double-clicked (shots/cell_1.png), ALONE typed letter by letter and Enter pressed (cell_2)."""
    send(app)
    snap(app, "cell_0")
    edit(app, "cell_0", ALONE_ROW, ALONE, "cell")
    snap(app, "cell_2")


def edit(app: App, shot: str, k: int, text: str, name: str | None = None) -> None:
    """The k-th cell of the first column double-clicked and `text` typed over it, then Enter; with a `name`, a shot of the
    opened cell (<name>_1) and of each letter (<name>_t<n>)."""
    app.mouse(PANEL, *scenes.middle(row(shot, k)), kind="double")
    time.sleep(SETTLE)
    if name:
        snap(app, f"{name}_1", settle=False)
    for n, letter in enumerate(text, 1):
        app.op("type_text", target="QLineEdit", text=letter)
        time.sleep(SETTLE / 2)
        if name:
            snap(app, f"{name}_t{n}", settle=False)
    app.key("Return", target="QLineEdit")
    time.sleep(1)
    app.idle()


def conflicting(app: App) -> None:
    """The second file named as the first: shots/conflict.png."""
    send(app)
    snap(app, "conflict_0")
    edit(app, "conflict_0", 1, names()[0].split(".")[0])
    snap(app, "conflict")


def looks(app: App) -> None:
    """The gear's popup: shots/look.png."""
    before = app.open_windows()
    press(app, PANEL, record("cell_2")["QToolButton"][0])
    retake(app, "look", before, "PopupBase")
    app.close_menus()


def default_text(app: App) -> None:
    """Fixed holds FIXED_TEXT again, as on the first use: the panel keeps the last text of an earlier shoot."""
    snap(app, "text_0")
    add_column(app, "text_0", "Fixed", "text_1")
    click_header(app, "text_1", 1, "text_2")
    app.op("modal_input", field="text", value=FIXED_TEXT)
    time.sleep(SETTLE)
    app.close_menus()


def building(app: App) -> None:
    """Fixed added (shots/build_1.png), its header clicked (build_2) and WORD_ typed; Sequential added (build_4); Name's header
    clicked (build_5) and Remove column clicked (build_6)."""
    send(app)
    default_text(app)
    send(app)
    shut(app, "build_0")
    add_column(app, "build_0", "Fixed", "build_1")
    before = click_header(app, "build_1", 1, "build_2")
    field = fields("build_2_p_0")[0]
    app.mouse(COLUMN_POPUP, *scenes.middle(field), kind="double")
    time.sleep(SETTLE)
    spell(app, "text", f"{WORD}_", "build_word", before)
    shut(app, "build_3")
    add_column(app, "build_3", "Sequential", "build_4")
    click_header(app, "build_4", 0, "build_5")
    press(app, COLUMN_POPUP, button("build_5_p_0", "Remove column"), 1)
    shut(app, "build_6")


def ordering(app: App) -> None:
    """Over build_6, the first row dragged with the middle button to below the fifth (shots/order_d1.png and on, order_1), the header of
    Sequential clicked (order_2) and Re-sequence clicked (order_3)."""
    shut(app, "order_0")
    start, end = DRAG
    app.mouse(PANEL, *scenes.middle(row("order_0", start)), button="middle", kind="press")
    for k in range(start + 1, end + 1):
        app.mouse(PANEL, *drop_spot(k), button="middle", kind="move")
        time.sleep(SETTLE / 2)
        snap(app, f"order_d{k}", settle=False)
    app.mouse(PANEL, *drop_spot(end), button="middle", kind="release")
    time.sleep(SETTLE)
    app.idle()
    snap(app, "order_1")
    click_header(app, "order_1", 1, "order_2")
    press(app, COLUMN_POPUP, button("order_2_p_0", "Re-sequence"))
    shut(app, "order_3")


def drop_spot(k: int) -> tuple[int, int]:
    """Low in the k-th row, where a dragged row lands below it."""
    x, y, w, h = row("order_0", k)
    return round(x + w / 2), round(y + h * 0.8)


def columns_again(app: App) -> None:
    """The columns of build_6 anew, over the photos in the order they came: Fixed still holds WORD_."""
    send(app)
    snap(app, "again_0")
    add_column(app, "again_0", "Fixed", "again_1")
    add_column(app, "again_1", "Sequential", "again_2")
    click_header(app, "again_2", 0, "again_3")
    press(app, COLUMN_POPUP, button("again_3_p_0", "Remove column"), 1)


def running(app: App) -> None:
    """Rename clicked (shots/run_0.png), its question (run_ask), OK clicked and the notice of the panel renamed (run_2)."""
    columns_again(app)
    shut(app, "run_0")
    press(app, PANEL, button("run_0", "Rename"), 1.5)
    snap(app, "run_1", scenes.dialog(app, "run_ask", "BaseDialog"))
    before = app.open_windows()
    app.op("modal_click", text="OK")
    time.sleep(NOTICE)
    toast = scenes.notice(app, "run_toast", before)
    snap(app, "run_2", toast)


def compose() -> None:
    screen()
    add_film()
    build_film()
    run_film()
    replace_film()
    cell_film()
    order_film()
    crop(load("conflict"), "renamer_conflict", whole("conflict"))
    view()


def whole(shot: str) -> tuple[float, float, float, float]:
    im = load(shot)
    return 0, 0, im.width / 2, im.height / 2


def screen() -> None:
    """The panel over the columns of the film of building, its parts numbered."""
    data, im = record("build_6"), load("build_6")
    tables = views(data)
    rename = button("build_6", "Rename")

    def draw(note, box, brace):
        for n, name in ((1, "original"), (2, "result")):
            x, _, w, _ = tables[name]
            brace(n, "top", 0, x + 3, x + w - 3)
        _, y, _, h = tables["columns"]
        brace(3, "left", 0, y + 3, y + h - 3)
        x, y, w, h = rename[:4]
        note(4, im.width / 2 + 28, y + h / 2 - 15.5, (x, y, w, h))

    annotate(im, "renamer_screen", 40, draw)


def film_of(first: str, grow: bool = False) -> tuple[Layers, Script]:
    """A film of the whole panel, the mouse resting on the empty part of the columns' table."""
    box = whole(first)
    film = Layers(first, box, box[2:], grow)
    return film, Script(film.spot(box[2] * 0.72, box[3] * 0.7), MOVE, RING)


def below(pictures: dict[int, dict]) -> Callable:
    """mouse_film's `under`: on the frames that have them, a key or the mouse (theme -> lit -> picture) below the film, lit
    while it is pressed."""

    def under(frame: Image.Image, theme: str, move: Move, j: int, m: int) -> None:
        if move.frame in pictures:
            cap = pictures[move.frame][theme][move.click or move.lit]
            frame.paste(cap, ((frame.width - cap.width) // 2, frame.height - (G - 13) * 2), cap)

    return under


def key(text: str) -> dict:
    return {theme: {lit: key_cap(text, lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}


def wheel() -> dict:
    """The mouse of the GridViewer's films, its wheel pressed when lit."""
    grid = importlib.import_module("wikitools.shoot.pages.panel-grid")
    return {theme: {lit: grid.wheel_click(lit, on, letter) for lit in (False, True)} for theme, (on, _, letter) in KEY_INK.items()}


def popup_click(film: Layers, s: Script, shot: str, box: list) -> None:
    """The popup of `shot` shown, and its widget `box` clicked."""
    frame = film.add(shot)
    s.hold(frame, OPENED)
    s.click(frame, film.inside(shot, box))


def letters(film: Layers, s: Script, name: str, text: str, last: float = STEP) -> int:
    """The shots of spell(), a letter each; the last one stays a while. Returns its frame."""
    frames = [film.add(f"{name}{k}") for k in range(1, len(text) + 1)]
    for frame in frames:
        s.hold(frame, PER_KEY)
    s.hold(frames[-1], last)
    return frames[-1]


def add_film() -> None:
    """The first photo clicked and the last one with Shift, a right-click, the menus opened to Set: the panel holds them."""
    grid = record("add_0")["GridView"][0]
    size = (grid[2], ADD_HEIGHT)
    film = Layers("add_0", (*grid[:2], *size), size)

    def at(spot):
        return film.spot(grid[0] + spot[0], grid[1] + spot[1])

    s = Script(at((330, 330)), MOVE, RING)
    none, one, every = (film.add(f"add_{k}") for k in range(3))
    s.hold(none, FIRST)
    s.click(none, at(FIRST_PHOTO))
    s.hold(one, STEP)
    s.click(one, at(LAST_PHOTO))
    s.hold(every, STEP)
    s.click(every, at(MENU_SPOT))
    for k, text in enumerate(SET_PATH):
        shot = f"add_{3 + k}"
        frame = film.add(shot)
        s.hold(frame, OPENED)
        s.click(frame, film.inside(shot, scenes.menu_item(f"add_m{k}_0", text), k))
    s.hold(film.add("add_6"), LAST)
    mouse_film("renamer_add", film.frames, s.plan, FPS, below({one: key("Shift")}))


def build_film() -> None:
    """Fixed added and WORD_ typed into it, Sequential added, Name removed."""
    film, s = film_of("build_0", grow=True)
    first = film.add("build_0")
    s.hold(first, FIRST)
    s.click(first, film.middle(headers("build_0")[-2]))
    popup_click(film, s, "build_1_m", scenes.menu_item("build_1_m_p_0", "Fixed"))
    fixed = film.add("build_1")
    s.hold(fixed, STEP)
    s.click(fixed, film.middle(headers("build_1")[1]))
    opened = film.add("build_2")
    s.hold(opened, OPENED)
    s.click(opened, film.inside("build_2", fields("build_2_p_0")[0], dx=14), times=2)
    typed = letters(film, s, "build_word_", f"{WORD}_")
    s.click(typed, film.middle(original_row("build_3")))
    ready = film.add("build_3")
    s.hold(ready, STEP / 2)
    s.click(ready, film.middle(headers("build_3")[-2]))
    popup_click(film, s, "build_4_m", scenes.menu_item("build_4_m_p_0", "Sequential"))
    numbered = film.add("build_4")
    s.hold(numbered, STEP)
    s.click(numbered, film.middle(headers("build_4")[0]))
    popup_click(film, s, "build_5", button("build_5_p_0", "Remove column"))
    done = film.add("build_6_was")
    s.hold(done, STEP)
    s.click(done, film.middle(original_row("build_6")))
    s.hold(film.add("build_6"), LAST)
    mouse_film("renamer_build", film.frames, s.plan, FPS)


def run_film() -> None:
    """Rename clicked, OK clicked in its question: the notice tells how many files are renamed."""
    film, s = film_of("run_0")
    first = film.add("run_0")
    s.hold(first, FIRST)
    s.click(first, film.middle(button("run_0", "Rename")))
    ask = film.add("run_1")
    s.hold(ask, FIRST)
    s.click(ask, film.inside("run_1", button("run_ask", "OK")))
    s.hold(film.add("run_2"), LAST)
    mouse_film("renamer_run", film.frames, s.plan, FPS)


def replace_film() -> None:
    """Name's header clicked, its Replace opened, CAMERA typed into Find and WORD into Replace."""
    film, s = film_of("rep_0", grow=True)
    first = film.add("rep_0")
    s.hold(first, FIRST)
    s.click(first, film.middle(headers("rep_0")[0]))
    popup_click(film, s, "rep_1", button("rep_1_p_0", "Replace", "ToggleButton"))
    opened = film.add("rep_2")
    s.hold(opened, OPENED)
    find, put = fields("rep_2_p_0")
    s.click(opened, film.inside("rep_2", find))
    found = letters(film, s, "rep_find_", CAMERA, STEP / 2)
    s.click(found, film.inside(f"rep_find_{len(CAMERA)}", put))
    typed = letters(film, s, "rep_word_", WORD)
    s.click(typed, film.middle(original_row("rep_3")))
    s.hold(film.add("rep_3"), LAST)
    mouse_film("renamer_replace", film.frames, s.plan, FPS)


def cell_film() -> None:
    """A cell of Name double-clicked, ALONE typed over it and Enter pressed."""
    film, s = film_of("cell_0")
    first = film.add("cell_0")
    s.hold(first, FIRST)
    s.click(first, film.middle(row("cell_0", ALONE_ROW)), times=2)
    opened = film.add("cell_1")
    s.hold(opened, OPENED)
    s.go(opened, film.spot(*scenes.middle(row("cell_0", ALONE_ROW, -1))), MOVE / 2)  # out of the way of the letters
    typed = letters(film, s, "cell_t", ALONE)
    s.plan.append(Move(typed, s.here, s.here, KEY_TIME, lit=True))
    s.hold(film.add("cell_2"), LAST)
    mouse_film("renamer_cell", film.frames, s.plan, FPS, below({typed: key("Enter")}))


def order_film() -> None:
    """The first row dragged with the wheel button to below the fifth, then Sequential's header and Re-sequence clicked."""
    film, s = film_of("order_0", grow=True)
    start, end = DRAG
    first = film.add("order_0")
    s.hold(first, FIRST)
    s.go(first, film.middle(row("order_0", start)))
    s.plan.append(Move(first, s.here, s.here, KEY_TIME, lit=True))
    keys = {first: wheel()}  # the film's keys: the wheel while the row is dragged
    for k in range(start + 1, end + 1):
        frame = film.add(f"order_d{k}")
        keys[frame] = keys[first]
        s.plan.append(Move(frame, s.here, film.spot(*drop_spot(k)), MOVE / 2, lit=True))
        s.here = film.spot(*drop_spot(k))
    s.plan.append(Move(frame, s.here, s.here, KEY_TIME, lit=True))
    moved = film.add("order_1")
    s.hold(moved, FIRST)
    s.click(moved, film.middle(headers("order_1")[1]))
    popup_click(film, s, "order_2", button("order_2_p_0", "Re-sequence"))
    done = film.add("order_3_was")
    s.hold(done, STEP)
    s.click(done, film.middle(original_row("order_3")))
    s.hold(film.add("order_3"), LAST)
    mouse_film("renamer_order", film.frames, s.plan, FPS, below(keys))


def view() -> None:
    """The panel with the settings its gear opens, where they opened."""
    data = record("look")
    (cx, cy), (name, (x, y, _, _), _) = data["client"], data["layers"][0]
    panel, popup = load("look"), load(name)
    dx, dy = round((x - cx) / 2), round((y - cy) / 2)
    left = max(0, -dx)
    w = max(panel.width // 2, dx + popup.width // 2) + left
    h = max(panel.height // 2, dy + popup.height // 2)
    scene("renamer_view", w + 2 * G, h + 2 * G, [(panel, G + left, G), (popup, G + left + dx, G + dy, 12)])
