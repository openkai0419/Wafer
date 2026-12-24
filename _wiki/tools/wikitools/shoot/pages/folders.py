"""Adding folders: the Add Folder button, the bar of a running collection, a folder ignored and a parent folder removed in
the Folder Tree, the Database Manager, the buttons and selector of databases."""

import shutil
import time

from wafer.core.common.paths import profile_data_root
from wafer.core.db.setting_db import SettingDB
from wikitools.shoot import photos, scenes
from wikitools.shoot.app import CALL_TIMEOUT, DATABASE, PROFILE, App, split, widgets
from wikitools.shoot.compose import Layers, Script, annotate, around, load, mouse_film, record

SHOTS = ["folder_add", "collecting", "folder_remove", "folder_ignore", "db_manager", "folder_db_add", "folder_db_switch", "folder_db_delete"]
TOOLBAR = ("WorkspaceToolbarWidget", "IconButtonBar")  # the Toolbar above the Folder Tree: its two rows of buttons
DB_TOP = 420  # the CSS y in the Folder Tree where the picture of the database selector starts
PROGRESS = "ThinProgressBar"
SHOWN = 0.3  # the share of the collection done when the bar is taken: enough of the bar to see
COLLECT_TIMEOUT = 120.0
DB_MANAGER = (1000, 1400)  # the Database Manager's floating window on the screen, frame included
PATTERN = "*.tmp"  # typed into the Ignore Patterns of the Database Manager for its picture, never saved
GROUPS = ("Source Folders", "Ignored Folders", "Ignore Patterns")
DB_DEPTH = 20  # the lists of the Database Manager sit about 16 levels below its window; their rows hold paths to rewrite
DB_PARTS = {"folder_db_add": (7, 19, -22), "folder_db_delete": (31, 20, 78), "folder_db_switch": (54, 151, 196)}  # the + , the - and the selector: x, width and the arrow's start (CSS px)
POLL = 0.3  # s between looks at the bar; the collection moves on in steps several seconds apart
EXTRA = photos.ROOT / "Camera"  # a second parent folder, added for the films that take folders out and removed by them
EXTRA_FOLDERS = {"2026 Spring": "2025 Flowers", "2026 Summer": "2024 Coast"}  # its folders, and where their photos come from
EXTRA_PHOTOS = 4  # photos in each of its folders
IGNORED = "2026 Summer"
FILM_SIZE = (678, 470)  # CSS px of the films (the text column less its mat): the Folder Tree and the left of the GridViewer, wide enough for the question
FILM_LAYOUT = split(scenes.H, (200, 760), "Folder Tree", "GridViewer")
FPS, FIRST, MOVE, RING, OPENED, LAST = 30, 1.2, 0.6, 0.18, 0.6, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu or window just opened, the result


def capture(app: App) -> None:
    scenes.view_main(app)
    database_manager(app)
    collecting(app)
    taking_out(app)


def bar_state(app: App) -> tuple[int, int]:
    """How much of the collection the bar shows as done, and of how much."""
    value, maximum = (app.session.call("get_property", {"name": PROGRESS, "prop": prop}, None, CALL_TIMEOUT) for prop in ("value", "maximum"))
    return value, maximum


def collecting(app: App) -> None:
    """The window while every collector runs again over the photos (Recollect › This Database › All collector), once the
    bar has filled SHOWN of its length: shots/collecting.png. Waits for the collection to end before going on."""
    if "collecting" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, dormant=False)
    app.go("file.recollect.db.reset_all")
    if not scenes.wait_menu(app):
        raise RuntimeError("Recollect All asked nothing")
    app.op("modal_click", text="Recollect")
    deadline = time.monotonic() + COLLECT_TIMEOUT
    while True:
        value, maximum = bar_state(app)
        if maximum and value >= SHOWN * maximum:
            break
        if time.monotonic() > deadline:
            raise RuntimeError(f"the bar of the collection did not reach {SHOWN:.0%} within {COLLECT_TIMEOUT:g}s (last {value} / {maximum})")
        time.sleep(POLL)
    app.shot("collecting", settle=False)
    app.idle()


