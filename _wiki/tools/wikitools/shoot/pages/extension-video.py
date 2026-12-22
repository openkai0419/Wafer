"""The video extension: the film of videos playing in the GridViewer's cells, the film of the FileViewer playing one with its
control bar, and the two parts of Widgets > Video (the GridViewer's items, the FileViewer's).

Neither player can be filmed: mpv draws the FileViewer's video in a window of its own, the cells' videos never stop, and a
shot taken in time lands on another frame each run. So the app is shot standing still, and the films lay the frames of the
video files (ffmpeg) where the players stand, each from the moment it starts."""

import time
from contextlib import ExitStack
from itertools import pairwise

from wikitools.shoot import scenes
from wikitools.shoot.app import CALL_TIMEOUT, App, print_window, split, widgets, window_rect
from wikitools.shoot.compose import COLUMN, G, KEY_INK, MARGIN, THEMES, around, click_ring, clip_frames, cursor, key_cap, load, mat, menu, poster, record, scene, video, window_cut
from wikitools.shoot.compose import SHOTS as SHOTS_DIR
from wikitools.shoot.photos import PHOTOS, VIDEO_TYPES

SHOTS = ["ext_video_grid", "ext_video_viewer", "ext_video_menu_grid", "ext_video_menu_viewer"]
FPS = 30
FILM = 9.0  # s
PICTURE = (COLUMN - 2 * G, 400 + 2 * MARGIN)  # the window each film shows round its panel, CSS px: as wide as a film of the text column allows
GUESS = (1760, 1000)  # the window's outer size before it is fitted to PICTURE, screen px
FIT_TRIES = 6  # resizes of the window until the filmed panel with its margin is PICTURE
# each film's panel with a neighbor beside and above, so that the margin round it (around) shows which panel it is
GRID_WINDOW = split(scenes.H, (200, 620), "Folder Tree", split(scenes.V, (24, 400), "Search", "GridViewer"))
VIEWER_WINDOW = split(scenes.H, (260, 620), split(scenes.V, (24, 400), "Search", "GridViewer"), "FileViewer")
# Widgets > Video: the labels that head each part, as the menu shows them
GRID_LABELS = ("Video Grid", "Autoplay")
VIEWER_LABEL = "Video Viewer"
PLAYER = "VideoViewerWidget"
CELL = "MpvCellWidget"
VIEWER_CLIP = "clip_1.mp4"
# the FileViewer's options the menu shows, put back to their defaults: the widget's attribute, its default and the command that turns it
VIEWER_DEFAULTS = {"looping": (True, "vview.toggle_loop"), "pause_in_background": (False, "vview.toggle_pause_in_background")}
LABEL_ROOM = 6  # CSS px kept above a label that heads a part of the menu: less cuts the label, more shows the row above

# the FileViewer film: the mouse moves over the playing video, the control bar shows and hides HIDE_AFTER s after it stops
BAR_EVERY = 0.25  # s: the bar shows the position every 250 ms (_POSITION_UPDATE_MS), so it is shot that often
MOVE = (1.2, 2.0)  # s: the mouse moves
HIDE_AFTER = 3.0  # s: the bar hides after the mouse stands still this long (_HIDE_DELAY_MS)
CURSOR_PATH = ((0.84, 0.72), (0.6, 0.46))  # where the mouse stands before and after, in fractions of the panel
FRAME_STEP_WAIT = 0.04  # s for mpv to step a frame and report its position

# the GridViewer film: the mouse plays each video in turn by pointing at it and keeps it playing by selecting it
GRID_HEIGHT = 130  # row height, CSS px
PICKED = 3  # the videos the mouse selects: as many as play at once by default (Max Playback Slots), so none stops
STEP = (0.6, 0.4, 0.4)  # s: moving to a video, pointing at it before the click, after the click
START = 0.6  # s before the mouse first moves
CLICK_RING = 0.18  # s the ring of a click spreads
ABOVE = 28  # CSS px above the GridViewer where the mouse rests, over the Search Panel, off the videos so that none plays
KEY_LIT = 0.24  # s the Ctrl key stays lit round a Ctrl + click


