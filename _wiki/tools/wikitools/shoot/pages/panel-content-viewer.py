"""The FileViewer panel: a photo enlarged with the wheel and moved by a drag, and a slideshow started from the menu."""

import importlib
import time

from PIL import Image, ImageDraw

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import KEY_INK, THEMES, G, Layers, Move, Script, mouse_film, record
from wikitools.shoot.photos import photo

SHOTS = ["fviewer_zoom", "fviewer_slideshow"]
H, V = scenes.H, scenes.V
VIEWER = "ContentViewerWidget"
ZOOM_LAYOUT = split(H, (150, 300, 560), "Folder Tree", split(V, (24, 400), "Search", "GridViewer"), "FileViewer")
ZOOM_SIZE = (560, 374)  # CSS px of the FileViewer, the shape of ZOOM_PHOTO
ZOOM_PHOTO = 1360  # a town under snow, its church tower right of the middle
WHEEL_AT = (0.62, 0.55)  # where the wheel turns and the drag begins, shares of the FileViewer
NOTCHES = 9
DRAG, DRAG_STEPS = (-150, 70), 24  # CSS px the photo is dragged, in this many shots
SLIDE_LAYOUT = split(H, (180, 250, 420), split(V, (54, 646), "Toolbar", "Folder Tree"), split(V, (24, 676), "Search", "GridViewer"), "FileViewer")
SLIDE_FILM = (678, 712)  # CSS px of the film: the whole window, tall enough for the menus
SLIDES = 1127, 1134, 1139  # photos next to each other in 2024 Food
FPS, FIRST, MOVE, RING, OPENED, NOTCH, HELD, LAST = (
    30,
    1.2,
    0.6,
    0.18,
    0.5,
    0.12,
    0.6,
    1.8,
)  # s: the first picture, a move of the mouse, a click's ring, a menu just opened, a notch of the wheel, a rest, the end
INTERVAL = 3.0  # s a file stays in a slideshow, as Wafer sets it


def capture(app: App) -> None:
    slides(app)
    zooming(app)


def zooming(app: App) -> None:
    """ZOOM_PHOTO whole (shots/vz_00.png), after each notch of the wheel (vz_<k>), and on the way of a drag (vd_<k>)."""
    if f"vd_{DRAG_STEPS:02d}" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(ZOOM_LAYOUT, "justified", 80)
    app.clear_query()
    app.open(photo(ZOOM_PHOTO), wait=2.5)
    app.idle()
    scenes.fit(app, lambda widgets: widgets[VIEWER][0][:4], ZOOM_SIZE)
    app.idle()
    app.shot("vz_00")
    x, y = (round(ZOOM_SIZE[k] * WHEEL_AT[k]) for k in (0, 1))
    for k in range(1, NOTCHES + 1):
        app.op("wheel", target=VIEWER, dy=1, x=x, y=y)
        time.sleep(0.4)
        app.shot(f"vz_{k:02d}")
    app.mouse(VIEWER, x, y, kind="press")
    try:
        for k in range(1, DRAG_STEPS + 1):
            dx, dy = drag_at(k)
            app.mouse(VIEWER, x + dx, y + dy, kind="move")
            time.sleep(0.15)
            app.shot(f"vd_{k:02d}")
    finally:
        app.mouse(VIEWER, x + DRAG[0], y + DRAG[1], kind="release")


def drag_at(k: int) -> tuple[int, int]:
    """How far the drag has come at its k-th shot, CSS px: slow at both ends."""
    t = k / DRAG_STEPS
    e = t * t * (3 - 2 * t)
    return round(DRAG[0] * e), round(DRAG[1] * e)


def slides(app: App) -> None:
    """The menu down to Widgets > FileViewer (shots/sl_menu.png and its menus), and each of SLIDES shown (sl_<k>.png). The
    slideshow itself never runs: the film shows the files at its pace."""
    if "sl_2" in app.taken:
        return
    scenes.film_window(app, SLIDE_LAYOUT, SLIDES[0], SLIDE_FILM)
    for k, n in enumerate(SLIDES):
        app.open(photo(n), wait=2.0)
        app.idle()
        scenes.state(app, f"sl_{k}")
        if k:
            continue
        root = scenes.open_popup(app, "sl_r", scenes.MENU, scenes.MENU_BUTTON)
        try:
            scenes.state(app, "sl_menu1", root)
            widgets = scenes.submenu(app, "sl_w", "Widgets")
            scenes.state(app, "sl_menu2", root, widgets)
            viewer = scenes.submenu(app, "sl_v", "FileViewer")
            scenes.state(app, "sl_menu3", root, widgets, viewer)
        finally:
            app.close_menus()


