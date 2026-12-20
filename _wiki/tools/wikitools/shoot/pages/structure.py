"""How Wafer is built: the diagram and its drawings, the Viewer, the WebUI, the Tray, quitting."""

import math

from PIL import Image

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, THEMES, drawing, ink_over, lay, menu, menus_with_ring, save, scene
from wikitools.shoot.frame import framed, phone, taskbar, viewer, web

SHOTS = ["map_tall", "map_wide", "s_database", "s_folder", "s_indexer", "flow_tray", "flow_viewer", "flow_webui", "tray", "windows", "webui", "quit"]
TASKBAR_WIDTH = 360


def capture(app: App) -> None:
    scenes.windows(app, "look_gallery", "look_split", "tiny_standard")
    scenes.main_menu(app, "menu", "Process")
    scenes.tray_menu(app)
    scenes.web(app, "web_pc", "web_sp", "web_tiny")


def compose() -> None:
    sketches()
    maps()
    flows()
    pc, sp = web("web_pc"), web("web_sp")
    scene("windows", 790, 520, [(viewer("look_gallery", 480), 56, 56), (viewer("look_split", 480), 254, 145)])
    scene("webui", 790, 520, [(framed(pc[0], "browser", pc[1], 530), 56, 56), (phone(*sp, 170, 380), 554, 84, 44)])
    quit_all()
    tray()


def oval(cx, cy, a, b, t0=0, t1=360, n=9):
    return [(cx + a * math.cos(math.radians(t0 + (t1 - t0) * i / (n - 1))), cy + b * math.sin(math.radians(t0 + (t1 - t0) * i / (n - 1)))) for i in range(n)]


def sketch(name, w, h, seed, strokes):
    def draw(p):
        for k, (pts, closed) in enumerate(strokes):
            p.stroke(pts, seed + k, 0.16, 0.15, closed=closed)

    drawing(name, w, h, seed, draw)


PICTURES = {
    "wide": {"tray": (170, 494, 104, 48), "viewer": (117, 0, 210, 147), "webui": (117, 228, 210, 147), "db": (476, 157, 72, 60), "indexer": (656, 157, 72, 60), "folder": (821, 157, 72, 60)},
    "tall": {"tray": (108, 186, 104, 48), "viewer": (32, 0, 116, 81.2), "webui": (172, 0, 116, 81.2), "db": (74, 566, 72, 60), "indexer": (74, 392, 72, 60), "folder": (214, 392, 72, 60)},
}  # the pictures of the diagram's nodes over map_wide and map_tall (CSS px), as the theme lays them out on structure.html
CAPTION = 52.8  # the name and the line below a node's picture
DRAWN = {"db": (12, 6, 48, 49), "indexer": (12, 8, 48, 47), "folder": (6, 8, 60, 45)}  # the ink inside each drawing of sketches()


def sketches() -> None:
    """The drawings of the diagram: a folder, the indexer's lens, the database."""
    folder = [(6, 50), (6, 30), (6, 12), (9, 8), (26, 8), (32, 15), (48, 15), (63, 15), (66, 18), (66, 34), (66, 50), (63, 53), (36, 53), (9, 53), (6, 50)]
    sketch("s_folder", 72, 60, 11, [(folder, True), ([(7, 25), (36, 24.4), (65, 25)], False)])
    sketch(
        "s_indexer",
        72,
        60,
        31,
        [(oval(30, 26, 18, 18, -60, 300, 13), True), ([(43, 39), (51, 47), (60, 55)], False), ([(21, 22), (30, 21.6), (39, 22)], False), ([(21, 30), (27, 29.7), (34, 30)], False)],
    )
    side = [(12, 13), (12, 30), (12, 47), (18, 52), (36, 54.5), (54, 52), (60, 47), (60, 30), (60, 13)]
    sketch("s_database", 72, 60, 51, [(oval(36, 13, 24, 7, -90, 270, 13), True), (side, False), ([(12, 30), (18, 35), (36, 37.5), (54, 35), (60, 30)], False)])


def node(layout: str, name: str, whole: bool = False) -> tuple[float, float, float, float]:
    """A node of the diagram over the map of `layout`: the ink of its drawing (its picture for a screen), or with whole
    the picture and the name and line below it."""
    x, y, w, h = PICTURES[layout][name]
    if whole:
        return (x, y, w, h + CAPTION)
    ix, iy, iw, ih = DRAWN.get(name, (0, 0, w, h))
    return (x + ix, y + iy, iw, ih)


