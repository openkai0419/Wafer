"""OverlayPlugin: a GridViewer whose files carry marks, shown as badges at the top left of their cells. The marks are made for
the shot and taken off again (sources.helper)."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import crop, load, record
from wikitools.shoot.photos import number, photo
from wikitools.shoot.sources import helper, rest

SHOTS = ["kind_overlay"]
LAYOUT = split(scenes.H, (200, 620), "Folder Tree", split(scenes.V, (24, 400), "Search", "GridViewer"))
PICTURE = (560, 300)  # CSS px
ROW_HEIGHT = 140
FLOWER = 1846  # its folder is in the GridViewer
KINDS = [["Favorite", "#ff5a5f", "heart"], ["Print", "#ffc83d", "star"], ["Shared", "#4aa8ff", "circle"]]
MARKED = {0: ("Favorite",), 1: ("Favorite", "Print"), 3: ("Shared",), 4: ("Print",), 6: ("Favorite", "Print", "Shared")}  # the k-th file: its marks


def capture(app: App) -> None:
    if "marked" in app.taken:
        return
    listed = sorted(photo(FLOWER).parent.glob("photo_*.jpg"), key=number, reverse=True)  # as the GridViewer lists them
    files = [[listed[k].as_posix(), name] for k, names in MARKED.items() for name in names]
    app.at_scale(2.0)
    with helper(app):
        app.size(*scenes.OUTER)
        app.layout(LAYOUT, "justified", ROW_HEIGHT)
        app.clear_query()
        app.open(photo(FLOWER), show_viewer=False)
        scenes.fit(app, lambda g: g["GridView"][0][:4], PICTURE)
        app.go("grid.clear_selection")
        app.top()
        app.go("shoot.mark", kinds=KINDS, files=files)  # not right after the start, when the Indexer may not hear of it
        try:
            rest(app, 4)
            app.shot("marked")
        finally:
            app.go("shoot.unmark", kinds=KINDS, files=files)
            rest(app, 4)


def compose() -> None:
    crop(load("marked"), "kind_overlay", record("marked")["GridView"][0][:4])
