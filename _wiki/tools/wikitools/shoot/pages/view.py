"""Viewing pictures and videos: the panels of a window, the three panels working together, the film of showing the next file,
and a video in the FileViewer."""

import time

from PIL import Image, ImageDraw

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from extensions.ffmpeg._downloader import get_ffmpeg_path
from wafer.core.platform.process import run_external
from wikitools.shoot.compose import SHOTS as SHOT_FILES
from wikitools.shoot.compose import G, THEMES, annotate, cursor, load, mat, poster, record, save, video
from wikitools.shoot.frame import viewer
from wikitools.shoot.photos import photo
from wikitools.shoot.photos import video as video_file

SHOTS = ["panels", "view_flow", "next", "video_play"]
STEPS = [None, "next", "next", "next", "next", "prev", "prev"]
PANELS_X = 207  # the CSS x where the GridViewer starts in view_main
PAGE_W = 790
NEXT_OUTER = (1840, 1060)
FPS = 30
FIRST_FRAME = "look_video_frame.png"


def capture(app: App) -> None:
    scenes.windows(app, "big_standard")
    scenes.view_main(app)
    if "look_fv0" not in app.taken:
        next_steps(app)
    if "look_video" not in app.taken:
        playing(app)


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


def playing(app: App) -> None:
    """The FileViewer showing the video, paused. mpv draws in a native window that a grab leaves black, so the first frame
    is kept beside the shot for compose to paste."""
    next_layout(app)
    app.open(video_file(1), select_folder=False)
    app.idle()
    app.go("vview.toggle_pause")
    time.sleep(1.5)
    app.shot("look_video")
    run_external([get_ffmpeg_path(), "-v", "error", "-y", "-i", str(video_file(1)), "-frames:v", "1", str(SHOT_FILES / FIRST_FRAME)], timeout=60, capture_output=True, check=True)


def compose() -> None:
    named_panels()
    view_flow()
    next_film()
    video_play()


def named_panels() -> None:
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


def view_flow() -> None:
    im = load("view_main")
    panels = im.crop((PANELS_X * 2, 0, im.width, im.height))
    k = (PAGE_W - 2 * G) / (panels.width / 2)
    panels = panels.resize((round(panels.width * k), round(panels.height * k)), Image.LANCZOS)

    def flow(note, box, brace):
        box((216 - PANELS_X) * k, 255 * k, 206 * k, 146 * k)
        note(1, -30, 330 * k, ((216 - PANELS_X - 6) * k, 330 * k))
        w = panels.width / 2
        brace(2, "right", w, 8 * k, 304 * k)
        brace(3, "right", w, 318 * k, 612 * k)

    annotate(panels, "view_flow", 70, flow)


def next_film() -> None:
    """Close on the FileViewer: clicks on its right half show the next file, on its left half the previous one."""
    cx, cy, cw, ch = record("look_fv0")["ContentViewerWidget"][0][:4]

    def viewer_of(i):
        p = load(f"look_fv{i}").crop((cx * 2, cy * 2, (cx + cw) * 2, (cy + ch) * 2))
        k = (PAGE_W - 2 * G) * 2 / p.width
        return p.resize((round(p.width * k), 2 * round(p.height * k / 2)), Image.LANCZOS), k

    k = viewer_of(0)[1]

    def spot(side):  # 2x px on the mat: the middle of a half of the FileViewer
        return (G * 2 + cw * (0.75 if side == "next" else 0.25) * 2 * k, G * 2 + ch * 0.5 * 2 * k)

    def ring(r):
        layer = Image.new("RGBA", (200, 200))
        ImageDraw.Draw(layer).ellipse((100 - r, 100 - r, 100 + r, 100 + r), outline=(255, 255, 255, 230), width=5)
        return layer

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
        frames = [mat(viewer_of(i)[0], theme) for i in range(len(STEPS))]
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
                        r = ring(10 + 22 * t)
                        frame.paste(r, (int(x - 100), int(y - 100)), r)
                    frame.paste(arrow, (int(x), int(y)), arrow)
                    if first:
                        poster(frame, f"next{theme}")
                        first = False
                    write(frame)


def video_play() -> None:
    """The FileViewer with the first frame of the video pasted where mpv shows it: centered and contained, black around."""
    data = record("look_video")
    s = data["scale"]
    cx, cy, cw, ch = data["ContentViewerWidget"][0][:4]
    vx, vy, vw, vh = data["VideoViewerWidget"][0][:4]
    shot = load("look_video")
    frame = Image.open(SHOT_FILES / FIRST_FRAME).convert("RGB")
    k = min(vw * s / frame.width, vh * s / frame.height)
    frame = frame.resize((round(frame.width * k), round(frame.height * k)), Image.LANCZOS)
    shot.paste(frame, (round(vx * s + (vw * s - frame.width) / 2), round(vy * s + (vh * s - frame.height) / 2)))
    panel = shot.crop((round(cx * s), round(cy * s), round((cx + cw) * s), round((cy + ch) * s)))
    k = (PAGE_W - 2 * G) * 2 / panel.width
    panel = panel.resize((round(panel.width * k), 2 * round(panel.height * k / 2)), Image.LANCZOS)
    for theme in THEMES:
        save(mat(panel, theme), f"video_play{theme}")
