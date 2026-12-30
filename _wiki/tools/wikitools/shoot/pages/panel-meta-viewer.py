"""The MetaViewer panel: the rows of its tags narrowed by a word typed into their search field, and the menu of a row. The
tags of TAGS are put on a photo for the shots and taken off again."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import THEMES, Layers, Script, mouse_film, record, save
from wikitools.shoot.pages import metadata
from wikitools.shoot.photos import photo

SHOTS = ["mviewer_search", "mviewer_menu"]
PHOTO = 1093  # its folder, 2025 Flowers, is not in the pictures: they show the MetaViewer alone
TAGS = {"camera": "Film camera", "flower": "rose", "light": "Morning", "place": "Rose garden", "season": "Spring"}
WORD = "ros"
FILM_HEIGHT, MENU_HEIGHT = 330, 300  # CSS px of the MetaViewer in the film, and in the picture of the menu
FPS, FIRST, MOVE, RING, PER_KEY, LAST = 30, 1.2, 0.6, 0.18, 0.25, 2.2  # s: the first picture, a move of the mouse, a click's ring, a letter, the end


def capture(app: App) -> None:
    if "mvm_1" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(metadata.LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photo(PHOTO), wait=2.5)
    app.idle()
    folded = [k for k in (1, 0) if metadata.cards(app)[k][3] >= metadata.FOLDED]
    for k in folded:
        metadata.toggle(app, metadata.cards(app)[k])
    added = set()
    try:
        for key, value in TAGS.items():
            metadata.open_add(app)
            for field, text in (("Type:", metadata.FILM_TAG[0]), ("Key:", key), ("Value:", value)):
                app.op("modal_input", field=field, value=text)
            metadata.save(app)
            added.add(key)
        typing(app)
        menu(app)
    finally:
        app.close_menus()
        take_off(app, added)
        for k in reversed(folded):
            metadata.toggle(app, metadata.cards(app)[k])


def search_field(data: dict) -> list:
    """The search field of the topmost section that has one."""
    section = min(data[metadata.LISTS], key=lambda b: b[1])
    return next(b for b in data["QLineEdit"] if b[:2] == section[:2])


def typing(app: App) -> None:
    """The tags (shots/mvs_0.png), then WORD typed a letter more in each shot (mvs_<k>), and the field cleared again."""
    app.shot("mvs_0")
    app.mouse("MainWindow", *scenes.middle(search_field(record("mvs_0"))))
    for k, letter in enumerate(WORD, 1):
        app.key(letter)
        time.sleep(1)
        app.shot(f"mvs_{k}", settle=False)
    for _ in WORD:
        app.key("Backspace")
    time.sleep(1)


def menu(app: App) -> None:
    """The menu of the first tag, right-clicked: shots/mvm_1.png."""
    opened = scenes.open_popup(app, "mvm_m", scenes.MENU, metadata.first_row(app.geo()), "right")
    scenes.state(app, "mvm_1", opened)
    app.close_menus()


def take_off(app: App, added: set[str]) -> None:
    """Deletes the tags of `added` from the photo; stops at a row that is none of them."""
    for _ in range(len(added)):
        app.mouse("MainWindow", *metadata.first_row(app.geo()), kind="double")
        state = scenes.wait_menu(app)
        key = (state["title"] if state else "").removeprefix("Edit metadata - ")
        if key not in added:
            app.close_menus()
            raise RuntimeError(f"the topmost row is {key!r}, not one of {sorted(added)}; they stay on {photo(PHOTO).name}")
        app.op("modal_click", text="Delete")
        metadata.modal(app, metadata.DELETE_DIALOG[1])
        app.op("modal_click", text="Only from this file")
        time.sleep(2)
        app.idle()
        added.discard(key)


def compose() -> None:
    panel = record("mvs_0")["MetaViewerWidget"][0]
    search_film(panel)
    menu_still(panel)


def search_film(panel: list) -> None:
    size = (panel[2], FILM_HEIGHT)
    film = Layers("mvs_0", (panel[0], panel[1], *size), size)
    frames = [film.add(f"mvs_{k}", popups=False) for k in range(len(WORD) + 1)]
    s = Script(film.spot(panel[0] + size[0] * 0.7, panel[1] + size[1] * 0.8), MOVE, RING)
    s.hold(frames[0], FIRST)
    s.click(frames[0], film.middle(search_field(record("mvs_0"))))
    s.hold(frames[0], PER_KEY)
    for frame in frames[1:]:
        s.hold(frame, PER_KEY)
    s.hold(frames[-1], LAST)
    mouse_film("mviewer_search", film.frames, s.plan, FPS)


def menu_still(panel: list) -> None:
    size = (panel[2], MENU_HEIGHT)
    film = Layers("mvm_1", (panel[0], panel[1], *size), size, grow=True)
    film.add("mvm_1")
    for theme in THEMES:
        save(film.frames(theme)[0], f"mviewer_menu{theme}")
