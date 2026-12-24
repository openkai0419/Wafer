"""Collecting the details of files: the MetaViewer with a tag and a metadata added, the Metadata Filter, the Collectors tab
of the Plugin Manager, the window that adds a tag."""

import time

from PIL import Image

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, Script, annotate, around, load, mat, mouse_film, popup_over, record, scene
from wikitools.shoot.photos import photo

SHOTS = ["meta_view", "meta_kinds", "meta_collectors", "meta_filter", "meta_add", "meta_edit", "meta_delete"]
FILM = (678, 430)  # CSS px of a film: the MetaViewer at its right, the FileViewer beside it; the text column less its mat
DIALOG_TOP = 60  # CSS px from the film's top to a window the MetaViewer opens, laid in the middle
FPS, FIRST, MOVE, RING, PER_KEY, OPENED, LAST = 30, 1.2, 0.6, 0.18, 0.14, 0.5, 2.0  # s: the first picture, a move of the mouse, a click's ring, a letter, a window just opened, the result
H, V = scenes.H, scenes.V
LAYOUT = split(H, (190, 430, 360), split(V, (54, 566), "Toolbar", "Folder Tree"), split(V, (24, 596), "Search", "GridViewer"), split(V, (60, 560), "FileViewer", "MetaViewer"))
PHOTO = 1015  # orange tulips in 2025 Flowers
ADDED = (("Tag (links to filehash)", "flower", "tulip"), ("Metadata (links to path)", "album", "Spring walk"))  # (Type, Key, Value)
FILM_TAG, CHANGED = ADDED[0], "rose"  # the tag the films add, change to CHANGED and delete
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


def first_row(g: dict) -> tuple[int, int]:
    """Where the first row of the topmost section that has a search field is clicked: a third into it, CSS px."""
    section = min(g[LISTS], key=lambda b: b[1])
    x, y, w, _ = next(b for b in g["QListView"] if section[1] <= b[1] < section[1] + section[3])[:4]
    return x + w // 3, y + 8


def tagged(app: App) -> None:
    """The films of a tag (FILM_TAG) added, its value changed and the tag deleted, each step's MetaViewer and window shot
    (shots/<step>.png, add_steps(), edit_steps(), delete_steps()); between them the metadata of ADDED is put on too, and the
    MetaViewer with both is shot (shots/meta_view.png). The source section stays folded so that they show; then the
    metadata is deleted again and source unfolded, so no other shot shows them."""
    if "meta_view" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photo(PHOTO), wait=2.5)
    app.idle()
    added = []
    toggle(app, cards(app)[1])
    try:
        shoot_add(app)
        added.append(FILM_TAG[1])
        kind, key, value = ADDED[1]
        open_add(app)
        for field, text in (("Type:", kind), ("Key:", key), ("Value:", value)):
            app.op("modal_input", field=field, value=text)
        save(app)
        added.append(key)
        app.shot("meta_view")
        shoot_edit(app)
        shoot_delete(app)
        added.remove(FILM_TAG[1])
    finally:
        source = cards(app)[1]
        if source[3] < FOLDED:
            toggle(app, source)
        remove(app, added)  # tag rows come first, so the film's tag goes before the metadata
    app.clear_query()


def add_steps() -> list[tuple[str, str, str]]:
    """The window that adds a tag as the film shows it, as (shot, Key, Value): empty, the key typed, then the value."""
    _, key, value = FILM_TAG
    return [("add_0", "", ""), *[(f"add_k{n}", key[:n], "") for n in range(1, len(key) + 1)], *[(f"add_v{n}", key, value[:n]) for n in range(1, len(value) + 1)]]


def edit_values() -> list[str]:
    """The value as the film of changing it shows it: the old one cleared letter by letter, the new one typed."""
    old, new = FILM_TAG[2], CHANGED
    return [old[:n] for n in range(len(old), -1, -1)] + [new[:n] for n in range(1, len(new) + 1)]


def open_add(app: App) -> None:
    app.mouse("MainWindow", *middle(header_add(app.geo())))
    modal(app, ADD_DIALOG[1])


