"""The GridViewer panel: the whole window with its parts named, the layouts, the orientations, the film of the row height, the
film of the auto-scroll and the film of the GridViewer following the FileViewer."""

import math
import time

import numpy as np
from PIL import Image, ImageDraw

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import COLUMN, G, KEY_INK, MEDIA, SHARE, THEMES, annotate, around, click_ring, cursor, draw_key, font, inner, key_cap, load, mask, mat, poster, record, video, with_margin
from wikitools.shoot.frame import viewer
from wikitools.shoot.photos import photo

from wafer.core.store.workspace import UIPreset

LAYOUTS = ("justified", "masonry", "multiSpan", "multiSpanTiling", "bento", "spiral")
# media name: the command that sets the orientation
ORIENTATIONS = {"z": "grid.orientation_z", "s": "grid.orientation_reverse_z", "n": "grid.orientation_n", "rn": "grid.orientation_reverse_n"}
SHOTS = ["overview", *(f"layout_{n}" for n in LAYOUTS), *(f"orientation_{n}" for n in ORIENTATIONS), "zoom", "autoscroll", "sync"]
GALLERY = split(scenes.H, (292, 666), split(scenes.V, (54, 556), "Toolbar", "Folder Tree"), split(scenes.V, (24, 580), "Search", "GridViewer"))
# the auto-scroll film: a GridViewer that runs from its left margin inside the film's left edge to the window's right edge, so
# that the film shows its margin on the left and the whole GridViewer, its scroll bar included
SCROLL_PICTURE = (COLUMN - 2 * G, with_margin(480))  # the window the film shows round the GridViewer, CSS px
SCROLL_PART = inner(SCROLL_PICTURE)  # the GridViewer it holds, its margin round it
SCROLL_SIDE = 289 + round(SCROLL_PART[0] * SHARE)  # CSS px: the Toolbar and the Folder Tree, wider by the film's left margin
SCROLL_WINDOW = split(scenes.H, (SCROLL_SIDE, 958 - SCROLL_SIDE), split(scenes.V, (54, 556), "Toolbar", "Folder Tree"), split(scenes.V, (24, 580), "Search", "GridViewer"))
LAYOUT_PAGE = (650, 540)  # each layout's picture on the page, CSS px: the GridViewer's top left and its margin
# the film: one shot per notch of Ctrl+wheel, shown at these times (s) with this direction
# (s, notch): each notch scales the rows by 1.1; 3 out, 5 in and 2 out end near the row height the film starts at
NOTCHES = [(round(1.5 + 0.2 * k, 3), -1) for k in range(3)] + [(round(4.1 + 0.2 * k, 3), 1) for k in range(5)] + [(round(7.98 + 0.2 * k, 3), -1) for k in range(2)]
WHEEL_AT = (670, 325)  # CSS px in the window
FILM = (0.7, 9.6, 30)  # start, end (s) and frames per second
FPS = FILM[2]
FILM_HEIGHT = 475  # CSS px of the Search and the GridViewer below it the film shows: several widgets, so it has no margin
SHOWN_AFTER = 0.03  # a notch shows on the screen this long after it is turned
KEY_LIT = 0.24  # how long the wheel of the key picture stays lit after a notch
BG = "#1e1e1e"
# the auto-scroll film: the GridViewer from photo SCROLL_FROM on, SCROLL_SHOTS shots SCROLL_NOTCH wheel notches apart, joined
SCROLL_FROM, SCROLL_HEIGHT, SCROLL_SHOTS, SCROLL_NOTCH = 50, 140, 5, 3
SCROLL_TIMES = (1.0, 8.0, 9.2)  # wheel click to start, wheel click to stop, end of the film (s)
SCROLL_SPEED = 45  # CSS px per s, about what AutoScroll does at its default speed
SCROLL_AT = (380, 300)  # the cursor, CSS px in the film's GridViewer
RING = 0.18  # how long the ring of a click spreads (s)
MATCH_STEP = 4  # 2x px per sample when finding how far two shots moved
SCROLL_EDGE = 8  # 2x px left off the top and bottom of each auto-scroll shot
SCROLL_BAR = 24  # 2x px left off its right: the scroll bar, which would stand still in each piece of the strip
# the sync film: ↓ shows the next file in the FileViewer, and the GridViewer, synced with it (Widgets > GridViewer > Sync with
# FileViewer), scrolls the file to its middle; the film shows the three without a margin, as they are several, and the Folder
# Tree left of them stays out of it
SYNC_WINDOW = split(scenes.H, (150, 300, 330), "Folder Tree", split(scenes.V, (24, 436), "Search", "GridViewer"), "FileViewer")
SYNC_PANELS = ("SearchContainer", "GridView", "ContentViewerWidget")  # the part the film shows
SYNC_PICTURE = (COLUMN - 2 * G, 460)  # CSS px
SYNC_GUESS = (1500, 1000)  # the window's outer size before it is fitted to SYNC_PICTURE, screen px
SYNC_FROM, SYNC_HEIGHT, SYNC_PRESSES = 40, 120, 6  # the photo shown first, the row height (CSS px), the presses of ↓
SYNC_TIMES = (1.2, 1.1, 1.6)  # s before the first ↓, between two, after the last
SYNC_PRESET = "wiki-shoot-sync"
SYNC_IDLE = 3.5  # s: the GridViewer does not follow for 3 s after it is used (ViewerFollower.IDLE_SECONDS)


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
    sync_shots(app)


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


