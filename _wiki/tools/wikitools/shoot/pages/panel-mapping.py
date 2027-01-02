"""The Mapping Panel over the photos: its parts, the first map of the database made in its Settings tab, the map drawn near and
moved, and the files of a group laid out alone. The Mapping parser places the photos while these shots are taken only."""

import shutil
import time

from debug.mcp_server import DebugError
from wafer.core.common.paths import profile_data_root
from wikitools.shoot import apart, scenes
from wikitools.shoot.app import PROFILE, App, split, widgets
from wikitools.shoot.compose import Layers, Script, annotate, around, load, mouse_film, record
from wikitools.shoot.photos import photo

SHOTS = ["mapping_screen", "mapping_setup", "mapping_look", "mapping_drill"]
SIZE = (678, 470)  # CSS px of the pictures: the panel, the text column less its mat
SETUP_SIZE = (678, 600)  # CSS px of the film of the Settings tab, which shows from Keys down to Save and Retrain
DEPTH = 24  # the levels of widgets that reach into the Settings tab
PANEL, VIEW, TAB, POPUP = "MappingPanel", "MapView", "QTabBarTab", "KeyPickerPopup"
FILES = 1015  # a photo of the folder that is laid out: flowers of many colors
KEY = "[Color] Palette"
TRAINING, READY, TRAIN_TIMEOUT = "Training…", "Ready", 600.0  # what the Settings tab says while the map is made and once it is saved; s
ZOOMS, DRAG_STEPS = 8, 14  # notches of the wheel; pictures of the drag
DRAG = (-150, -70)  # CSS px the map is dragged
BAND = (0.02, 0.3), (0.42, 0.92)  # the corners of the part of the map that is laid out alone, shares of its width and height
DRILL, SET = ("Widgets", "Mapping", "Map Selection Only"), ("Selection", "Mapping", "Set")
GRID_SPOT = (60, 40)  # a photo of the GridViewer, CSS px from its top left
LIST_WIDTH = 165  # CSS px of the file list: its names show, and the menus of the map end within the picture
MENU_SPOT = (0.06, 0.05)  # where the menu of the map opens, an empty place: shares of its width and height
MENU_TRIES = 3
FPS, FIRST, MOVE, RING, OPENED, STEP, NOTCH, LAST = 30, 1.2, 0.7, 0.18, 0.5, 1.4, 0.12, 2.4  # s


def capture(app: App) -> None:
    if "md_back" in app.taken:
        return
    shutil.rmtree(profile_data_root(PROFILE) / ".cache" / "mapping", ignore_errors=True)  # the map of an earlier shoot
    with apart.only(app, None, (), ("mapping",)):
        window(app, SETUP_SIZE)
        setup(app)
        laid_out(app)
        look(app)
        drill(app)


def part(g: dict) -> tuple:
    return tuple(g[PANEL][0][:4])


def geo(app: App) -> dict:
    """widgets() of the main window, deep enough for the Settings tab."""
    return widgets(next(n for n in app.tree(depth=DEPTH) if n["class"] == "MainWindow"))


def state(app: App, name: str, *layers: list[list]) -> None:
    scenes.state(app, name, *layers, depth=DEPTH)


def window(app: App, size: tuple[int, int] = SIZE) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(split(scenes.H, (1,), "Mapping"))
    scenes.fit(app, part, size)


def tab(app: App, name: str) -> None:
    app.mouse("MainWindow", *scenes.middle(next(b for b in geo(app)[TAB] if b[4] == name)))
    time.sleep(1)


def add_button(g: dict) -> list:
    """The + of Keys: the last button of the bar that holds the keys."""
    x, y, w, h = g["FeatureBar"][0][:4]
    return max((b for b in g["QToolButton"] if x <= b[0] < x + w and y <= b[1] < y + h), key=lambda b: (b[1], b[0]))


def button(g: dict, text: str) -> list:
    return next(b for b in g["QPushButton"] if b[4] == text)


