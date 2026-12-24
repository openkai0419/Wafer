"""Adding folders: a folder added by the Add Folder button, the bar of a running collection, a folder ignored and a source
folder removed in the Folder Tree, a folder added in the Database Manager, a database added, switched to and deleted below the
Folder Tree. The folder dialog of Windows, which no shot can take, is answered by the debug agent and drawn (frame.folder_picker)."""

import shutil
import time

from wafer.core.common.paths import profile_data_root
from wafer.core.db.setting_db import SettingDB
from wikitools.shoot import photos, scenes
from wikitools.shoot.app import CALL_TIMEOUT, DATABASE, PROFILE, App, split, windows_named
from wikitools.shoot.compose import SHOTS as SHOT_DIR, Dialogs, Layers, Script, annotate, around, list_row, load, mouse_film, popup_over, record
from wikitools.shoot.frame import PICKER_WORDS, folder_picker

SHOTS = ["folder_add", "collecting", "folder_out", "db_manager", "folder_db"]
TOOLBAR = ("WorkspaceToolbarWidget", "IconButtonBar")  # the Toolbar above the Folder Tree: its two rows of buttons
PROGRESS = "ThinProgressBar"
SHOWN = 0.3  # the share of the collection done when the bar is taken: enough of the bar to see
COLLECT_TIMEOUT = 120.0
DB_MANAGER = (1000, 1400)  # the Database Manager's floating window on the screen, frame included
ADD_FOLDER = (148, 32, 35, 31)  # the Add Folder button of the Toolbar, window CSS px in scenes.STANDARD
SAVED = 0.8  # s from Save to the shot of its notice, which fades in and goes in 3 s
PICKER_TOP = 90  # CSS px from the top of the Database Manager to the folder dialog laid over it in its film
DB_DEPTH = 20  # the lists of the Database Manager sit about 16 levels below its window; their rows hold paths to rewrite
POLL = 0.3  # s between looks at the bar; the collection moves on in steps several seconds apart
EXTRA = photos.ROOT / "Camera"  # a second source folder, added for the films that take folders out and removed by them
EXTRA_FOLDERS = {"2026 Spring": "2025 Flowers", "2026 Summer": "2024 Coast"}  # its folders, and where their photos come from
EXTRA_PHOTOS = 4  # photos in each of its folders
IGNORED = "2026 Summer"
PICKED = sorted([EXTRA.name, photos.PHOTOS.name])  # the folders the drawn folder dialog shows: those of the neutral drive
FILM_SIZE = (678, 470)  # CSS px of the films (the text column less its mat): the Folder Tree and the left of the GridViewer, wide enough for the question
FILM_LAYOUT = split(scenes.H, (200, 760), "Folder Tree", "GridViewer")
FPS, FIRST, MOVE, RING, OPENED, LAST = 30, 1.2, 0.6, 0.18, 0.6, 2.0  # s: the first picture, a move of the mouse, a click's ring, a menu or window just opened, the result
PER_KEY, STEP = 0.16, 0.8  # s: each letter typed, a step's result
NEW_DB = "Work"  # the database the film adds, switches away from and deletes
DB_SELECTOR = "ComboBoxWithButtons"  # below the Folder Tree: the + and the - of databases, then the box that chooses one
DB_LIST = "QFrame"  # the window of the list of the box
DB_SHORTER = 150  # CSS px the window loses for the film of databases, so that the whole Folder Tree fits its height
DB_TIMEOUT = 20.0  # s for a database to appear or go
RESTORER = (1060, 1170)  # the Database Manager's window on the screen, frame included, for the film of folders taken out: it fits OUT_FILM below WINDOW_TOP
OUT_FILM = (678, 610)  # CSS px of the film of folders taken out: taller than FILM_SIZE, for the Database Manager laid over it, down to the bottom of the Folder Tree Panel with its databases
OUTS = (("ig", IGNORED, "Ignore this folder", "Ignore"), ("rm", EXTRA.name, "Remove from view", "Remove"))  # the film's steps: the folder, the item of its menu, the button of the question
RESTORE_TIMEOUT = 30.0  # s for the folder let in again to come back to the tree


def capture(app: App) -> None:
    scenes.view_main(app)
    adding(app)
    managing(app)
    collecting(app)
    taking_out(app)
    databases(app)


