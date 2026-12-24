"""Collecting the details of files: the MetaViewer with a tag and a metadata added, the Metadata Filter, the Collectors tab
of the Plugin Manager, the window that adds a tag."""

import time

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, annotate, around, load, record, scene
from wikitools.shoot.photos import photo

SHOTS = ["meta_view", "meta_kinds", "meta_collectors", "meta_filter", "meta_add", "meta_edit", "meta_delete"]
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
FILTER_SIZE = (1300, 760)
EDIT_DIALOG = "SearchKvDetailDialog"  # the window a double-click on a row opens
DELETE_DIALOG = ("ConfirmDialog", "Delete metadata")
TITLE_LEFT, TITLE_WIDTH, TITLE_HEIGHT = 4, 84, 18  # CSS px: the fold arrow, the mark and the name at the top of a section
MARK_WIDTH = 28  # CSS px from the left of a title row: the fold arrow and the mark (an arrow from the left can't pass the fold arrow)
COLOR_ROW = 54  # CSS px: the color section, its title and its row of colors
BLOCK_WIDTH = 46  # CSS px: the Block column of the Metadata Filter
FILTER_GAP = 56  # CSS px between the strip and the Metadata Filter: the number of its tabs stands there
STRIP, STRIP_GAP = 32, 16  # CSS px: the top row of the MetaViewer above the window its + opens, and the gap between them


def capture(app: App) -> None:
    scenes.plugin_manager(app)
    tagged(app)
    metadata_filter(app)


def middle(box: list) -> tuple[int, int]:
    return box[0] + box[2] // 2, box[1] + box[3] // 2


def top_tools(g: dict) -> list[list]:
    """The tool buttons of the MetaViewer's top row, right to left: the +, reload, the gear."""
    x, y, w, _ = g["MetaViewerWidget"][0][:4]
    return sorted((b for b in g.get("QToolButton", []) if x <= b[0] < x + w and y <= b[1] < y + 40), key=lambda b: -b[0])


def header_add(g: dict) -> list:
    """The + at the top right of the MetaViewer."""
    return top_tools(g)[0]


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
        edited(app, added[0])
        added.pop(0)
    finally:
        source = cards(app)[1]
        if source[3] < FOLDED:
            toggle(app, source)
        remove(app, added)
    app.clear_query()


def edit_window(app: App, key: str) -> None:
    """Double-clicks the first row and checks that it opened the window that edits `key`."""
    app.mouse("MainWindow", *first_row(app), kind="double")
    state = scenes.wait_menu(app)
    if not state or state["title"] != f"Edit metadata - {key}":
        app.close_menus()
        raise RuntimeError(f"the topmost row is not {key!r} ({state and state['title']!r} opened); it stays on {photo(PHOTO).name}")


def edited(app: App, key: str) -> None:
    """The window that edits `key` (shots/meta_edit.png) and the question its Delete asks (shots/meta_delete.png); the key is
    deleted from this file only."""
    edit_window(app, key)
    app.size_window(f"Edit metadata - {key}", *ADD_SIZE)
    app.shot("meta_edit", EDIT_DIALOG)
    app.op("modal_click", text="Delete")
    modal(app, DELETE_DIALOG[1])
    app.shot("meta_delete", DELETE_DIALOG[0])
    app.op("modal_click", text="Only from this file")
    time.sleep(2)
    app.idle()


def remove(app: App, keys: list[str]) -> None:
    """Deletes the keys from the photo through their rows, topmost first; stops at a row of another key."""
    for key in keys:
        edit_window(app, key)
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
    kinds_picture()
    collectors_picture()
    filter_picture()
    add_picture()
    edit_picture()
    delete_picture()


def ring_of(b, ox: float = 0, oy: float = 0, pad: float = 2) -> tuple:
    return (b[0] - ox - pad, b[1] - oy - pad, b[2] + 2 * pad, b[3] + 2 * pad)


def titles(data: dict) -> list[tuple]:
    """The title rows of the MetaViewer's sections, top to bottom: file, source, tag, meta, then the plugins'."""
    return [(b[0] + TITLE_LEFT, b[1], TITLE_WIDTH, TITLE_HEIGHT) for b in sorted(data[CARD], key=lambda b: b[1])]


