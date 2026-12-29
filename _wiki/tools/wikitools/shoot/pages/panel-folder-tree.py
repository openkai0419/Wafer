"""The Folder Tree panel, over a source folder of its own (TRIPS) that the shoot adds and takes away: folders opened one at a
time and all at once, a folder renamed, and the menu of a folder."""

import shutil
import time

from wikitools.shoot import photos, scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import KEY_INK, THEMES, G, Layers, Script, key_cap, mouse_film, record, save
from wikitools.shoot.pages.folders import FILM_LAYOUT, FILM_SIZE, row_of, settings, tree_row, wait_tree

SHOTS = ["ftree_expand", "ftree_rename", "ftree_menu"]
TRIPS = photos.ROOT / "Trips"  # a source folder of this page alone
FOLDERS = {"2025/Coast": "2024 Coast", "2025/Mountains": "2025 Mountains", "2026/City": "2025 City", "2026/Flowers": "2025 Flowers"}  # its folders, and where their photos come from
EACH = 3  # photos in each
OLD, NEW = "Flowers", "Garden"
EDITOR = "QLineEdit"  # the name open for typing, the only text field of FILM_LAYOUT
ARROW = 9  # CSS px from a folder's row to the middle of the arrow at its left
FPS, FIRST, MOVE, RING, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.9, 2.0  # s: the first picture, a move of the mouse, a click's ring, a step's result, the end
PER_KEY, KEY_TIME, EDITING = 0.16, 0.35, 0.7  # s: each letter typed, a key pressed, the name open for typing
SETTLE = 1.2  # s from an action to its shot


def capture(app: App) -> None:
    if "tm_1" in app.taken:
        return
    app.stop()
    files()
    db = settings()
    db.remove_parent_folder(str(TRIPS))  # left by a shoot that was stopped
    if not db.add_parent_folder(str(TRIPS)):
        raise RuntimeError(f"could not add {TRIPS}")
    try:
        app.start(app.scale)
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(FILM_LAYOUT, "justified", 90)
        app.clear_query()
        app.idle()
        opening(app)
        renaming(app)
        menu(app)
    finally:  # the Viewer last: the shots may have stopped because it hangs
        settings().remove_parent_folder(str(TRIPS))
        shutil.rmtree(TRIPS, ignore_errors=True)
        app.close_menus()


def files() -> None:
    if TRIPS.exists():
        shutil.rmtree(TRIPS)
    for name, source in FOLDERS.items():
        folder = TRIPS / name
        folder.mkdir(parents=True)
        for photo in sorted((photos.PHOTOS / source).glob("photo_*.jpg"), key=photos.number)[:EACH]:
            shutil.copy2(photo, folder / photo.name)


def click_row(app: App, folder: str, button: str = "left") -> None:
    app.mouse("LazyFolderTreeView", *scenes.middle(tree_row(app, folder)), button=button)
    time.sleep(SETTLE)
    app.idle()


def arrow(app: App, folder: str, modifiers: str = "") -> None:
    """A click on the arrow left of a folder's row."""
    x, y, _, h = tree_row(app, folder)
    app.mouse("LazyFolderTreeView", x - ARROW, round(y + h / 2), modifiers=modifiers)
    time.sleep(SETTLE)
    app.idle()


def opening(app: App) -> None:
    """TRIPS chosen (shots/ex_0.png), its arrow clicked (ex_1) and clicked again (ex_2), then clicked with Shift: every folder
    in it opens (ex_3)."""
    click_row(app, TRIPS.name)
    scenes.state(app, "ex_0")
    arrow(app, TRIPS.name)
    wait_tree(app, "2025", True)
    scenes.state(app, "ex_1")
    arrow(app, TRIPS.name)
    wait_tree(app, "2025", False)
    scenes.state(app, "ex_2")
    arrow(app, TRIPS.name, "shift")
    wait_tree(app, OLD, True)
    time.sleep(SETTLE)
    scenes.state(app, "ex_3")


def renaming(app: App) -> None:
    """OLD chosen (shots/rn_0.png), F2 pressed (rn_1), NEW typed letter by letter (rn_k<k>) and Enter pressed (rn_2)."""
    click_row(app, OLD)
    scenes.state(app, "rn_0")
    app.key("F2", target="LazyFolderTreeView")
    time.sleep(SETTLE)
    editing(app, "rn_1")
    for k, letter in enumerate(NEW, 1):
        app.op("type_text", target=EDITOR, text=letter)
        time.sleep(0.3)
        editing(app, f"rn_k{k}")
    app.key("Return", target=EDITOR)
    wait_tree(app, NEW, True)
    time.sleep(3)
    app.idle()
    scenes.state(app, "rn_2")