def bar_state(app: App) -> tuple[int, int]:
    """How much of the collection the bar shows as done, and of how much."""
    value, maximum = (app.session.call("get_property", {"name": PROGRESS, "prop": prop}, None, CALL_TIMEOUT) for prop in ("value", "maximum"))
    return value, maximum


def collecting(app: App) -> None:
    """The window while every collector runs again over the photos (Recollect › This Database › All collector), once the
    bar has filled SHOWN of its length: shots/collecting.png. Waits for the collection to end before going on."""
    if "collecting" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, dormant=False)
    app.go("file.recollect.db.reset_all")
    if not scenes.wait_menu(app):
        raise RuntimeError("Recollect All asked nothing")
    app.op("modal_click", text="Recollect")
    deadline = time.monotonic() + COLLECT_TIMEOUT
    while True:
        value, maximum = bar_state(app)
        if maximum and value >= SHOWN * maximum:
            break
        if time.monotonic() > deadline:
            raise RuntimeError(f"the bar of the collection did not reach {SHOWN:.0%} within {COLLECT_TIMEOUT:g}s (last {value} / {maximum})")
        time.sleep(POLL)
    app.shot("collecting", settle=False)
    app.idle()


def adding(app: App) -> None:
    """EXTRA added by the Add Folder button, its folder dialog answered: the window before (shots/add_0.png) and after (add_1),
    the dialog drawn (add_pick_0, add_pick_1). EXTRA is then taken off again."""
    if "add_1" in app.taken:
        return
    extra_files()
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, dormant=False)
    app.idle()
    scenes.state(app, "add_0")
    app.op("answer_folder_dialog", path=str(EXTRA))
    app.go("ft.add_folder")
    pickers(app, "add_pick")
    wait_tree(app, EXTRA.name, True)
    time.sleep(1)
    scenes.state(app, "add_1")
    app.idle()
    drop_extra(app)


def managing(app: App) -> None:
    """EXTRA added in the Database Manager: the manager (shots/dm_0.png), the + of Source Folders clicked and the folder dialog
    answered (dm_1; the dialog drawn as dm_pick_0 and dm_pick_1), Save clicked (dm_2) and its notice (saved_notice). EXTRA is then
    taken off again."""
    if "dm_2" in app.taken:
        return
    extra_files()
    app.at_scale(2.0)
    open_manager(app)
    try:
        app.shot("dm_0", "FloatingWindow", depth=DB_DEPTH)
        app.op("answer_folder_dialog", path=str(EXTRA))
        manager_click(app, plus("dm_0", "Source Folders"))
        pickers(app, "dm_pick")
        app.shot("dm_1", "FloatingWindow", depth=DB_DEPTH)
        if len(group_rows("dm_1", "Source Folders", EXTRA.name)) != 1:
            raise RuntimeError(f"Source Folders does not show {EXTRA.name!r} after its +")
        before = app.open_windows()
        app.mouse("FloatingWindow", *scenes.middle(record("dm_1")["save_btn"][0][:4]))
        time.sleep(SAVED)
        saved_notice(app, before, "dm")
        app.shot("dm_2", "FloatingWindow", depth=DB_DEPTH)
    finally:
        scenes.shut_window(app, "Database Manager", "setting.database_manager")
    wait_tree(app, EXTRA.name, True)
    app.idle()
    drop_extra(app)


def saved_notice(app: App, before: set[int], name: str) -> None:
    """The notice Save showed, a window of its own (shots/<name>_toast_0.png), and where it stands from the Database
    Manager's top left, 2x px (<name>_toast.json)."""
    toast = app.print_popups(f"{name}_toast", "Toast", before)
    if len(toast) != 1:
        raise RuntimeError(f"Save showed {len(toast)} notices, not 1")
    x, y, _, _ = next(n for n in windows_named(app.tree(), "FloatingWindow") if n["text"] == "Database Manager")["geometry"]
    app.record(f"{name}_toast", {"offset": [round(toast[0][0] - x * app.scale), round(toast[0][1] - y * app.scale)]})


def with_notice(shot: str, name: str) -> str:
    """shots/<shot>_notice.png: the Database Manager's shot with the notice of its Save (saved_notice) laid where it stood."""
    im = load(shot)
    popup_over(im, load(f"{name}_toast_0"), *record(f"{name}_toast")["offset"])
    im.save(SHOT_DIR / f"{shot}_notice.png")
    return f"{shot}_notice"