def save(app: App) -> None:
    app.op("modal_click", text="Save")
    time.sleep(2)
    app.idle()


def shoot_add(app: App) -> None:
    """The MetaViewer before (shots/add_before.png) and after (shots/add_after.png) FILM_TAG is added through its +, and the
    window that adds it at each step of add_steps()."""
    app.shot("add_before")
    open_add(app)
    app.size_window(ADD_DIALOG[1], *ADD_SIZE)
    app.op("modal_input", field="Type:", value=FILM_TAG[0])
    for name, key, value in add_steps():
        if key:
            app.op("modal_input", field="Key:" if not value else "Value:", value=value or key)
        app.shot(name, ADD_DIALOG[0])
    save(app)
    app.shot("add_after")


def shoot_edit(app: App) -> None:
    """The MetaViewer before (shots/edit_before.png) and after (shots/edit_after.png) the value of FILM_TAG changes to CHANGED
    through the window its row opens, and that window at each value of edit_values() (shots/edit_<n>.png)."""
    app.shot("edit_before")
    edit_window(app, FILM_TAG[1])
    app.size_window(f"Edit metadata - {FILM_TAG[1]}", *ADD_SIZE)
    for n, value in enumerate(edit_values()):
        if n:
            app.op("modal_input", field="Value:", value=value)
        app.shot(f"edit_{n}", EDIT_DIALOG)
    save(app)
    app.shot("edit_after")


def shoot_delete(app: App) -> None:
    """The MetaViewer before (shots/delete_before.png) and after (shots/delete_after.png) FILM_TAG is deleted from this file
    through the window its row opens (shots/delete_window.png) and the question its Delete asks (shots/delete_ask.png)."""
    app.shot("delete_before")
    edit_window(app, FILM_TAG[1])
    app.size_window(f"Edit metadata - {FILM_TAG[1]}", *ADD_SIZE)
    app.shot("delete_window", EDIT_DIALOG)
    app.op("modal_click", text="Delete")
    modal(app, DELETE_DIALOG[1])
    app.shot("delete_ask", DELETE_DIALOG[0])
    app.op("modal_click", text="Only from this file")
    time.sleep(2)
    app.idle()
    app.shot("delete_after")


def edit_window(app: App, key: str) -> None:
    """Double-clicks the first row and checks that it opened the window that edits `key`."""
    app.mouse("MainWindow", *first_row(app.geo()), kind="double")
    state = scenes.wait_menu(app)
    if not state or state["title"] != f"Edit metadata - {key}":
        app.close_menus()
        raise RuntimeError(f"the topmost row is not {key!r} ({state and state['title']!r} opened); it stays on {photo(PHOTO).name}")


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
    add_film()
    edit_film()
    delete_film()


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


