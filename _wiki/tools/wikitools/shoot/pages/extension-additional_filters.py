"""The additional_filters extension: the film of a Datetime row that narrows the files to one year, over files of its own dates
(ALBUM) that the shoot adds and takes away, and the film of a pattern typed into a Regex row."""

import os
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from wikitools.shoot import photos, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import Layers, Script, list_row, mouse_film, record
from wikitools.shoot.pages.folders import settings
from wikitools.shoot.pages.search import bounds, search_tools

SHOTS = ["ext_filters_datetime", "ext_filters_regex"]
H, V = scenes.H, scenes.V
FILM = (678, 400)  # CSS px of a film: the Search and the GridViewer below it, the text column less its mat
LAYOUT = split(H, (170, 700), "Folder Tree", split(V, (60, 400), "Search", "GridViewer"))
PARTS = ("SearchContainer", "GridView")
ALBUM = photos.ROOT / "Album"  # a source folder of this page alone
YEARS = {"2023 Animals": 2023, "2024 Food": 2024, "2025 Flowers": 2025}  # its folders, copied from the Photos folder, and the year their files are of
EACH, RECENT = 8, 5  # files of each folder; files of the last days, in one more folder
RECENT_FROM, RECENT_TO = "2025 Mountains", "New"
MODES = ("Last", "Between")
YEAR = ("2024/01/01", "2024/12/31")
PATTERN = "photo_10[1-3]"  # photo_1010 to photo_1039
FPS, FIRST, MOVE, RING, OPENED, STEP, PER_KEY, LAST = 30, 1.2, 0.6, 0.18, 0.5, 1.3, 0.16, 2.2  # s


@contextmanager
def source(app: App, folder: Path) -> Iterator[None]:
    """`folder`, which the caller filled, as a source folder beside the photos while Wafer runs; then taken off and deleted."""
    app.stop()
    settings().remove_parent_folder(str(folder))  # left by a shoot that was stopped
    if not settings().add_parent_folder(str(folder)):
        raise RuntimeError(f"could not add {folder}")
    try:
        app.start(app.scale)
        app.idle()
        yield
    finally:  # the Viewer last: the shots may have stopped because it hangs
        settings().remove_parent_folder(str(folder))
        shutil.rmtree(folder, ignore_errors=True)
        app.close_menus()


def album() -> None:
    """ALBUM anew: EACH photos of each folder, modified on days of its year, and RECENT ones of the last days."""
    shutil.rmtree(ALBUM, ignore_errors=True)
    for name, year in YEARS.items():
        copies(name, name, [datetime(year, 1 + k, 10, 12) for k in range(EACH)])
    copies(RECENT_FROM, RECENT_TO, [datetime.now() - timedelta(days=1 + k) for k in range(RECENT)])


def copies(origin: str, name: str, dates: list[datetime]) -> None:
    folder = ALBUM / name
    folder.mkdir(parents=True)
    found = sorted((photos.PHOTOS / origin).glob("photo_*.jpg"), key=photos.number)[: len(dates)]
    for photo, date in zip(found, dates, strict=True):
        copied = Path(shutil.copy2(photo, folder / photo.name))
        os.utime(copied, (date.timestamp(), date.timestamp()))


def capture(app: App) -> None:
    pattern(app)
    dates(app)


def part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in PARTS])


