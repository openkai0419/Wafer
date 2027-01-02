"""Turns shots into media: the page-colored mat, the frame round a window, the hand-drawn notes, 1x and 2x files.
Every size is in CSS px of the page; shots are taken at 2x, so a picture is written as <name>@2x.webp and <name>.webp."""

import json
import os
import re
import subprocess
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from wikitools.shoot import pen

WIKI = Path(__file__).resolve().parents[3]
SHOTS_ROOT = WIKI / "shots"  # a folder for each page: see shots()
MEDIA = WIKI / "media"
G = 56  # the least gap between a picture and the edge of its mat; the numbers of the notes live in it
COLUMN = 790  # CSS px: the widest film of the text column, mat included
THEMES = {"": ("#1b1c1f", "#565a63", (250, 250, 250), 110), "-light": ("#f1f2f4", "#9ea2aa", (28, 29, 32), 60)}  # mat, edge, ink, shadow
KEY_INK = {"": ((243, 243, 244), "#777a81", "#1c1d1f"), "-light": ((28, 29, 32), "#8a8e96", "#f3f3f4")}  # key pictures: lit, idle, the letter on a lit key
PAPER = (250, 250, 250)  # the ink over a picture is always white
NEUTRAL_DRIVE = "D:"
NEUTRAL_ROOT = f"{NEUTRAL_DRIVE}/Photos"
PATH = re.compile(r"^[A-Za-z]:[\\/](?:.*[\\/])?([^\\/]+)[\\/]([^\\/]+)$")
PHOTOS_PATH = re.compile(r"^[A-Za-z]:[\\/](?:.*[\\/])?Photos((?:[\\/][^\\/]+)*)$")  # the photo folder of the shooting profile, or a path in it
SCRATCH_PATH = re.compile(r"^[A-Za-z]:[\\/](?:.*[\\/])?scratch((?:[\\/][^\\/]+)+)$")  # another folder of the shooting profile's scratch
PATH_FONT, PATH_SIZE, PATH_SPACING = "segoeui.ttf", 12, 4
CHANGED_LEVEL = 24  # a pixel counts as changed when one of its channels moves more than this (0-255)
CHANGED_PIXELS = 100  # a picture counts as changed when more pixels than this changed; a word changing on a button changes hundreds
WINDOW_TOP = 40  # CSS px from the top of a film's cut to a window laid over it (Layers.add)
RESTART_FADE, RESTART_GONE = 1 / 6, 1.2  # s a window takes to close when Wafer restarts, and the bare mat shows after
VIDEO_COLOR = ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def font(name: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(name, round(size))


def neutral(text: str) -> str:
    """A path on this machine as the wiki shows it: the photo folder is D:/Photos, so a photo is D:/Photos/<folder>/<file>; another
    folder of the profile's scratch stands on D: too."""
    if match := PHOTOS_PATH.match(text.strip()):
        return NEUTRAL_ROOT + match[1].replace("\\", "/")
    if match := SCRATCH_PATH.match(text.strip()):
        return NEUTRAL_DRIVE + match[1].replace("\\", "/")
    match = PATH.match(text.strip())
    return f"{NEUTRAL_ROOT}/{match[1]}/{match[2]}" if match else text


def changed_pixels(a: np.ndarray, b: np.ndarray) -> int:
    """How many pixels of two pictures of one size (int16 arrays) differ visibly."""
    return int((np.abs(a - b).max(axis=2) > CHANGED_LEVEL).sum())


def wrap(text: str, width: float, face: ImageFont.FreeTypeFont) -> str:
    """D:/Photos/, the folder and the file on as few lines as fit in width, broken only after a slash."""
    lines: list[str] = []
    for part in re.findall(r"[^/]*/|[^/]+$", text):
        if lines and face.getlength(lines[-1] + part) <= width:
            lines[-1] += part
        else:
            lines.append(part)
    return "\n".join(lines)


_page = ""


@contextmanager
def page_shots(name: str) -> Iterator[None]:
    """The shots written and read inside are those of the page `name`."""
    global _page
    before, _page = _page, name
    shots().mkdir(parents=True, exist_ok=True)
    try:
        yield
    finally:
        _page = before


def shots() -> Path:
    """The folder of the page being shot or composed: pages name their shots freely, and never see each other's."""
    return SHOTS_ROOT / _page


def load(name: str) -> Image.Image:
    """A shot with every path it recorded painted over by its neutral form, which the record holds."""
    image = Image.open(shots() / f"{name}.png").convert("RGB")
    record = shots() / f"{name}.json"
    if not record.is_file():
        return image
    data = json.loads(record.read_text("utf-8"))
    s = data.get("scale", 1)
    draw = ImageDraw.Draw(image)
    face = font(PATH_FONT, PATH_SIZE * s)
    for x, y, w, h, text in data.get("paths", []):
        box = (round(x * s), round(y * s), round((x + w) * s), round((y + h) * s))
        fill = Counter(image.crop(box).getdata()).most_common(1)[0][0]  # the ground of the text: a selected row's band too
        draw.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), fill=fill)
        draw.multiline_text((x * s, y * s - 1), wrap(text, w * s, face), font=face, fill="#fff", spacing=PATH_SPACING * s)
    return image


