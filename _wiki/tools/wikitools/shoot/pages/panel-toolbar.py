"""The Toolbar panel: its two rows of buttons numbered, the folders chosen saved and another set applied from its Path, and
the Workspaces its Recent lists."""

import time
from datetime import UTC, datetime, timedelta

from wafer.core.store.workspace import PathPreset, WindowSlot
from wikitools.shoot import photos, scenes
from wikitools.shoot.app import DATABASE, App, split
from wikitools.shoot.compose import THEMES, Layers, Script, annotate, around, load, mouse_film, record, save
from wikitools.shoot.pages.layout import SECTION_POPUP, TOAST, main_widgets, preset_row

SHOTS = ["toolbar_buttons", "toolbar_path", "toolbar_recent"]
H, V = scenes.H, scenes.V
WIDE = split(H, (420, 540), split(V, (54, 556), "Toolbar", "Folder Tree"), split(V, (24, 580), "Search", "GridViewer"))  # room for a number at each button
FILM = (678, 470)  # CSS px of the films: the text column less its mat
SIDE = split(H, (230, 448), split(V, (54, 386), "Toolbar", "Folder Tree"), split(V, (24, 416), "Search", "GridViewer"))
DEPTH = 16  # the Toolbar's buttons sit about 13 levels below the window
PHOTO = 46  # its folder is the one chosen first
OTHER, OTHER_NAME, SAVED_NAME = "2023 Animals", "Animals", "Path 1"  # the folder saved before the film, its name, and what Save current makes
WORKSPACES = (("Animals", "2023 Animals", 1), ("", "2024 Coast", 2), ("Trips", "2025 Mountains", 5))  # the Workspaces Recent lists: name, folder, days ago
RECENT_SIZE = (420, 330)  # CSS px of the picture of Recent
FPS, FIRST, MOVE, RING, OPENED, STEP, LAST = 30, 1.2, 0.6, 0.18, 0.6, 0.8, 2.0  # s: the first picture, a move of the mouse, a click's ring, a popup just opened, a step's result, the end


def capture(app: App) -> None:
    buttons(app)
    paths(app)
    recent(app)


def buttons(app: App) -> None:
    """The window with a wide Toolbar: shots/tb_0.png."""
    if "tb_0" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(WIDE, "justified", 90)
    app.idle()
    app.shot("tb_0", depth=DEPTH)


def section(app: App, title: str) -> list:
    return next(b for b in main_widgets(app, DEPTH)["_SectionButton"] if b[4] == title)


def paths(app: App) -> None:
    """The saved folders below the Toolbar's Path, OTHER_NAME alone (shots/pt_1.png), Save current clicked (pt_2), and
    OTHER_NAME applied (pt_3). The profile's own saved folders are put back afterwards."""
    if "pt_3" in app.taken:
        return
    scenes.film_window(app, SIDE, PHOTO, FILM, show_viewer=False)
    store = app.store()
    kept = store.list_presets(PathPreset)
    for preset in kept:
        store.delete_preset(PathPreset, preset.preset_id)
    root = str(photos.PHOTOS).replace("\\", "/")
    store.save_preset(PathPreset(preset_id="wiki-animals-saved", name=OTHER_NAME, database_name=DATABASE, expanded=[root], selected=[f"{root}/{OTHER}"]))
    try:
        scenes.state(app, "pt_0", depth=DEPTH)
        before = app.open_windows()
        opened = scenes.open_popup(app, "pt_a", SECTION_POPUP, scenes.middle(section(app, "Path")))
        scenes.state(app, "pt_1", opened, depth=DEPTH)
        app.mouse(SECTION_POPUP, *scenes.middle(save_current("pt_a_0")))
        time.sleep(TOAST)
        names = [p.name for p in store.list_presets(PathPreset)]
        if SAVED_NAME not in names:
            raise RuntimeError(f"Save current saved no {SAVED_NAME!r}; the saved folders are {names}")
        saved = scenes.popups(app, "pt_b", SECTION_POPUP, before)
        scenes.state(app, "pt_2", saved, depth=DEPTH)
        app.mouse(SECTION_POPUP, *scenes.middle(preset_row(saved[0][0], OTHER_NAME)))
        time.sleep(TOAST)
        app.idle()
        shown = scenes.popups(app, "pt_c", SECTION_POPUP, before) if app.open_windows() - before else []
        scenes.state(app, "pt_3", shown, depth=DEPTH)
    finally:
        app.close_menus()
        for preset in store.list_presets(PathPreset):
            store.delete_preset(PathPreset, preset.preset_id)
        for preset in kept:
            store.save_preset(preset)


