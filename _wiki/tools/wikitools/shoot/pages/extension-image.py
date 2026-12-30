"""The image extension: the FileViewer showing one photo without the extension and with it, side by side."""

from wikitools.shoot import kept, scenes
from wikitools.shoot.app import App, split
from wikitools.shoot.compose import G, around, load, record, scene
from wikitools.shoot.photos import photo
from wikitools.shoot.sources import rest

SHOTS = ["ext_image_viewer"]
H, V = scenes.H, scenes.V
LAYOUT = split(H, (150, 300, 320), "Folder Tree", split(V, (24, 300), "Search", "GridViewer"), "FileViewer")
VIEWER = "ContentViewerWidget"
PICTURE = (320, 214)  # CSS px of the FileViewer: the shape of the photo, so that no black shows round it
GAP = 24  # CSS px between the two
OWL = 1883  # its feathers show how fine the picture is


def capture(app: App) -> None:
    if "image_off" in app.taken:
        return
    app.at_scale(2.0)
    show(app, "image_on")
    with kept.plugins_switched(app, {"imageloader:ImageFileLoader": False}):
        show(app, "image_off")


def show(app: App, name: str) -> None:
    app.size(*scenes.OUTER)
    scenes.scope(app, LAYOUT, OWL, every_folder=False)
    app.layout(LAYOUT, "justified", 90)
    scenes.fit(app, viewer_part, PICTURE)
    app.open(photo(OWL), select_folder=False)
    rest(app)
    app.shot(name)


def viewer_part(g: dict) -> tuple:
    return tuple(g[VIEWER][0][:4])


def compose() -> None:
    both = [around(load(name), viewer_part(record(name)))[0] for name in ("image_off", "image_on")]
    w, h = PICTURE
    scene("ext_image_viewer", 2 * w + GAP + 2 * G, h + 2 * G, [(im, G + k * (w + GAP), G) for k, im in enumerate(both)])
