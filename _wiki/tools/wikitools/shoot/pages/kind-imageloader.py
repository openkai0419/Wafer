"""LoaderPlugin: the window with the GridViewer on the left and the FileViewer on the right, each marked along its edge."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import annotate, record
from wikitools.shoot.frame import TALL, viewer

SHOTS = ["kind_imageloader"]
WIDTH = 640  # the window as the section shows it, CSS px
INSET = 3  # how far a ] keeps in from the top and bottom of its panel, CSS px
LAYOUT = split(scenes.H, (480, 480), split(scenes.V, (24, 560), "Search", "GridViewer"), "FileViewer")
TOUCAN = 1970  # a parrot in bright colors


def capture(app: App) -> None:
    if "loader_window" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    scenes.scope(app, LAYOUT, TOUCAN, every_folder=False)
    app.layout(LAYOUT, "masonry", 150)
    app.top()
    app.shot("loader_window")


def compose() -> None:
    data = record("loader_window")
    im = viewer("loader_window", WIDTH)
    k = WIDTH / data["MainWindow"][0][2]  # the shot's CSS px to the picture's

    def draw(note, box, brace):
        for n, (side, edge, widget) in enumerate((("left", 0, "GridView"), ("right", im.width / 2, "ContentViewerWidget")), 1):
            y, h = data[widget][0][1] * k + round(TALL["viewer"] * k), data[widget][0][3] * k
            brace(n, side, edge, y + INSET, y + h - INSET)

    annotate(im, "kind_imageloader", 520, draw)