def sync_part(g: dict) -> tuple[float, float, float, float]:
    """The Search, the GridViewer and the FileViewer of the sync film as one box, CSS px from the window."""
    boxes = [g[name][0][:4] for name in SYNC_PANELS]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top


def follow(app: App, on: bool) -> None:
    """Widgets > GridViewer > Sync with FileViewer, set (not toggled: the profile keeps it from one run to the next)."""
    app.store().save_preset(UIPreset(preset_id=SYNC_PRESET, name=SYNC_PRESET, component_states={"grid": {"follow_viewer": on, "scroll_anchor": "center"}}))
    app.go("ui_preset.apply", preset_id=SYNC_PRESET, restore_window_state=False)
    time.sleep(1)


def sync_shots(app: App) -> None:
    """The FileViewer on photo SYNC_FROM and the GridViewer following it, then after each ↓ (the next file)."""
    app.size(*SYNC_GUESS)
    scenes.scope(app, SYNC_WINDOW, SYNC_FROM, every_folder=True)
    app.layout(SYNC_WINDOW, "justified", SYNC_HEIGHT)
    scenes.fit(app, sync_part, SYNC_PICTURE, margin=False)
    follow(app, True)
    try:
        app.open(photo(SYNC_FROM), select_folder=False, scroll_grid=True)
        time.sleep(SYNC_IDLE)
        app.idle()
        for k in range(SYNC_PRESSES + 1):
            if k:
                app.go("fv.next_file")  # what ↓ runs (standard keys); a key sent by the debug op finds no key target
                time.sleep(1.2)
                app.idle()
            app.shot(f"sync_{k:02d}")
    finally:
        follow(app, False)


def compose() -> None:
    overview()
    for name in LAYOUTS:
        layout(f"layout_{name}")
    for name in ORIENTATIONS:
        layout(f"orientation_{name}")
    strip, tops = scrolled_strip()
    for theme in THEMES:
        film(theme)
        autoscroll_film(strip, tops, theme)
        sync_film(theme)


