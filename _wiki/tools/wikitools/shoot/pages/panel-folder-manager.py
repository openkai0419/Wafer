"""The Folder Manager panel, over a source folder of its own (ARCHIVE) that the shoot adds and takes away: the panel with its
parts numbered, a rule added that marks the folders with videos, the marked folders selected and shown alone, and the
folders selected in the panel selected in the Folder Tree as well."""

import shutil
import time

from PySide6.QtCore import QSettings

from wafer.core.common.paths import profile_data_root
from wikitools.shoot import photos, scenes
from wikitools.shoot.app import PROFILE, App, split, windows_named
from wikitools.shoot.compose import G, Dialogs, Layers, Script, annotate, load, menu, mouse_film, record, scene
from wikitools.shoot.pages.folders import settings

SHOTS = ["fm_screen", "fm_rule", "fm_select", "fm_sync", "fm_files"]
TITLE, COMMAND, PANEL = "Folder Manager", "setting.folder_manager", "FloatingWindow"
TREE = "FolderManagerTreeView"
DEPTH = 20
ARCHIVE = photos.ROOT / "Archive"  # a source folder of this page alone
# folder of ARCHIVE: (where its photos come from, how many of them, how many videos)
FOLDERS = {
    "Trips": ("2025 City", 4, 0),
    "Trips/Coast": ("2024 Coast", 9, 2),
    "Trips/City": ("2025 City", 7, 0),
    "Garden": ("2025 Flowers", 6, 0),
    "Recipes": ("2024 Food", 3, 0),
    "Recipes/Breakfast": ("2024 Food", 5, 0),
    "Pets": ("2023 Animals", 8, 1),
}
OPENED = ("Archive", "Recipes", "Trips")  # the folders of ARCHIVE that have folders, and ARCHIVE
SIZE = (1356, 900)  # the panel's window on the screen, frame included: 678 CSS px less the frame, the widest film of the text column
QUERY = ".mp4"  # what the rule of the film searches for
FIELD = "Enter search terms..."  # the search field of a rule
EMPTY = 40  # CSS px at the bottom of the folders, below the last one
ARROW, RULE_ROW = 20, 22  # CSS px: the arrow left of a folder's icon, and the height of a rule's row
MENU_ROW = "Archive"  # the folder right-clicked
SAVED = "folder_manager"  # the group of the panel's settings
SYNC_FILM, SYNC_ROW = (678, 600), 60  # CSS px: the window in that film, and the height of its photos, which leave the lower half free
SYNC_SIZE, SYNC_AT = (840, 600), (40, 270)  # the panel over the GridViewer: its window on the screen, and CSS px from the GridViewer's top left
SYNC_ROWS = ("City", "Garden")  # the folders clicked: ones not selected yet, as a click on a selected one edits its name
SYNC_LAYOUT = split(scenes.H, (180, 498), "Folder Tree", "GridViewer")
FPS, FIRST, MOVE, RING, STEP, LAST, PER_KEY = 30, 1.2, 0.6, 0.18, 1.0, 2.0, 0.16  # s: the first picture, a move of the mouse, a click's ring, a step's result, the end, each letter typed
COLLECTED = 600.0  # s at most for ARCHIVE to be collected
SETTLE, COUNTED = 0.6, 2.0  # s from a click to its shot, and from a query typed to its counts
SELECT, ONLY, COLLAPSE, FOLLOW, COLUMNS, REFRESH, ADD = range(7)  # the buttons of the bar, left to right


def files() -> None:
    """ARCHIVE as the shoot starts from it."""
    if ARCHIVE.exists():
        shutil.rmtree(ARCHIVE)
    for name, (source, count, clips) in FOLDERS.items():
        folder = ARCHIVE / name
        folder.mkdir(parents=True)
        for photo in sorted((photos.PHOTOS / source).glob("photo_*.jpg"), key=photos.number)[-count:]:
            shutil.copy2(photo, folder / photo.name)
        for clip in sorted(photos.PHOTOS.rglob("clip_*.mp4"))[:clips]:
            shutil.copy2(clip, folder / clip.name)