def clips() -> list:
    return sorted(PHOTOS.rglob("clip_*.mp4"), key=lambda p: p.name, reverse=True)


def viewer_clip():
    return next(PHOTOS.rglob(VIEWER_CLIP))


def capture(app: App) -> None:
    if "vgrid_0" not in app.taken:
        grid_shots(app)
        viewer_shots(app)
        menu_state(app)
    scenes.main_menu(app, "vmenu", "Widgets", "Video", tall=True)


def shown(app: App, target: str) -> tuple[float, float]:
    """The size of the window a picture of `target` shows round it (window_cut), CSS px."""
    root = next(n for n in app.tree() if n["class"] == "MainWindow")
    return window_cut(root["geometry"][2:], widgets(root)[target][0][:4])[2:]


def fit(app: App, target: str) -> None:
    """Sizes the window so that `target` with the window round it (window_cut) is PICTURE: its margin stops at the window's
    edge, so the panel grows to the edge there. The panels beside it share what the window gains, so each resize steps by how
    much the last one moved the picture (2 screen px per CSS px)."""
    left, top, right, bottom = app.window_bounds()
    outer = [right - left, bottom - top]
    size = shown(app, target)
    gain = [1.0, 1.0]  # CSS px the picture grows per CSS px of the window
    for _ in range(FIT_TRIES):
        if tuple(size) == PICTURE:
            return
        step = [round((PICTURE[k] - size[k]) / gain[k]) * 2 for k in (0, 1)]
        app.size(outer[0] + step[0], outer[1] + step[1])
        app.idle()
        moved = shown(app, target)
        gain = [(moved[k] - size[k]) / (step[k] / 2) if step[k] and moved[k] != size[k] else gain[k] for k in (0, 1)]
        outer = [outer[0] + step[0], outer[1] + step[1]]
        size = moved
    if tuple(size) != PICTURE:
        raise RuntimeError(f"ext_video: {target} with its margin is {size[0]:g}x{size[1]:g} CSS px, not {PICTURE[0]}x{PICTURE[1]}")


