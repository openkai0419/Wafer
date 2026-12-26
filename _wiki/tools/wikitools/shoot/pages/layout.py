"""Arranging the window: the grip between two panels dragged; a panel opened from the Panel Menu of the Edit Layout button; a
panel moved in Edit Mode; one panel shown alone and back (Space); the arrangement saved and another one applied from the UI
of the Toolbar. Each film shows the whole window, FILM large."""

import time

from wafer.core.store.workspace import UIPreset
from wikitools.shoot import scenes
from wikitools.shoot.app import DORMANT_PANELS, TREE_DEPTH, App, panels_of, split, widgets
from wikitools.shoot.compose import G, KEY_INK, THEMES, Layers, Script, key_cap, mouse_film, record

SHOTS = ["layout_resize", "layout_show", "layout_edit", "layout_solo", "layout_save"]
H, V = scenes.H, scenes.V
FILM = (678, 470)  # CSS px of the window in the films: the text column less its mat
SIDE = split(V, (54, 386), "Toolbar", "Folder Tree")
GRID = split(V, (24, 416), "Search", "GridViewer")
TREE = split(H, (193, 273, 190), SIDE, GRID, split(V, (220, 220), "FileViewer", "MetaViewer"))
MOVED = split(H, (193, 273, 190), split(V, (54, 216, 166), "Toolbar", "Folder Tree", "MetaViewer"), GRID, "FileViewer")  # MetaViewer below the Folder Tree
GALLERY = split(H, (193, 485), SIDE, GRID)  # the arrangement saved before the film of saving, which applies it
GALLERY_NAME, SAVED_NAME = "Gallery", "UI 1"  # Save current names the first arrangement it saves UI 1
DRAGGED = (0, 20, 40, 60, 80)  # CSS px the grip between the GridViewer and the FileViewer has moved left in each shot
PHOTOS = {"resize": 40, "show": 63, "edit": 36, "solo": 46, "save": 74}  # the photo in the FileViewer of each film: its folder in the GridViewer
EDIT_LAYOUT = 3  # the Edit Layout button: the fourth of the Toolbar's row of icons
SECTION_POPUP = "_SectionPopup"
TOAST = 3.5  # s an info toast stays, and a little more
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu just opened, a step's result, the result
DRAG_STEP, KEY_LIT = 0.12, 0.3  # s: each shot of the drag, a key held


def capture(app: App) -> None:
    resizing(app)
    showing(app)
    editing(app)
    solo(app)
    saving(app)


def main_widgets(app: App, depth: int = TREE_DEPTH) -> dict:
    return widgets(next(n for n in app.tree(depth=depth) if n["class"] == "MainWindow"))


def edit_layout(data: dict) -> list:
    """The Edit Layout button in widgets(): the EDIT_LAYOUT-th button of the Toolbar's row of icons."""
    bar = data["IconButtonBar"][0]
    row = sorted((b for b in data["QPushButton"] if bar[1] <= b[1] + b[3] / 2 < bar[1] + bar[3] and bar[0] <= b[0] < bar[0] + bar[2]), key=lambda b: b[0])
    return row[EDIT_LAYOUT]


def grip(data: dict) -> tuple[float, float]:
    """The middle of the grip between the GridViewer and the FileViewer."""
    grid, viewer = data["GridView"][0], data["ContentViewerWidget"][0]
    return (grid[0] + grid[2] + viewer[0]) / 2, viewer[1] + (data["MainWindow"][0][3] - viewer[1]) / 2


def resizing(app: App) -> None:
    """The grip between the GridViewer and the FileViewer moved left by DRAGGED: shots/rs_<k>.png."""
    if f"rs_{len(DRAGGED) - 1}" in app.taken:
        return
    scenes.film_window(app, TREE, PHOTOS["resize"], FILM)
    for k, d in enumerate(DRAGGED):
        app.layout(split(H, (193, 273 - d, 190 + d), SIDE, GRID, split(V, (220, 220), "FileViewer", "MetaViewer")))
        app.idle()
        scenes.state(app, f"rs_{k}")


