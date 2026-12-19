"""Adding folders: the Add Folder button, the bar of a running collection, the Folder Tree's menus, the database selector."""

import time

from PIL import Image

from wikitools.shoot import scenes
from wikitools.shoot.app import CALL_TIMEOUT, App
from wikitools.shoot.compose import annotate, load, menu, popup_over, record

SHOTS = ["folder_add", "collecting", "folder_menu", "folder_ignore", "folder_db"]
BAR = (0, 0, 212 * 2, 62 * 2)  # the Toolbar above the Folder Tree, 2x px
DB_TOP = 420  # the CSS y in the Folder Tree where the picture of the database selector starts
ITEM_Y = 378  # the CSS y of the marked item inside the Folder Tree's menu
PROGRESS = "ThinProgressBar"
SHOWN = 0.3  # the share of the collection done when the bar is taken: enough of the bar to see
COLLECT_TIMEOUT = 120.0
POLL = 0.3  # s between looks at the bar; the collection moves on in steps several seconds apart


def capture(app: App) -> None:
    scenes.view_main(app)
    scenes.tree_menu(app, "fmenu", 50, 11)
    scenes.tree_menu(app, "smenu", 80, 31)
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


def compose() -> None:
    im = load("view_main")
    bar = im.crop(BAR)

    def add(note, box):
        bx, by, bw, bh = 152, 36, 27, 23
        box(bx - 4, by - 4, bw + 8, bh + 8)
        note(None, bx + bw / 2 + 46, 62 + 24, (bx + bw / 2 + 2, by + bh + 12), k=0.85)

    annotate(bar, "folder_add", 80, add)
    collecting_bar()
    db = im.crop((0, (62 + DB_TOP) * 2, 212 * 2, 620 * 2))

    def base(note, box):
        y, h = 532 - DB_TOP, 19
        for n, (x, w, nx) in enumerate(((7, 19, -22), (31, 20, 78), (54, 151, 196)), 1):
            box(x - 1, y - 2, w + 2, h + 4)
            note(n, nx, 558 - DB_TOP + 30, (x + w / 2, y + h + 10), k=0.85)

    annotate(db, "folder_db", 90, base)
    tree_menu("fmenu", "folder_menu", (0, 0, 560, 1000), 112)
    tree_menu("smenu", "folder_ignore", (0, 0, 600, 1060), 104)


def collecting_bar() -> None:
    """The Toolbar while collecting, its thin bar pointed at from the left: it runs in the gap between two rows of buttons,
    too narrow for a ring or an underline."""
    x, y, _, h = record("collecting")[PROGRESS][0][:4]

    def draw(note):
        note(None, -36, y + h / 2 + 22, (x - 5, y + h / 2))

    annotate(load("collecting").crop(BAR), "collecting", 85, draw)


def tree_menu(shot: str, name: str, corner: tuple[int, int, int, int], item_w: int) -> None:
    """The Folder Tree's menu over its window, one item ringed and pointed at from the right."""
    data = record(f"{shot}_win")
    (cx, cy), (px, py) = data["client"], data["pop"][0][:2]
    x, y = px - cx + 4, py - cy + 4
    window: Image.Image = popup_over(load(f"{shot}_win").crop(corner), menu(f"{shot}_pop_0"), x, y)
    X, Y, W = x / 2, y / 2, window.width / 2

    def draw(note, box):
        box(X + 30, Y + ITEM_Y, item_w, 22)
        note(None, W + 28, Y + ITEM_Y + 11, (X + 39 + item_w, Y + ITEM_Y + 11))

    annotate(window, name, 120, draw)
