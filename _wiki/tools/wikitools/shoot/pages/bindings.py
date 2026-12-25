"""Changing the controls: the keys shown at the right of a menu's items; a mouse action given a command in the Mouse
Bindings; a key added in the Key Bindings and pressed; a key given another command in one panel (Override); a key's command
deleted. The binding windows are dialogs of the Viewer, moved over the middle of its window, and the films lay them where
they stood. Every change is cancelled, so the profile keeps its bindings; the films show OK clicked, which shuts them alike."""

import time
from collections.abc import Callable

from wikitools.shoot import scenes
from wikitools.shoot.app import ORDER, App, split, widgets
from wikitools.shoot.compose import G, KEY_INK, THEMES, Layers, Script, annotate, around, key_cap, load, menu, mouse_film, popup_over, record
from wikitools.shoot.photos import photo

SHOTS = ["bind_menu", "bind_mouse", "bind_key", "bind_override", "bind_delete"]
H, V = scenes.H, scenes.V
FILM = (678, 560)  # CSS px of the window in the films: the binding windows (600 and 640 x 480) fit in it below DIALOG_TOP
TREE = split(H, (193, 273, 190), split(V, (54, 476), "Toolbar", "Folder Tree"), split(V, (24, 506), "Search", "GridViewer"), split(V, (270, 270), "FileViewer", "MetaViewer"))
DIALOG_TOP = 40  # CSS px from the window's top to a binding window
KEYS, MOUSE, KEY_INPUT = "KeyBindingEditor", "MouseBindingEditor", "_TwoKeyCaptureDialog"
KEYS_TITLE, MOUSE_TITLE = "Key Bindings", "Mouse Bindings"
DEPTH = 20  # the buttons of the binding windows sit deep in their scroll areas
PHOTOS = {"menu": 17, "mouse": 22, "key": 67, "override": 1, "delete": 31}  # the photo in the FileViewer of each film: its folder in the GridViewer
KEY = "R"  # the key the film adds, given KEY_ITEM
KEY_PATH, KEY_ITEM = ("Query",), "Cycle Sort By"
ACTION, MODIFIER = "WHEEL DOWN", "Shift +"  # the mouse action the film gives MOUSE_ITEM, with Shift held
MOUSE_PATH, MOUSE_ITEM = ("Widgets", "FileViewer"), "Next File"
OVERRIDDEN, SCOPE = "Space", "VideoView"  # the key the film gives another command in one panel, and the panel's name
SCOPE_PATH, SCOPE_ITEM = ("Widgets", "Video"), "Play/Pause"
DELETED = "1"  # the key whose command the film deletes: bound alone (X is bound only with Ctrl)
MENU_PATH = ("Selection", "Mark")  # the menus the picture of keys opens (Widgets › GridViewer is taller than the window)
KEY_COLUMN = 0.55  # a label of the last menu that starts past this share of its width is a key
SCROLL_NOTCHES, SCROLL_TRIES, SCROLL_ROOM = 2, 12, 60  # wheel notches between the shots of the Mouse Bindings scrolled down until MODIFIER stands this many CSS px below the list's top (or the list ends): the command menu it opens has room below
RIGHT_CLICK = (60, 70)  # CSS px into the GridViewer where the picture of keys right-clicks
NOTE_AT = (70, -64)  # CSS px from the middle of the ring's top to the number of the picture of keys
MENU_MARGIN = 24  # CSS px of the window kept round the menus of the picture of keys
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu or window just opened, a step's result, the result
SCROLLED, KEY_LIT = 0.25, 0.3  # s: each shot of the scroll, a key held


def capture(app: App) -> None:
    keys_shown(app)
    mouse_steps(app)
    key_steps(app)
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
        if top not in (KEY_INPUT, KEYS, MOUSE):
            return
        cancel(app, top)