def panel_menu(app: App, name: str) -> list[list]:
    """The Panel Menu the Edit Layout button opens, as a layer."""
    return scenes.open_popup(app, name, scenes.MENU, scenes.middle(edit_layout(main_widgets(app))))


def click_item(app: App, layer: list[list], text: str, wait: float = 2.5) -> None:
    """A click on the item `text` of the menu of `layer`; then any menu left open is shut."""
    app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(layer[0][0], text)))
    time.sleep(wait)
    app.idle()
    app.close_menus()


def showing(app: App) -> None:
    """The window (shots/sh_0.png), the Panel Menu of the Edit Layout button (sh_1), and the Log its item opens in a window
    of its own (sh_log), shut again."""
    if "sh_log" in app.taken:
        return
    scenes.film_window(app, TREE, PHOTOS["show"], FILM)
    scenes.shut_window(app, "Log", "panel.toggle_log")
    scenes.state(app, "sh_0")
    menu = panel_menu(app, "sh_m")
    scenes.state(app, "sh_1", menu)
    try:
        click_item(app, menu, "Log")
        if not app.titled("Log"):
            raise RuntimeError("sh_log: the click on Log opened no window")
        app.shot("sh_log", "FloatingWindow")
    finally:
        scenes.shut_window(app, "Log", "panel.toggle_log")


def editing(app: App) -> None:
    """Edit Mode turned on from the Panel Menu (shots/ed_0..2.png), MetaViewer moved below the Folder Tree (ed_3), and Edit
    Mode turned off again (ed_4, ed_5). The arrangement is put back afterwards."""
    if "ed_5" in app.taken:
        return
    scenes.film_window(app, TREE, PHOTOS["edit"], FILM)
    scenes.state(app, "ed_0")
    menu = panel_menu(app, "ed_m1")
    scenes.state(app, "ed_1", menu)
    click_item(app, menu, "Edit Mode")
    scenes.state(app, "ed_2")
    app.layout(MOVED)
    app.idle()
    app.go("win.toggle_layout_mode")
    time.sleep(2)
    scenes.state(app, "ed_3")
    menu = panel_menu(app, "ed_m4")
    scenes.state(app, "ed_4", menu)
    click_item(app, menu, "Edit Mode")
    scenes.state(app, "ed_5")
    if "panel_dock_MetaViewer" not in record("ed_2") or "panel_dock_MetaViewer" in record("ed_5"):
        raise RuntimeError("Edit Mode did not show the names of the panels, or did not end")
    app.layout(TREE)


def solo(app: App) -> None:
    """The window (shots/so_0.png) and the GridViewer alone (so_1), as Space over it shows it."""
    if "so_1" in app.taken:
        return
    scenes.film_window(app, TREE, PHOTOS["solo"], FILM)
    scenes.state(app, "so_0")
    app.go("panel.solo", name="GridViewer")
    time.sleep(2)
    app.idle()
    scenes.state(app, "so_1")
    app.go("panel.solo", name="GridViewer")
    time.sleep(2)
    if not alone(record("so_1")):
        raise RuntimeError("so_1: the GridViewer is not alone")


