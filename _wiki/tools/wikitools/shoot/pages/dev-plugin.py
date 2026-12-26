"""Making a plugin: the code of the page itself put in the extensions folder and loaded, three files selected and its command
chosen in the menu, the notice it shows; and the Log Panel with the line the notice leaves (the page on debugging)."""

import re
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from wafer.core.common.paths import get_plugin_dir
from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, KEY_INK, THEMES, Layers, Script, crop, key_cap, load, mouse_film, record

SHOTS = ["dev_plugin", "dev_log"]
PAGE = Path(__file__).resolve().parents[4] / "pages" / "ja" / "dev-plugin.md"
CODE = re.compile(r"^```python\n(.*?)^```$", re.M | re.S)  # the first block of the page is the file FILE of the folder NAME
NAME, FILE = "my_plugin", "commands.py"
MENUS = ("Selection", "My Plugin", "Show Total Size")  # what the page tells to choose
H, V = scenes.H, scenes.V
FILM = (678, 470)  # CSS px of the window in the film: the text column less its mat
TREE = split(H, (193, 485), split(V, (54, 386), "Toolbar", "Folder Tree"), split(V, (24, 416), "Search", "GridViewer"))
PHOTO = 53  # its folder is in the GridViewer
PICKED = [(225, 65), (278, 65), (353, 65)]  # CSS px of the window: the files the film selects, the later ones with Ctrl, in
# the first row
RIGHT_CLICK = (228, 84)  # on the first of them, low enough for the menu to leave the row in sight
LOG_SIZE = (1040, 420)  # the Log's window on the screen, frame included
NOTICE_TIMEOUT = 5.0  # s for the notice to show after the click
TOAST = 3.5  # s an info toast stays, and a little more
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.5, 2.5  # s: the first picture, a move of the mouse, a click's ring, a menu just opened, a file selected, the result
KEY_LIT = 0.3  # s Ctrl shows held before its click


def page_code() -> str:
    """The code the page tells the reader to paste."""
    found = CODE.search(PAGE.read_text("utf-8"))
    if found is None:
        raise RuntimeError(f"{PAGE.name} has no python block")
    return found[1]


@contextmanager
def plugin(app: App) -> Iterator[None]:
    """Wafer started again with the page's plugin in its extensions folder, and once more without it at the end."""
    folder = Path(get_plugin_dir()) / NAME
    folder.mkdir()  # stops when there is one already: it is someone's own
    try:
        (folder / FILE).write_text(page_code(), "utf-8")
        scenes.restart(app)
        yield
    finally:
        shutil.rmtree(folder)
        scenes.restart(app)


def capture(app: App) -> None:
    if "pl_log" in app.taken:
        return
    app.at_scale(2.0)
    with plugin(app):
        choosing(app)
        logging(app)


def choosing(app: App) -> None:
    """The window (shots/pl_0.png), the files PICKED selected one by one (pl_s1...), the menu of a right click on one (pl_1)
    and the submenus of MENUS opened (pl_2, pl_3), and the command chosen: its notice (pl_done)."""
    scenes.show_window(app, "Log", "panel.toggle_log")  # a window that opens takes the focus and hands it to the Viewer when
    scenes.shut_window(app, "Log", "panel.toggle_log")  # it shuts: right after a start no panel has it, and the notice would show nowhere
    scenes.film_window(app, TREE, PHOTO, FILM, show_viewer=False)
    app.go("grid.clear_selection")
    app.top()
    scenes.state(app, "pl_0")
    for k, spot in enumerate(PICKED, 1):
        app.mouse("MainWindow", *spot, modifiers="Ctrl" if k > 1 else "")
        time.sleep(0.8)
        app.idle()
        scenes.state(app, f"pl_s{k}")
    menus = scenes.open_popup(app, "pl_root", scenes.MENU, RIGHT_CLICK, "right")
    scenes.state(app, "pl_1", menus)
    for k, text in enumerate(MENUS[:-1]):
        menus = [*menus, *scenes.submenu(app, f"pl_m{k}", text)]
        scenes.state(app, f"pl_{k + 2}", menus)
    scenes.state(app, "pl_done", run(app, menus[-1][0], "pl_toast"))
    time.sleep(TOAST)


def run(app: App, menu: str, name: str) -> list[list]:
    """The command clicked in the shot `menu` of its open menu: the notice it shows, as a layer."""
    before = app.open_windows()
    app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(menu, MENUS[-1])))  # a row of the menu, not an action
    deadline = time.monotonic() + NOTICE_TIMEOUT
    while not (notice := scenes.popups(app, name, "Toast", before)):
        if time.monotonic() > deadline:
            raise RuntimeError(f"{name}: the click on {MENUS[-1]} showed no notice")
        time.sleep(0.2)
    app.close_menus()
    return notice


def logging(app: App) -> None:
    """The Log in a window of its own, cleared, and the command run again: the line of its notice (shots/pl_log.png)."""
    scenes.show_window(app, "Log", "panel.toggle_log")
    try:
        app.size_window("Log", *LOG_SIZE)
        app.op("click", target="Clear")
        time.sleep(0.5)
        run_again(app)
        app.shot("pl_log", "FloatingWindow")
    finally:
        scenes.shut_window(app, "Log", "panel.toggle_log")


def run_again(app: App) -> None:
    menus = scenes.open_popup(app, "pl_again", scenes.MENU, RIGHT_CLICK, "right")
    for k, text in enumerate(MENUS[:-1]):
        menus = scenes.submenu(app, f"pl_again{k}", text)
    run(app, menus[0][0], "pl_toast_again")


def compose() -> None:
    film()
    crop(load("pl_log"), "dev_log", record("pl_log")["LogPanel"][0][:4])


def film() -> None:
    """Three files clicked, the later ones with Ctrl held (the key below lights), then one right-clicked, MENUS opened one in the
    other, and the command clicked: its notice shows."""
    film = Layers("pl_0", (0, 0, *FILM), FILM)
    s = Script(film.spot(FILM[0] * 0.6, FILM[1] * 0.8), MOVE, RING)
    window = film.add("pl_0")
    s.hold(window, FIRST)
    ctrl = []  # the moves that end in a click with Ctrl
    for k, spot in enumerate(PICKED, 1):
        s.click(window, film.spot(*spot))
        if k > 1:
            ctrl += [len(s.plan) - 2, len(s.plan) - 1]
        window = film.add(f"pl_s{k}")
        s.hold(window, STEP)
    s.click(window, film.spot(*RIGHT_CLICK))
    opened = film.add("pl_1")
    s.hold(opened, OPENED)
    for k, text in enumerate(MENUS):
        at = film.inside(f"pl_{k + 1}", scenes.menu_item("pl_root_0" if k == 0 else f"pl_m{k - 1}_0", text), k=k)
        if text == MENUS[-1]:
            s.click(opened, at)
        else:
            s.go(opened, at)
            opened = film.add(f"pl_{k + 2}")
            s.hold(opened, OPENED)
    s.hold(film.add("pl_done"), LAST)
    plan = [move._replace(lit=n in ctrl) for n, move in enumerate(s.plan)]
    caps = {theme: {lit: key_cap("Ctrl", lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}

    def ctrl_key(frame, theme, move, j, m):
        cap = caps[theme][move.lit and (move.click or j >= m - round(KEY_LIT * FPS))]
        frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM[1] + 13) * 2), cap)

    mouse_film("dev_plugin", film.frames, plan, FPS, ctrl_key)
