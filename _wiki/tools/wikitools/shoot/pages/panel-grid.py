"""The GridViewer panel: the whole window with its parts named, the layouts, the orientations, the film of the row height and
the film of the auto-scroll."""

import time

import numpy as np
from PIL import Image, ImageDraw

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, KEY_INK, MEDIA, THEMES, annotate, click_ring, cursor, font, load, mask, mat, menu, poster, record, video
from wikitools.shoot.frame import viewer
from wikitools.shoot.photos import photo

LAYOUTS = ("justified", "masonry", "multiSpan", "multiSpanTiling", "bento", "spiral")
# media name: the command that sets the orientation
ORIENTATIONS = {"z": "grid.orientation_z", "s": "grid.orientation_reverse_z", "n": "grid.orientation_n", "rn": "grid.orientation_reverse_n"}
SHOTS = ["overview", *(f"layout_{n}" for n in LAYOUTS), *(f"orientation_{n}" for n in ORIENTATIONS), "zoom", "autoscroll", "autoscroll_menu", "badge_menu"]
# media name: (the first and last item of the rows of Widgets > GridViewer it shows, the item whose options button it rings)
MENU_ROWS = {"autoscroll_menu": ("AutoScroll", "AutoScroll Speed Down", "AutoScroll"), "badge_menu": ("Settings", "Toggle cell overlay", "Overlay badge size")}
ROW_PAD = 6  # CSS px of the menu kept above the first row and below the last
GALLERY = split(scenes.H, (292, 666), split(scenes.V, (54, 556), "Toolbar", "Folder Tree"), split(scenes.V, (24, 580), "Search", "GridViewer"))
# the auto-scroll film: a GridViewer as wide as a film of the text column once its scroll bar is cut off
SCROLL_WINDOW = split(scenes.H, (268, 690), split(scenes.V, (54, 556), "Toolbar", "Folder Tree"), split(scenes.V, (24, 580), "Search", "GridViewer"))
LAYOUT_SHOT = (1328, 1160)  # the GridViewer's top left kept from each layout shot, 2x px
LAYOUT_PAGE = (1300, 1080)
# the film: one shot per notch of Ctrl+wheel, shown at these times (s) with this direction
# (s, notch): each notch scales the rows by 1.1; 3 out, 5 in and 2 out end near the row height the film starts at
NOTCHES = [(round(1.5 + 0.2 * k, 3), -1) for k in range(3)] + [(round(4.1 + 0.2 * k, 3), 1) for k in range(5)] + [(round(7.98 + 0.2 * k, 3), -1) for k in range(2)]
WHEEL_AT = (670, 325)  # CSS px in the window
FILM = (0.7, 9.6, 30)  # start, end (s) and frames per second
FPS = FILM[2]
FILM_CROP = (305, 0, 676, 480)  # the part of the window the film shows, CSS px
SHOWN_AFTER = 0.03  # a notch shows on the screen this long after it is turned
KEY_LIT = 0.24  # how long the wheel of the key picture stays lit after a notch
BG = "#1e1e1e"
# the auto-scroll film: the GridViewer from photo SCROLL_FROM on, SCROLL_SHOTS shots SCROLL_NOTCH wheel notches apart, joined
SCROLL_FROM, SCROLL_HEIGHT, SCROLL_SHOTS, SCROLL_NOTCH = 50, 140, 5, 3
SCROLL_VIEW = (676, 480)  # the part of the GridViewer the film shows, from its top left, CSS px
SCROLL_TIMES = (1.0, 8.0, 9.2)  # wheel click to start, wheel click to stop, end of the film (s)
SCROLL_SPEED = 45  # CSS px per s, about what AutoScroll does at its default speed
SCROLL_AT = (380, 300)  # the cursor, CSS px in the film's GridViewer
RING = 0.18  # how long the ring of a click spreads (s)
MATCH_STEP = 4  # 2x px per sample when finding how far two shots moved
SCROLL_EDGE = 8  # 2x px left off the top and bottom of each auto-scroll shot
SCROLL_BAR = 24  # 2x px left off its right: the scroll bar, which would stand still in each piece of the strip


def capture(app: App) -> None:
    scenes.windows(app, "big_standard")
    scenes.main_menu(app, "gmenu", "Widgets", "GridViewer", tall=True)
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
    app.layout(GALLERY, "justified", 130)
    for name, command in ORIENTATIONS.items():
        app.go(command)
        time.sleep(2)
        app.idle()
        app.top()
        app.shot(f"orientation_{name}")
    app.go(ORIENTATIONS["z"])
    autoscroll_shots(app)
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