def overview() -> None:
    """The grid page's own whole window, with the names of its parts."""
    g = record("big_standard")
    k = 880 / g["MainWindow"][0][2]
    im = viewer("big_standard", 880, 578)
    dy = round(31 * k)
    w, h = im.width / 2, im.height / 2

    def at(name):
        return [v * k + (dy if i == 1 else 0) for i, v in enumerate(g[name][0][:4])]

    def draw(note, box, brace):
        x, _, bw, _ = at("GridView")
        brace(1, "bottom", h, x + 3, x + bw - 3)
        _, y, _, bh = at("LazyFolderTreeView")
        brace(2, "left", 0, y + 3, y + bh - 3)
        x, y, bw, bh = at("SearchContainer")
        ring = (x - 2, y - 2, bw + 4, bh + 4)
        box(*ring)
        note(3, x + bw * 0.75 + 30, -36, ring)
        _, y, _, bh = at("ContentViewerWidget")
        brace(4, "right", w, y + 3, y + bh - 3)
        _, y, _, bh = at("MetaViewerWidget")
        brace(5, "right", w, y + 3, y + bh - 3)

    annotate(im, "overview", 3, draw)


def layout(name: str) -> None:
    """The GridViewer's top left of a shot of one layout or orientation, with the window round it (around)."""
    x, y = record(name)["GridView"][0][:2]
    w, h = LAYOUT_PAGE
    c, _ = around(load(name), (x, y, *inner(LAYOUT_PAGE)), LAYOUT_PAGE)  # the same margin in each, so the GridViewer stands still as they switch
    c.save(MEDIA / f"{name}@2x.webp", quality=86, method=6)
    c.resize((w, h), Image.LANCZOS).save(MEDIA / f"{name}.webp", quality=92, method=6)


def chip(lit: int, on: tuple, idle: str, key: str) -> Image.Image:
    """Ctrl + the wheel, drawn at 8x and reduced; lit is the notch being turned (1 up, -1 down, 0 none)."""
    face = font("segoeui.ttf", 13 * 8)
    layer = Image.new("RGBA", (190 * 8, 30 * 8))
    q = ImageDraw.Draw(layer)
    draw_key(q, "Ctrl", bool(lit), on, idle, key)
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
    part = film_part()
    _, gy, pw, ph = part
    data = record("zoom")
    notches = [tuple(n) for n in data["notches"]]
    first, (ox, oy) = around(load("zoom_00"), part, margin=False)
    w, h = pw + 2 * G, ph + 2 * G
    on, idle, key = KEY_INK[theme]
    base = mat(Image.new("RGB", (pw * 2, ph * 2), BG), theme)
    edge = mask(pw * 2, ph * 2, 12)
    arrow = cursor()
    px, py = G + data["at"][0] - ox, G + gy - oy + min(data["at"][1] - gy, 300)
    chips = {lit: chip(lit, on, idle, key) for lit in (-1, 0, 1)}
    shots: dict[int, Image.Image] = {0: first}
    with video(f"zoom{theme}", (w * 2, h * 2), fps=fps) as write:
        for n in range(round((end - start) * fps)):
            t = start + n / fps
            shown = sum(t >= at + SHOWN_AFTER for at, _ in notches)
            if shown not in shots:
                shots[shown] = around(load(f"zoom_{shown:02d}"), part, margin=False)[0]
            frame = base.copy()
            frame.paste(shots[shown], (G * 2, G * 2), edge)
            lit = next((dy for at, dy in reversed(notches) if 0 <= t - at < KEY_LIT), 0)
            frame.paste(chips[lit], (w - 104, (G + ph + 13) * 2), chips[lit])
            frame.paste(arrow, (int(px * 2), int(py * 2)), arrow)
            if n == 0:
                poster(frame, f"zoom{theme}")
            write(frame)


def film_part() -> tuple[float, float, float, float]:
    """The Search and the top FILM_HEIGHT of the GridViewer below it, which the row height film shows, CSS px from the window."""
    g = record("zoom_00")
    (sx, sy, sw, _), (gx, _, gw, _) = g["SearchContainer"][0][:4], g["GridView"][0][:4]
    left = min(sx, gx)
    return left, sy, max(sx + sw, gx + gw) - left, FILM_HEIGHT