def grid_shots(app: App) -> None:
    """The GridViewer showing the videos and nothing else (a search for their type), so that no picture of another plugin
    is in the film, as it stands before any click and after each one: vgrid_0 (none selected), vgrid_1 (the first video),
    vgrid_2 (and the second, Ctrl + click)... up to PICKED. The videos then play in the shots, but the film lays its own frames
    over them."""
    app.at_scale(2.0)
    app.size(*GUESS)
    scenes.scope(app, GRID_WINDOW, 1, every_folder=True)
    app.query([{"filter": "text", "params": {"keywords": " ".join(VIDEO_TYPES)}}])
    app.layout(GRID_WINDOW, "justified", GRID_HEIGHT)
    fit(app, "GridView")
    app.open(clips()[0], select_folder=False, scroll_grid=True, show_viewer=False)
    for _ in range(2):  # on to the end, so that the last row stands whole
        app.go("grid.scroll_down", multiplier=60)
        time.sleep(0.5)
    app.go("grid.clear_selection")
    time.sleep(3)
    app.idle()
    app.shot("vgrid_0", settle=False)  # a video under the mouse would never stop
    cells = sorted(record("vgrid_0")[CELL], key=lambda b: (b[1], b[0]))
    if len(cells) != len(clips()):
        raise RuntimeError(f"ext_video: the GridViewer shows {len(cells)} videos, not the {len(clips())} of the photo folder")
    gx, gy = record("vgrid_0")["GridView"][0][:2]
    for k, (x, y, w, h, _) in enumerate(cells[:PICKED], 1):
        app.mouse("GridView", x - gx + w // 2, y - gy + h // 2, modifiers="Ctrl" if k > 1 else "")
        time.sleep(1.5)
        app.shot(f"vgrid_{k}", settle=False)
        selected = len(app.op("get_state")["selected"])
        if selected != k:
            raise RuntimeError(f"ext_video: {selected} files are selected after clicking {k} videos")
    app.go("grid.clear_selection")
    app.clear_query()


def viewer_shots(app: App) -> None:
    """The FileViewer playing the clip: vbar_play, its control bar while it plays (the button shows pause), then the clip
    paused and stepped frame by frame from its start, vbar_<k> the bar every BAR_EVERY s; each json holds the position."""
    app.at_scale(2.0)
    app.size(*GUESS)
    app.layout(VIEWER_WINDOW, "justified", GRID_HEIGHT)
    app.open(viewer_clip(), select_folder=False, wait=4)
    fit(app, PLAYER)
    defaults(app)
    time.sleep(1)
    app.shot("vview", settle=False)  # the window round the player; the film lays the clip's frames over mpv's black
    print_bar(app, "vbar_play")
    for old in SHOTS_DIR.glob("vbar_[0-9]*"):
        old.unlink()
    app.go("vview.toggle_pause")
    app.go("vview.seek_backward")
    time.sleep(1)
    app.go("vview.frame_step")  # a seek forgets the position until the next frame
    time.sleep(FRAME_STEP_WAIT * 5)
    k, pos = 0, position(app)
    while True:
        target = k * BAR_EVERY
        while pos is not None and pos < target - 0.5 / FPS:
            last = pos
            app.go("vview.frame_step")
            time.sleep(FRAME_STEP_WAIT)
            pos = position(app)
            if pos is None or pos <= last:
                break
        if pos is None or pos < target - 0.5 / FPS:
            break
        time.sleep(0.4)  # the bar takes the position on its next tick
        print_bar(app, f"vbar_{k:02d}", pos=pos)
        k += 1
    if k < 2:
        raise RuntimeError(f"ext_video: the clip could not be stepped through ({k} positions)")
    app.go("vview.toggle_pause")


def player(app: App, prop: str):
    """An attribute of the FileViewer's video widget, called when it is a method (debug get_property)."""
    return app.session.call("get_property", {"name": PLAYER, "prop": prop}, None, CALL_TIMEOUT)


def position(app: App) -> float | None:
    return player(app, "_prev_time_pos")


def defaults(app: App) -> None:
    """The FileViewer's options back at their defaults; an earlier run in the shared profile may have changed them."""
    for prop, (default, command) in VIEWER_DEFAULTS.items():
        if player(app, prop) != default:
            app.go(command)


def print_bar(app: App, name: str, **extra) -> None:
    """shots/<name>.png: the FileViewer's control bar as Windows draws it (it is a window of its own over mpv's); its json
    holds the bar's box and its play button's (CSS px from the player)."""
    player(app, "_show_controls")
    time.sleep(0.15)
    hwnd = app.window()
    left, top, _, _ = window_rect(hwnd)
    ox, oy = app.client_origin()
    geo = app.geo()
    px, py = geo[PLAYER][0][:2]
    x, y, w, h = geo["VideoControlBar"][0][:4]
    button = min((b for b in geo["_MediaButton"] if y <= b[1] < y + h), key=lambda b: b[0])
    s = 2
    dx, dy = ox - left, oy - top
    print_window(hwnd).crop((x * s + dx, y * s + dy, (x + w) * s + dx, (y + h) * s + dy)).save(SHOTS_DIR / f"{name}.png")
    app.record(name, {"bar": [x - px, y - py, w, h], "button": [button[0] - x, button[1] - y, button[2], button[3]], **extra})
    app.taken.add(name)


def menu_state(app: App) -> None:
    """Both players in the window, so that Widgets > Video shows both parts as a user sees them."""
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, "justified", 120)
    app.open(viewer_clip(), scroll_grid=True, wait=4)
    defaults(app)
    app.idle()


def compose() -> None:
    grid_film()
    viewer_film()
    menu_parts()


def eased(t: float) -> float:
    return t * t * (3 - 2 * t)