def drawn(name: str, theme: str) -> Image.Image:
    """A window laid over a film: a shot, or the picture of `theme` of a window drawn in both (frame.folder_picker)."""
    return load(name + theme) if theme and (shots() / f"{name}{theme}.png").is_file() else load(name)


def record(name: str) -> dict:
    return json.loads((shots() / f"{name}.json").read_text("utf-8"))


def list_row(shot: str, rows: tuple[str, ...], text: str) -> tuple:
    """The row `text` of the list of a combo box (CSS px of its window), its rows being `rows` top to bottom."""
    x, y, w, h = next(boxes for kind, boxes in record(shot).items() if kind.endswith("ListView"))[0][:4]
    row = h / len(rows)
    return (x, y + row * rows.index(text), w, row)


def mask(w: int, h: int, r: float) -> Image.Image:
    m = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), r * 4, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def lay(canvas: Image.Image, im: Image.Image, x: int, y: int, r: float, edge: str, shadow: int, blur: int = 20, drop: int = 10) -> None:
    """A picture with a rounded edge and a soft shadow below it, at 2x px."""
    sh = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((x, y + drop, x + im.width, y + im.height + drop), r, fill=shadow)
    canvas.paste(Image.new("RGB", canvas.size, "#000000"), (0, 0), sh.filter(ImageFilter.GaussianBlur(blur)))
    canvas.paste(Image.new("RGB", (im.width + 2, im.height + 2), edge), (x - 1, y - 1), mask(im.width + 2, im.height + 2, r + 1))
    canvas.paste(im, (x, y), mask(im.width, im.height, r))


def mat(im: Image.Image, theme: str, r: int = 6) -> Image.Image:
    """The shot (2x) on the page color, with the least gap on every side."""
    bg, edge, _, dark = THEMES[theme]
    c = Image.new("RGB", (im.width + G * 4, im.height + G * 4), bg)
    lay(c, im, G * 2, G * 2, r * 2, edge, dark)
    return c


