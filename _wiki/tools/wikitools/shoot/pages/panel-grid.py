"""The GridViewer panel: the whole window with its parts named, the sort button, the five layouts, the film of the row height."""

import time

from PIL import Image, ImageDraw

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, MEDIA, THEMES, annotate, cursor, font, load, mask, mat, poster, record, video
from wikitools.shoot.frame import viewer

LAYOUTS = ("justified", "masonry", "multiSpan", "bento", "spiral")
SHOTS = ["overview", "sort", *(f"layout_{n}" for n in LAYOUTS), "zoom"]
GALLERY = split(scenes.H, (292, 666), split(scenes.V, (54, 556), "Toolbar", "Folder Tree"), split(scenes.V, (24, 580), "Search", "GridViewer"))
LAYOUT_SHOT = (1328, 1160)  # the GridViewer's top left kept from each layout shot, 2x px
LAYOUT_PAGE = (1300, 1080)
# the film: one shot per notch of Ctrl+wheel, shown at these times (s) with this direction
# (s, notch): each notch scales the rows by 1.1; 3 out, 5 in and 2 out end near the row height the film starts at
NOTCHES = [(round(1.5 + 0.2 * k, 3), -1) for k in range(3)] + [(round(4.1 + 0.2 * k, 3), 1) for k in range(5)] + [(round(7.98 + 0.2 * k, 3), -1) for k in range(2)]
WHEEL_AT = (670, 325)  # CSS px in the window
FILM = (0.7, 9.6, 30)  # start, end (s) and frames per second
FILM_CROP = (305, 0, 676, 480)  # the part of the window the film shows, CSS px
SHOWN_AFTER = 0.03  # a notch shows on the screen this long after it is turned
KEY_LIT = 0.24  # how long the wheel of the key picture stays lit after a notch
BG = "#1e1e1e"
SEARCH_FIELD = "Enter search terms..."


def capture(app: App) -> None:
    scenes.windows(app, "big_standard")
    if "zoom_00" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    scenes.scope(app, scenes.STANDARD, 18, every_folder=True)
    app.layout(scenes.STANDARD, "justified", 100)
    app.top()
    app.shot("overview")
    scenes.scope(app, scenes.STANDARD, 63, every_folder=True)
    for name in LAYOUTS:
        app.layout(GALLERY, name, 130)
        app.top()
        app.shot(f"layout_{name}")
    scenes.scope(app, scenes.STANDARD, 4, every_folder=True)
    app.layout(GALLERY, "justified", 170)
    app.top()
    grid = app.geo()["GridView"][0][:4]

    def grab(k):
        app.idle()
        time.sleep(0.4)
        app.shot(f"zoom_{k:02d}")

    grab(0)
    for k, (_, dy) in enumerate(NOTCHES, 1):
        app.op("wheel", target="GridView", dy=dy, x=WHEEL_AT[0] - grid[0], y=WHEEL_AT[1] - grid[1], modifiers="Ctrl")
        time.sleep(0.5)
        grab(k)
    app.record("zoom", {"notches": NOTCHES, "at": WHEEL_AT, "grid": grid})


def compose() -> None:
    overview()
    sort()
    for name in LAYOUTS:
        layout(name)
    for theme in THEMES:
        film(theme)


def overview() -> None:
    """The grid page's own whole window, with the names of its parts."""
    g = record("big_standard")
    k = 880 / g["MainWindow"][0][2]
    im = viewer("big_standard", 880, 578)
    dy = round(31 * k)
    w, h = im.width / 2, im.height / 2

    def at(name):
        return [v * k + (dy if i == 1 else 0) for i, v in enumerate(g[name][0][:4])]

    def draw(note, box, brace, under, hooked):
        x, _, bw, _ = at("GridView")
        brace(1, "bottom", h, x + 3, x + bw - 3)
        _, y, _, bh = at("LazyFolderTreeView")
        brace(2, "left", 0, y + 3, y + bh - 3)
        x, y, bw, bh = at("SearchContainer")
        under(x + 4, x + bw - 4, y + bh + 9)
        hooked(3, x + bw - 14, -30, (x + bw + 3, y + bh + 9))
        _, y, _, bh = at("ContentViewerWidget")
        brace(4, "right", w, y + 3, y + bh - 3)
        _, y, _, bh = at("MetaViewerWidget")
        brace(5, "right", w, y + 3, y + bh - 3)

    annotate(im, "overview", 3, draw)