def first_use() -> None:
    """The rules, columns and buttons of the panel as on its first use (with the app stopped)."""
    store = QSettings(str(profile_data_root(PROFILE) / "viewer_settings.ini"), QSettings.IniFormat)
    store.remove(SAVED)
    store.sync()


def capture(app: App) -> None:
    if "sync_3" in app.taken:
        return
    app.stop()
    files()
    first_use()
    settings().remove_source_folder(str(ARCHIVE))  # left by a shoot that was stopped
    if not settings().add_source_folder(str(ARCHIVE)):
        raise RuntimeError(f"could not add {ARCHIVE}")
    try:
        app.start(app.scale)
        app.idle(COLLECTED)
        opening(app)
        ruling(app)
        menus(app)
        selecting(app)
        syncing(app)
        scenes.shut_window(app, TITLE, COMMAND)
    finally:  # the Viewer is asked for nothing before its restart: the shots may have stopped because it hangs
        settings().remove_source_folder(str(ARCHIVE))
        app.stop()
        first_use()
        shutil.rmtree(ARCHIVE, ignore_errors=True)
        app.start(app.scale)
        scenes.shut_window(app, TITLE, COMMAND)  # open again when the shots stopped before they shut it


def snap(app: App, name: str, settle: bool = True) -> None:
    """shots/<name>.png of the panel's window. settle=False while a field has the caret, whose blinking never settles."""
    app.shot(name, PANEL, settle=settle, depth=DEPTH)


def click(app: App, box: list, kind: str = "click") -> None:
    app.mouse(PANEL, *scenes.middle(box), kind=kind)
    time.sleep(SETTLE)


def row_of(shot: str, folder: str) -> list:
    """The row of a folder in a shot of the panel, from its icon on."""
    return next(b for b in record(shot)["QTreeItem"] if b[4].split("\t")[0] == folder)


def arrow_of(shot: str, folder: str) -> list:
    """The arrow that opens a folder, left of its icon."""
    x, y, _, h = row_of(shot, folder)[:4]
    return [x - ARROW, y, ARROW, h]


def bar(shot: str) -> list[list]:
    """The buttons of the bar at the top, left to right (SELECT and on)."""
    data = record(shot)
    top = min(b[1] for b in data["QToolButton"])
    return sorted((b for b in data["QToolButton"] if b[1] == top), key=lambda b: b[0])


def rule(shot: str, k: int) -> dict[str, list]:
    """The parts of the k-th rule's row in a shot."""
    data = record(shot)
    x, y, w, _ = sorted(data["RuleRow"], key=lambda b: b[1])[k][:4]
    line = [x, y, w, RULE_ROW]

    def inside(kind: str) -> list[list]:
        return sorted((b for b in data[kind] if y <= b[1] + b[3] / 2 < y + RULE_ROW), key=lambda b: b[0])

    color, chevron, remove = inside("QToolButton")
    return {"line": line, "check": inside("QCheckBox")[0], "color": color, "name": inside("NameEdit")[0], "open": chevron, "remove": remove}


def field(shot: str) -> list:
    """The search field in the body of the open rule."""
    return next(b for b in record(shot)["QLineEdit"] if b[2] > 300)