def open_manager(app: App) -> None:
    scenes.show_window(app, "Database Manager", "setting.database_manager")
    app.size_window("Database Manager", *DB_MANAGER)
    time.sleep(1)
    app.idle()


def manager_click(app: App, b: list, settle: float = 0.6) -> None:
    app.mouse("FloatingWindow", *scenes.middle(b))
    time.sleep(settle)
    app.idle()


def pickers(app: App, name: str) -> None:
    """The folder dialog the app has just asked for (answer_folder_dialog), drawn before EXTRA is chosen (<name>_0) and after
    (<name>_1), with the title the app gave it."""
    asked = app.op("folder_dialog_asked")
    if len(asked) != 1:
        raise RuntimeError(f"the app asked for {len(asked)} folder dialogs, not 1")
    for k, chosen in enumerate((None, EXTRA.name)):
        folder_picker(f"{name}_{k}", asked[0], PICKED, chosen)


def picker_clicks(name: str) -> tuple[list, list]:
    """What choosing EXTRA in the drawn folder dialog clicks: its row in <name>_0, then the button that chooses in <name>_1."""
    row = next(r for r in record(f"{name}_0")["rows"] if r[4] == EXTRA.name)
    return row, next(b for b in record(f"{name}_1")["QPushButton"] if b[4] == PICKER_WORDS["choose"])


def drop_extra(app: App) -> None:
    """EXTRA taken off Source Folders in the Database Manager and saved, so that the profile knows the Photos folder alone."""
    open_manager(app)
    try:
        app.shot("drop", "FloatingWindow", depth=DB_DEPTH)
        rows = group_rows("drop", "Source Folders", EXTRA.name)
        if len(rows) != 1:
            raise RuntimeError(f"Source Folders shows {len(rows)} rows of {EXTRA.name!r}")
        group = next(g for g in record("drop")["QGroupBox"] if g[4] == "Source Folders")
        for target in (rows[0][:4], inside(record("drop")["remove_btn"], group), record("drop")["save_btn"][0][:4]):
            manager_click(app, target)
    finally:
        scenes.shut_window(app, "Database Manager", "setting.database_manager")
    wait_tree(app, EXTRA.name, False)
    app.idle()


def wait_tree(app: App, folder: str, shown: bool) -> None:
    """Until the Folder Tree shows `folder` (or no longer does)."""
    deadline = time.monotonic() + RESTORE_TIMEOUT
    while any(b[4].split("\t")[0] == folder for b in app.geo().get("QTreeItem", [])) != shown:
        if time.monotonic() > deadline:
            raise RuntimeError(f"{folder!r} did not {'come to' if shown else 'leave'} the Folder Tree")
        time.sleep(POLL)


def plus(shot: str, title: str) -> list:
    """The + of the group `title` in a shot of the Database Manager."""
    data = record(shot)
    return inside(data["folder_add_btn"], next(g for g in data["QGroupBox"] if g[4] == title))


def inside(boxes: list[list], group: list) -> list:
    """The one of `boxes` [x, y, w, h, text] that lies in `group`."""
    gx, gy, gw, gh = group[:4]
    return next(b[:4] for b in boxes if gx <= b[0] and b[0] + b[2] <= gx + gw and gy <= b[1] and b[1] + b[3] <= gy + gh)


def group_rows(shot: str, title: str, folder: str) -> list[list]:
    """The rows of the list of the group `title` that end in `folder`, in a shot of the Database Manager (a row runs on under
    the scroll bar, past the group's right)."""
    data = record(shot)
    group = next(g for g in data["QGroupBox"] if g[4] == title)
    gx, gy, gw, gh = group[:4]
    return [b for b in data.get("QListWidgetItem", []) if gx <= b[0] < gx + gw and gy <= b[1] and b[1] + b[3] <= gy + gh and b[4].endswith(folder)]


def toolbar(shot: str) -> tuple:
    """The Toolbar of a shot (around), and the window's CSS px where the picture starts."""
    g = record(shot)
    (x, y, w, _), (_, by, _, bh) = (g[name][0][:4] for name in TOOLBAR)
    bar, (ox, oy) = around(load(shot), (x, y, w, by + bh - y))
    return bar, ox, oy


