"""Shots that several pages use. Each is taken once per run (App.taken), at the scale it needs."""

import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import numpy as np
from PIL import Image

from playwright.sync_api import sync_playwright

from debug import profile_setup
from wafer.core.common.paths import profile_data_root
from wafer.core.db.setting_db import SettingDB
from wafer.core.logs import AppLogger

from wikitools.shoot.app import DATABASE, ORDER, PROFILE, TREE_DEPTH, App, client_of, split, widgets, window_rect, windows_named
from wikitools.shoot.compose import SHOTS, neutral, record, window_cut
from wikitools.shoot.photos import photo

H, V = "horizontal", "vertical"
OUTER = (1976, 1278)  # the Viewer window on the screen, frame included
TINY_OUTER = (1456, 998)
FIT_TRIES = 6  # resizes of the window until a film's part is the film's size


def shown(app: App, part: Callable[[dict], tuple]) -> tuple[float, float]:
    """The size of the window a picture of the part `part(widgets)` picks shows (window_cut), CSS px."""
    root = next(n for n in app.tree() if n["class"] == "MainWindow")
    return window_cut(root["geometry"][2:], part(widgets(root)))[2:]


def fit(app: App, part: Callable[[dict], tuple], size: tuple[int, int]) -> None:
    """Sizes the window so that the part `part(widgets)` picks (window_cut) is `size` CSS px. The panels beside it share what
    the window gains, so each resize steps by how much the last one moved the picture (2 screen px per CSS px)."""
    left, top, right, bottom = app.window_bounds()
    outer = [right - left, bottom - top]
    now = shown(app, part)
    gain = [1.0, 1.0]  # CSS px the picture grows per CSS px of the window
    for _ in range(FIT_TRIES):
        if tuple(now) == size:
            return
        step = [round((size[k] - now[k]) / gain[k]) * 2 for k in (0, 1)]
        app.size(outer[0] + step[0], outer[1] + step[1])
        app.idle()
        moved = shown(app, part)
        gain = [(moved[k] - now[k]) / (step[k] / 2) if step[k] and moved[k] != now[k] else gain[k] for k in (0, 1)]
        outer = [outer[0] + step[0], outer[1] + step[1]]
        now = moved
    if tuple(now) != size:
        raise RuntimeError(f"the part is {now[0]:g}x{now[1]:g} CSS px, not {size[0]}x{size[1]}: the window could not be fitted")


WHOLE = (0, 0, 10**5, 10**5)  # a part that is the whole window


def film_window(app: App, tree: dict, n: int, size: tuple[int, int], show_viewer: bool = True) -> None:
    """The window arranged as `tree`, the folder of photo n in the GridViewer and the photo in the FileViewer, the whole
    window `size` CSS px: a film of the window as it is. show_viewer=False for a `tree` without the FileViewer, which would
    open in a window of its own."""
    app.at_scale(2.0)
    app.size(*OUTER)
    app.layout(tree, "justified", 80)
    app.clear_query()
    app.open(photo(n), show_viewer=show_viewer, wait=2.5)
    app.idle()
    fit(app, lambda _: WHOLE, size)


def place(app: App, title: str, x: float, y: float) -> None:
    """The window `title` (a dialog of the Viewer) moved so that its inside starts x, y CSS px from the inside of the Viewer
    window: a film lays it where it stood (compose.Layers)."""
    hwnd = app.titled(title)
    if hwnd is None:
        raise RuntimeError(f"no window {title!r} is open")
    left, top, right, bottom = window_rect(hwnd)
    inside = client_of(hwnd)
    cx, cy = app.client_origin()
    at = (round(cx + x * app.scale) - (inside[0] - left), round(cy + y * app.scale) - (inside[1] - top))
    app.size(right - left, bottom - top, hwnd, at=at)