def view_picture() -> None:
    """The MetaViewer alone: the name of a section (1, source, folded) and the search field of tag (2)."""
    data = record("meta_view")
    im, (ox, oy) = around(load("meta_view"), data["MetaViewerWidget"][0][:4])
    search = min(data[LISTS], key=lambda b: b[1])  # the search field heads the topmost section that has one
    search = next(b for b in data["QLineEdit"] if b[:2] == search[:2])

    def draw(note, box):
        one, two = ring_of(titles(data)[1], ox, oy, 0), ring_of(search, ox, oy)
        for n, r in ((1, one), (2, two)):
            box(*r)
            note(n, -40, r[1] + r[3] / 2 - 15.5, r)

    annotate(im, "meta_view", 610, draw)


def kinds_picture() -> None:
    """The sections tag, meta and color of the MetaViewer: the green mark of tag (1), the blue of meta (2); color shows the
    green of a plugin's section."""
    data = record("meta_view")
    rows = titles(data)
    tag, meta, color = rows[2], rows[3], rows[4]
    x, _, w, _ = data["MetaViewerWidget"][0][:4]
    im, (ox, oy) = around(load("meta_view"), (x, tag[1] - 4, w, color[1] + COLOR_ROW - tag[1] + 4))

    def draw(note, box):
        for n, row in ((1, tag), (2, meta)):
            r = (row[0] - ox, row[1] - oy - 1, MARK_WIDTH, TITLE_HEIGHT)  # the fold arrow and the mark, not the name
            box(*r)
            note(n, -40, r[1] + r[3] / 2 - 15.5, r)

    annotate(im, "meta_kinds", 620, draw)


def strip_above(window, gap: int) -> tuple:
    """The top row of the MetaViewer (its gear, reload and +) laid above a window, flush with the window's right edge: the
    strip, where the strip and the window start on the mat, the mat's size, and the strip's CSS px in the main window."""
    view = record("meta_view")
    x, y, w, _ = view["MetaViewerWidget"][0][:4]
    strip, origin = around(load("meta_view"), (x, y, w, STRIP))
    sw, sh, ww, wh = strip.width // 2, strip.height // 2, window.width // 2, window.height // 2
    strip_at = (G + ww - sw, G)
    window_at = (G, G + sh + gap)
    return strip, strip_at, window_at, (G + ww + G, window_at[1] + wh + G), origin


def tool(n: int) -> list:
    """The n-th tool button of the MetaViewer's top row in the shot meta_view, from the right: 0 is the +, 2 the gear."""
    return top_tools(record("meta_view"))[n]


def filter_picture() -> None:
    """The gear of the MetaViewer above the Metadata Filter it opens: the gear (1), the plugins' tabs (2), Filter Mode (3),
    Block (4), Save (5)."""
    data, window = record("meta_filter"), load("meta_filter")
    strip, strip_at, (wx, wy), size, (sx, sy) = strip_above(window, FILTER_GAP)
    combo = data["QComboBox"][0]
    label = next(b for b in data["QLabel"] if b[4] == "Filter Mode:")
    save = next(b for b in data["QPushButton"] if b[4] == "Save")
    head, tabs = data["QHeaderView"][0], data["qt_tabwidget_tabbar"][0]
    bottom = wy + window.height // 2

    def draw(p):
        gear = ring_of(tool(2), sx - strip_at[0], sy - strip_at[1])
        pen.loop(p, *gear, 630)
        pen.note(p, 1, gear[0] - 22, gear[1] - 40, gear, 631)
        two = (wx + tabs[0] - 2, wy + tabs[1] - 2, tabs[2] + 4, tabs[3] + 2)  # the tabs and Filter Mode stand 1 px apart:
        three = (wx + label[0] - 2, wy + combo[1], combo[0] + combo[2] - label[0] + 4, combo[3] + 2)  # their rings keep apart
        four = ring_of((head[0], head[1], BLOCK_WIDTH, head[3]), -wx, -wy)
        five = ring_of(save, -wx, -wy, 3)
        for k, r in enumerate((two, three, four, five)):
            pen.loop(p, *r, 640 + k * 10)
        pen.note(p, 2, two[0] + 10, two[1] - 40, two, 645)
        pen.note(p, 3, G - 40, three[1] + three[3] / 2 - 15.5, three, 655)
        pen.note(p, 4, G - 40, four[1] + four[3] / 2 - 15.5, four, 665)
        pen.note(p, 5, five[0] - 24, bottom + 18, five, 675)

    scene("meta_filter", *size, [(strip, *strip_at), (window, wx, wy)], draw, 630)


