"""Changing the controls: a mouse action given a command in the Mouse Bindings; a key added in the Key Bindings and
pressed; a key given a command with options (the square button, Apply); a key given another command in one panel
(Override); a key's command deleted. The binding windows are dialogs of the Viewer, moved over the middle of its window, and the films lay them where
they stood. Every change is cancelled, so the profile keeps its bindings; the films show OK clicked, which shuts them alike."""

import time
from collections.abc import Callable

from wikitools.shoot import scenes
from wikitools.shoot.app import ORDER, App, split, widgets
from PIL import Image, ImageDraw

from wikitools.shoot.compose import G, KEY_INK, THEMES, Layers, Script, font, key_cap, mouse_film, record

SHOTS = ["bind_mouse", "bind_key", "bind_search", "bind_filter", "bind_option", "bind_override", "bind_delete"]
H, V = scenes.H, scenes.V
FILM = (678, 560)  # CSS px of the window in the films: the binding windows (600 and 640 x 480) fit in it below DIALOG_TOP
TREE = split(H, (193, 273, 190), split(V, (54, 476), "Toolbar", "Folder Tree"), split(V, (24, 506), "Search", "GridViewer"), split(V, (270, 270), "FileViewer", "MetaViewer"))
DIALOG_TOP = 40  # CSS px from the window's top to a binding window
KEYS, MOUSE, KEY_INPUT, OPTIONS = "KeyBindingEditor", "MouseBindingEditor", "_TwoKeyCaptureDialog", "CommandOptionsDialog"
KEYS_TITLE, MOUSE_TITLE = "Key Bindings", "Mouse Bindings"
DEPTH = 20  # the buttons of the binding windows sit deep in their scroll areas
PHOTOS = {"mouse": 22, "key": 67, "search": 40, "filter": 63, "option": 17, "override": 1, "delete": 31}  # the photo in the FileViewer of each film: its folder in the GridViewer
KEY = "R"  # the key the film adds, given KEY_ITEM
KEY_PATH, KEY_ITEM = ("Query",), "Cycle Sort By"
ACTION, MODIFIER = "WHEEL DOWN", "Shift +"  # the mouse action the film gives MOUSE_ITEM, with Shift held
MOUSE_PATH, MOUSE_ITEM = ("Widgets", "FileViewer"), "Next File"
SEARCH_PATH, SEARCH_ITEM = ("Widgets", "FileViewer"), "Next File"  # the command Search Command looks for: bound to Down alone
UNSET = "None (Unset)"  # the top item of a command menu: it ends the search
FILTER_MOD, FILTER_KEY, ALL = "Control", "C", "(All)"  # the keys the film picks in the Modifier Key and Main Key lists, and the item that picks every key
OPTION_KEY, OPTION_CAPS, OPTION_BOX = "Ctrl+Down", ("Ctrl", "↓"), "Control+Down"  # the key the film gives OPTION_ITEM with options (unbound at first; Down alone runs it with step 1), its keys below the film, its box
OPTION_PATH, OPTION_ITEM, OPTION_STEP = ("Widgets", "FileViewer"), "Next File", 10  # its option step: the file OPTION_STEP files on
OVERRIDDEN, SCOPE = "Space", "VideoView"  # the key the film gives another command in one panel, and the panel's name
SCOPE_PATH, SCOPE_ITEM = ("Widgets", "Video"), "Play/Pause"
DELETED = "1"  # the key whose command the film deletes: bound alone (X is bound only with Ctrl)
SCROLL_NOTCHES, SCROLL_TRIES, SCROLL_ROOM = 2, 12, 60  # wheel notches between the shots of the Mouse Bindings scrolled down until MODIFIER stands this many CSS px below the list's top (or the list ends): the command menu it opens has room below
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu or window just opened, a step's result, the result
SCROLLED, KEY_LIT = 0.25, 0.3  # s: each shot of the scroll, a key held


def capture(app: App) -> None:
    mouse_steps(app)
    key_steps(app)
    search_steps(app)
    filter_steps(app)
    option_steps(app)
    override_steps(app)
    delete_steps(app)


def window(app: App, film: str) -> None:
    scenes.film_window(app, TREE, PHOTOS[film], FILM)


def tree_of(app: App, cls: str) -> dict:
    return widgets(next(n for n in app.tree(depth=DEPTH) if n["class"] == cls))


def box_of(data: dict, kind: str, text: str) -> list:
    """The first widget `kind` whose text starts with `text`, in widgets() or a shot's record."""
    found = [b for b in data.get(kind, []) if b[4].startswith(text)]
    if not found:
        raise RuntimeError(f"no {kind} {text!r} in {[b[4] for b in data.get(kind, [])]}")
    return found[0]