def keys_shown(app: App) -> None:
    """The menus of a right click on the GridViewer, MENU_PATH opened in them: shots/keys_<k>.png, the deepest first, over
    the window (keys_window)."""
    if "keys_window" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, dormant=False)
    app.clear_query()
    app.open(photo(PHOTOS["menu"]), wait=2.5)
    app.idle()
    app.shot("keys_window")
    gx, gy = record("keys_window")["GridView"][0][:2]
    before = app.open_windows()
    clicked = app.mouse("MainWindow", gx + RIGHT_CLICK[0], gy + RIGHT_CLICK[1], button="right")
    if not scenes.wait_menu(app):
        raise RuntimeError("the right click on the GridViewer opened no menu")
    for text in MENU_PATH:
        app.op("modal_click", text=text)
        time.sleep(1.2)
    try:
        rects = app.print_popups("keys", scenes.MENU, before)
    finally:
        shut_menus(app)
    if len(rects) != 1 + len(MENU_PATH):
        raise RuntimeError(f"keys: {len(rects)} menus opened instead of {1 + len(MENU_PATH)}")
    if wrong := scenes.misplaced(rects, scenes.on_screen(app, clicked), app.window_bounds()):
        raise RuntimeError(f"keys: {wrong}")
    app.record("keys", {"popups": rects, "client": app.client_origin()})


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


def commands(app: App, prefix: str, shots: int, cls: str, opener: Callable[[], None], path: tuple[str, ...], item: str) -> int:
    """After shot `shots` of a binding window `cls`: `opener` opens the command menu, each menu of `path` is opened, `item`
    clicked; a shot after each (shots/<prefix>_<k>.png). Returns the number of the last shot."""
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
    app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(menus[-1][0], item)))  # the mouse op reaches the menu on top
    time.sleep(1.5)
    shut_menus(app)
    shots += 1
    scenes.state(app, f"{prefix}_{shots}", scenes.dialog(app, f"{prefix}_d{shots}", cls))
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
        scroll = box_of(tree_of(app, MOUSE), "QScrollArea", "")
        for _ in range(SCROLL_TRIES):
            button = box_of(tree_of(app, MOUSE), "QPushButton", MODIFIER)
            if button[1] <= scroll[1] + SCROLL_ROOM:
                break
            app.op("wheel", target=MOUSE, dy=-SCROLL_NOTCHES, x=round(scroll[0] + scroll[2] / 2), y=round(scroll[1] + scroll[3] / 2))
            time.sleep(0.8)
            if box_of(tree_of(app, MOUSE), "QPushButton", MODIFIER)[1] == button[1]:  # the end of the list
                break
            shots += 1
            scenes.state(app, f"ms_{shots}", scenes.dialog(app, f"ms_d{shots}", MOUSE))
        button = box_of(tree_of(app, MOUSE), "QPushButton", MODIFIER)
        if button[1] + button[3] > scroll[1] + scroll[3]:
            raise RuntimeError(f"ms: {MODIFIER} did not scroll into sight")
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


def keys_window(app: App, film: str, prefix: str) -> None:
    """The Key Bindings opened by its command, moved over the window: shots/<prefix>_0.png."""
    window(app, film)
    app.go("setting.keybind")
    time.sleep(2)
    opened(app, KEYS_TITLE, KEYS)
    scenes.state(app, f"{prefix}_0", scenes.dialog(app, f"{prefix}_d0", KEYS))


def override_steps(app: App) -> None:
    """The Key Bindings (shots/ov_0.png), OVERRIDDEN clicked (1), Override clicked: its menu (2), SCOPE clicked (3), the
    button of SCOPE clicked, SCOPE_PATH opened in the command menu and SCOPE_ITEM clicked; then Cancel (ov_end)."""
    if "ov_end" in app.taken:
        return
    try:
        keys_window(app, "override", "ov")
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
        keys_window(app, "delete", "dl")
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
    keys_picture()
    mouse_bindings_film()
    key_film()
    override_film()
    delete_film()