def trees(height, side_w, grid_w, meta_w, view_h, review, split_w):
    """The five arrangements of the window at one scale, `height` being the inner height in CSS px."""
    side = split(V, (54, height - 54), "Toolbar", "Folder Tree")
    grid = split(V, (24, height - 24), "Search", "GridViewer")
    width = side_w + grid_w + meta_w
    return {
        "standard": split(H, (side_w, grid_w, meta_w), side, grid, split(V, (view_h, height - view_h), "FileViewer", "MetaViewer")),
        "gallery": split(H, (side_w, width - side_w), side, grid),
        "review": split(V, (height - review[0], review[0]), split(H, (width - review[1], review[1]), "FileViewer", "MetaViewer"), "GridViewer"),
        "split": split(H, (split_w, width - split_w), split(V, (24, height - 24), "Search", "GridViewer"), "FileViewer"),
        "wall": {"type": "leaf", "panel": "GridViewer"},
    }


TINY = split(H, (186, 330, 204), split(V, (54, 426), "Toolbar", "Folder Tree"), split(V, (24, 456), "Search", "GridViewer"), split(V, (190, 290), "FileViewer", "MetaViewer"))
SCALES = {1.0: trees(1240, 230, 1230, 500, 500, (280, 460), 720), 1.6: trees(775, 195, 690, 340, 330, (165, 325), 430), 2.0: trees(620, 190, 480, 310, 300, (150, 300), 330)}
# shot: (scale, arrangement, GridViewer layout, row height, folder (None: all), photo in the FileViewer)
WINDOWS = {
    "wide_standard": (1.0, "standard", "justified", 170, "2024 Coast", 31),
    "wide_gallery": (1.0, "gallery", "masonry", 240, "2025 Mountains", 26),
    "wide_review": (1.0, "review", "justified", 130, "2025 City", 7),
    "wide_split": (1.0, "split", "justified", 150, "2025 Mountains", 17),
    "wide_wall": (1.0, "wall", "bento", 230, None, 18),
    "big_standard": (1.6, "standard", "justified", 120, None, 72),
    "look_gallery": (2.0, "gallery", "masonry", 170, "2025 City", 74),
    "look_split": (2.0, "split", "justified", 90, "2024 Coast", 36),
    "tiny_standard": (2.0, "standard", "justified", 92, None, 56),
}
# shot: (viewport width, height, phone, folder to open, sidebar closed after the folder)
WEB = {
    "web_pc": (900, 600, False, "2025 Mountains", False),
    "web_sp": (330, 680, True, None, False),
    "web_tiny": (720, 440, False, "2024 Coast", False),
    "web_feat": (620, 420, False, "2023 Animals", True),
    "web_feat_sp": (330, 680, True, "2025 Flowers", True),
}
STANDARD = split(H, (201, 454, 303), split(V, (54, 556), "Toolbar", "Folder Tree"), split(V, (24, 580), "Search", "GridViewer"), split(V, (303, 301), "FileViewer", "MetaViewer"))
PLUGIN_MANAGER = (1040, 1500)  # its floating window on the screen, frame included
RECOMMENDED = ("image", "video", "animated")  # the extensions the page shows before they are installed
PLUGIN_DEPTH = 20  # deep enough for the buttons and names inside the Plugin Manager's cards


def scope(app: App, tree: dict, n: int, every_folder: bool) -> None:
    """The folder of photo n (or every folder) in the tree, its photos in ORDER, photo n in the FileViewer."""
    app.layout(tree, "justified", 120)
    app.clear_query()
    app.open(photo(n), wait=2.5)
    if every_folder:
        app.go("ft.parent_folder", trigger_search=True, collapse=False)
        time.sleep(2)
    app.go(f"qry.sort_{ORDER}")
    app.go("qry.search", force=True)
    time.sleep(2.5)
    app.idle()


def windows(app: App, *names: str) -> None:
    """Whole windows, each with its own folder, order and photo; those at the app's present scale first."""
    todo = sorted((n for n in names if n not in app.taken), key=lambda n: WINDOWS[n][0] != app.scale)
    for name in todo:
        scale, arrangement, grid, height, folder, n = WINDOWS[name]
        app.at_scale(scale)
        app.size(*OUTER)
        scope(app, SCALES[scale]["standard"], n, folder is None)
        if name == "tiny_standard":
            app.size(*TINY_OUTER)
        app.layout(TINY if name == "tiny_standard" else SCALES[scale][arrangement], grid, height)
        app.top()
        app.shot(name)


