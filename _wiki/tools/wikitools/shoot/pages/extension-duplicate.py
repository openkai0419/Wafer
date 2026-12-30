"""The duplicate extension: the copies found among the photos of two folders, whose names differ."""

import shutil
import time

from wikitools.shoot import apart, photos, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, around, load, record, scene
from wikitools.shoot.pages.search import bounds

SHOTS = ["ext_duplicate"]
TRIP, BACKUP = "Trip", "Backup"
FROM, EACH, COPIED = "2025 Mountains", 12, 5  # the photos of TRIP; those of them with a copy in BACKUP
FOLDER = photos.ROOT / "Pictures"  # the source folder of this page alone
KEY = "duplicate.has_duplicate"
SIZE = (678, 330)  # CSS px of the picture: the Folder Tree, the Search and the GridViewer
LAYOUT = split(scenes.H, (150, 520), "Folder Tree", split(scenes.V, (30, 320), "Search", "GridViewer"))
PARTS = ("LazyFolderTreeView", "SearchContainer", "GridView")


def album() -> None:
    """FOLDER anew: EACH photos in TRIP, and COPIED of them in BACKUP under names of its own."""
    shutil.rmtree(FOLDER, ignore_errors=True)
    for name in (TRIP, BACKUP):
        (FOLDER / name).mkdir(parents=True)
    found = sorted((photos.PHOTOS / FROM).glob("photo_*.jpg"), key=photos.number)[:EACH]
    for k, photo in enumerate(found):
        shutil.copy2(photo, FOLDER / TRIP / photo.name)
        if k < COPIED:
            shutil.copy2(photo, FOLDER / BACKUP / f"backup_{k + 1}.jpg")


def capture(app: App) -> None:
    if "dup" in app.taken:
        return
    album()
    with apart.only(app, FOLDER, ("parser:DuplicateParser",), ("duplicate",)):
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(LAYOUT, "justified", 90)
        app.clear_query()
        app.open(next((FOLDER / TRIP).iterdir()), show_viewer=False, wait=2.5)
        app.go("ft.parent_folder", trigger_search=True, collapse=False)
        time.sleep(2)
        scenes.fit(app, part, SIZE)
        app.query([{"filter": "text", "params": {"keys": [KEY], "keywords": "1"}}], sort="size")  # a copy stands beside its photo
        app.top()
        app.shot("dup")


def part(g: dict) -> tuple:
    return bounds([g[name][0][:4] for name in PARTS])


def compose() -> None:
    picture, _ = around(load("dup"), part(record("dup")), SIZE)
    scene("ext_duplicate", SIZE[0] + 2 * G, SIZE[1] + 2 * G, [(picture, G, G)])