def films(name: str, size: tuple[int, int]):
    """One writer per theme of media/<name>[-light].mp4, each given (theme, frame)."""
    stack = ExitStack()
    writers = {theme: stack.enter_context(video(f"{name}{theme}", size, fps=FPS)) for theme in THEMES}
    return stack, writers


def viewer_film() -> None:
    """The FileViewer playing the clip from its start, with the window round it. The mouse moves over it at MOVE: the control
    bar shows, its position going on with the video, and hides HIDE_AFTER s after the mouse stops."""
    box = record("vview")[PLAYER][0][:4]
    window, (ox, oy) = around(load("vview"), box, PICTURE)
    w, h = (v * 2 for v in box[2:])
    at = (round((box[0] - ox) * 2), round((box[1] - oy) * 2))  # the player's top left in the picture, 2x px
    bars = []
    while (SHOTS_DIR / f"vbar_{len(bars):02d}.png").is_file():
        bars.append(load(f"vbar_{len(bars):02d}"))
    playing = load("vbar_play")
    bx, by = (v * 2 for v in record("vbar_play")["bar"][:2])
    kx, ky, kw, kh = (v * 2 for v in record("vbar_play")["button"])
    pause_button = playing.crop((kx, ky, kx + kw, ky + kh))
    for bar in bars:
        bar.paste(pause_button, (kx, ky))
    frames = clip_frames(viewer_clip(), (w, h), FPS)
    arrow = cursor()
    (fx, fy), (tx, ty) = CURSOR_PATH
    stack, writers = films("ext_video_viewer", (PICTURE[0] * 2 + G * 4, PICTURE[1] * 2 + G * 4))
    with stack:
        for n in range(round(FILM * FPS)):
            t = n / FPS
            picture = next(frames)
            if MOVE[0] <= t < MOVE[1] + HIDE_AFTER:
                picture.paste(bars[min(int(t / BAR_EVERY), len(bars) - 1)], (bx, by))
            e = eased(min(max((t - MOVE[0]) / (MOVE[1] - MOVE[0]), 0), 1))
            spot = (G * 2 + at[0] + w * (fx + (tx - fx) * e), G * 2 + at[1] + h * (fy + (ty - fy) * e))
            whole = window.copy()
            whole.paste(picture, at)
            for theme, write in writers.items():
                frame = mat(whole, theme)
                frame.paste(arrow, (int(spot[0]), int(spot[1])), arrow)
                if n == 0:
                    poster(frame, f"ext_video_viewer{theme}")
                write(frame)


def grid_plan(cells: list, gx: int, gy: int) -> tuple[list, list, list]:
    """When each video starts (s), the mouse's path [(t, x, y)] in CSS px of the GridViewer, and the clicks [(t, ctrl)]:
    from above the GridViewer, onto each video in turn, then up off them."""
    first, top = cells[0], -ABOVE
    rest = (first[0] - gx + first[2] * 0.4, top)
    path, starts, clicks = [(0.0, *rest)], [], []
    t = START
    for k, (x, y, w, h, _) in enumerate(cells):
        spot = (x - gx + w * 0.5, y - gy + h * 0.55)
        path.append((t, *path[-1][1:]))
        t += STEP[0]
        path.append((t, *spot))
        starts.append(t - STEP[0] * 0.3)  # the video starts as the mouse comes onto its cell
        t += STEP[1]
        clicks.append((t, k > 0))
        t += STEP[2]
    last = cells[-1]
    away = (last[0] - gx + last[2] * 0.6, top)
    path += [(t, *path[-1][1:]), (t + STEP[0], *away)]
    return starts, path, clicks


def at(path: list, t: float) -> tuple[float, float]:
    for (t0, x0, y0), (t1, x1, y1) in pairwise(path):
        if t0 <= t < t1:
            e = eased((t - t0) / (t1 - t0))
            return x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
    return path[-1][1:]


