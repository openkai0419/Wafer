"""The zip extension: the GridViewer with a ZIP file and the photos in it, and the film of one of them opened by a double-click
and the next ones by the ↓ key.

The ZIP file is made from the photos in a source folder of its own (sources.archive), taken off again. Its icon is the one of Windows (sources.ZIP_ICON_CODE)."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import COLUMN, G, KEY_INK, THEMES, Layers, Script, crop, key_cap, load, mouse_film, record
from wikitools.shoot.photos import ROOT
from wikitools.shoot.sources import ZIP_ICON_CODE, archive, helper, rest, source_folder

SHOTS = ["ext_zip_grid", "ext_zip_viewer"]
H, V = scenes.H, scenes.V
FOLDER = ROOT / "Archives"
ZIP = FOLDER / "Zoo" / "zoo.zip"
# the files list by name from the last, so the ZIP file comes before what is in it
INSIDE = {f"animal_{k}.jpg": n for k, n in enumerate((1883, 1970, 1290, 1671, 1202, 1949, 1662), 1)}
GRID_LAYOUT = split(H, (200, 620), "Folder Tree", split(V, (24, 400), "Search", "GridViewer"))
FILM_LAYOUT = split(H, (150, 290, 380), "Folder Tree", split(V, (24, 400), "Search", "GridViewer"), "FileViewer")
GRID_PICTURE, FILM = (560, 300), (COLUMN - 2 * G, 330)  # CSS px
ROW_HEIGHT, FILM_ROW = 140, 90
PICKED = (330, 90)  # CSS px of the window: the photo the film opens, one of the first row (a photo has no widget of its own)
PRESSED = 3  # how often ↓ is pressed
FPS, FIRST, STEP, LAST, KEY_LIT = 30, 1.2, 1.3, 1.8, 0.24  # s


def capture(app: App) -> None:
    if f"zfilm_{PRESSED + 1}" in app.taken:
        return
    archive(ZIP, INSIDE)
    app.at_scale(2.0)
    with helper(app, zip_icon=ZIP_ICON_CODE), source_folder(app, FOLDER):
        app.size(*scenes.OUTER)
        app.layout(GRID_LAYOUT, "justified", ROW_HEIGHT)
        app.clear_query()
        app.open(ZIP, show_viewer=False)
        scenes.fit(app, lambda g: g["GridView"][0][:4], GRID_PICTURE)
        app.go("grid.clear_selection")
        app.top()
        rest(app)
        app.shot("zgrid")
        film_shots(app)


def film_part(g: dict) -> tuple:
    x, (vx, vy, vw, vh) = g["GridView"][0][0], g["ContentViewerWidget"][0][:4]
    return x, vy, vx + vw - x, vh


def film_shots(app: App) -> None:
    """The window before (shots/zfilm_0.png), with the photo of a double-click (zfilm_1) and after each ↓ (zfilm_2...)."""
    app.size(*scenes.OUTER)
    app.layout(FILM_LAYOUT, "justified", FILM_ROW)
    app.open(ZIP)
    scenes.fit(app, film_part, FILM)
    app.go("grid.clear_selection")
    app.top()
    rest(app)
    scenes.state(app, "zfilm_0")
    app.mouse("MainWindow", *PICKED, kind="double")
    rest(app)
    scenes.state(app, "zfilm_1")
    for k in range(PRESSED):
        app.go("fv.next_file")
        rest(app, 1.5)
        scenes.state(app, f"zfilm_{k + 2}")


def compose() -> None:
    grid = record("zgrid")["GridView"][0][:4]
    crop(load("zgrid"), "ext_zip_grid", grid)
    film()


def film() -> None:
    layers = Layers("zfilm_0", film_part(record("zfilm_0")), FILM)
    frames = [layers.add(f"zfilm_{k}") for k in range(PRESSED + 2)]
    x, y = PICKED
    script = Script(layers.spot(x + 60, y + 90))
    script.hold(frames[0], FIRST)
    script.click(frames[0], layers.spot(x, y), times=2)
    script.hold(frames[1], STEP)
    for k in frames[2:]:
        script.plan.append(script.plan[-1]._replace(frame=k, seconds=KEY_LIT, lit=True, click=False))
        script.hold(k, STEP)
    script.hold(frames[-1], LAST - STEP)
    caps = {theme: {lit: key_cap("↓", lit, *KEY_INK[theme]) for lit in (False, True)} for theme in THEMES}

    def key(frame, theme, move, j, m):
        cap = caps[theme][move.lit]
        frame.paste(cap, ((frame.width - cap.width) // 2, (G + FILM[1] + 13) * 2), cap)

    mouse_film("ext_zip_viewer", layers.frames, script.plan, FPS, key)
