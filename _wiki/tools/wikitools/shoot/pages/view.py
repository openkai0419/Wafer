"""Viewing files: the panels of a window, the three panels working together, the film of showing the next file."""

import time

from PIL import Image

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import COLUMN, G, THEMES, annotate, around, click_ring, cursor, load, mat, poster, record, video
from wikitools.shoot.frame import viewer
from wikitools.shoot.photos import photo

SHOTS = ["panels", "view_flow", "next"]
STEPS = [None, "next", "next", "next", "next", "prev", "prev"]
FLOW_PANELS = ("SearchContainer", "GridView", "ContentViewerWidget", "MetaViewerWidget")  # the panels view_flow shows
PAGE_W = COLUMN
NEXT_OUTER = (1840, 1060)
FPS = 30


def capture(app: App) -> None:
    scenes.windows(app, "big_standard")
    scenes.view_main(app)
    if "look_fv0" not in app.taken:
        next_steps(app)


def next_layout(app: App) -> None:
    app.at_scale(2.0)
    app.size(*NEXT_OUTER)
    app.layout(split(scenes.H, (200, 700), split(scenes.V, (24, 480), "Search", "GridViewer"), "FileViewer"), dormant=False)


def next_steps(app: App) -> None:
    next_layout(app)
    app.clear_query()
    app.open(photo(18))
    app.go("grid.layout_justified")
    app.go("grid.set_scale", height=110)
    time.sleep(2)
    app.idle()
    app.go("qry.sort_name")
    time.sleep(2.5)
    app.idle()
    for _ in range(4):
        app.go("grid.scroll_up", multiplier=60)
        time.sleep(0.4)
    app.open(photo(18), select_folder=False, scroll_grid=True)
    app.idle()
    time.sleep(1)
    for i, step in enumerate(STEPS):
        if step:
            app.go(f"fv.{step}_file")
            time.sleep(1.2)
            app.idle()
            time.sleep(0.6)
        app.shot(f"look_fv{i}")


def compose() -> None:
    named_panels()
    view_flow()
    next_film()


def named_panels() -> None:
    """The whole window with every panel named."""
    g = record("big_standard")
    k = 880 / g["MainWindow"][0][2]
    im = viewer("big_standard", 880, 578)
    dy = round(31 * k)
    w, h = im.width / 2, im.height / 2

    def at(name):
        return [v * k + (dy if i == 1 else 0) for i, v in enumerate(g[name][0][:4])]

    def draw(note, box, brace):
        _, y, _, _ = at("WorkspaceToolbarWidget")
        _, y2, _, h2 = at("IconButtonBar")
        brace(1, "left", 0, y + 2, y2 + h2 - 1)
        _, y, _, bh = at("LazyFolderTreeView")
        brace(2, "left", 0, y + 3, y + bh - 3)
        x, y, bw, bh = at("SearchContainer")
        ring = (x - 2, y - 2, bw + 4, bh + 4)
        box(*ring)
        note(3, x + bw * 0.75 + 30, -36, ring)
        x, _, bw, _ = at("GridView")
        brace(4, "bottom", h, x + 3, x + bw - 3)
        _, y, _, bh = at("ContentViewerWidget")
        brace(5, "right", w, y + 3, y + bh - 3)
        _, y, _, bh = at("MetaViewerWidget")
        brace(6, "right", w, y + 3, y + bh - 3)

    annotate(im, "panels", 3, draw)


def view_flow() -> None:
    """The GridViewer, FileViewer and MetaViewer of view_main, without a margin as they are several: a cell ringed (1), the
    FileViewer (2) and the MetaViewer (3) along the right edge."""
    g = record("view_main")
    boxes = [g[name][0][:4] for name in FLOW_PANELS]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    panels, (ox, oy) = around(load("view_main"), (left, top, right - left, bottom - top), margin=False)
    k = (PAGE_W - 2 * G) / (panels.width / 2)
    panels = panels.resize((round(panels.width * k), round(panels.height * k)), Image.LANCZOS)

    def at(x, y):  # the window's CSS px to the picture's
        return (x - ox) * k, (y - oy) * k

    def flow(note, box, brace):
        x, y = at(216, 255)
        ring = (x, y, 206 * k, 146 * k)
        box(*ring)
        note(1, -30, at(0, 255 + 73)[1] - 15.5, ring)
        w = panels.width / 2
        brace(2, "right", w, at(0, 8)[1], at(0, 304)[1])
        brace(3, "right", w, at(0, 318)[1], at(0, 612)[1])

    annotate(panels, "view_flow", 70, flow)


def next_film() -> None:
    """Close on the FileViewer, with the window round it: clicks on its right half show the next file, on its left half the
    previous one."""
    box = record("look_fv0")["ContentViewerWidget"][0][:4]
    cx, cy, cw, ch = box
    viewers = [around(load(f"look_fv{i}"), box) for i in range(len(STEPS))]
    (ox, oy) = viewers[0][1]
    k = (PAGE_W - 2 * G) / (viewers[0][0].width / 2)

    def viewer_of(i):
        p = viewers[i][0]
        return p.resize((round(p.width * k), 2 * round(p.height * k / 2)), Image.LANCZOS)

    def spot(side):  # 2x px on the mat: the middle of a half of the FileViewer
        return (G * 2 + (cx - ox + cw * (0.75 if side == "next" else 0.25)) * 2 * k, G * 2 + (cy - oy + ch * 0.5) * 2 * k)

    arrow = cursor()
    pos = spot("next")
    plan = [(0, pos, pos, False, 1.2)]  # (frame, cursor from, cursor to, click ring, seconds)
    for i, step in enumerate(STEPS[1:], 1):
        to = spot(step)
        if to != pos:
            plan.append((i - 1, pos, to, False, 0.5))
        plan += [(i - 1, to, to, True, 0.18), (i, to, to, False, 1.0)]
        pos = to
    for theme in THEMES:
        frames = [mat(viewer_of(i), theme) for i in range(len(STEPS))]
        first = True
        with video(f"next{theme}", frames[0].size, fps=FPS) as write:
            for i, p0, p1, click, seconds in plan:
                m = round(seconds * FPS)
                for j in range(m):
                    t = (j + 1) / m
                    e = t * t * (3 - 2 * t)
                    x, y = p0[0] + (p1[0] - p0[0]) * e, p0[1] + (p1[1] - p0[1]) * e
                    frame = frames[i].copy()
                    if click:
                        r = click_ring(10 + 22 * t)
                        frame.paste(r, (int(x - 100), int(y - 100)), r)
                    frame.paste(arrow, (int(x), int(y)), arrow)
                    if first:
                        poster(frame, f"next{theme}")
                        first = False
                    write(frame)