WEB_SCALE = 2  # the device pixel ratio of the browser
VISIBLE_TEXT = """() => {
  const rows = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const text = n.textContent.trim();
    const style = n.parentElement && getComputedStyle(n.parentElement);
    if (!text || !style || style.visibility === 'hidden' || style.display === 'none') continue;
    const range = document.createRange();
    range.selectNodeContents(n);
    const r = range.getBoundingClientRect();
    if (r.width && r.height && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight) rows.push([r.left, r.top, r.width, r.height, text]);
  }
  for (const e of document.querySelectorAll('input, textarea')) {
    const r = e.getBoundingClientRect();
    if (e.value && r.width && r.height) rows.push([r.left, r.top, r.width, r.height, e.value]);
  }
  return rows;
}"""


def web_record(page, width: int) -> dict:
    """shots/<name>.json of a WebUI shot: the viewport width, the px per CSS px, the visible texts in their neutral form, and
    the boxes of the texts that are paths for compose.load. Texts that hold a path among other words stay as they are, for check."""
    rows = page.evaluate(VISIBLE_TEXT)
    paths = [[x, y, w, h, neutral(text)] for x, y, w, h, text in rows if neutral(text) != text]
    return {"viewport": width, "scale": WEB_SCALE, "texts": [neutral(text) for *_, text in rows], "paths": paths}


def web_page(browser, url: str, width: int, height: int, mobile: bool, folder: str | None, close_after: bool):
    """A page of the WebUI in a fresh context of `browser`, its photos in ORDER and `folder` (in Photos) opened. A phone shows
    the folder list above the files: it is closed before the folder unless close_after, which closes it after."""
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=WEB_SCALE, has_touch=mobile, is_mobile=mobile)
    page = context.new_page()
    page.goto(url)
    page.wait_for_timeout(2500)
    page.locator("#sort-select").select_option(label=ORDER)
    page.wait_for_timeout(1500)
    sidebar = page.locator("#sidebar-toggle")
    if mobile and not close_after:
        sidebar.click()
        page.wait_for_timeout(1500)
    if folder:
        page.locator("#folder-tree").get_by_text("Photos", exact=True).locator("xpath=preceding-sibling::*[1]").first.click()
        page.wait_for_timeout(1200)
        page.locator("#folder-tree").get_by_text(folder, exact=True).first.click()
        page.wait_for_timeout(2500)
    if close_after:
        sidebar.click()
        page.wait_for_timeout(1500)
    return page


def web(app: App, *names: str) -> None:
    """The WebUI in a desktop browser or a phone (Chromium at 2x), with a folder opened and the photos in ORDER."""
    todo = [n for n in names if n not in app.taken]
    if not todo:
        return
    url = app.webui()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for name in todo:
                width, height, mobile, folder, close_after = WEB[name]
                page = web_page(browser, url, width, height, mobile, folder, close_after)
                page.screenshot(path=str(SHOTS / f"{name}.png"))
                (SHOTS / f"{name}.json").write_text(json.dumps(web_record(page, width), ensure_ascii=False), "utf-8")
                page.context.close()
                app.taken.add(name)
        finally:
            browser.close()


def view_main(app: App) -> None:
    """The three panels side by side, photo 18 in the FileViewer and its tile in the GridViewer, sorted by name."""
    if "view_main" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*OUTER)
    app.layout(STANDARD, dormant=False)
    app.clear_query()
    app.open(photo(18))
    app.go("grid.layout_justified")
    app.go("grid.set_scale", height=110)
    time.sleep(2)
    app.idle()
    app.go("qry.sort_name")
    time.sleep(2.5)
    app.idle()
    app.open(photo(18), select_folder=False, scroll_grid=True)
    app.idle()
    time.sleep(1)
    app.shot("view_main")


