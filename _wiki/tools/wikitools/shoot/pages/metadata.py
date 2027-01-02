"""Collecting the details of files: the MetaViewer with a tag and a metadata added, a collector turned on in the Collectors
tab of the Plugin Manager, a key kept in the Metadata Filter, a tag added, changed and deleted."""

import time

import numpy as np
from PIL import Image

from wikitools.shoot import kept, scenes
from wikitools.shoot.app import DATABASE, App, split
from wikitools.shoot.compose import Dialogs, Script, annotate, around, changed_pixels, list_row, load, mouse_film, record, restarting
from wikitools.shoot.photos import photo

SHOTS = ["meta_view", "meta_kinds", "meta_collectors", "meta_filter", "meta_add", "meta_edit", "meta_delete"]
FILM = (678, 430)  # CSS px of a film: the MetaViewer at its right, the FileViewer beside it; the text column less its mat
DIALOG_TOP = 60  # CSS px from the film's top to a window the MetaViewer opens, laid in the middle
FPS, FIRST, MOVE, RING, PER_KEY, OPENED, STEP, LAST = (
    30,
    1.2,
    0.6,
    0.18,
    0.14,
    0.5,
    0.8,
    2.0,
)  # s: the first picture, a move of the mouse, a click's ring, a letter, a window just opened, a step's result, the result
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
FILTER_SIZE = (1240, 640)  # screen px of the Metadata Filter in the film: laid over the MetaViewer, below its gear
EDIT_DIALOG = "SearchKvDetailDialog"  # the window a double-click on a row opens
DELETE_DIALOG = ("ConfirmDialog", "Delete metadata")
TITLE_LEFT, TITLE_WIDTH, TITLE_HEIGHT = 4, 84, 18  # CSS px: the fold arrow, the mark and the name at the top of a section
MARK_WIDTH = 28  # CSS px from the left of a title row: the fold arrow and the mark (an arrow from the left can't pass the fold arrow)
COLOR_ROW = 54  # CSS px: the color section, its title and its row of colors
FILTER_TAB = 1  # the tab of the Metadata Filter the film chooses: the second plugin
MODES = ("Blacklist (block selected)", "Whitelist (use selected only)")  # the Filter Mode's list, top to bottom
MODE = MODES[1]  # the film chooses the keys to keep, as its section does
ASSIGNMENT = "Per-Database Assignment"
TOP_NOTCHES = 20  # of the wheel, past the first section of the MetaViewer
PLUGIN_TOP = 40  # CSS px from the top of the Collectors tab's film to the windows its Save opens


def capture(app: App) -> None:
    filter_steps(app)  # first: the films of tags leave the MetaViewer scrolled down, its gear out of sight
    collectors(app)
    tagged(app)
    to_top(app)  # the pages after this one show the MetaViewer from its first section


def to_top(app: App) -> None:
    x, y, w, h = app.geo()["MetaViewerWidget"][0][:4]
    app.op("wheel", target="MainWindow", dy=TOP_NOTCHES, x=x + w // 2, y=y + h // 2)
    time.sleep(1)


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
    source = cards(app)[1]
    if source[3] >= FOLDED:
        toggle(app, source)
    try:
        shoot_add(app, added)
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


def shoot_add(app: App, added: list[str]) -> None:
    """The MetaViewer before (shots/add_before.png) and after (shots/add_after.png) FILM_TAG is added through its +, and the
    window that adds it at each step of add_steps(); its key goes on `added` as soon as it is saved."""
    app.shot("add_before")
    open_add(app)
    app.size_window(ADD_DIALOG[1], *ADD_SIZE)
    app.op("modal_input", field="Type:", value=FILM_TAG[0])
    for name, key, value in add_steps():
        if key:
            app.op("modal_input", field="Key:" if not value else "Value:", value=value or key)
        app.shot(name, ADD_DIALOG[0])
    save(app)
    added.append(FILM_TAG[1])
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


def main_view(app: App) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photo(PHOTO), wait=2.5)
    app.idle()


def floating(app: App, name: str) -> None:
    app.shot(name, "FloatingWindow", depth=scenes.PLUGIN_DEPTH)