def click(app: App, cls: str, kind: str, text: str, wait: float = 1.2) -> None:
    """A click on the widget `kind` showing `text` in the open window `cls`."""
    app.mouse(cls, *scenes.middle(box_of(tree_of(app, cls), kind, text)))
    time.sleep(wait)


def opened(app: App, title: str, cls: str) -> None:
    """The binding window `title` that just opened, moved over the middle of the Viewer window."""
    for _ in range(10):
        if app.titled(title):
            break
        time.sleep(0.5)
    else:
        raise RuntimeError(f"{title} did not open")
    width = next(n for n in app.tree(depth=1) if n["class"] == cls)["geometry"][2]
    scenes.place(app, title, (FILM[0] - width) / 2, DIALOG_TOP)


def shut_menus(app: App) -> None:
    """Every menu open shut by Escape, and only menus: App.close_menus presses Escape while any modal is open, and would shut
    the binding window under them."""
    for _ in range(6):
        if (app.op("modal_state") or {}).get("class") != scenes.MENU:
            return
        app.key("Escape")
        time.sleep(0.5)
    raise RuntimeError("a menu stays open")


def cancel(app: App, cls: str) -> None:
    """The binding window `cls` shut by Cancel: nothing it changed is saved."""
    click(app, cls, "QPushButton", "Cancel", 1.5)
    if (app.op("modal_state") or {}).get("class") == cls:
        raise RuntimeError(f"{cls} did not shut")


def shut_all(app: App) -> None:
    """Any menu and binding window left open, cancelled (a shoot that stopped half way)."""
    shut_menus(app)
    for _ in range(3):
        top = (app.op("modal_state") or {}).get("class")
        if top == OPTIONS:
            cancel(app, OPTIONS)
            continue
        if top not in (KEY_INPUT, KEYS, MOUSE):
            return
        cancel(app, top)


def setting_menu(app: App, prefix: str, item: str, command: str, title: str, cls: str) -> None:
    """The window (shots/<prefix>_0.png), the menu of the menu button (1), Setting opened in it (2), and the binding window
    its `item` opens (`command`), moved over the window."""
    scenes.state(app, f"{prefix}_0")
    root = scenes.open_popup(app, f"{prefix}_root", scenes.MENU, scenes.MENU_BUTTON)
    scenes.state(app, f"{prefix}_1", root)
    setting = scenes.submenu(app, f"{prefix}_set", "Setting")
    scenes.state(app, f"{prefix}_2", root, setting)
    scenes.menu_item(setting[0][0], item)  # stops when Setting has no such item
    shut_menus(app)
    app.go(command)  # a click on the item in the submenu did not open the window (cause unknown); the film shows the click
    opened(app, title, cls)


def open_commands(app: App, prefix: str, shots: int, cls: str, opener: Callable[[], None], path: tuple[str, ...]) -> tuple[int, list, list]:
    """After shot `shots` of a binding window `cls`: `opener` opens the command menu and each menu of `path` is opened; a shot
    after each (shots/<prefix>_<k>.png). Returns the number of the last shot, the window's layer and the menus."""
    dialog = scenes.dialog(app, f"{prefix}_d{shots}", cls)
    before = app.open_windows()
    opener()
    menus = scenes.popups(app, f"{prefix}_c", scenes.MENU, before)
    if len(menus) != 1:
        raise RuntimeError(f"{prefix}: {len(menus)} command menus opened instead of 1")
    shots += 1
    scenes.state(app, f"{prefix}_{shots}", dialog, menus)
    for k, text in enumerate(path):
        menus = [*menus, *scenes.submenu(app, f"{prefix}_c{k}", text)]
        shots += 1
        scenes.state(app, f"{prefix}_{shots}", dialog, menus)
    return shots, dialog, menus


def commands(app: App, prefix: str, shots: int, cls: str, opener: Callable[[], None], path: tuple[str, ...], item: str) -> int:
    """open_commands, then `item` clicked: a shot of the binding window after (shots/<prefix>_<k>.png). Returns its number."""
    shots, _, menus = open_commands(app, prefix, shots, cls, opener, path)
    app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(menus[-1][0], item)))  # the mouse op reaches the menu on top
    time.sleep(1.5)
    shut_menus(app)
    shots += 1
    scenes.state(app, f"{prefix}_{shots}", scenes.dialog(app, f"{prefix}_d{shots}", cls))
    return shots