class Film:
    """The pictures of a MetaViewer film: the window cut to FILM round the MetaViewer, with a window it opened laid in the
    middle, and over that the question it asked. Places are 2x px on the matted frame."""

    def __init__(self, before: str):
        self.data = record(before)
        x, y, w, _ = self.data["MetaViewerWidget"][0][:4]
        self.box = (x + w - FILM[0], y, FILM[0], FILM[1])
        self.pictures: list[tuple[str, tuple[str, ...]]] = []  # (the main window's shot, the windows over it)
        _, (self.ox, self.oy) = around(load(before), self.box, FILM)

    def add(self, shot: str, *windows: str) -> int:
        self.pictures.append((shot, windows))
        return len(self.pictures) - 1

    def dialog_at(self, name: str, over: str | None = None) -> tuple[int, int]:
        """Where a window starts on the mat: the first in the middle, a question in the middle of the window below it."""
        w, h = (v // 2 for v in load(name).size)
        if over is None:
            return round((G + (FILM[0] - w) / 2) * 2), (G + DIALOG_TOP) * 2
        (ux, uy), (uw, uh) = self.dialog_at(over), (v // 2 for v in load(over).size)
        return round(ux + (uw - w)), round(uy + (uh - h))

    def frames(self, theme: str) -> list[Image.Image]:
        out, cut = [], {}
        for shot, windows in self.pictures:
            if shot not in cut:
                cut[shot] = around(load(shot), self.box, FILM)[0]
            frame = mat(cut[shot], theme)
            for k, name in enumerate(windows):
                popup_over(frame, load(name), *self.dialog_at(name, windows[k - 1] if k else None))
            out.append(frame)
        return out

    def spot(self, x: float, y: float) -> tuple[int, int]:
        """The main window's CSS px to 2x px on the mat."""
        return round((G + x - self.ox) * 2), round((G + y - self.oy) * 2)

    def at(self, name: str, b: list, over: str | None = None) -> tuple[int, int]:
        """The middle of a widget `b` of the window `name` (its CSS px), on the mat."""
        x, y = self.dialog_at(name, over)
        return round(x + (b[0] + b[2] / 2) * 2), round(y + (b[1] + b[3] / 2) * 2)

    def row(self) -> tuple[int, int]:
        return self.spot(*first_row(self.data))

    def rest(self) -> tuple[int, int]:
        return self.spot(self.box[0] + FILM[0] * 0.25, self.box[1] + FILM[1] * 0.75)


def button(name: str, text: str) -> list:
    return next(b for b in record(name)["QPushButton"] if b[4] == text)


def add_film() -> None:
    """The + clicked, the key and the value typed into the window it opens, Save clicked; the tag shows in tag."""
    film, steps = Film("add_before"), add_steps()
    s = Script(film.rest(), MOVE, RING)
    before = film.add("add_before")
    s.hold(before, FIRST)
    s.click(before, film.spot(*middle(header_add(film.data))))
    windows = {name: film.add("add_before", name) for name, _, _ in steps}
    first = steps[0][0]
    s.hold(windows[first], OPENED)
    s.click(windows[first], film.at(first, record(first)["QLineEdit"][0]))
    typed = first
    for name, _, value in steps[1:]:
        if len(value) == 1:  # the key is whole: a click in Value
            s.click(windows[typed], film.at(first, record(first)["QPlainTextEdit"][0]))
        s.hold(windows[name], PER_KEY)
        typed = name
    last = steps[-1][0]
    s.click(windows[last], film.at(last, button(last, "Save")))
    after = film.add("add_after")
    s.hold(after, LAST)
    s.go(after, film.rest())
    mouse_film("meta_add", film.frames, s.plan, FPS)


def edit_film() -> None:
    """A double-click on the tag's row, its value cleared and CHANGED typed in the window it opens, Save clicked."""
    film, values = Film("edit_before"), edit_values()
    s = Script(film.rest(), MOVE, RING)
    before = film.add("edit_before")
    s.hold(before, FIRST)
    s.click(before, film.row(), times=2)
    windows = [film.add("edit_before", f"edit_{n}") for n in range(len(values))]
    s.hold(windows[0], OPENED)
    s.click(windows[0], film.at("edit_0", record("edit_0")["QPlainTextEdit"][0]))
    for frame in windows[1:]:
        s.hold(frame, PER_KEY)
    last = f"edit_{len(values) - 1}"
    s.click(windows[-1], film.at(last, button(last, "Save")))
    after = film.add("edit_after")
    s.hold(after, LAST)
    s.go(after, film.rest())
    mouse_film("meta_edit", film.frames, s.plan, FPS)


def delete_film() -> None:
    """A double-click on the tag's row, Delete in the window it opens, Only from this file in the question; the tag is gone."""
    film = Film("delete_before")
    s = Script(film.rest(), MOVE, RING)
    before = film.add("delete_before")
    s.hold(before, FIRST)
    s.click(before, film.row(), times=2)
    window = film.add("delete_before", "delete_window")
    s.hold(window, OPENED)
    s.click(window, film.at("delete_window", button("delete_window", "Delete")))
    ask = film.add("delete_before", "delete_window", "delete_ask")
    s.hold(ask, OPENED)
    s.click(ask, film.at("delete_ask", button("delete_ask", "Only from this file"), "delete_window"))
    after = film.add("delete_after")
    s.hold(after, LAST)
    s.go(after, film.rest())
    mouse_film("meta_delete", film.frames, s.plan, FPS)