def plugin_manager(app: App) -> None:
    """The Plugin Manager in its own window as it is (shots/plugin_manager.png), then with the RECOMMENDED extensions shown
    as before they are installed, their Install buttons (shots/plugin_install.png; the debug op changes the display only).
    Then the cards are built again from the disk (shutting the window keeps them); the shot stops when they do not show
    the real state."""
    if "plugin_install" in app.taken:
        return
    app.at_scale(2.0)
    show_window(app, "Plugin Manager", "setting.plugin_manager")
    app.size_window("Plugin Manager", *PLUGIN_MANAGER)
    real = plugin_states(app)
    app.shot("plugin_manager", "FloatingWindow", depth=PLUGIN_DEPTH)
    shown = app.op("show_not_installed", extensions=list(RECOMMENDED))
    if shown != sorted(RECOMMENDED):
        raise RuntimeError(f"the Plugin Manager has no cards of {sorted(set(RECOMMENDED) - set(shown))}")
    time.sleep(0.5)
    app.shot("plugin_install", "FloatingWindow", depth=PLUGIN_DEPTH)
    app.op("rescan_extensions")
    time.sleep(3)
    app.idle()
    again = plugin_states(app)
    app.go("setting.plugin_manager")
    time.sleep(1)
    if again != real:
        raise RuntimeError(f"the Plugin Manager opened again shows {again}, not its real state {real}")


def plugin_states(app: App) -> list[str]:
    """The words on the status buttons of the open Plugin Manager's cards, top to bottom."""
    window = next(n for n in app.tree(depth=PLUGIN_DEPTH) if n["class"] == "FloatingWindow" and n["text"] == "Plugin Manager")
    return [box[4] for box in sorted(widgets(window).get("status_btn", []), key=lambda box: box[1])]


MENU_TRIES = 3
MENU = "StickyMenu"  # the class of every menu the Viewer and the Tray open
MENU_BUTTON = (18, 47)  # the menu button at the top left of the Viewer window, in CSS px
OPENED = 1.5  # s for a popup to show after its click
COMBO_LIST = "QFrame"  # the window of the list a combo box opens
CHECK_SQUARE, CHECKED_LEVEL = 16, 100  # CSS px of a check box's square; its mean gray: about 177 checked, 30 empty
MENU_SLACK = 24  # how far, in screen px, a menu may stand from where it should: the click, or the right edge of its menu
TRAY_MENU_AT = (900, 500)  # high enough on the screen for the whole menu to open below it


PLUGIN_INI = "viewer_plugins.ini"  # the profile's plugin settings: the plugins on, the collectors of new databases, a call to restart
COLLECTORS = "enabled_collectors"  # the setting of a database that names its collectors


@contextmanager
def plugins_kept(app: App) -> Iterator[None]:
    """Shots that change the plugin settings and set them back at their end. If they stop half way, the settings as they were
    are written back while Wafer is stopped, and Wafer started again: later shots and runs see the plugins as before."""
    root = profile_data_root(PROFILE)
    ini = root / PLUGIN_INI
    saved = ini.read_bytes() if ini.is_file() else None
    database = SettingDB(str(profile_setup.settings_db_path(root, DATABASE)))
    collectors = database.get_setting(COLLECTORS)
    try:
        yield
    except BaseException:
        AppLogger.warning("[wiki] the shots stopped half way; the plugin settings are written back as they were")
        app.stop()
        if saved is None:
            ini.unlink(missing_ok=True)
        else:
            ini.write_bytes(saved)
        database.set_setting(COLLECTORS, collectors)
        app.start(app.scale)
        raise


def restart(app: App) -> None:
    """Wafer quit and started again: a saved plugin setting takes effect, and no call to restart is left over. The Plugin
    Manager is shut first, as the profile would open it again."""
    shut_window(app, "Plugin Manager", "setting.plugin_manager")
    app.stop()
    app.start(app.scale)
    app.idle()


def show_window(app: App, title: str, command: str) -> None:
    """The floating window `title` opened by its command, which shuts it when it is open."""
    if not app.titled(title):
        app.go(command)
        time.sleep(3)
    app.idle()


def shut_window(app: App, title: str, command: str) -> None:
    if app.titled(title):
        app.go(command)
        time.sleep(1)


def is_checked(shot: str, box: list) -> bool:
    """Whether the check box `box` (CSS px of the shot) shows its check: a checked square is light, an empty one dark."""
    data = record(shot)
    s = data.get("scale", 2)
    x, y = round((box[0] + CHECK_SQUARE / 2) * s), round((box[1] + box[3] / 2) * s)
    square = np.asarray(Image.open(SHOTS / f"{shot}.png").convert("L"), dtype=float)[y - 8 : y + 8, x - 8 : x + 8]
    if not square.size:
        raise RuntimeError(f"{shot}: the check box at {box[:2]} is out of the picture")
    return square.mean() > CHECKED_LEVEL