def compose() -> None:
    zoom_film()
    slide_film()


def zoom_film() -> None:
    """The wheel turned: the photo grows round the mouse; then dragged. The mouse below lights while it is used."""
    part = record("vz_00")[VIEWER][0]
    box = (part[0], part[1], *ZOOM_SIZE)
    film = Layers("vz_00", box, ZOOM_SIZE)
    zooms = [film.add(f"vz_{k:02d}", popups=False) for k in range(NOTCHES + 1)]
    drags = [film.add(f"vd_{k:02d}", popups=False) for k in range(1, DRAG_STEPS + 1)]
    x, y = part[0] + ZOOM_SIZE[0] * WHEEL_AT[0], part[1] + ZOOM_SIZE[1] * WHEEL_AT[1]
    s = Script(film.spot(x, y), MOVE, RING)
    s.hold(zooms[0], FIRST)
    for frame in zooms[1:]:
        s.plan.append(Move(frame, s.here, s.here, NOTCH, lit=True))
    s.hold(zooms[-1], HELD)
    for k, frame in enumerate(drags, 1):
        dx, dy = drag_at(k)
        s.go(frame, film.spot(x + dx, y + dy), 2 / FPS)
    s.hold(drags[-1], LAST)

    pictures = {theme: {lit: turning(lit, theme) for lit in (False, True)} for theme in THEMES}

    def under(frame, theme, move, j, m):
        picture = pictures[theme][move.lit]
        frame.paste(picture, ((frame.width - picture.width) // 2, frame.height - (G - 13) * 2), picture)

    mouse_film("fviewer_zoom", film.frames, s.plan, FPS, under)


def turning(lit: bool, theme: str) -> Image.Image:
    """The mouse and the ways its wheel turns, drawn at 8x and reduced: the way up lit while the photo grows."""
    grid = importlib.import_module("wikitools.shoot.pages.panel-grid")
    on, idle, _ = KEY_INK[theme]
    layer = Image.new("RGBA", (190 * 8, 30 * 8))
    q = ImageDraw.Draw(layer)
    grid.mouse(q, on, 8 - lit)
    for up, points in ((True, [(96, 13), (104, 13), (100, 7)]), (False, [(96, 18), (104, 18), (100, 24)])):
        q.polygon([(x * 8, y * 8) for x, y in points], fill=on if lit and up else idle)
    return layer.resize((380, 60), Image.LANCZOS)


def slide_film() -> None:
    """The menu button clicked, Widgets and FileViewer pointed at, Slideshow clicked: the next files follow by themselves."""
    film = Layers("sl_0", (0, 0, *SLIDE_FILM), SLIDE_FILM, grow=True)
    first = film.add("sl_0")
    menus = [film.add(f"sl_menu{k}") for k in (1, 2, 3)]
    others = [film.add(f"sl_{k}") for k in (1, 2)]
    s = Script(film.spot(SLIDE_FILM[0] * 0.55, SLIDE_FILM[1] * 0.6), MOVE, RING)
    s.hold(first, FIRST)
    s.click(first, film.spot(*scenes.MENU_BUTTON))
    s.hold(menus[0], OPENED)
    s.go(menus[0], film.inside("sl_menu1", scenes.menu_item("sl_r_0", "Widgets")))
    s.hold(menus[1], OPENED)
    s.go(menus[1], film.inside("sl_menu2", scenes.menu_item("sl_w_0", "FileViewer"), k=1))
    s.hold(menus[2], OPENED)
    s.click(menus[2], film.inside("sl_menu3", scenes.menu_item("sl_v_0", "Slideshow"), k=2))
    for frame in (first, *others):
        s.hold(frame, INTERVAL)
    mouse_film("fviewer_slideshow", film.frames, s.plan, FPS)