def saving(app: App) -> None:
    """The saved arrangements below the Toolbar's UI, GALLERY alone (shots/sv_1.png), Save current clicked (sv_2), and
    GALLERY applied (sv_3). The profile's own saved arrangements are put back afterwards."""
    if "sv_3" in app.taken:
        return
    scenes.film_window(app, TREE, PHOTOS["save"], FILM)
    store = app.store()
    kept = store.list_presets(UIPreset)
    for preset in kept:
        store.delete_preset(UIPreset, preset.preset_id)
    sleeping = {p: None for p in DORMANT_PANELS if p not in panels_of(GALLERY)}
    gallery = {"mode": "locked", "tree": {"root": GALLERY, "floating": {}, "collapsed": []}, "dormant": sleeping}
    store.save_preset(UIPreset(preset_id="wiki-gallery-saved", name=GALLERY_NAME, component_states={"layout": gallery}))
    try:
        scenes.state(app, "sv_0", depth=16)
        before = app.open_windows()
        ui = next(b for b in main_widgets(app, 16)["_SectionButton"] if b[4] == "UI")
        opened = scenes.open_popup(app, "sv_a", SECTION_POPUP, scenes.middle(ui))
        scenes.state(app, "sv_1", opened, depth=16)
        save = next(b for b in record(opened[0][0])["QPushButton"] if b[4] == "Save current")
        app.mouse(SECTION_POPUP, *scenes.middle(save))
        time.sleep(TOAST)
        names = [p.name for p in store.list_presets(UIPreset)]
        if SAVED_NAME not in names:
            raise RuntimeError(f"Save current saved no {SAVED_NAME!r}; the saved arrangements are {names}")
        saved = scenes.popups(app, "sv_b", SECTION_POPUP, before)
        scenes.state(app, "sv_2", saved, depth=16)
        app.mouse(SECTION_POPUP, *scenes.middle(preset_row(saved[0][0], GALLERY_NAME)))
        time.sleep(3)
        app.idle()
        shown = scenes.popups(app, "sv_c", SECTION_POPUP, before) if app.open_windows() - before else []
        scenes.state(app, "sv_3", shown, depth=16)
        if alone(record("sv_2")) or record("sv_3")["GridView"][0][2] < record("sv_2")["GridView"][0][2] * 1.5:
            raise RuntimeError(f"sv_3: {GALLERY_NAME} was not applied")
    finally:
        app.close_menus()
        for preset in store.list_presets(UIPreset):
            store.delete_preset(UIPreset, preset.preset_id)
        for preset in kept:
            store.save_preset(preset)
        app.layout(TREE)


def alone(data: dict) -> bool:
    """Whether the GridViewer takes most of the window's width."""
    return data["GridView"][0][2] > FILM[0] * 0.9


def preset_row(shot: str, name: str) -> list:
    """The clickable name of the saved arrangement `name` in a shot of the UI's popup."""
    data = record(shot)
    label = next(b for b in data["ElidingLabel"] if b[4] == name)
    y = label[1] + label[3] / 2
    return next(b for b in data["workspace_text_area"] if b[1] <= y < b[1] + b[3])


def compose() -> None:
    resize_film()
    show_film()
    edit_film()
    solo_film()
    save_film()


def whole(first: str, shots: list[str]) -> tuple[Layers, Script]:
    """A Layers film of the whole window over `shots`, and its Script with the mouse at rest low on the right."""
    film = Layers(first, (0, 0, *FILM), FILM, grow=True)
    for shot in shots:
        film.add(shot)
    s = Script(film.spot(FILM[0] * 0.62, FILM[1] * 0.72), MOVE, RING)
    s.hold(film.frame_of(first), FIRST)
    return film, s


def resize_film() -> None:
    """The grip between the GridViewer and the FileViewer pressed and dragged left: the FileViewer widens."""
    shots = [f"rs_{k}" for k in range(len(DRAGGED))]
    film, s = whole(shots[0], shots)
    s.click(film.frame_of(shots[0]), film.spot(*grip(record(shots[0]))))
    for shot in shots[1:]:
        s.go(film.frame_of(shot), film.spot(*grip(record(shot))), DRAG_STEP)
    s.hold(film.frame_of(shots[-1]), LAST)
    mouse_film("layout_resize", film.frames, s.plan, FPS)


def show_film() -> None:
    """The Edit Layout button clicked, Log clicked in the Panel Menu: the Log opens in a window of its own."""
    film, s = whole("sh_0", ["sh_0", "sh_1"])
    after = film.add("sh_0", "log", popups=False, window="sh_log")
    s.click(film.frame_of("sh_0"), film.middle(edit_layout(record("sh_0"))))
    s.hold(film.frame_of("sh_1"), OPENED)
    s.click(film.frame_of("sh_1"), film.inside("sh_1", scenes.menu_item("sh_m_0", "Log")))
    s.hold(after, LAST)
    mouse_film("layout_show", film.frames, s.plan, FPS)


