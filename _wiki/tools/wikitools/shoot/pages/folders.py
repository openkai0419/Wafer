"""Adding folders: the Add Folder button, the Folder Tree's menus, the database selector."""

from PIL import Image

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, menu, popup_over, record

SHOTS = ["folder_add", "folder_menu", "folder_ignore", "folder_db"]
BAR = (0, 0, 212 * 2, 62 * 2)  # the Toolbar above the Folder Tree, 2x px
DB_TOP = 420  # the CSS y in the Folder Tree where the picture of the database selector starts
ITEM_Y = 378  # the CSS y of the marked item inside the Folder Tree's menu


def capture(app: App) -> None:
    scenes.view_main(app)
    scenes.tree_menu(app, "fmenu", 50, 11)
    scenes.tree_menu(app, "smenu", 80, 31)


def compose() -> None:
    im = load("view_main")
    bar = im.crop(BAR)

    def add(note, box):
        bx, by, bw, bh = 152, 36, 27, 23
        box(bx - 4, by - 4, bw + 8, bh + 8)
        note(None, bx + bw / 2 + 46, 62 + 24, (bx + bw / 2 + 2, by + bh + 12), k=0.85)

    annotate(bar, "folder_add", 80, add)
    db = im.crop((0, (62 + DB_TOP) * 2, 212 * 2, 620 * 2))

    def base(note, box):
        y, h = 532 - DB_TOP, 19
        for n, (x, w, nx) in enumerate(((7, 19, -22), (31, 20, 78), (54, 151, 196)), 1):
            box(x - 1, y - 2, w + 2, h + 4)
            note(n, nx, 558 - DB_TOP + 30, (x + w / 2, y + h + 10), k=0.85)

    annotate(db, "folder_db", 90, base)
    tree_menu("fmenu", "folder_menu", (0, 0, 560, 1000), 112)
    tree_menu("smenu", "folder_ignore", (0, 0, 600, 1060), 104)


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