def compose() -> None:
    add_film()
    collecting_bar()
    manager_film()
    out_film()
    db_film()


def collecting_bar() -> None:
    """The Toolbar while collecting, its thin bar pointed at from the left: it runs in the gap between two rows of buttons,
    too narrow for a ring or an underline."""
    bar, ox, oy = toolbar("collecting")
    x, y, w, h = record("collecting")[PROGRESS][0][:4]

    def draw(note):
        note(None, -48, y - oy + h / 2 - 15.5, (x - ox, y - oy, w, h))

    annotate(bar, "collecting", 85, draw)


def add_film() -> None:
    """The Add Folder button clicked, EXTRA chosen in the folder dialog and its button clicked: EXTRA joins the Folder Tree and
    its collection begins."""
    film = Layers("add_0", (0, 0, *FILM_SIZE), FILM_SIZE)
    s = Script(film.spot(FILM_SIZE[0] * 0.7, FILM_SIZE[1] * 0.6), MOVE, RING)
    before = film.add("add_0")
    s.hold(before, FIRST)
    s.click(before, film.middle(ADD_FOLDER))
    for k, target in enumerate(picker_clicks("add_pick")):
        shown = film.add("add_0", f"add_pick_{k}", popups=False, window=f"add_pick_{k}")
        s.hold(shown, OPENED)
        s.click(shown, film.in_window(f"add_pick_{k}", target))
    s.hold(film.add("add_1"), LAST)
    mouse_film("folder_add", film.frames, s.plan, FPS)


def manager_film() -> None:
    """The + of Source Folders clicked, EXTRA chosen in the folder dialog and its button clicked, Save clicked: its notice
    tells the settings are saved."""
    im = load("dm_0")
    film = Dialogs("dm_0", (0, 0, im.width / 2, im.height / 2), top=PICKER_TOP)
    s = Script(film.spot(im.width / 4, im.height * 0.4), MOVE, RING)
    before = film.add("dm_0")
    s.hold(before, FIRST)
    s.click(before, film.middle(plus("dm_0", "Source Folders")))
    for k, target in enumerate(picker_clicks("dm_pick")):
        shown = film.add("dm_0", f"dm_pick_{k}")
        s.hold(shown, OPENED)
        s.click(shown, film.at(f"dm_pick_{k}", target))
    added = film.add("dm_1")
    s.hold(added, STEP)
    s.click(added, film.middle(record("dm_1")["save_btn"][0]))
    film.offsets["dm_toast_0"] = tuple(record("dm_toast")["offset"])
    s.hold(film.add("dm_2", "dm_toast_0"), LAST)
    mouse_film("db_manager", film.frames, s.plan, FPS)


def settings() -> SettingDB:
    return SettingDB(str(photos.profile_setup.settings_db_path(profile_data_root(PROFILE), DATABASE)))


def make_extra() -> None:
    """EXTRA (extra_files), known to the profile."""
    extra_files()
    if not settings().add_parent_folder(str(EXTRA)):
        raise RuntimeError(f"could not add {EXTRA}")


def extra_files() -> None:
    """EXTRA with EXTRA_PHOTOS photos in each of its folders, copied from the Photos folder."""
    for name, source in EXTRA_FOLDERS.items():
        folder = EXTRA / name
        folder.mkdir(parents=True, exist_ok=True)
        for photo in sorted((photos.PHOTOS / source).glob("photo_*.jpg"), key=photos.number)[:EXTRA_PHOTOS]:
            if not (folder / photo.name).exists():
                shutil.copy2(photo, folder / photo.name)


def row_of(data: dict, text: str) -> list:
    """The row of the Folder Tree named `text` in a shot's record: [x, y, w, h, texts] in the window."""
    row = next((b for b in data.get("QTreeItem", []) if b[4].split("\t")[0] == text), None)
    if row is None:
        raise RuntimeError(f"the Folder Tree shows no {text!r}: {[b[4] for b in data.get('QTreeItem', [])]}")
    return row


def tree_row(app: App, text: str) -> list:
    """The row of the Folder Tree named `text`, in the tree."""
    data = app.geo()
    x, y, w, h, _ = row_of(data, text)
    tree = data["LazyFolderTreeView"][0]
    return [x - tree[0], y - tree[1], w, h]