def click_in(app: App, b: list, window: str = "FloatingWindow") -> None:
    app.mouse(window, *middle(b))
    time.sleep(1.5)
    app.idle()


def tab(data: dict, k: int | str) -> list:
    """A tab of a window's tab bar: the k-th from the left, or the one named k."""
    tabs = sorted(data["QTabBarTab"], key=lambda b: b[0])
    return tabs[k] if isinstance(k, int) else next(b for b in tabs if b[4] == k)


def filter_steps(app: App) -> None:
    """The gear of the MetaViewer clicked (shots/mf_0.png): the Metadata Filter (mf_1), its FILTER_TAB chosen (mf_2), the list
    of its Filter Mode opened (mf_m and mf_list_0, mf_open recording where both stood), MODE chosen (mf_3), every key
    unchecked (mf_4), the first key used (mf_5), the question its Save asks (mf_ask); cancelled and reverted, so nothing is
    saved."""
    if "mf_ask" in app.taken:
        return
    close_filter(app)
    try:
        filtering(app)
    finally:
        close_filter(app)


def close_filter(app: App) -> None:
    """The Metadata Filter shut if it is open: left open, the profile opens it again with Wafer."""
    scenes.shut_window(app, FILTER, "setting.metadata_filter")


def filtering(app: App) -> None:
    main_view(app)
    app.shot("mf_0")
    click_in(app, top_tools(app.geo())[2], "MainWindow")
    app.size_window(FILTER, *FILTER_SIZE)
    floating(app, "mf_1")
    click_in(app, tab(record("mf_1"), FILTER_TAB))
    floating(app, "mf_2")
    before = app.open_windows()
    app.mouse("FloatingWindow", *middle(mode_combo(record("mf_2"))))
    time.sleep(scenes.OPENED)
    listing = scenes.popups(app, "mf_list", scenes.COMBO_LIST, before)
    if len(listing) != 1:
        app.close_menus()
        raise RuntimeError(f"the Filter Mode opened {len(listing)} lists")
    scenes.state(app, "mf_open", scenes.dialog(app, "mf_m", "FloatingWindow"), listing)
    app.key("Escape")
    time.sleep(0.5)
    app.key("Down")  # the list's rows are no widgets; the box keeps the focus and steps to the next mode
    time.sleep(1)
    app.idle()
    floating(app, "mf_3")
    if not changed(load("mf_2"), load("mf_3"), mode_combo(record("mf_3"))):
        raise RuntimeError(f"the Filter Mode did not change to {MODE!r}")
    click_in(app, button("mf_3", "Uncheck All"))  # Whitelist starts with every key used
    floating(app, "mf_4")
    click_in(app, first_key(record("mf_4")))
    floating(app, "mf_5")
    app.mouse("FloatingWindow", *middle(button("mf_5", "Save")))
    if not scenes.wait_menu(app):
        raise RuntimeError("the Save of the Metadata Filter asked nothing")
    app.shot("mf_ask", "FilterSaveConfirmDialog")
    app.op("modal_click", text="Cancel")
    time.sleep(0.5)
    click_in(app, button("mf_5", "Revert"))


def mode_combo(data: dict) -> list:
    """The Filter Mode of a shot of the Metadata Filter: its only combo box (the record holds no text of it)."""
    return data["QComboBox"][0]


def changed(a: Image.Image, b: Image.Image, box: list) -> bool:
    """Whether the part `box` (CSS px) of two shots of one window differs visibly."""
    crop = tuple(round(v * 2) for v in (box[0], box[1], box[0] + box[2], box[1] + box[3]))
    return changed_pixels(np.asarray(a.crop(crop), dtype=np.int16), np.asarray(b.crop(crop), dtype=np.int16)) > 0


def first_key(data: dict) -> list:
    """The first column (Block) of the first key in the Metadata Filter's list: a row with a count in its last column (a group
    of keys has none)."""
    return min((b for b in data["QTreeItem"] if b[4].split("\t")[-1]), key=lambda b: b[1])