def save(c: Image.Image, name: str) -> None:
    c.save(MEDIA / f"{name}@2x.webp", quality=90, method=6)
    c.resize((c.width // 2, c.height // 2), Image.LANCZOS).save(MEDIA / f"{name}.webp", quality=94, method=6)


def save_within(c: Image.Image, name: str, width_css: int) -> None:
    """save() a 2x picture, first scaled down when it is wider than `width_css`."""
    if c.width > width_css * 2:
        c = c.resize((width_css * 2, round(c.height * width_css * 2 / c.width)), Image.LANCZOS)
    save(c, name)


def ink_over(c: Image.Image, ink: Image.Image, color: tuple, *papers: tuple[Image.Image, int, int]) -> None:
    """Lays the ink in the page's color, white where it crosses one of `papers` (a picture and its top left, 2x px)."""
    layer = Image.new("RGB", c.size, color)
    for im, x, y in papers:
        layer.paste(PAPER, (x, y, x + im.width, y + im.height))
    c.paste(layer, (0, 0), ink.resize(c.size, Image.LANCZOS))


def annotate(im: Image.Image, name: str, seed: int, draw: Callable) -> None:
    """draw(note, box, brace) works in the shot's own CSS px; the same ink is laid over both themes. note(n, x, y, part)
    points at a part box (x, y, w, h), or at each of a list of them, from the number at x, y."""
    w, h = im.width / 2 + 2 * G, im.height / 2 + 2 * G
    p = pen.Pen(w, h)
    p.over(im, G, G)
    st = [seed]

    def note(n, x, y, part, **k):
        st[0] += 10
        boxes = [(b[0] + G, b[1] + G, b[2], b[3]) for b in part] if isinstance(part[0], (tuple, list)) else (part[0] + G, part[1] + G, part[2], part[3])
        pen.note(p, n, x + G, y + G, boxes, st[0], **k)

    def box(x, y, bw, bh):
        st[0] += 10
        pen.loop(p, x + G, y + G, bw, bh, st[0])

    def brace(n, side, edge, a, b, curly=False):
        st[0] += 10
        pen.bracket(p, n, side, edge + G, a + G, b + G, st[0], curly)

    draw(*(note, box, brace)[: draw.__code__.co_argcount])
    ink = p.ink(seed)
    for theme, (_, _, color, _) in THEMES.items():
        c = mat(im, theme)
        ink_over(c, ink, color, (im, G * 2, G * 2))
        save(c, name + theme)


def scene(name: str, w: int, h: int, parts: list[tuple], draw: Callable[[pen.Pen], None] | None = None, seed: int = 0) -> None:
    """Several pictures on one mat: (picture, x, y[, radius]) in CSS px, the last one in front; draw(pen) inks the mat in
    the same CSS px, white over the pictures."""
    ink = None
    if draw:
        p = pen.Pen(w, h)
        for im, x, y, *_ in parts:
            p.over(im, x, y)
        draw(p)
        ink = p.ink(seed)
    for theme, (bg, edge, color, dark) in THEMES.items():
        c = Image.new("RGB", (w * 2, h * 2), bg)
        for im, x, y, *r in parts:
            lay(c, im, x * 2, y * 2, r[0] if r else 12, edge, dark)
        if ink:
            ink_over(c, ink, color, *((im, x * 2, y * 2) for im, x, y, *_ in parts))
        save(c, name + theme)


def crop(im: Image.Image, name: str, box: tuple[float, float, float, float], size: tuple[int, int] | None = None) -> None:
    """The part `box` (x, y, w, h CSS px) of a shot on the mat (around)."""
    picture, _ = around(im, box, size)
    scene(name, picture.width // 2 + 2 * G, picture.height // 2 + 2 * G, [(picture, G, G)])


def window_cut(window: tuple[float, float], box: tuple[float, float, float, float], size: tuple[int, int] | None = None) -> tuple[float, float, float, float]:
    """The rect (x, y, w, h CSS px) of a window `window` large that a picture of the part `box` shows: the part alone, never
    past the window's edge. Given a `size`, the rect is that large from the part's top left, moved back inside the window
    where it would run past its edge."""
    (ww, wh), (x, y, w, h) = window, box
    if size is None:
        left, top = max(0, x), max(0, y)
        return left, top, min(ww, x + w) - left, min(wh, y + h) - top
    sw, sh = size
    left, top = min(max(0, x), ww - sw), min(max(0, y), wh - sh)
    if left < 0 or top < 0 or left + sw < x + w or top + sh < y + h:
        raise ValueError(f"a {sw}x{sh} CSS px picture of the {ww:g}x{wh:g} window cannot hold the part {box}")
    return left, top, sw, sh


def around(im: Image.Image, box: tuple[float, float, float, float], size: tuple[int, int] | None = None) -> tuple[Image.Image, tuple[float, float]]:
    """The part `box` (x, y, w, h CSS px) of a shot (2x) as window_cut takes it, and the window's CSS px where the picture
    starts."""
    x, y, w, h = window_cut((im.width / 2, im.height / 2), box, size)
    left, top = round(x * 2), round(y * 2)
    return im.crop((left, top, left + round(w * 2), top + round(h * 2))), (x, y)


def small(im: Image.Image, w: int) -> Image.Image:
    return im.resize((w * 2, round(im.height * w * 2 / im.width)), Image.LANCZOS)


def menu(name: str) -> Image.Image:
    """A popup menu without the rim and shadow Windows draws round it."""
    m = load(name)
    return m.crop((4, 4, m.width - 6, m.height - 6))


def popup_over(window: Image.Image, popup: Image.Image, x: int, y: int) -> Image.Image:
    """A menu laid over its window, as it stood on the screen (2x px)."""
    lay(window, popup, x, y, 24, "#3a3d42", 170, blur=14, drop=8)
    return window


def menus_with_ring(name: str, parts: list[tuple[Image.Image, tuple[int, int]]], size: tuple[int, int], ring: Callable[[pen.Pen], None], seed: int) -> None:
    """Menus side by side on the mat, the last one with ink drawn by ring() over it."""
    w, h = size
    for theme, (bg, edge, color, dark) in THEMES.items():
        c = Image.new("RGB", (w * 2, h * 2), bg)
        sh = Image.new("L", c.size, 0)
        draw = ImageDraw.Draw(sh)
        for im, (x, y) in parts:
            draw.rounded_rectangle((x, y + 10, x + im.width, y + im.height + 10), 24, fill=dark)
        c.paste(Image.new("RGB", c.size, "#000000"), (0, 0), sh.filter(ImageFilter.GaussianBlur(20)))
        for im, (x, y) in parts:
            c.paste(Image.new("RGB", (im.width + 2, im.height + 2), edge), (x - 1, y - 1), mask(im.width + 2, im.height + 2, 25))
            c.paste(im, (x, y), mask(im.width, im.height, 24))
        p = pen.Pen(w, h)
        for im, (x, y) in parts:
            p.over(im, x / 2, y / 2)
        ring(p)
        last, (lx, ly) = parts[-1]
        ink_over(c, p.ink(seed), color, (last, lx, ly))
        save(c, name + theme)


def drawing(name: str, w: int, h: int, seed: int, draw: Callable[[pen.Pen], None], width: float = 2.2) -> None:
    """Line drawings: white ink with alpha, colored by the page through a mask (PNG)."""
    p = pen.Pen(w, h, width)
    draw(p)
    m = p.ink(seed).resize((w * 2, h * 2), Image.LANCZOS)
    for theme, (_, _, color, _) in THEMES.items():
        o = Image.new("RGBA", m.size, color)
        o.putalpha(m)
        o.save(MEDIA / f"{name}{theme}.png")


@contextmanager
def video(name: str, size: tuple[int, int], crf: int = 20, fps: int = 30) -> Iterator[Callable[[Image.Image], None]]:
    """Writes the frames given to the yielded function as media/<name>.mp4 (H.264, 2x); the last film stays until the new one
    is whole."""
    partial = MEDIA / f"{name}.partial.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-", *VIDEO_COLOR]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(partial)]
    out = subprocess.Popen(cmd, stdin=subprocess.PIPE, bufsize=0)

    def write(frame: Image.Image) -> None:
        try:
            out.stdin.write(frame.tobytes())
        except OSError as e:
            raise RuntimeError(f"ffmpeg stopped while writing {name}.mp4 (exit {out.poll()})") from e

    try:
        yield write
        out.stdin.close()
        if out.wait():
            raise RuntimeError(f"ffmpeg could not write {name}.mp4 (exit {out.returncode})")
        os.replace(partial, MEDIA / f"{name}.mp4")
    finally:
        out.kill()
        out.wait()
        out.stdin.close()
        partial.unlink(missing_ok=True)


def clip_frames(path: Path, size: tuple[int, int], fps: int = 30, cover: bool = False) -> Iterator[Image.Image]:
    """The frames of a video file at `fps`, fitted to `size` (2x px) as a player draws them: whole on black (contain), or
    filling it and cut (cover); after the last frame the first again, as a looping player shows them."""
    w, h = size
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}" if cover else f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:-1:-1:black"
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={fps},{fit}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    while True:
        out = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        count = 0
        try:
            while len(data := out.stdout.read(w * h * 3)) == w * h * 3:
                count += 1
                yield Image.frombytes("RGB", size, data)
        finally:
            out.kill()
            out.wait()
        if not count:
            raise RuntimeError(f"ffmpeg read no frame of {path.name}")