def opening(app: App) -> None:
    """The panel as on its first use, ARCHIVE open to its last folder: shots/rule_0.png."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(SYNC_LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photos.photo(18), show_viewer=False)  # one folder selected and shown, whatever the page before left
    app.idle()
    scenes.show_window(app, TITLE, COMMAND)
    app.size_window(TITLE, *SIZE)
    time.sleep(1)
    app.idle()
    for folder in OPENED:
        snap(app, "rule_0")
        click(app, arrow_of("rule_0", folder))
        time.sleep(1)
    app.idle()
    snap(app, "rule_0")
    if len(record("rule_0")["RuleRow"]) != 1:
        raise RuntimeError(f"{PANEL} starts with {len(record('rule_0')['RuleRow'])} rules, not the 1 of its first use")


def ruling(app: App) -> None:
    """Add rule clicked (shots/rule_1.png), the rule opened by its arrow (rule_2), QUERY typed into its Query letter by letter
    (rule_t<k>), and the counts done (rule_3); then the rule shut (fm_all)."""
    click(app, bar("rule_0")[ADD])
    app.idle()
    snap(app, "rule_1")
    click(app, rule("rule_1", 1)["open"])
    snap(app, "rule_2")
    click(app, field("rule_2"))
    for k, letter in enumerate(QUERY, 1):
        app.op("type_text", target=FIELD, text=letter)
        time.sleep(SETTLE / 2)
        snap(app, f"rule_t{k}", settle=False)
    time.sleep(COUNTED)
    app.idle()
    snap(app, "rule_3", settle=False)
    click(app, rule("rule_3", 1)["open"])
    snap(app, "fm_all", settle=False)


def menus(app: App) -> None:
    """A right-click on MENU_ROW and Files in Folder opened: shots/files_m<k>_0.png over fm_all."""
    x, y = record("fm_all")[TREE][0][:2]
    bx, by, *_ = row_of("fm_all", MENU_ROW)
    layers = scenes.open_popup(app, "files_m0", scenes.MENU, (bx - x + 130, by - y + 10), "right", TREE)
    layers += scenes.submenu(app, "files_m1", "Files in Folder")
    app.close_menus()
    x, y, *_ = windows_named(app.tree(depth=1), PANEL)[0]["geometry"]
    app.record("files", {"layers": layers, "window": [round(x * app.scale), round(y * app.scale)]})


def selecting(app: App) -> None:
    """Mixed switched off and every folder shut (shots/sel_0.png); Select matches clicked (sel_1), then the funnel (sel_2)."""
    click(app, rule("fm_all", 0)["check"])
    x, y, w, h = record("fm_all")[TREE][0][:4]
    click(app, [x, y + h - EMPTY, w, EMPTY])  # nothing selected: Select matches would keep to the selected folders
    click(app, bar("fm_all")[COLLAPSE])
    app.idle()
    snap(app, "sel_0")
    click(app, bar("sel_0")[SELECT])
    time.sleep(COUNTED)
    app.idle()
    snap(app, "sel_1")
    click(app, bar("sel_1")[ONLY])
    time.sleep(COUNTED)
    app.idle()
    snap(app, "sel_2")
    click(app, bar("sel_2")[ONLY])
    time.sleep(COUNTED)


def syncing(app: App) -> None:
    """The panel over the GridViewer (shots/sync_0.png); its Auto Select FolderTree clicked (sync_1), then two folders of
    SYNC_ROWS (sync_2, sync_3): each is selected in the Folder Tree and shown in the GridViewer."""
    app.go("grid.set_scale", height=SYNC_ROW)
    scenes.fit(app, lambda _: scenes.WHOLE, SYNC_FILM)
    app.size_window(TITLE, *SYNC_SIZE)
    grid = record_main(app, "sync_main")["GridView"][0]
    scenes.place(app, TITLE, grid[0] + SYNC_AT[0], grid[1] + SYNC_AT[1])
    time.sleep(1)
    layered(app, "sync_0")
    click(app, bar("sync_0_p")[FOLLOW])
    layered(app, "sync_1")
    for k, folder in enumerate(SYNC_ROWS, 2):
        click(app, row_of(f"sync_{k - 1}_p", folder))
        time.sleep(1.5)
        app.idle()
        layered(app, f"sync_{k}")


def record_main(app: App, name: str) -> dict:
    scenes.state(app, name)
    return record(name)


def layered(app: App, name: str) -> None:
    """shots/<name>.png of the main window with the panel (<name>_p) laid over it."""
    snap(app, f"{name}_p")
    x, y, w, h = windows_named(app.tree(depth=1), PANEL)[0]["geometry"]
    s = app.scale
    scenes.state(app, name, [[f"{name}_p", [round(x * s), round(y * s), round((x + w) * s), round((y + h) * s)], False]])


def compose() -> None:
    screen()
    film_rule()
    film_select()
    film_sync()
    files_menu()


def screen() -> None:
    """The panel with a rule of its own: the buttons (1), the rules (2), the folders (3) and the columns (4)."""
    im, data = load("fm_all"), record("fm_all")
    buttons, rules, tree = bar("fm_all"), sorted(data["RuleRow"], key=lambda b: b[1]), data[TREE][0]
    rows = data["QTreeItem"]
    last = max(b[1] + b[3] for b in rows)

    def draw(note, box, brace):
        brace(1, "left", 0, buttons[0][1], buttons[0][1] + buttons[0][3])
        brace(2, "left", 0, rules[0][1], rules[-1][1] + RULE_ROW)
        brace(3, "left", 0, rows[0][1], last)
        brace(4, "right", im.width / 2, tree[1], last)

    annotate(im, "fm_screen", 960, draw)


def whole(shot: str) -> Dialogs:
    im = load(shot)
    return Dialogs(shot, (0, 0, im.width / 2, im.height / 2))


def film_rule() -> None:
    """Add rule, the new rule opened, QUERY typed letter by letter, and the marks that are left."""
    f = whole("rule_0")
    s = Script(f.spot(300, 330), MOVE, RING)
    for shot, seconds, target in (("rule_0", FIRST, bar("rule_0")[ADD]), ("rule_1", STEP, rule("rule_1", 1)["open"]), ("rule_2", STEP, field("rule_2"))):
        frame = f.add(shot)
        s.hold(frame, seconds)
        s.click(frame, f.middle(target))
    for k in range(1, len(QUERY) + 1):
        s.hold(f.add(f"rule_t{k}"), PER_KEY)
    s.hold(f.add("rule_3"), LAST + STEP)
    mouse_film("fm_rule", f.frames, s.plan, FPS)


def film_select() -> None:
    """Select matches, then the funnel."""
    f = whole("sel_0")
    s = Script(f.spot(300, 300), MOVE, RING)
    for shot, seconds, button in (("sel_0", FIRST, SELECT), ("sel_1", LAST, ONLY)):
        frame = f.add(shot)
        s.hold(frame, seconds)
        s.click(frame, f.middle(bar(shot)[button]))
    s.hold(f.add("sel_2"), LAST)
    mouse_film("fm_select", f.frames, s.plan, FPS)


def film_sync() -> None:
    """The cursor button of the panel, then two folders, each shown in the panels below."""
    w, h = (v / 2 for v in load("sync_0").size)
    f = Layers("sync_0", (0, 0, w, h), (w, h))
    s = Script(f.spot(w * 0.75, h * 0.8), MOVE, RING)
    targets = [bar("sync_0_p")[FOLLOW]] + [row_of(f"sync_{k}_p", folder) for k, folder in enumerate(SYNC_ROWS, 1)]
    for k, target in enumerate(targets):
        frame = f.add(f"sync_{k}")
        s.hold(frame, STEP if k else FIRST)
        s.click(frame, f.inside(f"sync_{k}", target))
    s.hold(f.add(f"sync_{len(targets)}"), LAST)
    mouse_film("fm_sync", f.frames, s.plan, FPS)


def files_menu() -> None:
    """The panel, a right-click on a folder and its Files in Folder, as they stood over it."""
    base = load("fm_all")
    layers = record("files")["layers"]
    x0, y0 = record("files")["window"]
    parts, right, bottom = [(base, G, G)], base.width / 2, base.height / 2
    for name, (x, y, *_), _ in layers:
        im = menu(name)
        px, py = (x - x0) / 2, (y - y0) / 2
        parts.append((im, round(G + px), round(G + py), 12))
        right, bottom = max(right, px + im.width / 2), max(bottom, py + im.height / 2)
    scene("fm_files", round(right + 2 * G), round(bottom + 2 * G), parts)
