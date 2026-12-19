"""Viewing pictures and videos: the panels of a window, the three panels working together, the film of showing the next file,
and the film of the FileViewer showing a photo, a video and an animated picture."""

import re
import subprocess
import time

from PIL import Image, ImageDraw, ImageSequence

from wikitools.shoot import scenes
from wikitools.shoot.app import CALL_TIMEOUT, App, split
from extensions.ffmpeg._downloader import get_ffmpeg_path
from wikitools.shoot.compose import KEY_INK, G, THEMES, annotate, cursor, load, mat, poster, record, video
from wikitools.shoot.frame import viewer
from wikitools.shoot.photos import ANIMATION_MS, animation, photo
from wikitools.shoot.photos import video as video_file

SHOTS = ["panels", "view_flow", "next", "types"]
STEPS = [None, "next", "next", "next", "next", "prev", "prev"]
PANELS_X = 207  # the CSS x where the GridViewer starts in view_main
PAGE_W = 790
NEXT_OUTER = (1840, 1060)
FPS = 30
# the film of the types: ↓ pressed at these times (s) goes photo → video → animated picture; the film ends at TYPES_END
TYPES_PRESS, TYPES_END = (1.6, 5.2), 8.8
SHOWN_AFTER = 0.1  # the next file shows this long after ↓
KEY_LIT = 0.24  # how long the key picture stays lit
BAR_SECONDS = 4  # the control bar is shot at 0, 1, 2 and 3 s of the video: the film plays its first 3.6 s


def capture(app: App) -> None:
    scenes.windows(app, "big_standard")
    scenes.view_main(app)
    if "look_fv0" not in app.taken:
        next_steps(app)
    if "look_types_0" not in app.taken:
        types_steps(app)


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


def types_steps(app: App) -> None:
    """The FileViewer on the last photo of the mountains, the video after it and the animated picture after that (↓ each time).
    mpv draws in a native window that a grab leaves black and the animation never stands still, so compose paints the
    frames of both files where these shots place them."""
    next_layout(app)
    app.clear_query()
    app.open(video_file(1))
    app.idle()
    app.go("fv.prev_file")
    for i in range(3):
        if i:
            app.go("fv.next_file")
        time.sleep(1.5)
        app.idle()
        app.shot(f"look_types_{i}", settle=i < 2)
        if i == 1:
            video_bar_steps(app)
    app.go("fv.prev_file")
    app.go("fv.prev_file")
    time.sleep(1)
    app.idle()


def video_bar_steps(app: App) -> None:
    """The control bar of the video, kept shown: once playing (for its pause button) and paused at each whole second of the
    part the film plays, so that its time and seek bar follow the frames compose pastes. A second forward is a second of
    frame steps: a seek lands on a key frame, and the clip has one only every few seconds."""
    show_video_bar_as_on_hover(app)
    app.shot("look_types_bar", settle=False)
    app.go("vview.toggle_pause")
    app.go("vview.seek_backward", seconds=10)
    for second in range(BAR_SECONDS):
        for _ in range(clip_fps() if second else 0):
            app.go("vview.frame_step")
        time.sleep(1)
        app.shot(f"look_types_bar{second}")


def show_video_bar_as_on_hover(app: App) -> None:
    """What the mouse over the bar does (show it, stop the timer that hides it): the bar shows on mouse moves over mpv's
    native window, which a sent mouse move does not reach. get_property calls a method it is given."""
    for method in ("_show_controls", "_on_control_enter"):
        app.session.call("get_property", {"name": "VideoViewerWidget", "prop": method}, None, CALL_TIMEOUT)
    time.sleep(0.5)


def compose() -> None:
    named_panels()
    view_flow()
    next_film()
    types_film()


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