def grid_film() -> None:
    """The GridViewer of videos: the mouse points at each of the first PICKED, which starts playing in its cell, and selects
    it (the first by a click, the others by Ctrl + click), so that they all keep playing side by side. The Ctrl key below lights
    while it is held."""
    data = record("vgrid_0")
    gx, gy = data["GridView"][0][:2]
    cells = sorted(data[CELL], key=lambda b: (b[1], b[0]))[:PICKED]
    starts, path, clicks = grid_plan(cells, gx, gy)
    shots = [around(load(f"vgrid_{k}"), data["GridView"][0][:4], PICTURE) for k in range(len(cells) + 1)]
    ox, oy = shots[0][1]
    players = [clip_frames(path_, (w * 2, h * 2), FPS, cover=True) for path_, (_, _, w, h, _) in zip(clips()[:PICKED], cells, strict=True)]
    arrow = cursor()
    keys = {theme: {lit: key_cap("Ctrl", lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}
    stack, writers = films("ext_video_grid", (PICTURE[0] * 2 + G * 4, PICTURE[1] * 2 + G * 4))
    with stack:
        for n in range(round(FILM * FPS)):
            t = n / FPS
            picture = shots[sum(t >= c for c, _ in clicks)][0].copy()
            cells_now = [(next(player), (round((x - ox) * 2), round((y - oy) * 2))) for (x, y, _, _, _), start, player in zip(cells, starts, players, strict=True) if t >= start]
            mx, my = at(path, t)
            spot = (int((G + gx - ox + mx) * 2), int((G + gy - oy + my) * 2))
            since = next((t - c for c, _ in clicks if 0 <= t - c < CLICK_RING), None)
            lit = any(ctrl and -KEY_LIT / 2 <= t - c < KEY_LIT for c, ctrl in clicks)
            for cell, xy in cells_now:
                picture.paste(cell, xy)
            for theme, write in writers.items():
                frame = mat(picture, theme)
                if since is not None:
                    ring = click_ring(10 + 22 * since / CLICK_RING)
                    frame.paste(ring, (spot[0] - 100, spot[1] - 100), ring)
                frame.paste(arrow, spot, arrow)
                if any(ctrl for _, ctrl in clicks):
                    cap = keys[theme][lit]
                    frame.paste(cap, ((frame.width - cap.width) // 2, (G + PICTURE[1] + 13) * 2), cap)
                if n == 0:
                    poster(frame, f"ext_video_grid{theme}")
                write(frame)


def menu_parts() -> None:
    """The Video submenu cut at its labels: from Video Grid to the end of Autoplay, and from Video Viewer to its end, each on
    the mat in both themes as the other menus are."""
    data, image = record("vmenu_0"), menu("vmenu_0")
    labels = {b[4]: b for b in data.get("QLabel", []) if b[4] in (*GRID_LABELS, VIEWER_LABEL)}
    missing = [name for name in (*GRID_LABELS, VIEWER_LABEL) if name not in labels]
    if missing:
        raise RuntimeError(f"ext_video: the Video menu shot has no label {missing}")
    rim = 4  # compose.menu cuts this much off the top and left
    rows = sorted({b[1] for b in data["commandMenuRow"]})
    viewer_top = labels[VIEWER_LABEL][1] - LABEL_ROOM
    grid_top = min(labels[name][1] for name in GRID_LABELS) - LABEL_ROOM
    grid_end = max(y for y in rows if y < viewer_top) if grid_top < viewer_top else image.height // 2
    row_h = next(b[3] for b in data["commandMenuRow"])
    grid_bottom = (grid_end + row_h + 4) if grid_top < viewer_top else image.height // 2
    viewer_bottom = (max(rows) + row_h + 4) if viewer_top > grid_top else grid_top
    for name, top, bottom in (("ext_video_menu_grid", grid_top, grid_bottom), ("ext_video_menu_viewer", viewer_top, viewer_bottom)):
        part = image.crop((0, max(0, (top - rim // 2) * 2), image.width, min(image.height, (bottom - rim // 2) * 2)))
        scene(name, part.width // 2 + 2 * G, part.height // 2 + 2 * G, [(part, G, G)])