def scroll_to(app: App, prefix: str, shots: int, modifier: str) -> int:
    """After shot `shots` of the Mouse Bindings, its list of buttons scrolled down until `modifier` shows, a shot after each
    scroll (shots/<prefix>_<k>.png); returns the number of the last shot."""
    scroll = box_of(tree_of(app, MOUSE), "QScrollArea", "")
    for _ in range(SCROLL_TRIES):
        button = box_of(tree_of(app, MOUSE), "QPushButton", modifier)
        if button[1] <= scroll[1] + SCROLL_ROOM:
            break
        app.op("wheel", target=MOUSE, dy=-SCROLL_NOTCHES, x=round(scroll[0] + scroll[2] / 2), y=round(scroll[1] + scroll[3] / 2))
        time.sleep(0.8)
        if box_of(tree_of(app, MOUSE), "QPushButton", modifier)[1] == button[1]:  # the end of the list
            break
        shots += 1
        scenes.state(app, f"{prefix}_{shots}", scenes.dialog(app, f"{prefix}_d{shots}", MOUSE))
    button = box_of(tree_of(app, MOUSE), "QPushButton", modifier)
    if button[1] + button[3] > scroll[1] + scroll[3]:
        raise RuntimeError(f"{prefix}: {modifier} did not scroll into sight")
    return shots


def mouse_steps(app: App) -> None:
    """The Mouse Bindings opened from the menu (shots/ms_0..3.png), ACTION clicked (4), its list scrolled down until MODIFIER
    shows, MODIFIER clicked, MOUSE_PATH opened in the command menu and MOUSE_ITEM clicked; then Cancel (ms_end)."""
    if "ms_end" in app.taken:
        return
    window(app, "mouse")
    try:
        setting_menu(app, "ms", "Mouse Binding Window", "setting.mousebind", MOUSE_TITLE, MOUSE)
        scenes.state(app, "ms_3", scenes.dialog(app, "ms_d3", MOUSE))
        click(app, MOUSE, "QListWidgetItem", ACTION)
        shots = 4
        scenes.state(app, "ms_4", scenes.dialog(app, "ms_d4", MOUSE))
        shots = scroll_to(app, "ms", shots, MODIFIER)
        last = commands(app, "ms", shots, MOUSE, lambda: click(app, MOUSE, "QPushButton", MODIFIER), MOUSE_PATH, MOUSE_ITEM)
        app.record("ms", {"scrolled": shots, "last": last})
        cancel(app, MOUSE)
        scenes.state(app, "ms_end")
    finally:
        shut_all(app)


def key_steps(app: App) -> None:
    """The Key Bindings opened from the menu (shots/ky_0..3.png), Add New clicked: the Key Input (4), KEY pressed (5), OK
    clicked, KEY_PATH opened in the command menu and KEY_ITEM clicked; Cancel (ky_end), and KEY_ITEM run as KEY runs it
    (ky_key). The files are sorted by ORDER again afterwards."""
    if "ky_key" in app.taken:
        return
    window(app, "key")
    try:
        setting_menu(app, "ky", "Key Binding Window", "setting.keybind", KEYS_TITLE, KEYS)
        scenes.state(app, "ky_3", scenes.dialog(app, "ky_d3", KEYS))
        click(app, KEYS, "QPushButton", "Add New", 1.5)
        if (app.op("modal_state") or {}).get("class") != KEY_INPUT:
            raise RuntimeError("ky: Add New opened no Key Input")
        dialog = scenes.dialog(app, "ky_d4", KEYS)
        scenes.state(app, "ky_4", dialog, scenes.dialog(app, "ky_i4", KEY_INPUT))
        app.key(KEY)
        time.sleep(1)
        scenes.state(app, "ky_5", dialog, scenes.dialog(app, "ky_i5", KEY_INPUT))
        last = commands(app, "ky", 5, KEYS, lambda: click(app, KEY_INPUT, "QPushButton", "OK"), KEY_PATH, KEY_ITEM)
        if not any(b[4] == KEY for b in record(f"ky_d{last}").get("_KeySequenceSection", [])):
            raise RuntimeError(f"ky: {KEY} has no section after {KEY_ITEM} was clicked")
        app.record("ky", {"last": last})
        cancel(app, KEYS)
        scenes.state(app, "ky_end")
        app.go("qry.cycle_sort")
        time.sleep(2.5)
        app.idle()
        scenes.state(app, "ky_key")
    finally:
        shut_all(app)
        app.go(f"qry.sort_{ORDER}")
        app.go("qry.search", force=True)
        time.sleep(2)


def bindings_window(app: App, film: str, prefix: str, command: str = "setting.keybind", title: str = KEYS_TITLE, cls: str = KEYS) -> None:
    """The binding window `cls` opened by its command, moved over the window: shots/<prefix>_0.png."""
    window(app, film)
    app.go(command)
    time.sleep(2)
    opened(app, title, cls)
    scenes.state(app, f"{prefix}_0", scenes.dialog(app, f"{prefix}_d0", cls))