def poster(frame: Image.Image, name: str) -> None:
    frame.save(MEDIA / f"{name}.webp", quality=88)


def cursor() -> Image.Image:
    """The arrow of the mouse, as large as the real one at 2x."""
    a = Image.new("RGBA", (176, 240))
    d = ImageDraw.Draw(a)
    pts = [(16, 16), (16, 184), (56, 148), (84, 212), (116, 196), (88, 136), (144, 136)]
    d.polygon(pts, fill="white")
    d.line(pts + pts[:2], fill=(20, 20, 20), width=9, joint="curve")
    return a.resize((26, 36), Image.LANCZOS)


def draw_key(q: ImageDraw.ImageDraw, text: str, lit: bool, on: tuple, idle: str, letter: str) -> None:
    """A key of the key pictures at 8x, at their left, filled while it is held (KEY_INK gives on, idle and letter)."""
    q.rounded_rectangle((4, 16, 44 * 8, 28 * 8), 40, outline=on if lit else idle, width=10, fill=on if lit else None)
    q.text((22 * 8 + 2, 15 * 8), text, font=font("segoeui.ttf", 13 * 8), fill=letter if lit else on, anchor="mm")


def key_cap(text: str, lit: bool, on: tuple, idle: str, letter: str) -> Image.Image:
    """The key alone (2x px), to lay below a film."""
    layer = Image.new("RGBA", (46 * 8, 30 * 8))
    draw_key(ImageDraw.Draw(layer), text, lit, on, idle, letter)
    return layer.resize((92, 60), Image.LANCZOS)