def all_button(g: dict) -> list:
    """The button that goes back to the first map; it also says how many files that has."""
    return next(b for b in g["QToolButton"] if b[4].startswith("All ("))


def setup(app: App) -> None:
    """The Settings tab as it first is (shots/ms_0.png), the list the + opens (ms_1), KEY added (ms_2), the map being made
    (ms_3) and the whole map (ms_4)."""
    tab(app, "Settings")
    app.idle()
    picker = scenes.open_popup(app, "ms_keys", POPUP, scenes.middle(add_button(geo(app))))
    state(app, "ms_1", picker)
    scenes.shut(app)
    state(app, "ms_0")
    app.mouse("MainWindow", *scenes.middle(add_button(geo(app))))
    time.sleep(1)
    app.mouse(POPUP, *scenes.middle(key_row()))
    time.sleep(1)
    state(app, "ms_2")
    app.mouse("MainWindow", *scenes.middle(button(geo(app), "Save and Retrain")))
    while not any(TRAINING in b[4] or READY in b[4] for b in geo(app)["QLabel"]):
        time.sleep(0.2)
    app.shot("ms_3", settle=False, depth=DEPTH, client=app.client_origin(), layers=[])
    deadline = time.monotonic() + TRAIN_TIMEOUT
    while not any(READY in b[4] for b in geo(app)["QLabel"]):
        if time.monotonic() > deadline:
            raise RuntimeError(f"the map was not made within {TRAIN_TIMEOUT:g} s")
        time.sleep(2)
    app.idle()
    time.sleep(6)  # the map of the whole database is drawn, then its groups
    state(app, "ms_4")


def key_row() -> list:
    return next(b for b in record("ms_keys_0")["QTreeItem"] if b[4].split("\t")[0] == KEY)


def menus(app: App, name: str, target: str, spot: tuple[int, int], path: tuple[str, ...]) -> list[list[list]]:
    """The menus from a right-click on `target` down to the one that holds the last item of `path`, each a layer
    (scenes.popups); opened again when a submenu stays shut, a known flake of the menus (scenes.main_menu)."""
    for left in reversed(range(MENU_TRIES)):
        try:
            opened = [scenes.open_popup(app, f"{name}0", scenes.MENU, spot, "right", target)]
            return opened + [scenes.submenu(app, f"{name}{k}", text) for k, text in enumerate(path[:-1], 1)]
        except (RuntimeError, DebugError):
            app.close_menus()
            if not left:
                raise


def choose(app: App, opened: list[list[list]], text: str) -> None:
    """The item `text` of the last of the menus clicked."""
    app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(opened[-1][0][0], text)))
    time.sleep(1)
    app.close_menus()


def laid_out(app: App) -> None:
    """The files of FILES' folder, set by the menu of the GridViewer, in the Map tab: shots/map.png."""
    app.layout(split(scenes.H, (150, 300, 400), "Folder Tree", split(scenes.V, (30, 400), "Search", "GridViewer"), "Mapping"), "justified", 90)
    app.clear_query()
    app.open(photo(FILES), show_viewer=False, wait=2.5)
    app.go("grid.select_all")
    time.sleep(1)
    choose(app, menus(app, "ma_m", "GridView", GRID_SPOT, SET), SET[-1])
    time.sleep(8)
    window(app)
    list_width(app)
    app.go("mapping.frame_selection")
    time.sleep(3)
    state(app, "map")


def list_width(app: App) -> None:
    """The line between the file list and the map dragged until the list is LIST_WIDTH wide."""
    g = geo(app)
    x, y = scenes.middle(g["qt_splithandle_"][0])
    to = x + LIST_WIDTH - g["FileList"][0][2]
    app.mouse("MainWindow", x, y, kind="press")
    app.mouse("MainWindow", to, y, kind="move")
    app.mouse("MainWindow", to, y, kind="release")
    time.sleep(1)
    if abs(geo(app)["FileList"][0][2] - LIST_WIDTH) > 2:
        raise RuntimeError(f"the file list is {geo(app)['FileList'][0][2]} px wide, not {LIST_WIDTH}")