def window(app: App, photo: Path) -> None:
    """The folder that holds the folder of `photo` chosen, its files under the Search, FILM large."""
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(LAYOUT, "justified", 90)
    app.clear_query()
    app.open(photo, show_viewer=False, wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    scenes.fit(app, part, FILM)


def step(app: App, name: str, bars: list[dict]) -> None:
    app.query(bars)
    app.top()
    scenes.state(app, name)


def add_menu(app: App, name: str, bars: list[dict]) -> None:
    """The files under `bars` with the menu of the + open."""
    app.query(bars)
    app.top()
    opened = scenes.open_popup(app, f"{name}_menu", scenes.MENU, scenes.middle(search_tools(app.geo())[-2]))
    scenes.state(app, name, opened)
    scenes.shut(app)


def text() -> dict:
    return {"filter": "text", "params": {}}


def dates(app: App) -> None:
    """The + and its menu (shots/dt_0.png), the Datetime row it adds (dt_1), the list of its Last box (dt_2), Between chosen
    (dt_3), the first day of YEAR in the left date (dt_4), its last day in the right one (dt_5)."""
    if "dt_5" in app.taken:
        return
    album()
    with source(app, ALBUM):
        window(app, next((ALBUM / "2024 Food").iterdir()))

        def row(**params) -> list[dict]:
            return [text(), {"filter": "date_range", "op": "AND", "params": {"target_key": "modified", **params}}]

        add_menu(app, "dt_0", [text()])
        step(app, "dt_1", row(mode="preset", preset_value=7, preset_unit="days", preset_ref="today"))
        opened = scenes.open_popup(app, "dt_list", scenes.COMBO_LIST, scenes.middle(mode_box(app.geo())))
        scenes.state(app, "dt_2", opened)
        scenes.shut(app)
        step(app, "dt_3", row(mode="range", range_from="today", range_to=""))
        step(app, "dt_4", row(mode="range", range_from=YEAR[0], range_to=""))
        step(app, "dt_5", row(mode="range", range_from=YEAR[0], range_to=YEAR[1]))
        app.clear_query()


def mode_box(g: dict) -> list:
    """The box Last or Between of the Datetime row: the first plain box right of its key."""
    key = g["_SectionCombo"][0]
    return min((b for b in g["QComboBox"] if b[0] > key[0] and abs(b[1] - key[1]) < 8), key=lambda b: b[0])


def pattern(app: App) -> None:
    """The + and its menu (shots/rx_0.png), the Regex row it adds (rx_1), then PATTERN typed one letter more in each shot
    (rx_t<k>)."""
    if f"rx_t{len(PATTERN)}" in app.taken:
        return
    window(app, photos.photo(26))

    def row(typed: str) -> list[dict]:
        return [text(), {"filter": "regex", "op": "AND", "params": {"keys": ["path"], "pattern": typed, "ignore_case": False}}]

    add_menu(app, "rx_0", [text()])
    step(app, "rx_1", row(""))
    for k in range(1, len(PATTERN) + 1):
        step(app, f"rx_t{k}", row(PATTERN[:k]))
    app.clear_query()


def compose() -> None:
    date_film()
    regex_film()


def begin(first: str) -> tuple[Layers, Script]:
    film = Layers(first, part(record(first)), FILM)
    x, y, w, h = film.box
    return film, Script(film.spot(x + w * 0.45, y + h * 0.7), MOVE, RING)


def added(film: Layers, s: Script, first: str, item: str) -> tuple[int, int]:
    """The film's start: the + of the picture `first` clicked, then the item of its menu; the pictures before the menu and
    where the mouse rested."""
    rest = s.here
    before, listed = film.add(first, "before", popups=False), film.add(first)
    s.hold(before, FIRST)
    s.click(before, film.middle(search_tools(record(first))[-2]))
    s.hold(listed, OPENED)
    s.click(listed, film.inside(first, scenes.menu_item(f"{first}_menu_0", item)))
    return before, rest


def removed(film: Layers, s: Script, last: str, before: int, rest: tuple[int, int]) -> None:
    """The film's end: the x of the last row clicked, and the files are as at the start."""
    s.click(film.frame_of(last), film.middle(search_tools(record(last))[-1]))
    s.hold(before, OPENED)
    s.go(before, rest)


def date_film() -> None:
    film, s = begin("dt_0")
    before, rest = added(film, s, "dt_0", "Datetime")
    last, listed, between, since, year = (film.add(f"dt_{k}") for k in range(1, 6))
    s.hold(last, STEP)
    s.click(last, film.middle(mode_box(record("dt_1"))))
    s.hold(listed, OPENED)
    s.click(listed, film.inside("dt_2", list(list_row("dt_list_0", MODES, "Between"))))
    s.hold(between, STEP)
    left, right = sorted((b for b in record("dt_3")["_DateInput"]), key=lambda b: b[0])[-2:]
    s.click(between, film.middle(left))
    s.hold(between, OPENED)
    s.hold(since, STEP)
    s.click(since, film.middle(right))
    s.hold(since, OPENED)
    s.hold(year, LAST)
    removed(film, s, "dt_5", before, rest)
    mouse_film("ext_filters_datetime", film.frames, s.plan, FPS)


def regex_film() -> None:
    film, s = begin("rx_0")
    before, rest = added(film, s, "rx_0", "Regex")
    empty = film.add("rx_1")
    s.hold(empty, OPENED)
    field = max(record("rx_1")["QLineEdit"], key=lambda b: b[1])
    s.click(empty, film.middle(field))
    s.hold(empty, OPENED)
    for k in range(1, len(PATTERN) + 1):
        s.hold(film.add(f"rx_t{k}"), PER_KEY)
    s.hold(film.frame_of(f"rx_t{len(PATTERN)}"), LAST)
    removed(film, s, f"rx_t{len(PATTERN)}", before, rest)
    mouse_film("ext_filters_regex", film.frames, s.plan, FPS)