def assignment_box(data: dict) -> list:
    """The first check box of Per-Database Assignment: the first collector in the column of the database. Only the boxes
    below the database's name count, as the cards scrolled out of sight above hold check boxes at the same places."""
    header = next(h for h in data["section_header"] if h[4] == ASSIGNMENT)
    column = next(b for b in data["QLabel"] if b[4] == DATABASE and b[1] > header[1])
    return min((b for b in data["QCheckBox"] if column[0] <= b[0] + b[2] / 2 < column[0] + column[2] and b[1] > column[1]), key=lambda b: b[1])


def collectors_tab(app: App, name: str) -> None:
    """The Plugin Manager opened on its Order tab (shots/<name>_s.png, then <name>_0), and its Collectors tab (<name>_1)."""
    app.at_scale(2.0)
    scenes.show_window(app, "Plugin Manager", "setting.plugin_manager")
    app.size_window("Plugin Manager", *scenes.PLUGIN_MANAGER)
    floating(app, f"{name}_s")
    click_in(app, tab(record(f"{name}_s"), "Order"))
    floating(app, f"{name}_0")
    click_in(app, tab(record(f"{name}_0"), "Collectors"))
    floating(app, f"{name}_1")


def collectors(app: App) -> None:
    """The first collector of the database turned off and saved before the shots (the data it collected kept), and Wafer
    restarted; then the Plugin Manager on its Order tab (shots/coll_0.png), the Collectors tab (coll_1), the collector
    checked (coll_2) and Save's call to restart (coll_restart). Not Now, and Wafer restarted: the collector is on as before."""
    if "coll_restart" in app.taken:
        return
    with kept.plugins_restored_on_failure(app):
        collectors_tab(app, "off")
        if scenes.is_checked("off_1", assignment_box(record("off_1"))):
            click_in(app, assignment_box(record("off_1")))
            app.mouse("FloatingWindow", *middle(record("off_1")["save_btn"][0]))
            modal(app, "Confirm Disable")
            app.op("modal_click", text="Confirm")
            modal(app, "Restart Required")
            app.op("modal_click", text="Not Now")
            scenes.restart(app)
        collectors_tab(app, "coll")
        if scenes.is_checked("coll_1", assignment_box(record("coll_1"))):
            raise RuntimeError("the collector is still on")
        click_in(app, assignment_box(record("coll_1")))
        floating(app, "coll_2")
        app.mouse("FloatingWindow", *middle(record("coll_2")["save_btn"][0]))
        modal(app, "Restart Required")
        app.shot("coll_restart", "QMessageBox")
        app.op("modal_click", text="Not Now")
        scenes.restart(app)


def compose() -> None:
    view_picture()
    kinds_picture()
    collectors_film()
    filter_film()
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


class Film(Dialogs):
    """A film of the MetaViewer: the window cut to FILM round the MetaViewer, the windows it opens laid in the middle."""

    def __init__(self, before: str):
        self.data = record(before)
        x, y, w, _ = self.data["MetaViewerWidget"][0][:4]
        super().__init__(before, (x + w - FILM[0], y, FILM[0], FILM[1]), FILM, DIALOG_TOP)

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
    s.click(windows[first], film.point_in(first, record(first)["QLineEdit"][0]))
    typed = first
    for name, _, value in steps[1:]:
        if len(value) == 1:  # the key is whole: a click in Value
            s.click(windows[typed], film.point_in(first, record(first)["QPlainTextEdit"][0]))
        s.hold(windows[name], PER_KEY)
        typed = name
    last = steps[-1][0]
    s.click(windows[last], film.point_in(last, button(last, "Save")))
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
    s.click(windows[0], film.point_in("edit_0", record("edit_0")["QPlainTextEdit"][0]))
    for frame in windows[1:]:
        s.hold(frame, PER_KEY)
    last = f"edit_{len(values) - 1}"
    s.click(windows[-1], film.point_in(last, button(last, "Save")))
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
    s.click(window, film.point_in("delete_window", button("delete_window", "Delete")))
    ask = film.add("delete_before", "delete_window", "delete_ask")
    s.hold(ask, OPENED)
    s.click(ask, film.point_in("delete_ask", button("delete_ask", "Only from this file"), "delete_window"))
    after = film.add("delete_after")
    s.hold(after, LAST)
    s.go(after, film.rest())
    mouse_film("meta_delete", film.frames, s.plan, FPS)