def wait_menu(app: App, process: str | None = None) -> dict | None:
    for _ in range(8):
        time.sleep(0.3)
        if state := app.op("modal_state", process=process):
            return state
    return None


def main_menu(app: App, name: str, *items: str, keys: tuple[str, ...] = (), tall: bool = False) -> None:
    """The menu of the menu button, `items` opened one in the other, as the windows it shows: shots/<name>_<k>.png, the
    deepest submenu first. A tall menu, higher than the window, is pushed by the screen's edges and may run out of the window.
    Known flakes of unknown cause: now and then a submenu stays shut, or another one (File's) opens in its place. The menus
    are then opened again, and the shot stops when they are still wrong after MENU_TRIES tries."""
    if f"{name}_0" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*OUTER)
    item = items[-1] if items else None
    for _ in range(MENU_TRIES):
        before = app.open_windows()
        clicked = app.mouse("MainWindow", *MENU_BUTTON)
        time.sleep(1.2)
        for text in items:
            app.op("modal_click", text=text)
            time.sleep(1.2)
        for key in keys:
            app.key(key)
            time.sleep(0.5)
        time.sleep(1)
        top = (app.op("modal_state") or {}).get("title")
        if item and top != item:
            wrong = f"the menu on top is {top!r}, not {item!r}"
        else:
            rects = app.print_popups(name, MENU, before)
            window = None if tall else app.window_bounds()
            wrong = f"{len(rects)} menus opened instead of {1 + len(items)}" if len(rects) != 1 + len(items) else misplaced(rects, on_screen(app, clicked), window)
        app.close_menus()
        if not wrong:
            app.record(name, {"popups": rects})
            return
        AppLogger.warning(f"[wiki] {name}: {wrong}; opening them again")
    raise RuntimeError(f"{name}: the menu button did not open {item or 'its menu'} right in {MENU_TRIES} tries")


def on_screen(app: App, clicked: dict) -> tuple[int, int]:
    """Where on the screen a mouse op on the Viewer window clicked (the op's window_position, in CSS px)."""
    x, y = app.client_origin()
    wx, wy = clicked["window_position"]
    return round(x + wx * app.scale), round(y + wy * app.scale)


def misplaced(rects: list[tuple[int, int, int, int]], click: tuple[int, int], window: tuple[int, int, int, int] | None) -> str:
    """Why the menus, the rightmost first, do not stand as the pictures take them ("" when they do): the leftmost, the menu
    opened by the click, at the click (not pushed by the screen's edge); each submenu next to the right edge of its menu, beside
    it (a tall submenu is pushed up by the screen's edge, so it only has to share some height with its menu); all inside the
    window (None: anywhere)."""
    left, top = rects[-1][:2]
    if abs(left - click[0]) > MENU_SLACK or abs(top - click[1]) > MENU_SLACK:
        return f"the leftmost menu stands at ({left}, {top}), not at the click ({click[0]}, {click[1]})"
    for sub, menu in zip(rects, rects[1:]):
        if abs(sub[0] - menu[2]) > MENU_SLACK or sub[1] >= menu[3] or sub[3] <= menu[1]:
            return f"the submenu at ({sub[0]}, {sub[1]}) does not stand next to its menu at ({menu[0]}, {menu[1]}, {menu[2]}, {menu[3]})"
    outside = [r for r in rects if window and (r[0] < window[0] or r[1] < window[1] or r[2] > window[2] or r[3] > window[3])]
    return f"the menu at ({outside[0][0]}, {outside[0][1]}) runs out of the window {window}" if outside else ""


NOTICE_TIMEOUT = 5.0  # s for a notice to show


def popups(app: App, name: str, window: str, before: set[int]) -> list[list]:
    """The windows opened since `before` (App.print_popups: shots/<name>_<k>.png) as layers of a state: [shot, rect on the
    screen, whether it is a menu, whose rim compose.menu cuts]."""
    return [[f"{name}_{k}", list(rect), window == MENU] for k, rect in enumerate(app.print_popups(name, window, before))]