def sort() -> None:
    """The Search bar with its sort button ringed."""
    g = record("overview")
    x, _, w, _ = g["SearchContainer"][0][:4]
    bx, by, bw, bh = sort_button(g)
    bx -= x

    def draw(note, box):
        box(bx - 5, by - 4, bw + 10, bh + 9)
        note(None, bx + bw / 2 + 66, -38, (bx + bw / 2 + 3, by - 11), k=0.85)

    annotate(load("overview").crop((x * 2, 0, (x + w) * 2, 172 * 2)), "sort", 40, draw)


def sort_button(g: dict) -> list:
    """The sort button has no name of its own: it is the first button right of the search field, on the field's row."""
    fx, fy, fw, fh = next(e[:4] for e in g["QLineEdit"] if e[4] == SEARCH_FIELD)
    row = [e[:4] for e in g["QToolButton"] if e[0] >= fx + fw and e[1] < fy + fh and e[1] + e[3] > fy]
    return min(row, key=lambda e: e[0])


def layout(name: str) -> None:
    x, y = record(f"layout_{name}")["GridView"][0][:2]
    c = load(f"layout_{name}").crop((x * 2, y * 2, x * 2 + LAYOUT_SHOT[0], y * 2 + LAYOUT_SHOT[1])).crop((0, 0, *LAYOUT_PAGE))
    c.save(MEDIA / f"layout_{name}@2x.webp", quality=86, method=6)
    c.resize((LAYOUT_PAGE[0] // 2, LAYOUT_PAGE[1] // 2), Image.LANCZOS).save(MEDIA / f"layout_{name}.webp", quality=92, method=6)


def chip(lit: int, on: tuple, idle: str, key: str) -> Image.Image:
    """Ctrl + the wheel, drawn at 8x and reduced; lit is the notch being turned (1 up, -1 down, 0 none)."""
    face = font("segoeui.ttf", 13 * 8)
    layer = Image.new("RGBA", (190 * 8, 30 * 8))
    q = ImageDraw.Draw(layer)
    q.rounded_rectangle((4, 16, 44 * 8, 28 * 8), 40, outline=on if lit else idle, width=10, fill=on if lit else None)
    q.text((22 * 8 + 2, 15 * 8), "Ctrl", font=face, fill=key if lit else on, anchor="mm")
    q.text((56 * 8, 15 * 8), "+", font=face, fill=idle, anchor="mm")
    q.rounded_rectangle((70 * 8, 3 * 8, 86 * 8, 28 * 8), 64, outline=on, width=10)
    q.rounded_rectangle((77 * 8 - 4, (8 - lit) * 8, 79 * 8 + 4, (14 - lit) * 8), 12, fill=on)
    for s, pts in ((1, [(96, 13), (104, 13), (100, 7)]), (-1, [(96, 18), (104, 18), (100, 24)])):
        q.polygon([(i * 8, j * 8) for i, j in pts], fill=on if lit == s else idle)
    return layer.resize((380, 60), Image.LANCZOS)


def film(theme: str) -> None:
    """The row height changing notch by notch, the key picture below lit while a notch turns."""
    start, end, fps = FILM
    gx, gy, gw, gh = FILM_CROP
    data = record("zoom")
    notches = [tuple(n) for n in data["notches"]]
    w, h = gw + 2 * G, gh + 2 * G
    on, idle, key = ((28, 29, 32), "#8a8e96", "#f3f3f4") if theme else ((243, 243, 244), "#777a81", "#1c1d1f")
    base = mat(Image.new("RGB", (gw * 2, gh * 2), BG), theme)
    edge = mask(gw * 2, gh * 2, 12)
    arrow = cursor()
    px, py = G + data["at"][0] - gx, G + min(data["at"][1] - gy, 300)
    chips = {lit: chip(lit, on, idle, key) for lit in (-1, 0, 1)}
    shots: dict[int, Image.Image] = {}
    with video(f"zoom{theme}", (w * 2, h * 2), fps=fps) as write:
        for n in range(round((end - start) * fps)):
            t = start + n / fps
            shown = sum(t >= at + SHOWN_AFTER for at, _ in notches)
            if shown not in shots:
                shots[shown] = load(f"zoom_{shown:02d}").crop((gx * 2, gy * 2, (gx + gw) * 2, (gy + gh) * 2))
            frame = base.copy()
            frame.paste(shots[shown], (G * 2, G * 2), edge)
            lit = next((dy for at, dy in reversed(notches) if 0 <= t - at < KEY_LIT), 0)
            frame.paste(chips[lit], (w - 104, (G + gh + 13) * 2), chips[lit])
            frame.paste(arrow, (int(px * 2), int(py * 2)), arrow)
            if n == 0:
                poster(frame, f"zoom{theme}")
            write(frame)