def recent(app: App) -> None:
    """The popup of Recent with this window and WORKSPACES in it: shots/rc_1.png. The profile's own list is put back."""
    if "rc_1" in app.taken:
        return
    scenes.film_window(app, SIDE, PHOTO, FILM, show_viewer=False)
    store = app.store()
    kept = store.load()["slots"]
    now = datetime.now(UTC)

    def listed(raw):
        current = max(kept, key=lambda slot_id: kept[slot_id].get("updated_at", ""))
        raw["slots"] = {current: {**kept[current], "name": "", "updated_at": now.isoformat(), "path": {"database_name": DATABASE, "selected": [f"D:/Photos/{photos.photo(PHOTO).parent.name}"]}}}
        for name, folder, days in WORKSPACES:
            slot = WindowSlot(name=name, path={"database_name": DATABASE, "selected": [f"D:/Photos/{folder}"]}, updated_at=(now - timedelta(days=days, hours=days)).isoformat())
            raw["slots"][slot.slot_id] = slot.to_dict()

    try:
        store.update(listed)
        button = min(main_widgets(app, DEPTH)["_SectionButton"], key=lambda b: b[0])
        opened = scenes.open_popup(app, "rc_a", SECTION_POPUP, scenes.middle(button))
        scenes.state(app, "rc_1", opened, depth=DEPTH)
    finally:
        app.close_menus()
        store.update(lambda raw: raw.update(slots=kept))


def save_current(shot: str) -> list:
    return next(b for b in record(shot)["QPushButton"] if b[4] == "Save current")


def compose() -> None:
    numbered()
    path_film()
    recent_still()


def numbered() -> None:
    """The Toolbar, a mark and a number at each button: 1 to 4 above the upper row, 5 to 11 below the lower one."""
    data = record("tb_0")
    upper, lower = data["WorkspaceToolbarWidget"][0], data["IconButtonBar"][0]
    bar, (ox, _) = around(load("tb_0"), (upper[0], upper[1], upper[2], lower[1] + lower[3] - upper[1]))
    sections = sorted(data["_SectionButton"], key=lambda b: b[0])
    icons = sorted((b for b in data["QPushButton"] if lower[1] <= b[1] + b[3] / 2 < lower[1] + lower[3] and lower[0] <= b[0] < lower[0] + lower[2]), key=lambda b: b[0])
    if len(sections) != 4 or len(icons) != 7:
        raise RuntimeError(f"the Toolbar shows {len(sections)} and {len(icons)} buttons, not 4 and 7")

    def draw(note, box, brace):
        for n, b in enumerate(sections, 1):
            brace(n, "top", 0, b[0] - ox + 3, b[0] + b[2] - ox - 3)
        for n, b in enumerate(icons, 5):
            brace(n, "bottom", bar.height / 2, b[0] - ox + 3, b[0] + b[2] - ox - 3)

    annotate(bar, "toolbar_buttons", 740, draw)


def path_film() -> None:
    """The Toolbar's Path clicked, Save current clicked: Path 1 joins the list; Animals clicked: its folder is shown."""
    film = Layers("pt_0", (0, 0, *FILM), FILM)
    frames = [film.add(f"pt_{k}") for k in range(4)]
    s = Script(film.spot(FILM[0] * 0.62, FILM[1] * 0.72), MOVE, RING)
    s.hold(frames[0], FIRST)
    s.click(frames[0], film.middle(next(b for b in record("pt_0")["_SectionButton"] if b[4] == "Path")))
    s.hold(frames[1], OPENED)
    s.click(frames[1], film.inside("pt_1", save_current("pt_a_0")))
    s.hold(frames[2], STEP)
    s.click(frames[2], film.inside("pt_2", preset_row("pt_b_0", OTHER_NAME)))
    s.hold(frames[3], LAST)
    mouse_film("toolbar_path", film.frames, s.plan, FPS)


def recent_still() -> None:
    film = Layers("rc_1", (0, 0, *RECENT_SIZE), RECENT_SIZE)
    film.add("rc_1")
    for theme in THEMES:
        save(film.frames(theme)[0], f"toolbar_recent{theme}")