def keys_picture() -> None:
    """The corner of the GridViewer and the menus of its right click, MENU_PATH opened: the keys at the right of the last
    menu's items ringed."""
    data, shot = record("keys"), record("keys_window")
    s = shot["scale"]
    (cx, cy), rects = data["client"], data["popups"]
    boxes = [((r[0] - cx) / s, (r[1] - cy) / s, (r[2] - r[0]) / s, (r[3] - r[1]) / s) for r in rects]
    left = min(b[0] for b in boxes) - MENU_MARGIN
    top = min(b[1] for b in boxes) - MENU_MARGIN
    right = max(b[0] + b[2] for b in boxes) + MENU_MARGIN
    bottom = max(b[1] + b[3] for b in boxes) + MENU_MARGIN
    picture, (ox, oy) = around(load("keys_window"), (left, top, right - left, bottom - top))
    for k in range(len(rects) - 1, -1, -1):  # the root menu first, the deepest on top
        x, y = boxes[k][:2]
        popup_over(picture, menu(f"keys_{k}"), round((x - ox) * 2) + 4, round((y - oy) * 2) + 4)
    rows = record("keys_0")["commandMenuRow"]
    width = max(b[0] + b[2] for b in rows)
    labels = [b for b in record("keys_0")["QLabel"] if b[0] > width * KEY_COLUMN and b[4]]
    if not labels:
        raise RuntimeError(f"keys: the menu of {MENU_PATH[-1]} shows no keys")
    mx, my = boxes[0][0] - ox, boxes[0][1] - oy
    kx = min(b[0] for b in labels) + mx
    ky = min(b[1] for b in labels) + my
    kw = max(b[0] + b[2] for b in labels) + mx - kx
    kh = max(b[1] + b[3] for b in labels) + my - ky

    def draw(note, box):
        ring = (kx - 6, ky - 3, kw + 12, kh + 6)
        box(*ring)
        note(None, ring[0] + ring[2] / 2 + NOTE_AT[0], ring[1] + NOTE_AT[1], ring, side="top")  # from above: the column of option buttons stands at the right of the keys

    annotate(picture, "bind_menu", 520, draw)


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
        s.go(film.at(shot), film.inside(shot, scenes.menu_item(f"{prefix}_c_0" if k == 0 else f"{prefix}_c{k - 1}_0", text), k=k + 1))
    shot = f"{prefix}_{first + len(path)}"
    s.hold(film.add(shot), OPENED)
    last = f"{prefix}_c{len(path) - 1}_0" if path else f"{prefix}_c_0"
    s.click(film.at(shot), film.inside(shot, scenes.menu_item(last, item), k=len(path) + 1))
    return film.add(f"{prefix}_{first + len(path) + 1}")


def in_dialog(film: Layers, shot: str, dialog: str, kind: str, text: str) -> tuple[int, int]:
    """The middle of a widget of the binding window laid in `shot` (its layer 0), the window's shot being `dialog`."""
    return film.inside(shot, box_of(record(dialog), kind, text))


def ok(film: Layers, s: Script, prefix: str, last: int, end: str) -> None:
    """OK clicked in the binding window of shot <prefix>_<last>: it shuts (shot `end`)."""
    shot = f"{prefix}_{last}"
    s.click(film.at(shot), in_dialog(film, shot, f"{prefix}_d{last}", "QPushButton", "OK"))
    s.hold(film.add(end), LAST)