def list_item(data: dict, text: str, main: bool) -> list:
    """The row `text` of the Modifier Key list, or of the Main Key list at its right (both hold (All))."""
    rows = sorted((b for b in data.get("QListWidgetItem", []) if b[4] == text), key=lambda b: b[0])
    if not rows:
        raise RuntimeError(f"no row {text!r} in {sorted({b[4] for b in data.get('QListWidgetItem', [])})}")
    return rows[-1] if main else rows[0]


def sections(shot: str) -> list[str]:
    """The keys of the boxes at the right of a shot of the Key Bindings."""
    return [b[4] for b in record(shot).get("_KeySequenceSection", [])]


def search_steps(app: App) -> None:
    """The Key Bindings (shots/sr_0.png), Search Command clicked: the command menu, SEARCH_PATH opened in it, SEARCH_ITEM
    clicked: its keys alone (sr_<last>); Search Command again, UNSET clicked: every key again (sr_back); then Cancel."""
    if "sr_back" in app.taken:
        return
    try:
        bindings_window(app, "search", "sr")
        every = sections("sr_d0")
        last = commands(app, "sr", 0, KEYS, lambda: click(app, KEYS, "QPushButton", "Search Command"), SEARCH_PATH, SEARCH_ITEM)
        found = sections(f"sr_d{last}")
        if not found or len(found) >= len(every):
            raise RuntimeError(f"sr: Search Command left the boxes {found}")
        dialog = scenes.dialog(app, f"sr_d{last}b", KEYS)
        before = app.open_windows()
        click(app, KEYS, "QPushButton", "Search Command")
        menus = scenes.popups(app, "sr_u", scenes.MENU, before)
        if len(menus) != 1:
            raise RuntimeError(f"sr: {len(menus)} command menus opened instead of 1")
        scenes.state(app, "sr_unset", dialog, menus)
        app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(menus[0][0], UNSET)))
        time.sleep(1.5)
        shut_menus(app)
        scenes.state(app, "sr_back", scenes.dialog(app, "sr_db", KEYS))
        if len(sections("sr_db")) != len(every):
            raise RuntimeError(f"sr: {UNSET} left {len(sections('sr_db'))} boxes of {len(every)}")
        app.record("sr", {"last": last})
        cancel(app, KEYS)
    finally:
        shut_all(app)


def filter_steps(app: App) -> None:
    """The Key Bindings (shots/fl_0.png), FILTER_MOD clicked in the Modifier Key list (1), FILTER_KEY in the Main Key list
    (2), ALL in the Main Key list (3) and in the Modifier Key list (4): every key again; then Cancel."""
    if "fl_4" in app.taken:
        return
    try:
        bindings_window(app, "filter", "fl")
        every = sections("fl_d0")
        for k, (text, main) in enumerate(((FILTER_MOD, False), (FILTER_KEY, True), (ALL, True), (ALL, False)), 1):
            app.mouse(KEYS, *scenes.middle(list_item(tree_of(app, KEYS), text, main)))
            time.sleep(1.2)
            scenes.state(app, f"fl_{k}", scenes.dialog(app, f"fl_d{k}", KEYS))
        if len(sections("fl_d2")) != 1:
            raise RuntimeError(f"fl: {FILTER_MOD} and {FILTER_KEY} left the boxes {sections('fl_d2')}")
        if not 1 < len(sections("fl_d1")) < len(every) or len(sections("fl_d4")) != len(every):
            raise RuntimeError(f"fl: the boxes were {len(sections('fl_d1'))} for {FILTER_MOD} and {len(sections('fl_d4'))} at the end, of {len(every)}")
        cancel(app, KEYS)
    finally:
        shut_all(app)


def square(shot: str, item: str) -> list:
    """The square button at the right of the row `item` of a menu shot (CSS px of the menu)."""
    row = scenes.menu_item(shot, item)
    found = [b for b in record(shot).get("QToolButton", []) if row[1] <= b[1] + b[3] / 2 < row[1] + row[3]]
    if not found:
        raise RuntimeError(f"{shot}: the row {item!r} has no square button")
    return found[-1]