def autoscroll_shots(app: App) -> None:
    """The GridViewer from one photo on, a few wheel notches apart; compose finds how far each moved and joins them."""
    scenes.scope(app, scenes.STANDARD, SCROLL_FROM, every_folder=True)
    app.layout(SCROLL_WINDOW, "justified", SCROLL_HEIGHT)
    app.open(photo(SCROLL_FROM), select_folder=False, scroll_grid=True, show_viewer=False)
    app.idle()
    for k in range(SCROLL_SHOTS):
        if k:
            app.go("grid.scroll_down", multiplier=SCROLL_NOTCH)
            time.sleep(1)
            app.idle()
        app.shot(f"autoscroll_{k:02d}")


def compose() -> None:
    overview()
    for name in LAYOUTS:
        layout(f"layout_{name}")
    for name in ORIENTATIONS:
        layout(f"orientation_{name}")
    strip = scrolled_strip()
    for theme in THEMES:
        film(theme)
        autoscroll_film(strip, theme)
    for name, rows in MENU_ROWS.items():
        menu_rows(name, *rows)


def menu_rows(name: str, first: str, last: str, item: str) -> None:
    """Some rows of Widgets > GridViewer, the options button at the right end of `item` ringed and pointed at from the right.
    The menu is higher than the screen at 2x, so Qt lays it out in two columns; the rows are cut from the column of `item`."""
    data = record("gmenu_0")
    labels = {text: (x, y, w, h) for x, y, w, h, text in data["QLabel"]}
    if item not in labels:
        raise RuntimeError(f"{name}: the menu taken as Widgets > GridViewer has no item {item!r}")
    def inside(box, row):
        return row[0] <= box[0] < row[0] + row[2] and row[1] <= box[1] < row[1] + row[3]

    def span(text):
        """The top and bottom of the row of an item, or of a heading, which has no row."""
        row = next((r for r in data["commandMenuRow"] if inside(labels[text], r)), None)
        return (row[1], row[1] + row[3]) if row else (labels[text][1], labels[text][1] + labels[text][3])

    row = next(r for r in data["commandMenuRow"] if inside(labels[item], r))
    bx, by, bw, bh = next(b[:4] for b in data["QToolButton"] if inside(b, row))
    rim = 2  # menu() cuts 4 px (2x) of rim off the left and top
    top, bottom = max(rim, span(first)[0] - ROW_PAD), span(last)[1] + ROW_PAD
    im = menu("gmenu_0").crop(((row[0] - rim) * 2, (top - rim) * 2, (row[0] - rim + row[2]) * 2, (bottom - rim) * 2))
    x, y = bx - row[0], by - top

    def draw(note, box):
        box(x - 3, y - 3, bw + 6, bh + 6)
        note(None, im.width / 2 + 46, y + bh / 2 + 4, (x + bw + 7, y + bh / 2))

    annotate(im, name, 260, draw)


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


