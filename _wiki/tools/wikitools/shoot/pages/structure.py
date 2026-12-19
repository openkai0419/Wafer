"""How Wafer is built: the diagram and its drawings, the Viewer, the WebUI, the Tray, quitting, the panels of a window."""

import math

from PIL import Image

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, THEMES, annotate, drawing, ink_over, lay, menu, menus_with_ring, record, save, scene
from wikitools.shoot.frame import framed, phone, taskbar, viewer, web

SHOTS = ["map_tall", "map_wide", "s_database", "s_folder", "s_indexer", "flow_tray", "flow_viewer", "flow_webui", "tray", "windows", "webui", "quit", "panels"]
TASKBAR_WIDTH = 360


def capture(app: App) -> None:
    scenes.windows(app, "big_standard", "look_gallery", "look_split", "tiny_standard")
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
    panels()
    tray()


def oval(cx, cy, a, b, t0=0, t1=360, n=9):
    return [(cx + a * math.cos(math.radians(t0 + (t1 - t0) * i / (n - 1))), cy + b * math.sin(math.radians(t0 + (t1 - t0) * i / (n - 1)))) for i in range(n)]


def sketch(name, w, h, seed, strokes):
    def draw(p):
        for k, (pts, closed) in enumerate(strokes):
            p.stroke(pts, seed + k, 0.16, 0.15, closed=closed)

    drawing(name, w, h, seed, draw)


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


def maps() -> None:
    """The arrows of the diagram, wide and tall."""

    def wide(p):
        pen.arrow(p, [(444, 73), (492, 88), (540, 122), (572, 164)], 310)
        pen.arrow(p, [(444, 301), (492, 286), (538, 250), (568, 208)], 313)
        pen.arrow(p, [(756, 188), (730, 186), (702, 187), (668, 188)], 316)
        pen.arrow(p, [(846, 188), (870, 186), (896, 187), (920, 188)], 319)
        pen.both(p, [(330, 486), (329, 470), (330, 454), (330, 438)], 301)
        pen.both(p, [(258, 542), (190, 540), (158, 516), (150, 460), (149, 300), (150, 147), (158, 99), (184, 77), (216, 73)], 304)
        pen.both(p, [(402, 542), (560, 543), (720, 540), (778, 524), (798, 482), (801, 396), (800, 282)], 307)

    def tall(p):
        pen.both(p, [(132, 178), (126, 166), (118, 154), (108, 142)], 331)
        pen.both(p, [(188, 178), (194, 166), (202, 154), (212, 142)], 334)
        pen.both(p, [(134, 344), (128, 356), (122, 370), (118, 386)], 337)
        pen.arrow(p, [(110, 512), (109, 526), (110, 542), (110, 558)], 340)
        pen.arrow(p, [(154, 422), (170, 421), (190, 422), (208, 422)], 343)
        pen.arrow(p, [(27, 48), (16, 60), (12, 100), (12, 320), (13, 540), (22, 584), (42, 597), (68, 597)], 346)
        pen.arrow(p, [(293, 48), (304, 60), (308, 100), (308, 320), (307, 540), (294, 584), (256, 597), (154, 597)], 349)

    drawing("map_wide", 1018, 644, 61, wide)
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
        pen.loop(p, bx + 8, by + 3, b.width / 2 - 16, 21, 210)
        pen.note(p, None, bx + b.width / 2 + 30, by - 38, (bx + b.width / 2 - 1, by + 13), 220, k=0.5)

    menus_with_ring("quit", [(a, (G * 2, G * 2)), (b, (G * 2 + a.width + 12, G * 2))], (w, h), ring, 210)


def panels() -> None:
    """The whole window with every panel named."""
    g = record("big_standard")
    k = 880 / g["MainWindow"][0][2]
    im = viewer("big_standard", 880, 578)
    dy = round(31 * k)
    w, h = im.width / 2, im.height / 2

    def at(name):
        return [v * k + (dy if i == 1 else 0) for i, v in enumerate(g[name][0][:4])]

    def draw(note, box, brace, under, hooked):
        _, y, _, _ = at("WorkspaceToolbarWidget")
        _, y2, _, h2 = at("IconButtonBar")
        brace(1, "left", 0, y + 2, y2 + h2 - 1)
        _, y, _, bh = at("LazyFolderTreeView")
        brace(2, "left", 0, y + 3, y + bh - 3)
        x, y, bw, bh = at("SearchContainer")
        under(x + 4, x + bw - 4, y + bh + 9)
        hooked(3, x + bw - 14, -30, (x + bw + 3, y + bh + 9))
        x, _, bw, _ = at("GridView")
        brace(4, "bottom", h, x + 3, x + bw - 3)
        _, y, _, bh = at("ContentViewerWidget")
        brace(5, "right", w, y + 3, y + bh - 3)
        _, y, _, bh = at("MetaViewerWidget")
        brace(6, "right", w, y + 3, y + bh - 3)

    annotate(im, "panels", 3, draw)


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
        cx, cy = G + x, by + 24
        pen.loop(p, cx - 15, cy - 15, 30, 30, 230)
        pen.note(p, None, cx + 70, by + 48 + 30, (cx + 3, cy + 19), 230, k=0.6)
        ink_over(c, p.ink(230), color)
        save(c, "tray" + theme)