def database_manager(app: App) -> None:
    """The Database Manager in its own window with a pattern typed into Ignore Patterns, then reverted: shots/db_manager.png."""
    if "db_manager" in app.taken:
        return
    app.at_scale(2.0)
    app.go("setting.database_manager")
    time.sleep(2)
    app.idle()
    app.size_window("Database Manager", *DB_MANAGER)
    window = next(n for n in app.tree(depth=DB_DEPTH) if n["class"] == "FloatingWindow" and n["text"] == "Database Manager")
    parts = widgets(window)
    x, y, w, h = inside(parts["folder_add_btn"], next(g for g in parts["QGroupBox"] if g[4] == "Ignore Patterns"))
    app.mouse("FloatingWindow", x + w // 2, y + h // 2)
    if not scenes.wait_menu(app):
        raise RuntimeError("the + of Ignore Patterns asked nothing")
    app.op("modal_input", field="Please enter text...", value=PATTERN)
    app.op("modal_click", text="OK")
    time.sleep(1)
    app.shot("db_manager", "FloatingWindow", depth=DB_DEPTH)
    x, y, w, h = parts["cancel_btn"][0][:4]
    app.mouse("FloatingWindow", x + w // 2, y + h // 2)
    time.sleep(0.5)
    app.go("setting.database_manager")
    time.sleep(1)


def inside(boxes: list[list], group: list) -> list:
    """The one of `boxes` [x, y, w, h, text] that lies in `group`."""
    gx, gy, gw, gh = group[:4]
    return next(b[:4] for b in boxes if gx <= b[0] and b[0] + b[2] <= gx + gw and gy <= b[1] and b[1] + b[3] <= gy + gh)


def toolbar(shot: str) -> tuple:
    """The Toolbar of a shot (around), and the window's CSS px where the picture starts."""
    g = record(shot)
    (x, y, w, _), (_, by, _, bh) = (g[name][0][:4] for name in TOOLBAR)
    bar, (ox, oy) = around(load(shot), (x, y, w, by + bh - y))
    return bar, ox, oy


def compose() -> None:
    bar, ox, oy = toolbar("view_main")

    def add(note, box):
        ring = (148 - ox, 32 - oy, 35, 31)
        box(*ring)
        note(None, ring[0] + ring[2] / 2 + 30, ring[1] + ring[3] + 36, ring)

    annotate(bar, "folder_add", 80, add)
    collecting_bar()
    g = record("view_main")
    x, _, w, _ = g["LazyFolderTreeView"][0][:4]
    column = next(b for b in g["GripSplitter"] if b[0] == x and b[2] == w)
    top = 62 + DB_TOP
    db, (ox, oy) = around(load("view_main"), (x, top, w, column[1] + column[3] - top))

    for name, part in DB_PARTS.items():
        annotate(db, name, 90, db_part(part, ox, oy))
    manager()
    out_film("folder_ignore", "ig", IGNORED, "Ignore this folder", "Ignore")
    out_film("folder_remove", "rm", EXTRA.name, "Remove from view", "Remove")


def db_part(part: tuple[int, int, int], ox: float, oy: float):
    """The drawing of one part below the Folder Tree, ringed and pointed at from below: x, width and the arrow's start."""
    bx, bw, nx = part
    ring = (bx - ox - 1, 532 + 62 - oy - 2, bw + 2, 19 + 4)

    def draw(note, box):
        box(*ring)
        note(None, nx - ox, 558 + 62 - oy + 30, ring)

    return draw


def collecting_bar() -> None:
    """The Toolbar while collecting, its thin bar pointed at from the left: it runs in the gap between two rows of buttons,
    too narrow for a ring or an underline."""
    bar, ox, oy = toolbar("collecting")
    x, y, w, h = record("collecting")[PROGRESS][0][:4]

    def draw(note):
        note(None, -48, y - oy + h / 2 - 15.5, (x - ox, y - oy, w, h))

    annotate(bar, "collecting", 85, draw)


def manager() -> None:
    """The Database Manager: its three lists (1-3) marked along the right edge, Save (4) ringed."""
    im = load("db_manager")
    data = record("db_manager")
    w, h = im.width / 2, im.height / 2
    groups = {g[4]: g for g in data["QGroupBox"]}

    def draw(note, box, brace):
        for n, title in enumerate(GROUPS, 1):
            _, y, _, gh, _ = groups[title]
            brace(n, "right", w, y + 3, y + gh - 3)
        x, y, bw, bh, _ = data["save_btn"][0]
        ring = (x - 3, y - 3, bw + 6, bh + 6)
        box(*ring)
        note(4, x - 24, h + 18, ring)

    annotate(im, "db_manager", 150, draw)


def settings() -> SettingDB:
    return SettingDB(str(photos.profile_setup.settings_db_path(profile_data_root(PROFILE), DATABASE)))


def make_extra() -> None:
    """EXTRA with EXTRA_PHOTOS photos in each of its folders, copied from the Photos folder, and known to the profile."""
    for name, source in EXTRA_FOLDERS.items():
        folder = EXTRA / name
        folder.mkdir(parents=True, exist_ok=True)
        for photo in sorted((photos.PHOTOS / source).glob("photo_*.jpg"), key=photos.number)[:EXTRA_PHOTOS]:
            if not (folder / photo.name).exists():
                shutil.copy2(photo, folder / photo.name)
    if not settings().add_parent_folder(str(EXTRA)):
        raise RuntimeError(f"could not add {EXTRA}")


def row_of(data: dict, text: str) -> list:
    """The row of the Folder Tree named `text` in a shot's record: [x, y, w, h, texts] in the window."""
    row = next((b for b in data.get("QTreeItem", []) if b[4].split("\t")[0] == text), None)
    if row is None:
        raise RuntimeError(f"the Folder Tree shows no {text!r}: {[b[4] for b in data.get('QTreeItem', [])]}")
    return row


def tree_row(app: App, text: str) -> list:
    """The row of the Folder Tree named `text`, in the tree."""
    data = app.geo()
    x, y, w, h, _ = row_of(data, text)
    tree = data["LazyFolderTreeView"][0]
    return [x - tree[0], y - tree[1], w, h]


def taking_out(app: App) -> None:
    """EXTRA added and opened in the Folder Tree (shots/ig_0.png); its IGNORED right-clicked (ig_1), Ignore this folder chosen
    (ig_2) and Ignore clicked (ig_3); then EXTRA right-clicked (rm_1), Remove from view chosen (rm_2) and Remove clicked (rm_3).
    The profile then knows the Photos folder alone again, and ignores nothing."""
    if "rm_3" in app.taken:
        return
    app.stop()
    make_extra()
    try:
        app.start(app.scale)
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(FILM_LAYOUT, "justified", 90)
        app.clear_query()
        app.idle()
        extra = tree_row(app, EXTRA.name)
        app.mouse("LazyFolderTreeView", *scenes.middle(extra))
        time.sleep(1)
        app.key("Right")
        time.sleep(1.5)
        app.idle()
        for step, folder, item, button in (("ig", IGNORED, "Ignore this folder", "Ignore"), ("rm", EXTRA.name, "Remove from view", "Remove")):
            scenes.state(app, f"{step}_0")
            menu = scenes.open_popup(app, f"{step}_m", scenes.MENU, scenes.middle(tree_row(app, folder)), "right", "LazyFolderTreeView")
            scenes.state(app, f"{step}_1", menu)
            app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(menu[0][0], item)))
            if not scenes.wait_menu(app):
                raise RuntimeError(f"{item} asked nothing")
            scenes.state(app, f"{step}_2", scenes.dialog(app, f"{step}_ask", "ConfirmDialog"))
            app.op("modal_click", text=button)
            time.sleep(1.5)
            app.idle()
            scenes.state(app, f"{step}_3")
    finally:
        db = settings()
        for path in db.get_all_ignore_folders():
            db.remove_ignore_folder(path)
        db.remove_parent_folder(str(EXTRA))
        app.close_menus()