def click_ring(r: float) -> Image.Image:
    """The ring that spreads where the mouse clicks, r px from its middle; paste it centered (100, 100) on the click."""
    layer = Image.new("RGBA", (200, 200))
    ImageDraw.Draw(layer).ellipse((100 - r, 100 - r, 100 + r, 100 + r), outline=(255, 255, 255, 230), width=5)
    return layer


class Move(NamedTuple):
    """One stretch of a mouse film: `frame` shows while the mouse goes from `start` to `end` (2x px on the picture, eased) in
    `seconds`; `click` spreads the ring of a click round `end`; `lit` is for the caller's keys below the picture."""

    frame: int
    start: tuple[float, float]
    end: tuple[float, float]
    seconds: float
    click: bool = False
    lit: bool = False


class Script:
    """Builds the plan of a mouse film step by step, the mouse going on from where it stopped; frames are counted from 0."""

    def __init__(self, rest: tuple[int, int], move: float = 0.6, ring: float = 0.18):
        self.here, self.plan, self.move, self.ring = rest, [], move, ring

    def hold(self, frame: int, seconds: float) -> None:
        self.plan.append(Move(frame, self.here, self.here, seconds))

    def go(self, frame: int, to: tuple[int, int], seconds: float | None = None) -> None:
        self.plan.append(Move(frame, self.here, to, self.move if seconds is None else seconds))
        self.here = to

    def click(self, frame: int, to: tuple[int, int], times: int = 1) -> None:
        self.go(frame, to)
        self.plan += [Move(frame, to, to, self.ring / times, click=True)] * times


class Cut:
    """A film of a window cut to `box` (CSS px of the window) and matted; places are 2x px on the matted frame."""

    def __init__(self, first: str, box: tuple[float, float, float, float], size: tuple[int, int] | None):
        self.box, self.size = box, size
        self.cut, (self.ox, self.oy) = around(load(first), box, size)

    def spot(self, x: float, y: float) -> tuple[int, int]:
        """The window's CSS px to 2x px on the mat."""
        return round((G + x - self.ox) * 2), round((G + y - self.oy) * 2)

    def middle(self, b: list) -> tuple[int, int]:
        return self.spot(b[0] + b[2] / 2, b[1] + b[3] / 2)