def look(app: App) -> None:
    """The wheel turned ZOOMS notches (shots/ml_z<k>.png), the map dragged with the wheel button (ml_d<k>)."""
    g = geo(app)
    w, h = g[VIEW][0][2:4]
    at = (round(w * 0.6), round(h * 0.45))
    for k in range(1, ZOOMS + 1):
        app.op("wheel", target=VIEW, dy=1, x=at[0], y=at[1])
        time.sleep(0.6)
        state(app, f"ml_z{k}")
    app.mouse(VIEW, *at, button="middle", kind="press")
    for k in range(1, DRAG_STEPS + 1):
        app.mouse(VIEW, at[0] + round(DRAG[0] * k / DRAG_STEPS), at[1] + round(DRAG[1] * k / DRAG_STEPS), button="middle", kind="move")
        time.sleep(0.3)
        state(app, f"ml_d{k}")
    app.mouse(VIEW, at[0] + DRAG[0], at[1] + DRAG[1], button="middle", kind="release")
    app.go("mapping.frame_selection")
    time.sleep(2)


def band(w: float, h: float) -> list[tuple[int, int]]:
    """The points the mouse goes through while it draws BAND in a map of w x h CSS px."""
    (x0, y0), (x1, y1) = BAND
    return [(round(w * (x0 + (x1 - x0) * k / DRAG_STEPS)), round(h * (y0 + (y1 - y0) * k / DRAG_STEPS))) for k in range(DRAG_STEPS + 1)]


def menu_spot(w: float, h: float) -> tuple[int, int]:
    return round(w * MENU_SPOT[0]), round(h * MENU_SPOT[1])


def drill(app: App) -> None:
    """BAND drawn over a part of the map (shots/md_b<k>.png), its files selected (md_1), the menu down to DRILL (md_2..4),
    these files laid out alone (md_5), All clicked (md_back)."""
    w, h = geo(app)[VIEW][0][2:4]
    points, spot = band(w, h), menu_spot(w, h)
    app.mouse(VIEW, *points[0], kind="press")
    for k, point in enumerate(points[1:], 1):
        app.mouse(VIEW, *point, kind="move")
        time.sleep(0.3)
        state(app, f"md_b{k}")
    app.mouse(VIEW, *points[-1], kind="release")
    time.sleep(1)
    state(app, "md_1")
    opened = menus(app, "md_m", VIEW, spot, DRILL)
    for k in range(1, len(opened) + 1):
        state(app, f"md_{k + 1}", *opened[:k])
    app.close_menus()
    choose(app, menus(app, "md_n", VIEW, spot, DRILL), DRILL[-1])  # the menus of before took no click once they were shot
    time.sleep(6)
    app.idle()
    state(app, "md_5")
    app.mouse("MainWindow", *scenes.middle(all_button(geo(app))))
    time.sleep(4)
    state(app, "md_back")


def compose() -> None:
    screen()
    setup_film()
    look_film()
    drill_film()


def screen() -> None:
    """The Map tab: 1 the toolbar, 2 the list of files, 3 the map, 4 the counts at its bottom left."""
    data = record("map")
    px, py, pw, ph = part(data)
    picture, (ox, oy) = around(load("map"), (px, py, pw, ph), SIZE)
    view, files = data[VIEW][0][:4], data["FileList"][0][:4]
    bar = data["MapToolbar"][0][:4]
    counts = next(b for b in data["QLabel"] if b[4].endswith("groups"))[:4]

    def draw(note, box, brace):
        def at(b):
            return (b[0] - ox, b[1] - oy, b[2], b[3])

        note(1, SIZE[0] + 34, at(bar)[1] - 6, at(bar))
        note(2, -34, at(files)[1] + files[3] * 0.4, at(files))
        note(3, SIZE[0] + 34, at(view)[1] + view[3] * 0.4, at(view))
        note(4, at(counts)[0] - 30, SIZE[1] + 34, at(counts))

    annotate(picture, "mapping_screen", 660, draw)