def taking_out(app: App) -> None:
    """EXTRA added and opened in the Folder Tree (shots/ig_0.png); its IGNORED right-clicked (ig_1), Ignore this folder chosen
    (ig_2) and Ignore clicked (ig_3); let in again in the Database Manager (letting_in); then EXTRA right-clicked (rm_1), Remove from view chosen (rm_2) and Remove clicked (rm_3).
    The profile then knows the Photos folder alone again, and ignores nothing."""
    if "rm_3" in app.taken:
        return
    app.stop()
    make_extra()
    try:
        app.start(app.scale)
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(FILM_LAYOUT, "justified", 90)
        app.clear_query()
        app.idle()
        extra = tree_row(app, EXTRA.name)
        app.mouse("LazyFolderTreeView", *scenes.middle(extra))
        time.sleep(1)
        app.key("Right", target="LazyFolderTreeView")  # the clicked tree, whether or not the window is active
        time.sleep(1.5)
        app.idle()
        for step, folder, item, button in OUTS:
            scenes.state(app, f"{step}_0")
            menu = scenes.open_popup(app, f"{step}_m", scenes.MENU, scenes.middle(tree_row(app, folder)), "right", "LazyFolderTreeView")
            scenes.state(app, f"{step}_1", menu)
            app.mouse(scenes.MENU, *scenes.middle(scenes.menu_item(menu[0][0], item)))
            if not scenes.wait_menu(app):
                raise RuntimeError(f"{item} asked nothing")
            scenes.state(app, f"{step}_2", scenes.dialog(app, f"{step}_ask", "ConfirmDialog"))
            app.op("modal_click", text=button)
            time.sleep(1.5)
            app.idle()
            scenes.state(app, f"{step}_3")
            if step == "ig":
                letting_in(app)
    finally:  # the settings first: they need no Viewer, which a stopped film may have left hung
        db = settings()
        for path in db.get_all_ignore_folders():
            db.remove_ignore_folder(path)
        db.remove_parent_folder(str(EXTRA))
        scenes.shut_window(app, "Database Manager", "setting.database_manager")
        app.close_menus()


def letting_in(app: App) -> None:
    """The Database Manager opened (shots/ig_db0.png), the row of IGNORED in Ignored Folders selected (ig_db1), its - clicked
    (ig_db2) and Save clicked (ig_db3) with its notice (saved_notice); IGNORED back in the tree behind it (ig_4), then the
    manager shut."""
    scenes.show_window(app, "Database Manager", "setting.database_manager")
    app.size_window("Database Manager", *RESTORER)
    time.sleep(1)
    app.idle()
    app.shot("ig_db0", "FloatingWindow", depth=DB_DEPTH)
    rows = group_rows("ig_db0", "Ignored Folders", IGNORED)
    if len(rows) != 1:
        raise RuntimeError(f"Ignored Folders shows {len(rows)} rows of {IGNORED!r}")
    for k, target in enumerate(manager_clicks("ig_db0", rows[0]), 1):
        before = app.open_windows()
        app.mouse("FloatingWindow", *scenes.middle(target))
        if k == 3:
            time.sleep(SAVED)
            saved_notice(app, before, "ig")
        time.sleep(0.6)
        app.idle()
        app.shot(f"ig_db{k}", "FloatingWindow", depth=DB_DEPTH)
    if group_rows("ig_db3", "Ignored Folders", IGNORED):
        raise RuntimeError(f"{IGNORED!r} is still in Ignored Folders after Save")
    wait_tree(app, IGNORED, True)
    time.sleep(1)
    app.idle()
    scenes.state(app, "ig_4")
    scenes.shut_window(app, "Database Manager", "setting.database_manager")


def manager_clicks(shot: str, row: list) -> tuple[list, list, list]:
    """What letting in a folder clicks in the Database Manager: its row, the - of Ignored Folders, Save."""
    data = record(shot)
    group = next(g for g in data["QGroupBox"] if g[4] == "Ignored Folders")
    return row[:4], inside(data["remove_btn"], group), data["save_btn"][0][:4]