def add_picture() -> None:
    """The top of the MetaViewer above the window its + opens: the + (1), Type (2), Key (3), Value (4), Save (5)."""
    data, dialog = record("meta_add"), load("meta_add")
    strip, strip_at, dialog_at, size, (sx, sy) = strip_above(dialog, STRIP_GAP)
    dw, dh = dialog.width // 2, dialog.height // 2
    fields = [data["QComboBox"][0], data["QLineEdit"][0], data["QPlainTextEdit"][0]]
    save = next(b for b in data["QPushButton"] if b[4] == "Save")
    lift = (-9, -3, -15.5)  # the numbers of Type and Key stand close: Type's goes up, so they keep apart

    def draw(p):
        one = ring_of(tool(0), sx - strip_at[0], sy - strip_at[1])
        pen.loop(p, *one, 640)
        pen.note(p, 1, size[0] - G + 24, one[1] + one[3] / 2 - 15.5, one, 641)
        right = dialog_at[0] + dw + 24
        for n, (b, up) in enumerate(zip(fields, lift), start=2):
            r = ring_of(b, -dialog_at[0], -dialog_at[1], 1)
            pen.loop(p, *r, 640 + n * 10)
            pen.note(p, n, right, r[1] + r[3] / 2 - 15.5 + up, r, 641 + n * 10)
        five = ring_of(save, -dialog_at[0], -dialog_at[1], 3)
        pen.loop(p, *five, 700)
        pen.note(p, 5, five[0] - 24, dialog_at[1] + dh + 18, five, 701)

    scene("meta_add", *size, [(strip, *strip_at), (dialog, *dialog_at)], draw, 640)


def edit_picture() -> None:
    """The window a double-click on a row opens: Value (1), Lock (2), Save (3); its Delete is not ringed."""
    data = record("meta_edit")
    im = load("meta_edit")
    w, h = im.width / 2, im.height / 2
    value = data["QPlainTextEdit"][0]
    lock = data["QCheckBox"][0]
    save = next(b for b in data["QPushButton"] if b[4] == "Save")

    def draw(note, box):
        one, two, three = ring_of(value), ring_of(lock), ring_of(save, pad=3)
        for r in (one, two, three):
            box(*r)
        note(1, w + 24, one[1] + one[3] / 2 - 15.5, one)
        note(2, two[0] - 24, h + 18, two)
        note(3, three[0] - 24, h + 18, three)

    annotate(im, "meta_edit", 710, draw)


def delete_picture() -> None:
    """The window a double-click on a row opens, its Delete not ringed, above the question that Delete asks."""
    edit, ask = load("meta_edit"), load("meta_delete")
    ew, eh, aw, ah = edit.width // 2, edit.height // 2, ask.width // 2, ask.height // 2
    ask_at = (G + ew - aw, G + eh + STRIP_GAP)
    scene("meta_delete", ew + 2 * G, ask_at[1] + ah + G, [(edit, G, G), (ask, *ask_at)])


def collectors_picture() -> None:
    """The Collectors tab of the Plugin Manager and the buttons below it: Per-Database Assignment (1) and Save (2); Default for
    New Databases above them is left unmarked."""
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
        brace(1, "right", w, per_db[1] - oy, collectors[1] - oy + collectors[3] - 3)
        x, y, bw, bh, _ = save
        ring = (x - ox - 3, y - oy - 3, bw + 6, bh + 6)
        box(*ring)
        note(2, ring[0] - 24, h + 18, ring)

    annotate(im, "meta_collectors", 90, draw)
