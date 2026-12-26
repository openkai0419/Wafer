"""The animated extension: the film of animated pictures playing in the GridViewer's cells, and the film of the FileViewer
playing one.

The pictures are made from the photos (sources.animate) in a source folder of their own, taken off again. They never stand
still, so the shots give the places only, and the films lay the frames of the files there, as Wafer draws them."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import COLUMN, G, THEMES, around, load, mat, poster, record, video
from wikitools.shoot.photos import ROOT
from wikitools.shoot.sources import FRAME_MS, LOOP, animate, animation_frames, rest, source_folder

SHOTS = ["ext_animated_grid", "ext_animated_viewer"]
H, V = scenes.H, scenes.V
FOLDER = ROOT / "Motion"
# the file: the photo it is made of, how it moves (sources.MOTIONS), its size
SEA = {
    "turtle": (1662, "sway", (720, 480)),
    "jellyfish": (1730, "bob", (720, 480)),
    "dolphins": (1691, "circle", (640, 480)),
    "medusa": (1220, "near", (720, 480)),
    "fish": (1786, "circle", (720, 480)),
    "bear": (1075, "sway", (640, 480)),
}
RUN = ("dog", (1949, "sway", (960, 640)))  # of the FileViewer's film
GRID_LAYOUT = split(H, (200, 620), "Folder Tree", split(V, (24, 400), "Search", "GridViewer"))
VIEWER_LAYOUT = split(H, (260, 620), split(V, (24, 400), "Search", "GridViewer"), "FileViewer")
CELL, PLAYER = "AnimatedCellWidget", "AnimatedViewerWidget"
ROW_HEIGHT = 140
GRID_PICTURE = (COLUMN - 2 * G, 330)  # CSS px: as wide as a film of the text column allows
VIEWER_PICTURE = (600, 400)  # the shape of the picture, so that it fills the panel
FPS, LOOPS = 30, 2  # the film ends where the pictures' loops do, so it goes on without a jump


def file(folder: str, name: str):
    return FOLDER / folder / f"{name}.webp"


def capture(app: App) -> None:
    if "aview" in app.taken:
        return
    for name, made in SEA.items():
        animate(file("Sea", name), *made)
    animate(file("Dog", RUN[0]), *RUN[1])
    app.at_scale(2.0)
    with source_folder(app, FOLDER):
        grid_shot(app)
        viewer_shot(app)


def grid_shot(app: App) -> None:
    app.size(*scenes.OUTER)
    app.layout(GRID_LAYOUT, "justified", ROW_HEIGHT)
    app.clear_query()
    app.open(file("Sea", "turtle"), show_viewer=False)
    scenes.fit(app, lambda g: g["GridView"][0][:4], GRID_PICTURE)
    app.go("grid.clear_selection")
    rest(app)
    app.shot("agrid", settle=False)
    if len(record("agrid")[CELL]) != len(SEA):
        raise RuntimeError(f"the GridViewer shows {len(record('agrid')[CELL])} animated pictures, not {len(SEA)}")


def viewer_shot(app: App) -> None:
    app.size(*scenes.OUTER)
    app.layout(VIEWER_LAYOUT, "justified", ROW_HEIGHT)
    app.open(file("Dog", RUN[0]))
    scenes.fit(app, lambda g: g[PLAYER][0][:4], VIEWER_PICTURE)
    rest(app)
    app.shot("aview", settle=False)


def compose() -> None:
    grid = record("agrid")
    names = sorted(SEA, reverse=True)  # the GridViewer lists by name from the last
    cells = sorted(grid[CELL], key=lambda b: (round(b[1]), b[0]))
    film("ext_animated_grid", "agrid", grid["GridView"][0][:4], [(file("Sea", n), c[:4], True) for n, c in zip(names, cells, strict=True)])
    box = record("aview")[PLAYER][0][:4]
    film("ext_animated_viewer", "aview", box, [(file("Dog", RUN[0]), box, False)])


def film(name: str, shot: str, box: tuple, players: list[tuple]) -> None:
    """The part `box` of the shot with each player (file, its box, whether it fills it) playing."""
    window, (ox, oy) = around(load(shot), box)
    laid = [(animation_frames(path, (round(w * 2), round(h * 2)), cover), (round((x - ox) * 2), round((y - oy) * 2))) for path, (x, y, w, h), cover in players]
    for theme in THEMES:
        with video(f"{name}{theme}", (window.width + G * 4, window.height + G * 4), fps=FPS) as write:
            for n in range(round(LOOPS * LOOP * FPS)):
                for frames, at in laid:
                    window.paste(frames[int(n / FPS * 1000 / FRAME_MS) % len(frames)], at)
                frame = mat(window, theme)
                if n == 0:
                    poster(frame, f"{name}{theme}")
                write(frame)