def out_film(name: str, step: str, folder: str, item: str, button: str) -> None:
    """A folder right-clicked, `item` chosen in its menu and `button` clicked in the question: the folder leaves the tree."""
    data = record(f"{step}_0")
    x, y = data["LazyFolderTreeView"][0][:2]
    film = Layers(f"{step}_0", (x, y, *FILM_SIZE), FILM_SIZE)
    s = Script(film.spot(x + FILM_SIZE[0] * 0.7, y + FILM_SIZE[1] * 0.6), MOVE, RING)
    question = f"{step}_ask"
    before, menu = film.add(f"{step}_0"), film.add(f"{step}_1")
    ask = film.add(f"{step}_2", popups=False, window=question)  # in the middle: where it opens runs out of the film
    after = film.add(f"{step}_3")
    s.hold(before, FIRST)
    s.click(before, film.middle(row_of(data, folder)))
    s.hold(menu, OPENED)
    s.click(menu, film.inside(f"{step}_1", scenes.menu_item(record(f"{step}_1")["layers"][0][0], item)))
    s.hold(ask, OPENED)
    s.click(ask, film.in_window(question, next(b for b in record(question)["QPushButton"] if b[4] == button)))
    s.hold(after, LAST)
    mouse_film(name, film.frames, s.plan, FPS)