def option_steps(app: App) -> None:
    """The Key Bindings (shots/op_0.png), Add New clicked: the Key Input (1), OPTION_KEY pressed (2), OK clicked, OPTION_PATH
    opened in the command menu (3..), the square button of OPTION_ITEM clicked: its options; OPTION_STEP typed in its step;
    Apply clicked; then Cancel (op_end), and OPTION_ITEM run with OPTION_STEP as OPTION_KEY runs it (op_key)."""
    if "op_key" in app.taken:
        return
    try:
        bindings_window(app, "option", "op")
        click(app, KEYS, "QPushButton", "Add New", 1.5)
        if (app.op("modal_state") or {}).get("class") != KEY_INPUT:
            raise RuntimeError("op: Add New opened no Key Input")
        dialog = scenes.dialog(app, "op_d1", KEYS)
        scenes.state(app, "op_1", dialog, scenes.dialog(app, "op_i1", KEY_INPUT))
        app.key(OPTION_KEY)
        time.sleep(1)
        scenes.state(app, "op_2", dialog, scenes.dialog(app, "op_i2", KEY_INPUT))
        k, dialog, menus = open_commands(app, "op", 2, KEYS, lambda: click(app, KEY_INPUT, "QPushButton", "OK"), OPTION_PATH)
        app.mouse(scenes.MENU, *scenes.middle(square(menus[-1][0], OPTION_ITEM)))
        time.sleep(1.5)
        if (app.op("modal_state") or {}).get("class") != OPTIONS:
            raise RuntimeError(f"op: the square button of {OPTION_ITEM} opened no options")
        scenes.state(app, f"op_{k + 1}", dialog, menus, scenes.dialog(app, f"op_o{k + 1}", OPTIONS))
        app.mouse(OPTIONS, *scenes.middle(record(f"op_o{k + 1}")["QSpinBox"][0]))  # step: the first of its options
        time.sleep(0.5)
        app.key("Ctrl+A")
        for digit in str(OPTION_STEP):
            app.key(digit)
        time.sleep(0.8)
        scenes.state(app, f"op_{k + 2}", dialog, menus, scenes.dialog(app, f"op_o{k + 2}", OPTIONS))
        click(app, OPTIONS, "QPushButton", "Apply", 1.5)
        if (app.op("modal_state") or {}).get("class") == OPTIONS:
            raise RuntimeError("op: Apply did not shut the options")
        shut_menus(app)
        scenes.state(app, f"op_{k + 3}", scenes.dialog(app, f"op_d{k + 3}", KEYS))
        if OPTION_BOX not in sections(f"op_d{k + 3}"):
            raise RuntimeError(f"op: no box {OPTION_BOX} in {sections(f'op_d{k + 3}')}")
        app.record("op", {"last": k + 3})
        cancel(app, KEYS)
        scenes.state(app, "op_end")
        app.go("fv.next_file", step=OPTION_STEP)
        time.sleep(2.5)
        app.idle()
        scenes.state(app, "op_key")
    finally:
        shut_all(app)


def override_steps(app: App) -> None:
    """The Key Bindings (shots/ov_0.png), OVERRIDDEN clicked (1), Override clicked: its menu (2), SCOPE clicked (3), the
    button of SCOPE clicked, SCOPE_PATH opened in the command menu and SCOPE_ITEM clicked; then Cancel (ov_end)."""
    if "ov_end" in app.taken:
        return
    try:
        bindings_window(app, "override", "ov")
        click(app, KEYS, "QListWidgetItem", OVERRIDDEN)
        scenes.state(app, "ov_1", scenes.dialog(app, "ov_d1", KEYS))
        dialog = scenes.dialog(app, "ov_d2", KEYS)
        before = app.open_windows()
        click(app, KEYS, "QToolButton", "Override")
        scopes = scenes.popups(app, "ov_s", scenes.MENU, before)
        scenes.state(app, "ov_2", dialog, scopes)
        app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(scopes[0][0], SCOPE)))
        time.sleep(1.2)
        shut_menus(app)
        scenes.state(app, "ov_3", scenes.dialog(app, "ov_d3", KEYS))
        last = commands(app, "ov", 3, KEYS, lambda: click(app, KEYS, "QPushButton", SCOPE), SCOPE_PATH, SCOPE_ITEM)
        app.record("ov", {"last": last})
        cancel(app, KEYS)
        scenes.state(app, "ov_end")
    finally:
        shut_all(app)


def delete_steps(app: App) -> None:
    """The Key Bindings (shots/dl_0.png), DELETED clicked (1), Delete clicked in its section (2); then Cancel (dl_end)."""
    if "dl_end" in app.taken:
        return
    try:
        bindings_window(app, "delete", "dl")
        click(app, KEYS, "QListWidgetItem", DELETED)
        scenes.state(app, "dl_1", scenes.dialog(app, "dl_d1", KEYS))
        sections = [b[4] for b in record("dl_d1").get("_KeySequenceSection", [])]
        if sections != [DELETED]:
            raise RuntimeError(f"dl: {DELETED} shows the sections {sections}, not its own alone")
        click(app, KEYS, "QToolButton", "Delete")
        scenes.state(app, "dl_2", scenes.dialog(app, "dl_d2", KEYS))
        if any(b[4] == DELETED for b in record("dl_d2").get("QListWidgetItem", [])):
            raise RuntimeError(f"dl: {DELETED} is still listed after Delete")
        cancel(app, KEYS)
        scenes.state(app, "dl_end")
    finally:
        shut_all(app)