def film(first: str, size: tuple[int, int] = SIZE, grow: bool = False) -> Layers:
    return Layers(first, part(record(first)), size, grow)


def setup_film() -> None:
    """The + of Keys clicked, KEY chosen in its list, Save and Retrain clicked: the map is made, and shows."""
    f = film("ms_0", SETUP_SIZE)
    s = Script(f.spot(SETUP_SIZE[0] * 0.7, SETUP_SIZE[1] * 0.6), MOVE, RING)
    before, picker, added, training, made = (f.add(f"ms_{k}") for k in range(5))
    s.hold(before, FIRST)
    s.click(before, f.middle(add_button(record("ms_0"))))
    s.hold(picker, OPENED)
    s.click(picker, f.inside("ms_1", key_row()))
    s.hold(added, STEP)
    s.click(added, f.middle(button(record("ms_2"), "Save and Retrain")))
    s.hold(training, STEP)
    s.hold(made, LAST)
    mouse_film("mapping_setup", f.frames, s.plan, FPS)


def map_spot(f: Layers, shot: str, x: float, y: float) -> tuple[int, int]:
    """A point of the map (CSS px of it) on the mat."""
    left, top = record(shot)[VIEW][0][:2]
    return f.spot(left + x, top + y)


def look_film() -> None:
    """The map drawn near with the wheel, moved with the wheel button held, and drawn back."""
    f = film("map")
    w, h = record("map")[VIEW][0][2:4]
    x, y = round(w * 0.6), round(h * 0.45)
    whole = f.add("map")
    s = Script(map_spot(f, "map", w * 0.85, h * 0.8), MOVE, RING)
    s.hold(whole, FIRST)
    s.go(whole, map_spot(f, "map", x, y))
    near = [f.add(f"ml_z{k}") for k in range(1, ZOOMS + 1)]
    for frame in near:
        s.hold(frame, NOTCH)
    s.hold(near[-1], STEP)
    for k in range(1, DRAG_STEPS + 1):
        s.go(f.add(f"ml_d{k}"), map_spot(f, "map", x + DRAG[0] * k / DRAG_STEPS, y + DRAG[1] * k / DRAG_STEPS), 0.1)
    s.hold(f.frame_of(f"ml_d{DRAG_STEPS}"), STEP)
    for frame in reversed(near[:-1]):
        s.hold(frame, NOTCH)
    s.hold(whole, STEP)
    s.go(whole, map_spot(f, "map", w * 0.85, h * 0.8))
    mouse_film("mapping_look", f.frames, s.plan, FPS)


def drill_film() -> None:
    """BAND drawn round some photos, DRILL chosen in the menu: these alone; All clicked, and the whole map is back."""
    f = film("map", grow=True)
    w, h = record("map")[VIEW][0][2:4]
    points = [map_spot(f, "map", *point) for point in band(w, h)]
    whole = f.add("map")
    drawn = [f.add(f"md_b{k}") for k in range(1, DRAG_STEPS + 1)]
    chosen, alone, back = f.add("md_1"), f.add("md_5"), f.add("md_back")
    opened = [f.add(f"md_{k}") for k in (2, 3, 4)]
    rest = map_spot(f, "map", w * 0.85, h * 0.8)
    s = Script(rest, MOVE, RING)
    s.hold(whole, FIRST)
    s.go(whole, points[0])
    for frame, point in zip(drawn, points[1:], strict=True):
        s.go(frame, point, 0.1)
    s.hold(chosen, STEP)
    s.click(chosen, map_spot(f, "map", *menu_spot(w, h)))
    for k, (frame, text) in enumerate(zip(opened, DRILL, strict=True)):
        s.hold(frame, OPENED)
        s.click(frame, f.inside(f"md_{k + 2}", scenes.menu_item(record(f"md_{k + 2}")["layers"][k][0], text), k))
    s.hold(alone, LAST)
    s.click(alone, f.middle(all_button(record("md_5"))))
    s.hold(back, STEP)
    s.go(back, rest)
    mouse_film("mapping_drill", f.frames, s.plan, FPS)