def out_film() -> None:
    """IGNORED right-clicked, Ignore this folder chosen and Ignore clicked: it leaves the tree. Let in again: the Database
    Manager laid over the tree, its row selected, - and Save clicked, and it is back. Then EXTRA right-clicked, Remove from
    view chosen and Remove clicked: it leaves the tree."""
    x, y = record("ig_0")["LazyFolderTreeView"][0][:2]
    film = Layers("ig_0", (x, y, *OUT_FILM), OUT_FILM)
    s = Script(film.spot(x + OUT_FILM[0] * 0.7, y + OUT_FILM[1] * 0.6), MOVE, RING)
    for step, folder, item, button in OUTS:
        question = f"{step}_ask"
        before, menu = film.add(f"{step}_0"), film.add(f"{step}_1")
        ask = film.add(f"{step}_2", popups=False, window=question)  # in the middle: where it opens runs out of the film
        after = film.add(f"{step}_3")
        s.hold(before, FIRST if step == "ig" else STEP)
        s.click(before, film.middle(row_of(record(f"{step}_0"), folder)))
        s.hold(menu, OPENED)
        s.click(menu, film.inside(f"{step}_1", scenes.menu_item(record(f"{step}_1")["layers"][0][0], item)))
        s.hold(ask, OPENED)
        s.click(ask, film.in_window(question, next(b for b in record(question)["QPushButton"] if b[4] == button)))
        if step == "rm":
            s.hold(after, LAST)
            break
        s.hold(after, STEP)
        for k, target in enumerate(manager_clicks("ig_db0", group_rows("ig_db0", "Ignored Folders", folder)[0])):
            shown = film.add(f"{step}_3", f"db{k}", window=f"ig_db{k}")
            s.hold(shown, OPENED)
            s.click(shown, film.in_window(f"ig_db{k}", target))
        s.hold(film.add(f"{step}_4", "db3", window=with_notice("ig_db3", "ig")), LAST)
    mouse_film("folder_out", film.frames, s.plan, FPS)


def db_parts(g: dict) -> tuple[list, list, list]:
    """The + , the - and the box of the selector of databases in a record (CSS px of the window)."""
    x, y, w, h = g[DB_SELECTOR][0][:4]
    buttons = sorted((b for b in g["QPushButton"] if x <= b[0] < x + w and y <= b[1] < y + h), key=lambda b: b[0])
    box = next(b for kind in ("NoWheelComboBox", "QComboBox") for b in g.get(kind, []) if x <= b[0] < x + w and y <= b[1] < y + h)
    return buttons[0], buttons[1], box


def db_names() -> list[str]:
    dirs = profile_data_root(PROFILE) / "dirs"
    return sorted(p.stem for p in dirs.glob("*.db"))


def wait_names(names: list[str]) -> bool:
    """Whether the profile has the databases `names` within DB_TIMEOUT: the indexer deletes one a moment after its question."""
    deadline = time.monotonic() + DB_TIMEOUT
    while db_names() != names:
        if time.monotonic() > deadline:
            return False
        time.sleep(POLL)
    return True


def choose_db(app: App, n: int, name: str) -> None:
    """The list of the selector opened (shots/db_<n>.png with it), shut, and `name` chosen: shots/db_<n + 1>.png."""
    listing = scenes.open_popup(app, f"db_list{n}", DB_LIST, scenes.middle(db_parts(app.geo())[2]))
    scenes.state(app, f"db_{n}", listing)
    scenes.shut(app)
    app.go("db.set_database", name=name)
    time.sleep(2)
    app.idle(database=None)
    scenes.state(app, f"db_{n + 1}")