def filter_film() -> None:
    """The gear of the MetaViewer clicked: the Metadata Filter opens; a plugin's tab chosen, MODE chosen in the Filter Mode,
    Uncheck All clicked and the first key used, Save clicked and Save in its question."""
    film = Film("mf_0")
    window, listing = (layer[1] for layer in record("mf_open")["layers"])
    film.offsets["mf_list_0"] = (listing[0] - window[0], listing[1] - window[1])
    s = Script(film.rest(), MOVE, RING)
    before = film.add("mf_0")
    s.hold(before, FIRST)
    s.click(before, film.middle(top_tools(film.data)[2]))
    opened, chosen = film.add("mf_0", "mf_1"), film.add("mf_0", "mf_2")
    s.hold(opened, OPENED)
    s.click(opened, film.point_in("mf_1", tab(record("mf_1"), FILTER_TAB)))
    s.hold(chosen, STEP)
    s.click(chosen, film.point_in("mf_2", mode_combo(record("mf_2"))))
    listed = film.add("mf_0", "mf_m", "mf_list_0")
    s.hold(listed, OPENED)
    s.click(listed, film.point_in("mf_list_0", list_row("mf_list_0", MODES, MODE), "mf_m"))
    mode, none, used = (film.add("mf_0", f"mf_{k}") for k in (3, 4, 5))
    s.hold(mode, STEP)
    s.click(mode, film.point_in("mf_3", button("mf_3", "Uncheck All")))
    s.hold(none, STEP)
    s.click(none, film.point_in("mf_4", first_key(record("mf_4"))))
    s.hold(used, STEP)
    s.click(used, film.point_in("mf_5", button("mf_5", "Save")))
    ask = film.add("mf_0", "mf_5", "mf_ask")
    s.hold(ask, OPENED)
    s.click(ask, film.point_in("mf_ask", button("mf_ask", "Save"), "mf_5"))
    after = film.add("mf_0", "mf_5")
    s.hold(after, LAST)
    s.go(after, film.rest())
    mouse_film("meta_filter", film.frames, s.plan, FPS)


def plugin_tabs(data: dict) -> tuple:
    """The part of the Plugin Manager from the top of its tabs (Collectors, Order) to the bottom of its buttons."""
    defaults = next(box for box in data["QGroupBox"] if box[4] == "Default for New Databases")
    tabs = next(box for box in data["QTabWidget"] if box[1] < defaults[1] < box[1] + box[3])
    bottom = max(b[1] + b[3] for b in (data["save_btn"][0], data["restart_btn"][0]))
    return tabs[0], tabs[1], tabs[2], bottom - tabs[1]


def collectors_film() -> None:
    """The Collectors tab chosen, the first collector of the database, off, checked; Save clicked and Restart in its call:
    the window closes as Wafer restarts."""
    film = Dialogs("coll_0", plugin_tabs(record("coll_1")), top=PLUGIN_TOP)
    rest = film.spot(film.box[0] + film.box[2] * 0.3, film.box[1] + film.box[3] * 0.8)
    s = Script(rest, MOVE, RING)
    order, chosen, checked = (film.add(f"coll_{k}") for k in range(3))
    s.hold(order, FIRST)
    s.click(order, film.middle(tab(record("coll_0"), "Collectors")))
    s.hold(chosen, STEP)
    s.click(chosen, film.middle(assignment_box(record("coll_1"))))
    s.hold(checked, STEP)
    s.click(checked, film.middle(record("coll_2")["save_btn"][0]))
    restart = film.add("coll_2", "coll_restart")
    s.hold(restart, OPENED)
    s.click(restart, film.point_in("coll_restart", button("coll_restart", "Restart")))
    restarting(film, s, "coll_2", FPS)
    mouse_film("meta_collectors", film.frames, s.plan, FPS)
