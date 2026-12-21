"""ViewerPlugin: the window with the three panels side by side that the view page also uses, below the Viewer's title bar,
the FileViewer marked by a ] along the window's right edge; and the Viewer Priority list of the Plugin Manager's Order tab."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App, widgets
from wikitools.shoot.compose import annotate, crop, load, record
from wikitools.shoot.frame import TALL, viewer

SHOTS = ["kind_viewer", "kind_viewer_priority"]
WIDTH = 640  # the window as the section shows it, CSS px
INSET = 3  # how far the ] keeps in from the FileViewer's top and bottom, CSS px
PRIORITY = "Viewer Priority"
TAB_BAR = "qt_tabwidget_tabbar"  # Qt's name for a QTabWidget's bar; the Plugin Manager's holds Collectors and Order
PANEL = "PluginManagerWidget"
TAB_END = 12  # how far in from an end of the tab bar its first and last tabs are clicked, CSS px
INTO_TAB = 100  # how far below the tab bar the wheel turns over the tab, CSS px
WHEEL_TRIES = 12  # notches the Order tab is scrolled at most to bring Viewer Priority whole into sight
ROOM = 6  # CSS px kept round the label and the list in the picture


def capture(app: App) -> None:
    scenes.view_main(app)
    order_tab(app)


def order_tab(app: App) -> None:
    """The Plugin Manager on its Order tab scrolled to Viewer Priority (shots/plugin_order.png), then back on its first tab
    and shut, as it was."""
    if "plugin_order" in app.taken:
        return
    app.at_scale(2.0)
    app.go("setting.plugin_manager")
    time.sleep(3)
    app.idle()
    try:
        app.size_window("Plugin Manager", *scenes.PLUGIN_MANAGER)
        found = plugin_window(app)
        (px, py, *_), (bx, by, bw, bh, _) = found[PANEL][0], found[TAB_BAR][0]
        app.mouse(PANEL, bx - px + bw - TAB_END, by - py + bh // 2)
        time.sleep(1)
        for _ in range(WHEEL_TRIES):
            if in_sight(plugin_window(app), by + bh):
                break
            app.op("wheel", target=PANEL, dy=-1, x=bx - px + INTO_TAB, y=by - py + bh + INTO_TAB)
            time.sleep(0.4)
        else:
            raise RuntimeError(f"the Order tab of the Plugin Manager does not show {PRIORITY!r} whole")
        app.shot("plugin_order", "FloatingWindow", depth=scenes.PLUGIN_DEPTH)
        app.mouse(PANEL, bx - px + TAB_END, by - py + bh // 2)
        time.sleep(0.5)
    finally:
        app.go("setting.plugin_manager")
        time.sleep(1)


def plugin_window(app: App) -> dict:
    return widgets(next(n for n in app.tree(depth=scenes.PLUGIN_DEPTH) if n["class"] == "FloatingWindow" and n["text"] == "Plugin Manager"))


def priority_boxes(found: dict) -> tuple[list, list]:
    """The Viewer Priority label and the list below it (CSS px from the window)."""
    label = next((box for box in found.get("section_header", []) if box[4] == PRIORITY), None)
    if label is None:
        raise RuntimeError(f"the Plugin Manager's Order tab has no {PRIORITY!r}")
    return label, min((box for box in found["_ReorderList"] if box[1] > label[1]), key=lambda box: box[1])


def in_sight(found: dict, below: int) -> bool:
    """Whether the label and its list stand whole inside the Order tab's scroll area, the one below the tab bar's bottom."""
    label, lst = priority_boxes(found)
    area = next(box for box in found["qt_scrollarea_viewport"] if box[1] >= below)
    return area[1] <= label[1] and lst[1] + lst[3] <= area[1] + area[3]


def compose() -> None:
    whole()
    priority()


def whole() -> None:
    data = record("view_main")
    im = viewer("view_main", WIDTH)
    k = WIDTH / data["MainWindow"][0][2]  # the shot's CSS px to the picture's
    _, y, _, h = (v * k for v in data["ContentViewerWidget"][0][:4])
    y += round(TALL["viewer"] * k)

    def draw(note, box, brace):
        brace(None, "right", im.width / 2, y + INSET, y + h - INSET)

    annotate(im, "kind_viewer", 500, draw)


def priority() -> None:
    """The Viewer Priority label and the list below it, cut out of the Order tab."""
    label, lst = priority_boxes(record("plugin_order"))
    left, top = min(label[0], lst[0]) - ROOM, label[1] - ROOM
    right, bottom = lst[0] + lst[2] + ROOM, lst[1] + lst[3] + ROOM
    crop(load("plugin_order"), "kind_viewer_priority", left, top, right - left, bottom - top)