def title_row(data: dict, panel: str) -> tuple[float, float]:
    """The middle of the row of a panel's name in Edit Mode, a little in from its left."""
    x, y, w, _, _ = data[f"panel_dock_{panel}"][0]
    return x + min(70, w / 3), y + 12


def edit_film() -> None:
    """Edit Mode turned on, MetaViewer's name dragged below the Folder Tree, Edit Mode turned off."""
    film, s = whole("ed_0", [f"ed_{k}" for k in range(6)])
    s.click(film.frame_of("ed_0"), film.middle(edit_layout(record("ed_0"))))
    s.hold(film.frame_of("ed_1"), OPENED)
    s.click(film.frame_of("ed_1"), film.inside("ed_1", scenes.menu_item("ed_m1_0", "Edit Mode")))
    s.hold(film.frame_of("ed_2"), STEP)
    start = film.spot(*title_row(record("ed_2"), "MetaViewer"))
    tree = record("ed_2")["panel_dock_Folder Tree"][0]
    s.click(film.frame_of("ed_2"), start)
    s.go(film.frame_of("ed_2"), film.spot(tree[0] + tree[2] / 2, tree[1] + tree[3] - 50), 1.0)
    s.hold(film.frame_of("ed_3"), STEP)
    s.click(film.frame_of("ed_3"), film.middle(edit_layout(record("ed_3"))))
    s.hold(film.frame_of("ed_4"), OPENED)
    s.click(film.frame_of("ed_4"), film.inside("ed_4", scenes.menu_item("ed_m4_0", "Edit Mode")))
    s.hold(film.frame_of("ed_5"), LAST)
    mouse_film("layout_edit", film.frames, s.plan, FPS)


def solo_film() -> None:
    """The mouse goes over the GridViewer; Space shows it alone, Space again shows every panel. The Space key below lights
    while it is pressed."""
    film, s = whole("so_0", ["so_0", "so_1"])
    grid = record("so_0")["GridView"][0]
    over = film.spot(grid[0] + grid[2] * 0.55, grid[1] + grid[3] * 0.45)
    s.go(film.frame_of("so_0"), over)
    s.plan.append(s.plan[-1]._replace(frame=film.frame_of("so_0"), start=over, seconds=KEY_LIT, lit=True))
    s.hold(film.frame_of("so_1"), LAST)
    s.plan.append(s.plan[-1]._replace(frame=film.frame_of("so_1"), seconds=KEY_LIT, lit=True))
    s.hold(film.frame_of("so_0"), LAST)
    caps = {theme: {lit: key_cap("Space", lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}

    def space(frame, theme, move, j, m):
        cap = caps[theme][move.lit]
        frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM[1] + 13) * 2), cap)

    mouse_film("layout_solo", film.frames, s.plan, FPS, space)


def save_film() -> None:
    """The Toolbar's UI clicked, Save current clicked: UI 1 joins the saved arrangements; Gallery clicked: the window takes
    its arrangement."""
    film, s = whole("sv_0", ["sv_0", "sv_1", "sv_2", "sv_3"])
    s.click(film.frame_of("sv_0"), film.middle(next(b for b in record("sv_0")["_SectionButton"] if b[4] == "UI")))
    s.hold(film.frame_of("sv_1"), OPENED)
    save = next(b for b in record("sv_a_0")["QPushButton"] if b[4] == "Save current")
    s.click(film.frame_of("sv_1"), film.inside("sv_1", save))
    s.hold(film.frame_of("sv_2"), STEP)
    s.click(film.frame_of("sv_2"), film.inside("sv_2", preset_row("sv_b_0", GALLERY_NAME)))
    s.hold(film.frame_of("sv_3"), LAST)
    mouse_film("layout_save", film.frames, s.plan, FPS)