def layout(name: str) -> None:
    """The GridViewer's top left of a shot of one layout or orientation."""
    x, y = record(name)["GridView"][0][:2]
    c = load(name).crop((x * 2, y * 2, x * 2 + LAYOUT_SHOT[0], y * 2 + LAYOUT_SHOT[1])).crop((0, 0, *LAYOUT_PAGE))
    c.save(MEDIA / f"{name}@2x.webp", quality=86, method=6)
    c.resize((LAYOUT_PAGE[0] // 2, LAYOUT_PAGE[1] // 2), Image.LANCZOS).save(MEDIA / f"{name}.webp", quality=92, method=6)


def chip(lit: int, on: tuple, idle: str, key: str) -> Image.Image:
    """Ctrl + the wheel, drawn at 8x and reduced; lit is the notch being turned (1 up, -1 down, 0 none)."""
    face = font("segoeui.ttf", 13 * 8)
    layer = Image.new("RGBA", (190 * 8, 30 * 8))
    q = ImageDraw.Draw(layer)
    q.rounded_rectangle((4, 16, 44 * 8, 28 * 8), 40, outline=on if lit else idle, width=10, fill=on if lit else None)
    q.text((22 * 8 + 2, 15 * 8), "Ctrl", font=face, fill=key if lit else on, anchor="mm")
    q.text((56 * 8, 15 * 8), "+", font=face, fill=idle, anchor="mm")
    mouse(q, on, 8 - lit)
    for s, pts in ((1, [(96, 13), (104, 13), (100, 7)]), (-1, [(96, 18), (104, 18), (100, 24)])):
        q.polygon([(i * 8, j * 8) for i, j in pts], fill=on if lit == s else idle)
    return layer.resize((380, 60), Image.LANCZOS)


def mouse(q: ImageDraw.ImageDraw, color, wheel_top: float, pressed_wheel=None) -> None:
    """The mouse of the key pictures at 8x, its wheel from wheel_top (1/8 px). A pressed mouse is filled like a pressed key,
    its wheel drawn in pressed_wheel."""
    q.rounded_rectangle((70 * 8, 3 * 8, 86 * 8, 28 * 8), 64, outline=color, width=10, fill=color if pressed_wheel else None)
    q.rounded_rectangle((77 * 8 - 4, wheel_top * 8, 79 * 8 + 4, (wheel_top + 6) * 8), 12, fill=pressed_wheel or color)


def wheel_click(pressed: bool, on: tuple, key: str) -> Image.Image:
    """The mouse alone, where chip draws it, filled while its wheel is pressed."""
    layer = Image.new("RGBA", (190 * 8, 30 * 8))
    mouse(ImageDraw.Draw(layer), on, 8, key if pressed else None)
    return layer.resize((380, 60), Image.LANCZOS)


def film(theme: str) -> None:
    """The row height changing notch by notch, the key picture below lit while a notch turns."""
    start, end, fps = FILM
    gx, gy, gw, gh = FILM_CROP
    data = record("zoom")
    notches = [tuple(n) for n in data["notches"]]
    w, h = gw + 2 * G, gh + 2 * G
    on, idle, key = KEY_INK[theme]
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


def moved(a: np.ndarray, b: np.ndarray) -> int:
    """How many rows the picture b moved up from a: the shift where their overlap differs least."""
    h = a.shape[0]
    costs = [np.abs(a[d:] - b[: h - d]).mean() for d in range(1, h // 2)]
    return (1 + int(np.argmin(costs))) * MATCH_STEP


def scrolled_strip() -> Image.Image:
    """The GridViewer of the auto-scroll shots as one long picture (2x px): each shot adds the rows it scrolled into view. The
    edge rows of the panel and its scroll bar stay out, or each join would show them."""
    x, y, w, h = record("autoscroll_00")["GridView"][0][:4]
    box = (x * 2, y * 2 + SCROLL_EDGE, (x + w) * 2 - SCROLL_BAR, (y + h) * 2 - SCROLL_EDGE)
    shots = [load(f"autoscroll_{k:02d}").crop(box) for k in range(SCROLL_SHOTS)]
    gray = [np.asarray(s.convert("L"), dtype=np.float32)[::MATCH_STEP, ::MATCH_STEP] for s in shots]
    strip = shots[0]
    for k in range(1, SCROLL_SHOTS):
        d = moved(gray[k - 1], gray[k])
        grown = Image.new("RGB", (strip.width, strip.height + d))
        grown.paste(strip)
        grown.paste(shots[k].crop((0, shots[k].height - d, strip.width, shots[k].height)), (0, strip.height))
        strip = grown
    start, stop, _ = SCROLL_TIMES
    need = (SCROLL_VIEW[1] + SCROLL_SPEED * (stop - start)) * 2
    if strip.height < need:
        raise RuntimeError(f"the auto-scroll shots cover {strip.height} px, the film needs {need:g}: take more of them (SCROLL_SHOTS)")
    return strip


def autoscroll_film(strip: Image.Image, theme: str) -> None:
    """A wheel click starts the GridViewer scrolling at an even speed; a second one stops it. The mouse below lights its wheel."""
    start, stop, end = SCROLL_TIMES
    vw, vh = SCROLL_VIEW
    vw = min(vw, strip.width // 2)
    w, h = vw + 2 * G, vh + 2 * G
    on, _, key = ((28, 29, 32), "#8a8e96", "#f3f3f4") if theme else ((243, 243, 244), "#777a81", "#1c1d1f")
    base = mat(Image.new("RGB", (vw * 2, vh * 2), BG), theme)
    edge = mask(vw * 2, vh * 2, 12)
    arrow = cursor()
    px, py = (G + SCROLL_AT[0]) * 2, (G + SCROLL_AT[1]) * 2
    wheels = {pressed: wheel_click(pressed, on, key) for pressed in (False, True)}
    with video(f"autoscroll{theme}", (w * 2, h * 2), fps=FPS) as write:
        for n in range(round(end * FPS)):
            t = n / FPS
            top = round(SCROLL_SPEED * 2 * (min(max(t, start), stop) - start))
            frame = base.copy()
            frame.paste(strip.crop((0, top, vw * 2, top + vh * 2)), (G * 2, G * 2), edge)
            since = next((t - at for at in (stop, start) if t >= at), None)
            pressed = since is not None and since < KEY_LIT
            if since is not None and since < RING:
                ring = click_ring(10 + 22 * since / RING)
                frame.paste(ring, (px - 100, py - 100), ring)
            frame.paste(wheels[pressed], (w - 104, (G + vh + 13) * 2), wheels[pressed])
            frame.paste(arrow, (px, py), arrow)
            if n == 0:
                poster(frame, f"autoscroll{theme}")
            write(frame)