def types_film() -> None:
    """The FileViewer showing a photo, a video (its control bar shown) and an animated picture in turn, the ↓ key below lit
    while it is pressed."""
    data = [record(f"look_types_{i}") for i in range(3)]
    s = data[0]["scale"]
    cx, cy, cw, ch = data[0]["ContentViewerWidget"][0][:4]
    k = (PAGE_W - 2 * G) * 2 / (cw * s)

    def panel(name):
        p = load(name).crop((round(cx * s), round(cy * s), round((cx + cw) * s), round((cy + ch) * s)))
        return p.resize((round(p.width * k), 2 * round(p.height * k / 2)), Image.LANCZOS)

    def place(widget, size):  # where a picture of `size` is drawn contained and centered in `widget` of shot 1 or 2, panel px
        x, y, w, h = (v * s * k for v in widget[:4])
        q = min(w / size[0], h / size[1])
        fw, fh = round(size[0] * q), round(size[1] * q)
        return (round(x - cx * s * k + (w - fw) / 2), round(y - cy * s * k + (h - fh) / 2)), (fw, fh)

    shown = [press + SHOWN_AFTER for press in TYPES_PRESS]
    with Image.open(animation()) as im:
        cells = [f.convert("RGB") for f in ImageSequence.Iterator(im)]
    cell_at, cell_size = place(data[2]["AnimatedViewerWidget"][0], cells[0].size)
    cells = [c.resize(cell_size, Image.LANCZOS) for c in cells]
    clip_at, clip_size = place(data[1]["VideoViewerWidget"][0], (1920, 1080))
    stills = [panel(f"look_types_{i}") for i in range(3)]
    bx, by, bw, bh = ((v - o) * s * k for v, o in zip(record("look_types_bar")["VideoControlBar"][0][:4], (cx, cy, 0, 0)))
    bar_box = (round(bx), round(by), round(bx + bw), round(by + bh))
    px, py, pw, ph = ((v - o) * s * k for v, o in zip(min(record("look_types_bar")["_MediaButton"])[:4], (cx, cy, 0, 0)))
    pause_box = (round(px), round(py), round(px + pw), round(py + ph))
    pause = panel("look_types_bar").crop(pause_box)
    bars = []
    for second in range(BAR_SECONDS):
        bar = panel(f"look_types_bar{second}")
        bar.paste(pause, pause_box[:2])
        bars.append(bar.crop(bar_box))
    for theme in THEMES:
        on, idle, key = KEY_INK[theme]
        chips = {lit: down_key(lit, on, idle, key) for lit in (False, True)}
        clip = clip_frames(clip_size, sum(shown[0] <= n / FPS < shown[1] for n in range(round(TYPES_END * FPS))))
        first = mat(stills[0], theme)
        with video(f"types{theme}", first.size, fps=FPS) as write:
            for n in range(round(TYPES_END * FPS)):
                t = n / FPS
                i = sum(t >= at for at in shown)
                picture = stills[i].copy()
                if i == 1:
                    picture.paste(next(clip), clip_at)
                    picture.paste(bars[min(int(t - shown[0]), BAR_SECONDS - 1)], bar_box[:2])
                elif i == 2:
                    ms = (t - shown[1]) * 1000
                    picture.paste(cells[int(ms // ANIMATION_MS) % len(cells)], cell_at)
                frame = mat(picture, theme)
                lit = any(0 <= t - press < KEY_LIT for press in TYPES_PRESS)
                frame.paste(chips[lit], ((frame.width - chips[lit].width) // 2, frame.height - G - chips[lit].height // 2), chips[lit])
                if n == 0:
                    poster(frame, f"types{theme}")
                write(frame)


def clip_fps() -> int:
    """The frame rate of the video, rounded: what ffmpeg says of its stream."""
    info = subprocess.run([get_ffmpeg_path(), "-hide_banner", "-i", str(video_file(1))], capture_output=True, text=True, encoding="utf-8").stderr
    return round(float(re.search(r"([\d.]+) fps", info).group(1)))


def clip_frames(size: tuple[int, int], count: int):
    """The first `count` frames of the video at FPS, at `size`: what the FileViewer plays after ↓. All are read, so ffmpeg ends."""
    w, h = size
    cmd = [get_ffmpeg_path(), "-v", "error", "-i", str(video_file(1)), "-frames:v", str(count), "-vf", f"fps={FPS},scale={w}:{h}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as out:
        while chunk := out.stdout.read(w * h * 3):
            yield Image.frombytes("RGB", size, chunk)


def down_key(lit: bool, on: tuple, idle: str, key: str) -> Image.Image:
    """The ↓ key, drawn at 8x and reduced; lit while it is pressed."""
    layer = Image.new("RGBA", (30 * 8, 30 * 8))
    q = ImageDraw.Draw(layer)
    q.rounded_rectangle((4, 4, 30 * 8 - 4, 30 * 8 - 4), 40, outline=on if lit else idle, width=10, fill=on if lit else None)
    ink = key if lit else on
    q.rounded_rectangle((15 * 8 - 6, 8 * 8, 15 * 8 + 6, 19 * 8), 6, fill=ink)
    q.polygon([(10 * 8, 16 * 8), (20 * 8, 16 * 8), (15 * 8, 22 * 8)], fill=ink)
    return layer.resize((60, 60), Image.LANCZOS)