def compose() -> None:
    mouse_bindings_film()
    key_film()
    search_film()
    filter_film()
    option_film()
    override_film()
    delete_film()


def whole(first: str) -> tuple[Layers, Script]:
    """A Layers film of the whole window starting at `first`, and its Script with the mouse at rest low on the right."""
    film = Layers(first, (0, 0, *FILM), FILM, grow=True)
    s = Script(film.spot(FILM[0] * 0.62, FILM[1] * 0.8), MOVE, RING)
    return film, s


def menu_steps(film: Layers, s: Script, prefix: str, item: str) -> None:
    """The menu button clicked, Setting pointed at and `item` clicked in it (shots <prefix>_0..2)."""
    steps = [film.add(f"{prefix}_{k}") for k in range(3)]
    s.hold(steps[0], FIRST)
    s.click(steps[0], film.spot(*scenes.MENU_BUTTON))
    s.hold(steps[1], OPENED)
    s.go(steps[1], film.inside(f"{prefix}_1", scenes.menu_item(f"{prefix}_root_0", "Setting")))
    s.hold(steps[2], OPENED)
    s.click(steps[2], film.inside(f"{prefix}_2", scenes.menu_item(f"{prefix}_set_0", item), k=1))


def command_steps(film: Layers, s: Script, prefix: str, first: int, path: tuple[str, ...], item: str) -> int:
    """The command menu opened in shot `first` (its layer 1, over the binding window), each menu of `path` pointed at and
    `item` clicked; returns the frame of the shot after."""
    for k, text in enumerate(path):
        shot = f"{prefix}_{first + k}"
        s.hold(film.add(shot), OPENED)
        s.go(film.frame_of(shot), film.inside(shot, scenes.menu_item(f"{prefix}_c_0" if k == 0 else f"{prefix}_c{k - 1}_0", text), k=k + 1))
    shot = f"{prefix}_{first + len(path)}"
    s.hold(film.add(shot), OPENED)
    last = f"{prefix}_c{len(path) - 1}_0" if path else f"{prefix}_c_0"
    s.click(film.frame_of(shot), film.inside(shot, scenes.menu_item(last, item), k=len(path) + 1))
    return film.add(f"{prefix}_{first + len(path) + 1}")


def in_dialog(film: Layers, shot: str, dialog: str, kind: str, text: str) -> tuple[int, int]:
    """The middle of a widget of the binding window laid in `shot` (its layer 0), the window's shot being `dialog`."""
    return film.inside(shot, box_of(record(dialog), kind, text))


def ok(film: Layers, s: Script, prefix: str, last: int, end: str) -> None:
    """OK clicked in the binding window of shot <prefix>_<last>: it shuts (shot `end`)."""
    shot = f"{prefix}_{last}"
    s.click(film.frame_of(shot), in_dialog(film, shot, f"{prefix}_d{last}", "QPushButton", "OK"))
    s.hold(film.add(end), LAST)


def scrolling(film: Layers, s: Script, prefix: str, first: int, scrolled: int) -> int:
    """The list of buttons of the Mouse Bindings scrolled from shot `first` to shot `scrolled`; returns `scrolled`."""
    s.hold(film.add(f"{prefix}_{first}"), STEP)
    scroll = box_of(record(f"{prefix}_d{first}"), "QScrollArea", "")
    s.go(film.frame_of(f"{prefix}_{first}"), film.inside(f"{prefix}_{first}", scroll))
    for k in range(first + 1, scrolled + 1):
        s.hold(film.add(f"{prefix}_{k}"), SCROLLED)
    s.hold(film.frame_of(f"{prefix}_{scrolled}"), STEP)
    return scrolled


def mouse_bindings_film() -> None:
    """The Mouse Bindings opened from the menu, ACTION clicked, its list scrolled down, MODIFIER clicked and MOUSE_ITEM
    clicked in the command menu, OK clicked."""
    scrolled, last = record("ms")["scrolled"], record("ms")["last"]
    film, s = whole("ms_0")
    menu_steps(film, s, "ms", "Mouse Binding Window")
    s.hold(film.add("ms_3"), STEP)
    s.click(film.frame_of("ms_3"), in_dialog(film, "ms_3", "ms_d3", "QListWidgetItem", ACTION))
    scrolling(film, s, "ms", 4, scrolled)
    s.click(film.frame_of(f"ms_{scrolled}"), in_dialog(film, f"ms_{scrolled}", f"ms_d{scrolled}", "QPushButton", MODIFIER))
    after = command_steps(film, s, "ms", scrolled + 1, MOUSE_PATH, MOUSE_ITEM)
    s.hold(after, STEP)
    ok(film, s, "ms", last, "ms_end")
    write("bind_mouse", film, s)