def maps() -> None:
    """The lines of the diagram, wide and tall: each leaves one node and points at another, curving smoothly into its side
    and passing no other node."""

    def wide(p):
        def n(name, whole=False):
            return node("wide", name, whole)

        for name in PICTURES["wide"]:
            p.avoid(n(name, True))
        pen.link(p, n("viewer"), "right", n("db"), "left", 310, via=[(360, 84), (393, 105.5), (433, 136.5)], b_at=0.3, square=False)
        pen.link(p, n("webui"), "right", n("db"), "left", 313, via=[(360, 291), (393, 269.5), (433, 238.5)], b_at=0.7, square=False)
        pen.link(p, n("indexer"), "left", n("db"), "right", 316)
        pen.link(p, n("indexer"), "right", n("folder"), "left", 319)
        pen.link(p, n("tray"), "top", n("webui", True), "bottom", 301, both=True)
        pen.link(p, n("tray"), "left", n("viewer"), "left", 304, via=[(50, 516), (42, 460), (41, 300), (42, 147), (60, 80)], both=True)
        pen.link(p, n("tray"), "right", n("indexer", True), "bottom", 307, via=[(452, 518), (612, 516), (668, 500), (690, 462)], both=True)

    def tall(p):
        def n(name, whole=False):
            return node("tall", name, whole)

        for name in PICTURES["tall"]:
            p.avoid(n(name, True))
        pen.link(p, n("tray"), "top", n("viewer", True), "bottom", 331, a_at=0.27, b_at=0.66, both=True, square=False)
        pen.link(p, n("tray"), "top", n("webui", True), "bottom", 334, a_at=0.73, b_at=0.34, both=True, square=False)
        pen.link(p, n("tray", True), "bottom", n("indexer"), "top", 337, a_at=0.27, b_at=0.73, both=True, square=False)
        pen.link(p, n("indexer", True), "bottom", n("db"), "top", 340)
        pen.link(p, n("indexer"), "right", n("folder"), "left", 343)
        pen.link(p, n("viewer"), "left", n("db"), "left", 346, via=[(16, 62), (12, 100), (12, 320), (13, 540), (22, 584), (48, 597)], a_at=0.6, square=False)
        pen.link(p, n("webui"), "right", n("db"), "right", 349, via=[(304, 62), (308, 100), (308, 320), (307, 540), (294, 584), (256, 597)], a_at=0.6, square=False)

    drawing("map_wide", 904, 597, 61, wide)
    drawing("map_tall", 320, 682, 62, tall)


def flows() -> None:
    """The small pictures inside the diagram: the Tray icon, a Viewer, a WebUI."""
    bar, x = taskbar(TASKBAR_WIDTH)
    save(bar.crop((round(x * 2) - 104, 0, round(x * 2) + 104, bar.height)), "flow_tray")
    save(viewer("tiny_standard", 210, 147), "flow_viewer")
    tiny = web("web_tiny")
    save(framed(tiny[0], "browser", tiny[1], 210, 147), "flow_webui")


def quit_all() -> None:
    """The menu with Process open, Quit All ringed."""
    a, b = menu("menu_1"), menu("menu_0")
    w, h = (a.width + b.width) // 2 + 6 + 2 * G, max(a.height // 2, b.height // 2) + 8 + 2 * G

    def ring(p):
        by = G + b.height / 2 - 27
        bx = G + a.width / 2 + 6
        ring = (bx + 8, by + 3, b.width / 2 - 16, 21)
        pen.loop(p, *ring, 210)
        pen.note(p, None, ring[0] + ring[2] + 46, ring[1] + ring[3] / 2 - 15.5, ring, 220)

    menus_with_ring("quit", [(a, (G * 2, G * 2)), (b, (G * 2 + a.width + 12, G * 2))], (w, h), ring, 210)


def tray() -> None:
    """The right end of the taskbar with the Wafer icon ringed, its menu above it."""
    bar, x = taskbar(TASKBAR_WIDTH)
    m = menu("tray_0")
    by = G + m.height // 2 + 14
    w, h = TASKBAR_WIDTH + 2 * G, by + 48 + 52
    parts = [(bar, G, by, 8), (m, round(G + x - m.width / 4), G, 12)]
    for theme, (bg, edge, color, dark) in THEMES.items():
        c = Image.new("RGB", (w * 2, h * 2), bg)
        for im, px, py, r in parts:
            lay(c, im, px * 2, py * 2, r, edge, dark)
        p = pen.Pen(w, h)
        for im, px, py, _ in parts:
            p.over(im, px, py)
        cx, cy = G + x, by + 24
        ring = (cx - 15, cy - 15, 30, 30)
        pen.loop(p, *ring, 230)
        pen.note(p, None, cx + 33, by + 48 + 30, ring, 230)
        ink_over(c, p.ink(230), color)
        save(c, "tray" + theme)