def mouse_bindings_film() -> None:
    """The Mouse Bindings opened from the menu, ACTION clicked, its list scrolled down, MODIFIER clicked and MOUSE_ITEM
    clicked in the command menu, OK clicked."""
    scrolled, last = record("ms")["scrolled"], record("ms")["last"]
    film, s = whole("ms_0")
    menu_steps(film, s, "ms", "Mouse Binding Window")
    s.hold(film.add("ms_3"), STEP)
    s.click(film.at("ms_3"), in_dialog(film, "ms_3", "ms_d3", "QListWidgetItem", ACTION))
    s.hold(film.add("ms_4"), STEP)
    scroll = box_of(record("ms_d4"), "QScrollArea", "")
    s.go(film.at("ms_4"), film.inside("ms_4", scroll))
    for k in range(5, scrolled + 1):
        s.hold(film.add(f"ms_{k}"), SCROLLED)
    s.hold(film.at(f"ms_{scrolled}"), STEP)
    s.click(film.at(f"ms_{scrolled}"), in_dialog(film, f"ms_{scrolled}", f"ms_d{scrolled}", "QPushButton", MODIFIER))
    after = command_steps(film, s, "ms", scrolled + 1, MOUSE_PATH, MOUSE_ITEM)
    s.hold(after, STEP)
    ok(film, s, "ms", last, "ms_end")
    write("bind_mouse", film, s)


def key_caps(key: str) -> dict:
    return {theme: {lit: key_cap(key, lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}


def write(name: str, film: Layers, s: Script, key: str | None = None) -> None:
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
    s.click(film.at("ky_3"), in_dialog(film, "ky_3", "ky_d3", "QPushButton", "Add New"))
    s.hold(film.add("ky_4"), OPENED)
    press(s, film.at("ky_4"))
    s.hold(film.add("ky_5"), STEP)
    s.click(film.at("ky_5"), film.inside("ky_5", box_of(record("ky_i5"), "QPushButton", "OK"), k=1))
    after = command_steps(film, s, "ky", 6, KEY_PATH, KEY_ITEM)
    s.hold(after, STEP)
    ok(film, s, "ky", last, "ky_end")
    grid = record("ky_end")["GridView"][0]
    s.go(film.at("ky_end"), film.spot(grid[0] + grid[2] * 0.5, grid[1] + grid[3] * 0.4))
    press(s, film.at("ky_end"))
    s.hold(film.add("ky_key"), LAST)
    write("bind_key", film, s, KEY)


def override_film() -> None:
    """The Key Bindings: OVERRIDDEN clicked, Override clicked, SCOPE clicked, its button clicked, SCOPE_ITEM clicked in the
    command menu, OK clicked."""
    last = record("ov")["last"]
    film, s = whole("ov_0")
    s.hold(film.add("ov_0"), FIRST)
    s.click(film.at("ov_0"), in_dialog(film, "ov_0", "ov_d0", "QListWidgetItem", OVERRIDDEN))
    s.hold(film.add("ov_1"), STEP)
    s.click(film.at("ov_1"), in_dialog(film, "ov_1", "ov_d1", "QToolButton", "Override"))
    s.hold(film.add("ov_2"), OPENED)
    s.click(film.at("ov_2"), film.inside("ov_2", scenes.menu_item("ov_s_0", SCOPE), k=1))
    s.hold(film.add("ov_3"), STEP)
    s.click(film.at("ov_3"), in_dialog(film, "ov_3", "ov_d3", "QPushButton", SCOPE))
    after = command_steps(film, s, "ov", 4, SCOPE_PATH, SCOPE_ITEM)
    s.hold(after, STEP)
    ok(film, s, "ov", last, "ov_end")
    write("bind_override", film, s)


def delete_film() -> None:
    """The Key Bindings: DELETED clicked, Delete clicked in its section, OK clicked."""
    film, s = whole("dl_0")
    s.hold(film.add("dl_0"), FIRST)
    s.click(film.at("dl_0"), in_dialog(film, "dl_0", "dl_d0", "QListWidgetItem", DELETED))
    s.hold(film.add("dl_1"), STEP)
    s.click(film.at("dl_1"), in_dialog(film, "dl_1", "dl_d1", "QToolButton", "Delete"))
    s.hold(film.add("dl_2"), STEP)
    ok(film, s, "dl", 2, "dl_end")
    write("bind_delete", film, s)
