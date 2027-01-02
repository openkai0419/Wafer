"""Starting the WebUI: the film of the menu's Start WebUI and Open WebUI Browser, and the Wafer WebUI window with its parts
numbered. The film does not run the commands: the WebUI window and the browser are shot apart and laid over the Viewer."""

import math

from PIL import Image

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import COLUMN, G, Layers, Script, annotate, load, mouse_film, record, shots
from wikitools.shoot.frame import framed
from wikitools.shoot.photos import photo
from wikitools.shoot.webfilm import WINDOW, opened, readdress, ring, snap, webui_window

SHOTS = ["webui_start", "webui_window"]
FILM_WINDOW = (1120, 700)  # screen px of the WebUI window the film lays over the Viewer, frame included
STILL_WINDOW = (1400, 860)  # screen px of the WebUI window of the numbered picture
WINDOW_W, BROWSER_W = 440, 500  # CSS px of the WebUI window and of the browser laid over the film
BROWSER = (900, 560)
FILM_MARGIN = 24  # CSS px of the Viewer kept below the menus
FPS, FIRST, OPENED, SHOWN, LAST = 30, 1.2, 0.6, 1.6, 2.4


def capture(app: App) -> None:
    menus(app)
    target = webui_window(app, FILM_WINDOW)
    app.shot("ws_win", WINDOW, process=target)
    readdress("ws_win")
    target = webui_window(app, STILL_WINDOW)
    app.shot("webui_window_shot", WINDOW, process=target)
    readdress("webui_window_shot")
    with opened(app, BROWSER, folder="2025 Mountains") as page:
        snap(app, page, "ws_browser")


def menus(app: App) -> None:
    """The Viewer (shots/ws_0.png), its menu (ws_1) and Process opened in it (ws_2), shut again."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, "justified", 90, dormant=False)
    app.clear_query()
    app.open(photo(18))
    app.idle()
    scenes.state(app, "ws_0")
    root = scenes.open_popup(app, "ws_root", scenes.MENU, scenes.MENU_BUTTON)
    scenes.state(app, "ws_1", root)
    process = scenes.submenu(app, "ws_p", "Process")
    scenes.state(app, "ws_2", root, process)
    app.close_menus()


def compose() -> None:
    start_film()
    named_window()


def laid(name: str, picture: Image.Image) -> str:
    """Keeps a picture to lay over the film as shots/<name>.png."""
    picture.save(shots() / f"{name}.png")
    return name


def start_film() -> None:
    win = record("ws_win")
    window = laid("ws_win_framed", framed(load("ws_win"), "viewer", win[WINDOW][0][2], WINDOW_W, title="Wafer WebUI"))
    browser = laid("ws_browser_framed", framed(load("ws_browser"), "browser", record("ws_browser")["viewport"], BROWSER_W))
    data = record("ws_2")
    bottom = max((rect[3] - data["client"][1]) / data["scale"] for _, rect, _ in data["layers"])
    box = (0, 0, COLUMN - 2 * G, math.ceil(bottom + FILM_MARGIN))  # as wide as the column, for the windows laid over it
    film = Layers("ws_0", box, (round(box[2]), round(box[3])))
    s = Script(film.spot(box[2] * 0.6, box[3] * 0.8))
    steps = [film.add("ws_0"), film.add("ws_1"), film.add("ws_2"), film.add("ws_0", "win", popups=False, window=window)]
    steps += [film.add("ws_1", "root2"), film.add("ws_2", "process2"), film.add("ws_0", "browser", popups=False, window=browser)]
    for k, item in ((0, "Start WebUI"), (3, "Open WebUI Browser")):
        s.hold(steps[k], FIRST if k == 0 else SHOWN)
        s.click(steps[k], film.spot(*scenes.MENU_BUTTON))
        s.hold(steps[k + 1], OPENED)
        s.go(steps[k + 1], film.inside("ws_1", scenes.menu_item("ws_root_0", "Process")))
        s.hold(steps[k + 2], OPENED)
        s.click(steps[k + 2], film.inside("ws_2", scenes.menu_item("ws_p_0", item), k=1))
    s.hold(steps[6], LAST)
    mouse_film("webui_start", film.frames, s.plan, FPS)


def named_window() -> None:
    """The WebUI window with its parts numbered: the address, the three buttons, Menu and the log."""
    data = record("webui_window_shot")
    im = load("webui_window_shot")
    w, h = im.width / 2, im.height / 2
    address = data["QLineEdit"][0][:4]
    buttons = sorted((b[:4] for b in data["QPushButton"] if b[1] < address[1] + address[3]), key=lambda b: b[0])[:3]
    menu = next(b[:4] for b in data["QToolButton"] if b[1] < address[1] + address[3])
    row_bottom = max(b[1] + b[3] for b in [address, menu, *buttons])

    def draw(note, box, brace):
        rings = [ring(b, side=2) for b in (address, *buttons, menu)]  # the row is packed tight
        for b in rings:
            box(*b)
        address_ring, *button_rings, menu_ring = rings
        note(1, -30, address_ring[1] + address_ring[3] / 2 - 15, address_ring)
        for n, b in enumerate(button_rings, 2):
            note(n, b[0] + b[2] + 12, -34, b)
        note(5, w + 30, menu_ring[1] + menu_ring[3] / 2 - 15, menu_ring)
        brace(6, "right", w, row_bottom + 10, h - 6)

    annotate(im, "webui_window", 21, draw)