def databases(app: App) -> None:
    """NEW_DB added through the + below the Folder Tree (shots/db_0.png before, the Create New window at each letter of its
    name: db_ask_<k>, db_1 after), the box of the selector opened and DATABASE chosen (db_2, db_3), opened again and NEW_DB
    chosen (db_4, db_5), then deleted through the - and the question (db_del, db_6). The profile then has DATABASE alone."""
    if "db_6" in app.taken:
        return
    if db_names() != [DATABASE]:
        raise RuntimeError(f"{PROFILE} has other databases ({', '.join(db_names())}); forget the profile (python -m debug.profile_setup forget {PROFILE}) and shoot again")
    app.at_scale(2.0)
    app.size(scenes.OUTER[0], scenes.OUTER[1] - round(DB_SHORTER * app.scale))
    app.layout(FILM_LAYOUT, "justified", 90)
    app.clear_query()
    app.idle()
    try:
        scenes.state(app, "db_0")
        app.mouse("MainWindow", *scenes.middle(db_parts(app.geo())[0]))
        if not scenes.wait_menu(app):
            raise RuntimeError("the + of databases asked nothing")
        for k in range(len(NEW_DB) + 1):
            if k:
                app.op("modal_input", field="Please enter text...", value=NEW_DB[:k])
            app.shot(f"db_ask_{k}", "InputDialog")
        app.op("modal_click", text="Create")
        time.sleep(3)
        app.idle(database=None)
        if not wait_names(sorted([DATABASE, NEW_DB])):
            raise RuntimeError(f"Create made no {NEW_DB}: {db_names()}")
        scenes.state(app, "db_1")
        choose_db(app, 2, DATABASE)
        choose_db(app, 4, NEW_DB)
        app.mouse("MainWindow", *scenes.middle(db_parts(app.geo())[1]))
        if not scenes.wait_menu(app):
            raise RuntimeError("the - of databases asked nothing")
        app.shot("db_del", "ConfirmDialog")
        app.op("modal_click", text="Delete")
        time.sleep(3)
        app.idle()
        scenes.state(app, "db_6")
    finally:
        app.close_menus()
        app.size(*scenes.OUTER)
        if not wait_names([DATABASE]) and NEW_DB in db_names():  # the film stopped before its Delete
            app.go("db.set_database", name=NEW_DB)
            time.sleep(2)
            app.go("db.remove_database")
            if scenes.wait_menu(app):
                app.op("modal_click", text="Delete")
        if not wait_names([DATABASE]):
            raise RuntimeError(f"{NEW_DB} is left in {PROFILE}: {db_names()}; forget the profile (python -m debug.profile_setup forget {PROFILE})")


def db_film() -> None:
    """The + clicked, NEW_DB typed and Create clicked; the selector's list opened and DATABASE chosen, opened again and NEW_DB
    chosen; the - clicked and Delete clicked: the Folder Tree and the GridViewer show each database in turn."""
    data = record("db_0")
    add, remove, box = db_parts(data)
    tree = data["LazyFolderTreeView"][0]
    bottom = load("db_0").height / 2  # the window's bottom, just below the selector
    film = Layers("db_0", (tree[0], bottom - FILM_SIZE[1], *FILM_SIZE), FILM_SIZE)
    rows = tuple(sorted([DATABASE, NEW_DB]))
    s = Script(film.spot(tree[0] + FILM_SIZE[0] * 0.7, bottom - FILM_SIZE[1] * 0.4), MOVE, RING)
    before = film.add("db_0")
    s.hold(before, FIRST)
    s.click(before, film.middle(add))
    asks = [f"db_ask_{k}" for k in range(len(NEW_DB) + 1)]
    frames = [film.add("db_0", ask, popups=False, window=ask) for ask in asks]
    s.hold(frames[0], OPENED)
    s.click(frames[0], film.in_window(asks[0], record(asks[0])["QLineEdit"][0]))
    for frame in frames[1:]:
        s.hold(frame, PER_KEY)
    s.click(frames[-1], film.in_window(asks[-1], next(b for b in record(asks[-1])["QPushButton"] if b[4] == "Create")))
    for n, name in ((2, DATABASE), (4, NEW_DB)):
        shown = film.add(f"db_{n - 1}")
        s.hold(shown, STEP)
        s.click(shown, film.middle(box))
        listing = film.add(f"db_{n}")
        s.hold(listing, OPENED)
        s.click(listing, film.inside(f"db_{n}", list_row(f"db_list{n}_0", rows, name)))
    chosen = film.add("db_5")
    s.hold(chosen, STEP)
    s.click(chosen, film.middle(remove))
    ask = film.add("db_5", "db_del", popups=False, window="db_del")
    s.hold(ask, OPENED)
    s.click(ask, film.in_window("db_del", next(b for b in record("db_del")["QPushButton"] if b[4] == "Delete")))
    after = film.add("db_6")
    s.hold(after, LAST)
    mouse_film("folder_db", film.frames, s.plan, FPS)
