"""The video extension: the GridViewer row of the clip among the photos, the FileViewer playing it, and the
two parts of Widgets > Video (the GridViewer's items, the FileViewer's)."""

import time

from PIL import Image

from wikitools.shoot import scenes
from wikitools.shoot.app import CALL_TIMEOUT, App, print_window, window_rect
from wikitools.shoot.compose import SHOTS as SHOTS_DIR
from wikitools.shoot.compose import load, menu, record, save_within
from wikitools.shoot.photos import PHOTOS

SHOTS = ["ext_video_grid", "ext_video_viewer", "ext_video_menu_grid", "ext_video_menu_viewer"]
CLIP = "clip_1.mp4"
WIDTH = 560  # the widest picture a plugin's item holds, CSS px
DARK = 24  # the brightest channel value of the black the FileViewer shows round the video, which its picture leaves out
BAR_SHOWN = 0.6  # s after the mouse moves over the clip, for its control bar to show
# Widgets > Video: the labels that head each part, as the menu shows them
GRID_LABELS = ("Video Grid", "Autoplay")
VIEWER_LABEL = "Video Viewer"
PLAYER = "VideoViewerWidget"
# the FileViewer's options the menu shows, put back to their defaults (off): the widget's attribute and the command that turns it
VIEWER_DEFAULTS = {"looping": "vview.toggle_loop", "pause_in_background": "vview.toggle_pause_in_background"}
LABEL_ROOM = 6  # CSS px kept above a label that heads a part of the menu: less cuts the label, more shows the row above


def clip():
    return next(PHOTOS.rglob(CLIP))


def capture(app: App) -> None:
    """The clip played first, so the FileViewer's video widget exists and its options can be put back to their defaults before
    the menu shows them; an earlier run in the shared profile may have left them on."""
    if "vplay" not in app.taken:
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(scenes.STANDARD, "justified", 120)
        app.clear_query()
        app.open(clip(), scroll_grid=True, wait=4)
        for _ in range(4):  # to the end, where the clip's row stands whole: in ORDER the videos come after every photo
            app.go("grid.scroll_down", multiplier=60)
            time.sleep(0.5)
        app.idle()
        for prop, command in VIEWER_DEFAULTS.items():
            if app.session.call("get_property", {"name": PLAYER, "prop": prop}, None, CALL_TIMEOUT):
                app.go(command)
        time.sleep(2)
        player = app.geo()[PLAYER][0]
        app.mouse(PLAYER, player[2] // 2, player[3] // 3, kind="move")
        time.sleep(BAR_SHOWN)
        app.shot("vplay", settle=False)
        screen(app)
    scenes.main_menu(app, "vmenu", "Widgets", "Video", tall=True)


def screen(app: App) -> None:
    """shots/vplay_screen.png: the window as Windows draws it, mpv's own window inside the FileViewer included, which a grab of
    the widgets leaves black; its json holds where the inside of the window starts in it (screen px)."""
    hwnd = app.window()
    left, top, _, _ = window_rect(hwnd)
    x, y = app.client_origin()
    print_window(hwnd).save(SHOTS_DIR / "vplay_screen.png")
    app.record("vplay_screen", {"inside": [x - left, y - top]})


def box(data: dict, name: str) -> tuple[int, int, int, int]:
    x, y, w, h = data[name][0][:4]
    return x, y, x + w, y + h


def compose() -> None:
    shot, data = load("vplay"), record("vplay")
    dx, dy = record("vplay_screen")["inside"]
    x0, y0, x1, y1 = (v * 2 for v in box(data, PLAYER))
    player = load("vplay_screen").crop((x0 + dx, y0 + dy, x1 + dx, y1 + dy))
    save_within(player.crop(player.point(lambda v: 255 if v > DARK else 0).getbbox()), "ext_video_viewer", WIDTH)
    _, y0, _, y1 = box(data, "MpvCellWidget")
    gx0, _, gx1, _ = box(data, "GridView")
    save_within(shot.crop((gx0 * 2, y0 * 2, gx1 * 2, y1 * 2)), "ext_video_grid", WIDTH)
    menu_parts()


def menu_parts() -> None:
    """The Video submenu cut at its labels: from Video Grid to the end of Autoplay, and from Video Viewer to its end."""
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
        save_within(part, name, WIDTH)