def editing(app: App, name: str) -> None:
    """A shot while the name has the caret, whose blinking never settles."""
    app.shot(name, settle=False, client=app.client_origin(), layers=[])


def menu(app: App) -> None:
    """The menu of a folder, right-clicked: shots/tm_1.png."""
    click_row(app, "2025")
    opened = scenes.open_popup(app, "tm_m", scenes.MENU, scenes.middle(tree_row(app, "2025")), "right", "LazyFolderTreeView")
    scenes.state(app, "tm_1", opened)
    app.close_menus()


def compose() -> None:
    expand_film()
    rename_film()
    menu_still()


def tree_film(first: str, size: tuple[int, int] = FILM_SIZE) -> tuple[Layers, float, float]:
    x, y = record(first)["LazyFolderTreeView"][0][:2]
    return Layers(first, (x, y, *size), size), x, y


def below(caps: dict[int, str]):
    """The key pressed in a frame, lit below the film: {frame: key}."""

    def draw(frame, theme, move, j, m):
        if text := caps.get(move.frame):
            cap = key_cap(text, move.lit, *KEY_INK[theme])
            frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM_SIZE[1] + 13) * 2), cap)

    return draw


def expand_film() -> None:
    """The arrow of TRIPS clicked twice, then with Shift: every folder in it opens."""
    film, x, y = tree_film("ex_0")
    frames = [film.add(f"ex_{k}") for k in range(4)]
    s = Script(film.spot(x + FILM_SIZE[0] * 0.6, y + FILM_SIZE[1] * 0.6), MOVE, RING)
    rx, ry, _, rh, _ = row_of(record("ex_0"), TRIPS.name)
    at = film.spot(rx - ARROW, ry + rh / 2)
    for k in range(3):
        s.hold(frames[k], FIRST if not k else STEP)
        if k == 2:
            s.plan.append(s.plan[-1]._replace(frame=frames[2], seconds=KEY_TIME, lit=True))
        s.click(frames[k], at)
    s.hold(frames[3], LAST)
    mouse_film("ftree_expand", film.frames, s.plan, FPS, below({frames[2]: "Shift"}))


def rename_film() -> None:
    """OLD clicked, F2 pressed, NEW typed and Enter pressed: the folder has its new name."""
    film, x, y = tree_film("ex_3")
    start, before, opened = film.add("ex_3"), film.add("rn_0"), film.add("rn_1")
    typed = [film.add(f"rn_k{k}") for k in range(1, len(NEW) + 1)]
    after = film.add("rn_2")
    s = Script(film.spot(x + FILM_SIZE[0] * 0.6, y + FILM_SIZE[1] * 0.6), MOVE, RING)
    s.hold(start, FIRST)
    rx, ry, rw, rh, _ = row_of(record("ex_3"), OLD)
    s.click(start, film.spot(rx + rw / 2, ry + rh / 2))
    s.hold(before, STEP)
    s.plan.append(s.plan[-1]._replace(frame=before, seconds=KEY_TIME, lit=True))
    s.hold(opened, EDITING)
    for frame in typed:
        s.hold(frame, PER_KEY)
    s.hold(typed[-1], EDITING)
    s.plan.append(s.plan[-1]._replace(frame=typed[-1], seconds=KEY_TIME, lit=True))
    s.hold(after, LAST)
    mouse_film("ftree_rename", film.frames, s.plan, FPS, below({before: "F2", typed[-1]: "Enter"}))


def menu_still() -> None:
    """The Folder Tree with the menu of a folder, as tall as the menu needs."""
    data = record("tm_1")
    x, y = data["LazyFolderTreeView"][0][:2]
    (cx, cy), rect = data["client"], data["layers"][0][1]
    size = (round((rect[2] - cx) / 2 - x) + 16, round((rect[3] - cy) / 2 - y) + 16)
    film = Layers("tm_1", (x, y, *size), size)
    film.add("tm_1")
    for theme in THEMES:
        save(film.frames(theme)[0], f"ftree_menu{theme}")