def moved(a: np.ndarray, b: np.ndarray) -> int:
    """How many rows the picture b moved up from a: the shift where their overlap differs least."""
    h = a.shape[0]
    costs = [np.abs(a[d:] - b[: h - d]).mean() for d in range(1, h // 2)]
    return (1 + int(np.argmin(costs))) * MATCH_STEP


def scrolled_strip() -> tuple[Image.Image, list[int]]:
    """The GridViewer of the auto-scroll shots as one long picture (2x px), and how far down it each shot stands: each shot
    adds the rows it scrolled into view. The edge rows of the panel and its scroll bar stay out, or each join would show them."""
    x, y, w, h = record("autoscroll_00")["GridView"][0][:4]
    box = (x * 2, y * 2 + SCROLL_EDGE, (x + w) * 2 - SCROLL_BAR, (y + h) * 2 - SCROLL_EDGE)
    shots = [load(f"autoscroll_{k:02d}").crop(box) for k in range(SCROLL_SHOTS)]
    gray = [np.asarray(s.convert("L"), dtype=np.float32)[::MATCH_STEP, ::MATCH_STEP] for s in shots]
    strip, tops = shots[0], [0]
    for k in range(1, SCROLL_SHOTS):
        d = moved(gray[k - 1], gray[k])
        tops.append(tops[-1] + d)
        grown = Image.new("RGB", (strip.width, strip.height + d))
        grown.paste(strip)
        grown.paste(shots[k].crop((0, shots[k].height - d, strip.width, shots[k].height)), (0, strip.height))
        strip = grown
    start, stop, _ = SCROLL_TIMES
    need = (SCROLL_PICTURE[1] - SCROLL_PART[1] * SHARE + SCROLL_SPEED * (stop - start)) * 2
    if strip.height < need:
        raise RuntimeError(f"the auto-scroll shots cover {strip.height} px, the film needs {need:g}: take more of them (SCROLL_SHOTS)")
    return strip, tops


def autoscroll_film(strip: Image.Image, tops: list[int], theme: str) -> None:
    """A wheel click starts the GridViewer scrolling at an even speed; a second one stops it. The mouse below lights its wheel.
    Round the scrolling rows stands the window of the shot scrolled nearest, its scroll bar included; the rows also fill the
    margin below, which is still the GridViewer."""
    start, stop, end = SCROLL_TIMES
    pw, ph = SCROLL_PICTURE
    gx, gy = record("autoscroll_00")["GridView"][0][:2]
    shots = [load(f"autoscroll_{k:02d}") for k in range(SCROLL_SHOTS)]
    grow = (gx - SCROLL_PART[0] * SHARE) - (shots[0].width / 2 - pw)
    if abs(grow) > 1:
        raise RuntimeError(f"the auto-scroll GridViewer must grow {grow:+g} CSS px to run from the film's margin to the window's edge: fit it (SCROLL_WINDOW)")
    part = (gx, gy + SCROLL_EDGE / 2, *SCROLL_PART)
    rounds = [around(shot, part, SCROLL_PICTURE) for shot in shots]
    ox, oy = rounds[0][1]
    rows_at = (round((gx - ox) * 2), round((part[1] - oy) * 2))
    w, h = pw + 2 * G, ph + 2 * G
    on, _, key = KEY_INK[theme]
    base = mat(Image.new("RGB", (pw * 2, ph * 2), BG), theme)
    edge = mask(pw * 2, ph * 2, 12)
    arrow = cursor()
    px, py = G * 2 + rows_at[0] + SCROLL_AT[0] * 2, G * 2 + rows_at[1] + SCROLL_AT[1] * 2
    wheels = {pressed: wheel_click(pressed, on, key) for pressed in (False, True)}
    with video(f"autoscroll{theme}", (w * 2, h * 2), fps=FPS) as write:
        for n in range(round(end * FPS)):
            t = n / FPS
            top = round(SCROLL_SPEED * 2 * (min(max(t, start), stop) - start))
            picture = rounds[min(range(SCROLL_SHOTS), key=lambda k: abs(tops[k] - top))][0].copy()
            picture.paste(strip.crop((0, top, strip.width, top + ph * 2 - rows_at[1])), rows_at)
            frame = base.copy()
            frame.paste(picture, (G * 2, G * 2), edge)
            since = next((t - at for at in (stop, start) if t >= at), None)
            pressed = since is not None and since < KEY_LIT
            if since is not None and since < RING:
                ring = click_ring(10 + 22 * since / RING)
                frame.paste(ring, (px - 100, py - 100), ring)
            frame.paste(wheels[pressed], (w - 104, (G + ph + 13) * 2), wheels[pressed])
            frame.paste(arrow, (px, py), arrow)
            if n == 0:
                poster(frame, f"autoscroll{theme}")
            write(frame)


def shift(a: Image.Image, b: Image.Image) -> int:
    """How many rows (2x px) the picture b moved up from a, 0 when it did not: the shift where their overlap differs least,
    found every MATCH_STEP rows and then to the row, or the join of the two shows a seam."""
    a, b = (np.asarray(im.convert("L"), dtype=np.float32)[:, ::MATCH_STEP] for im in (a, b))
    h = a.shape[0]

    def cost(d):
        return np.abs(a[d:] - b[: h - d]).mean()

    rough = min(range(0, h // 2, MATCH_STEP), key=cost)
    return min(range(max(0, rough - MATCH_STEP + 1), rough + MATCH_STEP), key=cost)


def sync_film(theme: str) -> None:
    """↓ lit below, the FileViewer shows the next file at once and the GridViewer scrolls it to its middle as the app does
    (OutQuad, 40 ms per doubling of the distance, at most 500 ms): its rows slide from where the last shot stood."""
    data = record("sync_00")
    part = sync_part(data)
    shots = [around(load(f"sync_{k:02d}"), part, SYNC_PICTURE, margin=False) for k in range(SYNC_PRESSES + 1)]
    ox, oy = shots[0][1]
    gx, gy, gw, gh = data["GridView"][0][:4]
    box = (round((gx - ox) * 2), round((gy - oy) * 2) + SCROLL_EDGE, round((gx - ox + gw) * 2) - SCROLL_BAR, round((gy - oy + gh) * 2) - SCROLL_EDGE)  # its rows, 2x px
    grids = [picture.crop(box) for picture, _ in shots]
    first, gap, last = SYNC_TIMES
    presses = [first + gap * k for k in range(SYNC_PRESSES)]
    moves = []
    for k in range(SYNC_PRESSES):
        d = shift(grids[k], grids[k + 1])
        moves.append((d, min(40 * math.log2(d / 2 + 1) + 2, 500) / 1000))
    keys = {lit: key_cap("↓", lit, *KEY_INK[theme]) for lit in (False, True)}
    pw, ph = SYNC_PICTURE
    with video(f"sync{theme}", ((pw + 2 * G) * 2, (ph + 2 * G) * 2), fps=FPS) as write:
        for n in range(round((presses[-1] + last) * FPS)):
            t = n / FPS
            k = sum(t >= p for p in presses)
            picture = shots[k][0].copy()
            if k:
                d, duration = moves[k - 1]
                e = min((t - presses[k - 1]) / duration, 1)
                off = round((1 - e) ** 2 * d)  # the rows still to come up: OutQuad eases out
                if off:
                    rows = Image.new("RGB", grids[k].size)
                    rows.paste(grids[k - 1].crop((0, d - off, rows.width, d)), (0, 0))
                    rows.paste(grids[k].crop((0, 0, rows.width, rows.height - off)), (0, off))
                    picture.paste(rows, box[:2])
            frame = mat(picture, theme)
            cap = keys[any(-KEY_LIT / 2 <= t - p < KEY_LIT for p in presses)]
            frame.paste(cap, ((frame.width - cap.width) // 2, (G + ph + 13) * 2), cap)
            if n == 0:
                poster(frame, f"sync{theme}")
            write(frame)
