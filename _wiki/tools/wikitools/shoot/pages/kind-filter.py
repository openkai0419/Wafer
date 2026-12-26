"""FilterPlugin: the menu of the Search's + that lists the filters, over the files it narrows; and the Filter Order list of the
Plugin Manager's Order tab. The other kinds of the Order tab take their lists here."""

import importlib
import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import THEMES, Layers, crop, load, record, save
from wikitools.shoot.pages.search import bounds, search_tools
from wikitools.shoot.photos import photo

viewer = importlib.import_module("wikitools.shoot.pages.kind-viewer")

SHOTS = ["kind_filter", "kind_filter_order"]
SIZE = (560, 300)  # CSS px of the picture: the Search and the top of the GridViewer below it, room for the menu
LAYOUT = split(scenes.H, (170, 580), "Folder Tree", split(scenes.V, (30, 320), "Search", "GridViewer"))
MARGIN = 6  # how far in from the left of the tab the wheel turns, CSS px: beside the lists, which keep the wheel to themselves
WHEEL_TRIES = 40  # notches the Order tab is scrolled at most to bring a list whole into sight


def capture(app: App) -> None:
    listed(app)
    order_list(app, "kind_filter_order", "Filter Order")


def part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in ("SearchContainer", "GridView")])


def window(app: App, n: int, size: tuple[int, int] = SIZE) -> None:
    """The folder of photo n below the Search, `size` large."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT, "justified", 100)
    app.clear_query()
    app.open(photo(n), show_viewer=False, wait=2.5)
    scenes.fit(app, part, size)
    app.top()


def listed(app: App) -> None:
    """The menu of the + open: shots/kf.png."""
    if "kf" in app.taken:
        return
    window(app, 26)
    scenes.state(app, "kf", scenes.open_popup(app, "kf_menu", scenes.MENU, scenes.middle(search_tools(app.geo())[-2])))
    scenes.shut(app)


def order_list(app: App, shot: str, title: str) -> None:
    """The Plugin Manager's Order tab scrolled until the list `title` stands whole in it: shots/<shot>.png; then back on the
    first tab and shut, as it was."""
    if shot in app.taken:
        return
    app.at_scale(2.0)
    scenes.show_window(app, "Plugin Manager", "setting.plugin_manager")
    try:
        app.size_window("Plugin Manager", *scenes.PLUGIN_MANAGER)
        found = viewer.plugin_window(app)
        (px, py, *_), (bx, by, bw, bh, _) = found[viewer.PANEL][0], found[viewer.TAB_BAR][0]
        app.mouse(viewer.PANEL, bx - px + bw - viewer.TAB_END, by - py + bh // 2)
        time.sleep(1)
        for _ in range(WHEEL_TRIES):
            if in_sight(viewer.plugin_window(app), title, by + bh):
                break
            app.op("wheel", target=viewer.PANEL, dy=-1, x=bx - px + MARGIN, y=by - py + bh + viewer.INTO_TAB)
            time.sleep(0.4)
        else:
            raise RuntimeError(f"the Order tab of the Plugin Manager does not show {title!r} whole")
        app.shot(shot, "FloatingWindow", depth=scenes.PLUGIN_DEPTH)
        app.mouse(viewer.PANEL, bx - px + viewer.TAB_END, by - py + bh // 2)
        time.sleep(0.5)
    finally:
        scenes.shut_window(app, "Plugin Manager", "setting.plugin_manager")


def list_boxes(found: dict, title: str) -> tuple[list, list]:
    """The label `title` of the Order tab and the list below it (CSS px from the window)."""
    label = next((box for box in found.get("section_header", []) if box[4] == title), None)
    if label is None:
        raise RuntimeError(f"the Plugin Manager's Order tab has no {title!r}")
    return label, min((box for box in found["_ReorderList"] if box[1] > label[1]), key=lambda box: box[1])


def in_sight(found: dict, title: str, below: int) -> bool:
    """Whether the label and its list stand whole inside the Order tab's scroll area, the one below the tab bar's bottom."""
    label, lst = list_boxes(found, title)
    area = next(box for box in found["qt_scrollarea_viewport"] if box[1] >= below)
    return area[1] <= label[1] and lst[1] + lst[3] <= area[1] + area[3]


def compose() -> None:
    menu_still("kf", "kind_filter")
    order_still("kind_filter_order", "Filter Order")


def menu_still(shot: str, name: str, size: tuple[int, int] = SIZE) -> None:
    """The window of a shot with the menu it opened."""
    film = Layers(shot, part(record(shot)), size, grow=True)
    film.add(shot)
    for theme in THEMES:
        save(film.frames(theme)[0], name + theme)


def order_still(name: str, title: str) -> None:
    label, lst = list_boxes(record(name), title)
    left, top = min(label[0], lst[0]), label[1]
    crop(load(name), name, (left, top, lst[0] + lst[2] - left, lst[1] + lst[3] - top))
