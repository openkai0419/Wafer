"""Adding folders: the Add Folder button, the bar of a running collection, the Folder Tree's menus, the Database Manager, the
database selector."""

import time

from PIL import Image

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import CALL_TIMEOUT, App, widgets
from wikitools.shoot.compose import MARGIN, G, annotate, around, load, menu, popup_over, record, scene

SHOTS = ["folder_add", "collecting", "folder_menus", "db_manager", "folder_db"]
TOOLBAR = ("WorkspaceToolbarWidget", "IconButtonBar")  # the Toolbar above the Folder Tree: its two rows of buttons
DB_TOP = 420  # the CSS y in the Folder Tree where the picture of the database selector starts
ITEM_Y = 378  # the CSS y of the marked item inside the Folder Tree's menu
PROGRESS = "ThinProgressBar"
SHOWN = 0.3  # the share of the collection done when the bar is taken: enough of the bar to see
COLLECT_TIMEOUT = 120.0
MENUS_GAP = 28  # CSS px between the two windows of the Folder Tree's menus
FOOD_ROW = 71  # the CSS y of 2024 Food in the Folder Tree: its photos lie dark beside the menu, under the white arrow 2
DB_MANAGER = (1000, 1400)  # the Database Manager's floating window on the screen, frame included
PATTERN = "*.tmp"  # typed into the Ignore Patterns of the Database Manager for its picture, never saved
GROUPS = ("Source Folders", "Ignored Folders", "Ignore Patterns")
DB_DEPTH = 20  # the lists of the Database Manager sit about 16 levels below its window; their rows hold paths to rewrite
POLL = 0.3  # s between looks at the bar; the collection moves on in steps several seconds apart


def capture(app: App) -> None:
    scenes.view_main(app)
    scenes.tree_menu(app, "fmenu", 50, 11)
    scenes.tree_menu(app, "smenu", 80, FOOD_ROW)
    database_manager(app)
    collecting(app)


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
    """The Toolbar of a shot with its margin (around), and the window's CSS px where the picture starts."""
    g = record(shot)
    (x, y, w, _), (_, by, _, bh) = (g[name][0][:4] for name in TOOLBAR)
    return around(load(shot), (x, y, w, by + bh - y)), x - MARGIN, y - MARGIN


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
    db = around(load("view_main"), (x, top, w, column[1] + column[3] - top))
    ox, oy = x - MARGIN, top - MARGIN

    def base(note, box):
        y, h = 532 + 62 - oy, 19
        for n, (bx, bw, nx) in enumerate(((7, 19, -22), (31, 20, 78), (54, 151, 196)), 1):
            ring = (bx - ox - 1, y - 2, bw + 2, h + 4)
            box(*ring)
            note(n, nx - ox, 558 + 62 - oy + 30, ring)

    annotate(db, "folder_db", 90, base)
    tree_menus()
    manager()


def collecting_bar() -> None:
    """The Toolbar while collecting, its thin bar pointed at from the left: it runs in the gap between two rows of buttons,
    too narrow for a ring or an underline."""
    bar, ox, oy = toolbar("collecting")
    x, y, w, h = record("collecting")[PROGRESS][0][:4]

    def draw(note):
        note(None, -48, y - oy + h / 2 - 15.5, (x - ox, y - oy, w, h))

    annotate(bar, "collecting", 85, draw)


def with_menu(shot: str, corner: tuple[int, int]) -> tuple[Image.Image, float, float]:
    """The Folder Tree's menu over the window's top left, `corner` CSS px of it shown with the margin past its edge, and the
    menu's top left in CSS px of the picture."""
    data = record(f"{shot}_win")
    (cx, cy), (px, py) = data["client"], data["pop"][0][:2]
    x, y = px - cx + 4 + MARGIN * 2, py - cy + 4 + MARGIN * 2
    part = (0, 0, corner[0] - MARGIN, corner[1] - MARGIN)
    return popup_over(around(load(f"{shot}_win"), part), menu(f"{shot}_pop_0"), x, y), x / 2, y / 2


def tree_menus() -> None:
    """The menus of a parent folder (1, Remove from view) and of a folder in it (2, Ignore this folder) side by side, each
    item ringed and pointed at from the outer side."""
    (a, ax, ay), (b, bx, by) = with_menu("fmenu", (280, 500)), with_menu("smenu", (300, 570))
    left, right = G, G + a.width // 2 + MENUS_GAP
    w, h = right + b.width // 2 + G, G + max(a.height, b.height) // 2 + G

    def draw(p):
        for n, (x, y, item_w, side) in enumerate(((left + ax, G + ay, 112, -1), (right + bx, G + by, 104, 1)), 1):
            ring_x, ring_y = x + 30, y + ITEM_Y
            ring = (ring_x, ring_y, item_w, 22)
            pen.loop(p, *ring, 120 + n)
            pen.note(p, n, G / 2 if side < 0 else w - G / 2, ring_y + 11 - 15.5, ring, 130 + n)

    scene("folder_menus", w, h, [(a, left, G), (b, right, G)], draw, 120)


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
