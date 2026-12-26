"""GridPlugin: the film of a GridViewer with animated pictures, videos and photos, where the animated pictures play by themselves
and a video while the mouse points at it; and the Grid Priority list of the Plugin Manager's Order tab.

As in extension-animated and extension-video, the shot gives the places only and the film lays the frames of the files there."""

import shutil
from itertools import chain, repeat

from PIL import Image

from wikitools.shoot import load_page, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import COLUMN, G, THEMES, around, clip_frames, crop, cursor, load, mat, poster, record, video
from wikitools.shoot.photos import PHOTOS, ROOT, photo
from wikitools.shoot.sources import FRAME_MS, LOOP, animate, animation_frames, rest, source_folder

SHOTS = ["kind_grid", "kind_grid_priority"]
H, V = scenes.H, scenes.V
FOLDER = ROOT / "Mixed"
PRIORITY = "Grid Priority"
ANIMATED = {"mix_7.webp": (1220, "near", (640, 480)), "mix_4.webp": (1075, "sway", (640, 480))}
VIDEOS = {"mix_6.mp4": "clip_1.mp4", "mix_2.mp4": "clip_3.mp4"}
PLAYED = "mix_6.mp4"  # the video the mouse points at
STILL = {"mix_5.jpg": 1290, "mix_3.jpg": 1970}
LAYOUT = split(H, (200, 620), "Folder Tree", split(V, (24, 400), "Search", "GridViewer"))
PICTURE = (COLUMN - 2 * G, 330)  # CSS px
ROW_HEIGHT = 140
FPS, LOOPS = 30, 3
OVER, AWAY, MOVE = 1.2, 5.4, 0.7  # s: the mouse reaches the video, leaves it, and how long a move takes
BELOW = 26  # CSS px from the bottom of the GridViewer to the mouse at rest, in the empty space under the rows


def capture(app: App) -> None:
    mixed(app)
    load_page("kind-viewer").order_tab(app)  # the Order tab scrolled to Viewer Priority, with Grid Priority above it


def mixed(app: App) -> None:
    if "gmix" in app.taken:
        return
    folder = FOLDER / "Trip"
    folder.mkdir(parents=True, exist_ok=True)
    for name, made in ANIMATED.items():
        animate(folder / name, *made)
    for name, source in [*((n, next(PHOTOS.rglob(c))) for n, c in VIDEOS.items()), *((n, photo(k)) for n, k in STILL.items())]:
        shutil.copy2(source, folder / name)
    app.at_scale(2.0)
    with source_folder(app, FOLDER):
        app.size(*scenes.OUTER)
        app.layout(LAYOUT, "justified", ROW_HEIGHT)
        app.clear_query()
        app.open(folder / "mix_7.webp", show_viewer=False)
        scenes.fit(app, lambda g: g["GridView"][0][:4], PICTURE)
        app.go("grid.clear_selection")
        app.top()
        rest(app)
        app.shot("gmix", settle=False)


def compose() -> None:
    film()
    priority()


def priority() -> None:
    """The Grid Priority label and the list below it, cut out of the Order tab."""
    data = record("plugin_order")
    label = next(b for b in data["section_header"] if b[4] == PRIORITY)
    lst = min((b for b in data["_ReorderList"] if b[1] > label[1]), key=lambda b: b[1])
    left, top = min(label[0], lst[0]), label[1]
    if top < data["qt_tabwidget_tabbar"][0][1] + data["qt_tabwidget_tabbar"][0][3]:
        raise RuntimeError(f"{PRIORITY!r} is scrolled out of the Order tab")
    crop(load("plugin_order"), "kind_grid_priority", (left, top, lst[0] + lst[2] - left, lst[1] + lst[3] - top))


def eased(t: float) -> float:
    t = min(max(t, 0), 1)
    return t * t * (3 - 2 * t)


def film() -> None:
    """The animated pictures play all the time. The mouse comes from below the rows onto a video, which plays until the mouse
    leaves it; its cell then shows the thumbnail again."""
    data = record("gmix")
    grid = data["GridView"][0][:4]
    window, (ox, oy) = around(load("gmix"), grid)
    cell = {}
    for widget, files in (("AnimatedCellWidget", ANIMATED), ("MpvCellWidget", VIDEOS)):  # the photos have no widget of their own
        boxes = sorted((b[:4] for b in data[widget]), key=lambda b: (round(b[1]), b[0]))
        cell.update(zip(sorted(files, reverse=True), boxes, strict=True))

    def spot(x: float, y: float) -> tuple[int, int]:
        return round((x - ox) * 2), round((y - oy) * 2)

    def size(box: tuple) -> tuple[int, int]:
        return round(box[2] * 2), round(box[3] * 2)

    moving = [(animation_frames(FOLDER / "Trip" / name, size(cell[name]), True), spot(*cell[name][:2])) for name in ANIMATED]
    x, y, w, h = cell[PLAYED]
    away, over = spot(x + w * 0.3, grid[1] + grid[3] - BELOW), spot(x + w * 0.55, y + h * 0.55)
    arrow = cursor()
    for theme in THEMES:
        played = chain(clip_frames(FOLDER / "Trip" / PLAYED, size(cell[PLAYED]), FPS, cover=True), repeat(None))
        with video(f"kind_grid{theme}", (window.width + G * 4, window.height + G * 4), fps=FPS) as write:
            for n in range(round(LOOPS * LOOP * FPS)):
                t = n / FPS
                picture: Image.Image = window.copy()
                for frames, at in moving:
                    picture.paste(frames[int(t * 1000 / FRAME_MS) % len(frames)], at)
                if OVER <= t < AWAY + MOVE * 0.4 and (frame := next(played)):
                    picture.paste(frame, spot(x, y))
                e = eased((t - OVER + MOVE * 0.6) / MOVE) - eased((t - AWAY) / MOVE)
                whole = mat(picture, theme)
                whole.paste(arrow, tuple(int(G * 2 + a + (b - a) * e) for a, b in zip(away, over, strict=True)), arrow)
                if n == 0:
                    poster(whole, f"kind_grid{theme}")
                write(whole)