def combo_cap(keys: tuple[str, ...], lit: bool, on: tuple, idle: str, letter: str) -> Image.Image:
    """The keys pressed together, joined by "+" (2x px), to lay below a film."""
    caps = [key_cap(k, lit, on, idle, letter) for k in keys]
    gap = 32
    layer = Image.new("RGBA", (sum(c.width for c in caps) + gap * (len(caps) - 1), caps[0].height))
    x = 0
    for k, cap in enumerate(caps):
        if k:
            ImageDraw.Draw(layer).text((x - gap / 2, layer.height / 2), "+", font=font("segoeui.ttf", 26), fill=idle, anchor="mm")
        layer.paste(cap, (x, 0), cap)
        x += cap.width + gap
    return layer


def key_caps(key: str | tuple[str, ...]) -> dict:
    """The key, or the keys pressed together, below a film: by theme, then unlit and lit."""
    def cap(lit, ink):
        return key_cap(key, lit, *ink) if isinstance(key, str) else combo_cap(key, lit, *ink)
    return {theme: {lit: cap(lit, KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}


def write(name: str, film: Layers, s: Script, key: str | tuple[str, ...] | None = None) -> None:
    """The film written, with `key` below it lit by the lit moves."""
    if key is None:
        mouse_film(name, film.frames, s.plan, FPS)
        return
    caps = key_caps(key)

    def lit(frame, theme, move, j, m):
        cap = caps[theme][move.lit]
        frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM[1] + 13) * 2), cap)

    mouse_film(name, film.frames, s.plan, FPS, lit)


def press(s: Script, frame: int) -> None:
    """The key below the film held for a while over `frame`, the mouse still."""
    s.hold(frame, KEY_LIT)
    s.plan[-1] = s.plan[-1]._replace(lit=True)


def key_film() -> None:
    """The Key Bindings opened from the menu, Add New clicked, KEY pressed, OK clicked, KEY_ITEM clicked in the command menu,
    OK clicked; then KEY pressed over the GridViewer: the files are sorted again."""
    last = record("ky")["last"]
    film, s = whole("ky_0")
    menu_steps(film, s, "ky", "Key Binding Window")
    s.hold(film.add("ky_3"), STEP)
    s.click(film.frame_of("ky_3"), in_dialog(film, "ky_3", "ky_d3", "QPushButton", "Add New"))
    s.hold(film.add("ky_4"), OPENED)
    press(s, film.frame_of("ky_4"))
    s.hold(film.add("ky_5"), STEP)
    s.click(film.frame_of("ky_5"), film.inside("ky_5", box_of(record("ky_i5"), "QPushButton", "OK"), k=1))
    after = command_steps(film, s, "ky", 6, KEY_PATH, KEY_ITEM)
    s.hold(after, STEP)
    ok(film, s, "ky", last, "ky_end")
    grid = record("ky_end")["GridView"][0]
    s.go(film.frame_of("ky_end"), film.spot(grid[0] + grid[2] * 0.5, grid[1] + grid[3] * 0.4))
    press(s, film.frame_of("ky_end"))
    s.hold(film.add("ky_key"), LAST)
    write("bind_key", film, s, KEY)


def search_film() -> None:
    """The Key Bindings: Search Command clicked, SEARCH_ITEM clicked in the command menu: its keys alone; Search Command
    again, UNSET clicked: every key again."""
    last = record("sr")["last"]
    film, s = whole("sr_0")
    s.hold(film.add("sr_0"), FIRST)
    s.click(film.frame_of("sr_0"), in_dialog(film, "sr_0", "sr_d0", "QPushButton", "Search Command"))
    after = command_steps(film, s, "sr", 1, SEARCH_PATH, SEARCH_ITEM)
    s.hold(after, LAST)
    s.click(after, in_dialog(film, f"sr_{last}", f"sr_d{last}", "QPushButton", "Search Command"))
    s.hold(film.add("sr_unset"), OPENED)
    s.click(film.frame_of("sr_unset"), film.inside("sr_unset", scenes.menu_item("sr_u_0", UNSET), k=1))
    s.hold(film.add("sr_back"), LAST)
    write("bind_search", film, s)


def filter_film() -> None:
    """The Key Bindings: FILTER_MOD and FILTER_KEY clicked in the lists, then ALL in both: every key again."""
    film, s = whole("fl_0")
    s.hold(film.add("fl_0"), FIRST)
    for k, (text, main) in enumerate(((FILTER_MOD, False), (FILTER_KEY, True), (ALL, True), (ALL, False))):
        s.click(film.frame_of(f"fl_{k}"), film.inside(f"fl_{k}", list_item(record(f"fl_d{k}"), text, main)))
        s.hold(film.add(f"fl_{k + 1}"), LAST if k in (1, 3) else STEP)
    write("bind_filter", film, s)