def notice(app: App, name: str, before: set[int]) -> list[list]:
    """The notice that shows after a click, waited for, as layers (popups())."""
    deadline = time.monotonic() + NOTICE_TIMEOUT
    while not (shown := popups(app, name, "Toast", before)):
        if time.monotonic() > deadline:
            raise RuntimeError(f"{name}: no notice showed")
        time.sleep(0.2)
    return shown


def dialog(app: App, name: str, window: str) -> list[list]:
    """The dialog `window` that just opened, without the frame Windows draws round it (shots/<name>.png), as a layer of a
    state where it stands on the screen."""
    app.shot(name, window)
    x, y, w, h = windows_named(app.tree(), window)[0]["geometry"]
    s = app.scale
    return [[name, [round(x * s), round(y * s), round((x + w) * s), round((y + h) * s)], False]]


def state(app: App, name: str, *layers: list[list], depth: int | None = None) -> None:
    """shots/<name>.png of the main window, and in its record the layers (popups()) that compose.Layers lays over it where
    they stood."""
    app.shot(name, depth=depth or TREE_DEPTH, client=app.client_origin(), layers=[layer for group in layers for layer in group])


def middle(b: list) -> tuple[int, int]:
    return round(b[0] + b[2] / 2), round(b[1] + b[3] / 2)


def open_popup(app: App, name: str, window: str, click: tuple[int, int], button: str = "left", target: str = "MainWindow") -> list[list]:
    """A click on `target` that opens one `window`: its layer (scenes.popups)."""
    before = app.open_windows()
    app.mouse(target, *click, button=button)
    time.sleep(OPENED)
    opened = popups(app, name, window, before)
    if len(opened) != 1:
        app.close_menus()
        raise RuntimeError(f"{name}: {len(opened)} {window} opened instead of 1")
    return opened


def submenu(app: App, name: str, text: str) -> list[list]:
    """The item `text` of the menu on top opened: its submenu as a layer (popups())."""
    before = app.open_windows()
    app.op("modal_click", text=text)
    time.sleep(1.2)
    top = (app.op("modal_state") or {}).get("title")
    opened = []
    for _ in range(2) if top == text else ():
        try:
            opened = popups(app, name, MENU, before)
            break
        except OSError as e:  # a window that shuts while the windows are printed (seen once; cause unknown)
            AppLogger.warning(f"[wiki] {name}: {e}; printing the menus again")
            time.sleep(0.5)
    if len(opened) != 1:
        app.close_menus()
        raise RuntimeError(f"{name}: {text} opened {len(opened)} menus; the menu on top is {top!r}")
    return opened


def shut(app: App, count: int = 1) -> None:
    """Escape shuts the popups on top, one each; then any menu left."""
    for _ in range(count):
        app.key("Escape")
        time.sleep(0.5)
    app.close_menus()


def menu_item(shot: str, text: str) -> list:
    """The row of a menu shot that holds the label `text` (CSS px of the menu)."""
    data = record(shot)
    texts = data.get("QLabel", []) + data.get("QAction", [])
    label = next((b for b in texts if b[4].replace("&", "") == text), None)
    if label is None:
        raise RuntimeError(f"{shot}: no item {text!r} in {[b[4] for b in texts]}")
    y = label[1] + label[3] / 2
    return next(b for b in data.get("commandMenuRow", []) + data.get("QAction", []) if b[1] <= y < b[1] + b[3])


def tray_menu(app: App) -> None:
    """The menu of the Tray icon, opened by the Tray's own debug agent: shots/tray_0.png."""
    if "tray_0" in app.taken:
        return
    tray = app.processes("tray")[0]
    before = app.open_windows(tray["pid"])
    app.op("tray_menu", process=tray["target"], x=TRAY_MENU_AT[0], y=TRAY_MENU_AT[1])
    if not wait_menu(app, tray["target"]):
        raise RuntimeError("the menu of the Tray icon did not open")
    time.sleep(1)
    rects = app.print_popups("tray", MENU, before, tray["pid"], tray["target"])
    app.close_menus(tray["target"])
    if wrong := misplaced(rects, (round(TRAY_MENU_AT[0] * app.scale), round(TRAY_MENU_AT[1] * app.scale)), None):
        raise RuntimeError(f"tray: {wrong}")