class Layers(Cut):
    """The pictures of a film of the main window: shots of it (scenes.state) cut to `box` (CSS px of the window), each with the
    popups it recorded laid where they stood, or without them. A popup that runs past the window's bottom (the Panel Menu, a
    long submenu) is laid over the mat; with `grow`, the mat grows below the cut to hold it whole in every frame. Places are 2x
    px on the matted frame."""

    def __init__(self, first: str, box: tuple[float, float, float, float], size: tuple[int, int], grow: bool = False):
        super().__init__(first, box, size)
        self.grow = grow
        self.width_2x = self.cut.width + 4 * G  # of a frame
        self.pictures: list[tuple[str, bool, str | None]] = []  # (shot, with its popups, a window laid over it)
        self.index: dict[str, int] = {}

    def add(self, shot: str, key: str | None = None, popups: bool = True, window: str | None = None) -> int:
        """A picture of the shot, with its popups or without; `window`, a window the shot opened, is laid over the cut
        WINDOW_TOP CSS px below its top (window_at), and cut where the cut ends."""
        self.index[key or shot] = len(self.pictures)
        self.pictures.append((shot, popups, window))
        return self.index[key or shot]

    def frame_of(self, key: str) -> int:
        return self.index[key]

    def popup_at(self, shot: str, k: int) -> tuple[int, int]:
        """Where the k-th popup of the shot starts on the mat, its rim included."""
        (cx, cy), (x, y, _, _) = record(shot)["client"], record(shot)["layers"][k][1]
        return round(G * 2 + x - cx - self.ox * 2), round(G * 2 + y - cy - self.oy * 2)

    def lowest(self) -> int:
        """Where the lowest popup of the pictures ends on the mat, 2x px."""
        ends = [self.popup_at(shot, k)[1] + rect[3] - rect[1] for shot, popups, _ in self.pictures if popups for k, (_, rect, _) in enumerate(record(shot)["layers"])]
        return max(ends, default=0)

    def frames(self, theme: str) -> list[Image.Image]:
        out, cut = [], {}
        height = max(self.cut.height + G * 4, (self.lowest() + G * 2 + 1) // 2 * 2 if self.grow else 0)  # even, for H.264
        for shot, popups, window in self.pictures:
            if shot not in cut:
                cut[shot] = around(drawn(shot, theme), self.box, self.size)[0]
            frame = Image.new("RGB", (self.cut.width + G * 4, height), THEMES[theme][0])
            frame.paste(mat(cut[shot], theme), (0, 0))
            for k, (name, _, rim) in enumerate(record(shot)["layers"] if popups else []):
                x, y = self.popup_at(shot, k)
                inset = 4 if rim else 0
                popup_over(frame, menu(name) if rim else load(name), x + inset, y + inset)
            if window:
                x, y = self.window_at(window)
                over = drawn(window, theme)
                popup_over(frame, over.crop((0, 0, min(over.width, frame.width - G * 2 - x), min(over.height, frame.height - G * 2 - y))), x, y)
            out.append(frame)
        return out

    def window_at(self, name: str) -> tuple[int, int]:
        """Where a window laid over the cut (add's `window`) starts on the mat: in the middle, or WINDOW_TOP from the left
        when it is wider than the cut, cut at the cut's right (and bottom)."""
        return max((self.width_2x - load(name).width) // 2, (G + WINDOW_TOP) * 2), (G + WINDOW_TOP) * 2

    def in_window(self, name: str, b: list) -> tuple[int, int]:
        """The middle of a widget `b` (CSS px of the window `name` laid over the cut) on the mat."""
        x, y = self.window_at(name)
        return round(x + (b[0] + b[2] / 2) * 2), round(y + (b[1] + b[3] / 2) * 2)

    def inside(self, shot: str, b: list, k: int = 0, dx: float | None = None) -> tuple[int, int]:
        """A point of the widget `b` (CSS px of the shot's k-th popup) on the mat: its middle, or `dx` from its left."""
        x, y = self.popup_at(shot, k)
        return round(x + (b[0] + (b[2] / 2 if dx is None else dx)) * 2), round(y + (b[1] + b[3] / 2) * 2)


class Dialogs(Cut):
    """The pictures of a film of one window cut to `box` (CSS px of the window; `size`: as large as that, or the box's own
    size), each with windows it opened laid over the middle of the cut, `top` CSS px below its top, and over each the question
    it asked, in its middle; or the window fading into the bare mat, as when the app restarts. Places are 2x px on
    the matted frame."""

    def __init__(self, first: str, box: tuple[float, float, float, float], size: tuple[int, int] | None = None, top: int = 60):
        super().__init__(first, box, size)
        self.top = top
        self.width_css = self.cut.width // 2
        self.offsets: dict[str, tuple[int, int]] = {}  # a popup's place from the top left of the window it opened from, 2x px
        self.pictures: list[tuple[str, tuple[str, ...], float]] = []  # (the window's shot, the windows over it, how far it faded)

    def add(self, shot: str, *windows: str) -> int:
        self.pictures.append((shot, windows, 0.0))
        return len(self.pictures) - 1

    def fade(self, shot: str, frames: int) -> list[int]:
        """The window of `shot` fading out in `frames` pictures, the last the bare mat."""
        start = len(self.pictures)
        self.pictures += [(shot, (), (k + 1) / frames) for k in range(frames)]
        return list(range(start, len(self.pictures)))

    def dialog_at(self, name: str, over: str | None = None) -> tuple[int, int]:
        """Where a window starts on the mat: the first in the middle, a question in the middle of the window below it, a popup
        (`offsets`) where it opened from that window, or from the film's window when it is the first."""
        w, h = (v // 2 for v in load(name).size)
        if name in self.offsets:
            (ux, uy), (dx, dy) = self.dialog_at(over) if over is not None else self.spot(0, 0), self.offsets[name]
            return ux + dx, uy + dy
        if over is None:
            return round((G + (self.width_css - w) / 2) * 2), (G + self.top) * 2
        (ux, uy), (uw, uh) = self.dialog_at(over), (v // 2 for v in load(over).size)
        return round(ux + (uw - w) / 2 * 2), round(uy + (uh - h) / 2 * 2)  # CSS px halved, then 2x px

    def frames(self, theme: str) -> list[Image.Image]:
        out, cut = [], {}
        for shot, windows, faded in self.pictures:
            if shot not in cut:
                cut[shot] = around(load(shot), self.box, self.size)[0]
            frame = mat(cut[shot], theme)
            for k, name in enumerate(windows):
                popup_over(frame, drawn(name, theme), *self.dialog_at(name, windows[k - 1] if k else None))
            if faded:
                frame = Image.blend(frame, Image.new("RGB", frame.size, THEMES[theme][0]), faded)
            out.append(frame)
        return out

    def point_in(self, name: str, b: list, over: str | None = None) -> tuple[int, int]:
        """The middle of a widget `b` of the window `name` (its CSS px), on the mat."""
        x, y = self.dialog_at(name, over)
        return round(x + (b[0] + b[2] / 2) * 2), round(y + (b[1] + b[3] / 2) * 2)


def restarting(film: Dialogs, script: "Script", shot: str, fps: int) -> None:
    """The window of `shot` closing as Wafer restarts, then the bare mat for a while."""
    faded = film.fade(shot, round(RESTART_FADE * fps))
    for k in faded:
        script.hold(k, 1 / fps)
    script.hold(faded[-1], RESTART_GONE)


def mouse_film(name: str, frames: Callable[[str], list[Image.Image]], plan: list[Move], fps: int = 30, under: Callable[[Image.Image, str, Move, int, int], None] | None = None) -> None:
    """media/<name>{theme}.mp4 and its poster: frames(theme) are the matted pictures; the arrow of the mouse moves over them
    by `plan`. under(frame, theme, move, j, m) may draw more on the j-th of the m frames of a move (keys below the picture)."""
    arrow = cursor()
    for theme in THEMES:
        pictures = frames(theme)
        first = None
        with video(f"{name}{theme}", pictures[0].size, fps=fps) as write:
            for move in plan:
                m = round(move.seconds * fps)
                for j in range(m):
                    t = (j + 1) / m
                    e = t * t * (3 - 2 * t)
                    x = move.start[0] + (move.end[0] - move.start[0]) * e
                    y = move.start[1] + (move.end[1] - move.start[1]) * e
                    frame = pictures[move.frame].copy()
                    if move.click:
                        ring = click_ring(10 + 22 * t)
                        frame.paste(ring, (int(x - 100), int(y - 100)), ring)
                    frame.paste(arrow, (int(x), int(y)), arrow)
                    if under:
                        under(frame, theme, move, j, m)
                    if first is None:
                        first = frame
                    write(frame)
        poster(first, f"{name}{theme}")