def option_film() -> None:
    """The Key Bindings: Add New clicked, OPTION_KEY pressed, OK clicked, OPTION_PATH pointed at in the command menu, the
    square button of OPTION_ITEM clicked, OPTION_STEP typed in its step, Apply clicked, OK clicked; then OPTION_KEY pressed
    over the GridViewer: the FileViewer shows the file OPTION_STEP files on."""
    last = record("op")["last"]
    menu = 2 + len(OPTION_PATH) + 1  # the shot of the last menu of OPTION_PATH
    film, s = whole("op_0")
    s.hold(film.add("op_0"), FIRST)
    s.click(film.frame_of("op_0"), in_dialog(film, "op_0", "op_d0", "QPushButton", "Add New"))
    s.hold(film.add("op_1"), OPENED)
    press(s, film.frame_of("op_1"))
    s.hold(film.add("op_2"), STEP)
    s.click(film.frame_of("op_2"), film.inside("op_2", box_of(record("op_i2"), "QPushButton", "OK"), k=1))
    for k, text in enumerate(OPTION_PATH):
        shot = f"op_{3 + k}"
        s.hold(film.add(shot), OPENED)
        s.go(film.frame_of(shot), film.inside(shot, scenes.menu_item("op_c_0" if k == 0 else f"op_c{k - 1}_0", text), k=k + 1))
    s.hold(film.add(f"op_{menu}"), OPENED)
    s.click(film.frame_of(f"op_{menu}"), film.inside(f"op_{menu}", square(f"op_c{len(OPTION_PATH) - 1}_0", OPTION_ITEM), k=len(OPTION_PATH) + 1))
    layer = len(OPTION_PATH) + 2  # the options, over the window and the menus
    s.hold(film.add(f"op_{menu + 1}"), OPENED)
    s.click(film.frame_of(f"op_{menu + 1}"), film.inside(f"op_{menu + 1}", record(f"op_o{menu + 1}")["QSpinBox"][0], k=layer))
    s.hold(film.add(f"op_{menu + 2}"), STEP)
    s.click(film.frame_of(f"op_{menu + 2}"), film.inside(f"op_{menu + 2}", box_of(record(f"op_o{menu + 2}"), "QPushButton", "Apply"), k=layer))
    s.hold(film.add(f"op_{last}"), STEP)
    ok(film, s, "op", last, "op_end")
    grid = record("op_end")["GridView"][0]
    s.go(film.frame_of("op_end"), film.spot(grid[0] + grid[2] * 0.5, grid[1] + grid[3] * 0.4))
    press(s, film.frame_of("op_end"))
    s.hold(film.add("op_key"), LAST)
    write("bind_option", film, s, OPTION_CAPS)


def override_film() -> None:
    """The Key Bindings: OVERRIDDEN clicked, Override clicked, SCOPE clicked, its button clicked, SCOPE_ITEM clicked in the
    command menu, OK clicked."""
    last = record("ov")["last"]
    film, s = whole("ov_0")
    s.hold(film.add("ov_0"), FIRST)
    s.click(film.frame_of("ov_0"), in_dialog(film, "ov_0", "ov_d0", "QListWidgetItem", OVERRIDDEN))
    s.hold(film.add("ov_1"), STEP)
    s.click(film.frame_of("ov_1"), in_dialog(film, "ov_1", "ov_d1", "QToolButton", "Override"))
    s.hold(film.add("ov_2"), OPENED)
    s.click(film.frame_of("ov_2"), film.inside("ov_2", scenes.menu_item("ov_s_0", SCOPE), k=1))
    s.hold(film.add("ov_3"), STEP)
    s.click(film.frame_of("ov_3"), in_dialog(film, "ov_3", "ov_d3", "QPushButton", SCOPE))
    after = command_steps(film, s, "ov", 4, SCOPE_PATH, SCOPE_ITEM)
    s.hold(after, STEP)
    ok(film, s, "ov", last, "ov_end")
    write("bind_override", film, s)


def delete_film() -> None:
    """The Key Bindings: DELETED clicked, Delete clicked in its section, OK clicked."""
    film, s = whole("dl_0")
    s.hold(film.add("dl_0"), FIRST)
    s.click(film.frame_of("dl_0"), in_dialog(film, "dl_0", "dl_d0", "QListWidgetItem", DELETED))
    s.hold(film.add("dl_1"), STEP)
    s.click(film.frame_of("dl_1"), in_dialog(film, "dl_1", "dl_d1", "QToolButton", "Delete"))
    s.hold(film.add("dl_2"), STEP)
    ok(film, s, "dl", 2, "dl_end")
    write("bind_delete", film, s)
