"""Collecting the details of files: the MetaViewer with a tag and a metadata added, the Metadata Filter, the Collectors tab
of the Plugin Manager, the window that adds a tag."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, annotate, around, load, record, scene
from wikitools.shoot.photos import photo

SHOTS = ["meta_view", "meta_filter", "meta_collectors", "meta_add"]
H, V = scenes.H, scenes.V
LAYOUT = split(H, (190, 430, 360), split(V, (54, 566), "Toolbar", "Folder Tree"), split(V, (24, 596), "Search", "GridViewer"), split(V, (60, 560), "FileViewer", "MetaViewer"))
PHOTO = 1015  # orange tulips in 2025 Flowers
ADDED = (("Tag (links to filehash)", "flower", "tulip"), ("Metadata (links to path)", "album", "Spring walk"))  # (Type, Key, Value)
ADD_DIALOG = ("ScopedSearchKvAddDialog", "Add tag or metadata")  # its class and title
ADD_SIZE = (960, 560)  # screen px of the window that adds a tag: its value box is tall by default
LISTS = "SearchableMetaWidget"  # a section of the MetaViewer that has a search field; tag and meta come first
CARD = "collapsibleCard"  # a section of the MetaViewer
FOLDED = 40  # CSS px: a section lower than this shows its title row only
FILTER = "Metadata Filter"
FILTER_SIZE = (1300, 1100)


def capture(app: App) -> None:
    scenes.plugin_manager(app)
    tagged(app)
    metadata_filter(app)


def middle(box: list) -> tuple[int, int]:
    return box[0] + box[2] // 2, box[1] + box[3] // 2


def header_add(g: dict) -> list:
    """The + at the top right of the MetaViewer: the rightmost tool button of its top row."""
    x, y, w, _ = g["MetaViewerWidget"][0][:4]
    top = [b for b in g.get("QToolButton", []) if x <= b[0] < x + w and y <= b[1] < y + 40]
    return max(top, key=lambda b: b[0])


def modal(app: App, title: str) -> dict:
    state = scenes.wait_menu(app)
    if not state or state["title"] != title:
        app.close_menus()
        raise RuntimeError(f"{title!r} did not open; {state and state['title']!r} did")
    return state


def cards(app: App) -> list[list]:
    """The sections of the MetaViewer, top to bottom: file and source first."""
    return sorted(app.geo()[CARD], key=lambda b: b[1])


def toggle(app: App, card: list) -> None:
    """A click on the title row of a section folds or unfolds it."""
    app.mouse("MainWindow", card[0] + 80, card[1] + 8)
    time.sleep(1)


def first_row(app: App) -> tuple[int, int]:
    """The middle of the first row of the topmost section that has a search field."""
    g = app.geo()
    section = min(g[LISTS], key=lambda b: b[1])
    x, y, w, _ = next(b for b in g["QListView"] if section[1] <= b[1] < section[1] + section[3])[:4]
    return x + w // 3, y + 8


def tagged(app: App) -> None:
    """The MetaViewer of a photo with ADDED put on it through its +, the source section folded so that they show:
    shots/meta_view.png, and the window of the first one filled in: shots/meta_add.png. Both are deleted again through
    their rows and source unfolded, so no other shot shows them."""
    if "meta_view" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photo(PHOTO), wait=2.5)
    app.idle()
    added = []
    try:
        for k, (kind, key, value) in enumerate(ADDED):
            app.mouse("MainWindow", *middle(header_add(app.geo())))
            modal(app, ADD_DIALOG[1])
            app.op("modal_input", field="Type:", value=kind)
            app.op("modal_input", field="Key:", value=key)
            app.op("modal_input", field="Value:", value=value)
            if k == 0:
                app.size_window(ADD_DIALOG[1], *ADD_SIZE)
                app.shot("meta_add", ADD_DIALOG[0])
            app.op("modal_click", text="Save")
            added.append(key)
            time.sleep(2)
            app.idle()
        toggle(app, cards(app)[1])
        time.sleep(1)
        app.shot("meta_view")
    finally:
        source = cards(app)[1]
        if source[3] < FOLDED:
            toggle(app, source)
        remove(app, added)
    app.clear_query()


def remove(app: App, keys: list[str]) -> None:
    """Deletes the keys from the photo through their rows, topmost first; stops at a row of another key."""
    for key in keys:
        app.mouse("MainWindow", *first_row(app), kind="double")
        state = scenes.wait_menu(app)
        if not state or state["title"] != f"Edit metadata - {key}":
            app.close_menus()
            raise RuntimeError(f"the topmost row is not {key!r} ({state and state['title']!r} opened); it stays on {photo(PHOTO).name}")
        app.op("modal_click", text="Delete")
        modal(app, "Delete metadata")
        app.op("modal_click", text="Only from this file")
        time.sleep(2)
        app.idle()


def metadata_filter(app: App) -> None:
    """The Metadata Filter in its own window, as it is: shots/meta_filter.png."""
    if "meta_filter" in app.taken:
        return
    app.at_scale(2.0)
    app.go("setting.metadata_filter")
    time.sleep(3)
    app.idle()
    app.size_window(FILTER, *FILTER_SIZE)
    app.shot("meta_filter", "FloatingWindow")
    app.go("setting.metadata_filter")
    time.sleep(1)


def compose() -> None:
    view_picture()
    filter_picture()
    collectors_picture()
    add_picture()


def view_picture() -> None:
    """The MetaViewer alone, the tag and the metadata below file and source."""
    im, _ = around(load("meta_view"), record("meta_view")["MetaViewerWidget"][0][:4])
    scene("meta_view", im.width // 2 + 2 * G, im.height // 2 + 2 * G, [(im, G, G)])


def filter_picture() -> None:
    im = load("meta_filter")
    scene("meta_filter", im.width // 2 + 2 * G, im.height // 2 + 2 * G, [(im, G, G)])


def add_picture() -> None:
    im = load("meta_add")
    scene("meta_add", im.width // 2 + 2 * G, im.height // 2 + 2 * G, [(im, G, G)])


def collectors_picture() -> None:
    """The Collectors tab of the Plugin Manager and the buttons below it: Default for New Databases (1), Per-Database
    Assignment (2) and Save (3)."""
    data = record("plugin_manager")
    defaults = next(box for box in data["QGroupBox"] if box[4] == "Default for New Databases")
    per_db = next(box for box in data["section_header"] if box[4] == "Per-Database Assignment")
    collectors = next(box for box in data["QGroupBox"] if box[4] == "Collectors")
    tabs = next(box for box in data["QTabWidget"] if box[1] < defaults[1] < box[1] + box[3])
    save = data["save_btn"][0]
    left, top = tabs[0], tabs[1]
    part = (left, top, tabs[2], max(b[1] + b[3] for b in (save, data["restart_btn"][0])) - top)
    im, (ox, oy) = around(load("plugin_manager"), part)
    w, h = im.width / 2, im.height / 2

    def draw(note, box, brace):
        _, y, _, gh, _ = defaults
        brace(1, "right", w, y - oy + 3, y - oy + gh - 3)
        brace(2, "right", w, per_db[1] - oy, collectors[1] - oy + collectors[3] - 3)
        x, y, bw, bh, _ = save
        ring = (x - ox - 3, y - oy - 3, bw + 6, bh + 6)
        box(*ring)
        note(3, ring[0] - 24, h + 18, ring)

    annotate(im, "meta_collectors", 90, draw)
