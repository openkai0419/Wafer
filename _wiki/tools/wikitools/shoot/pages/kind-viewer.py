"""ViewerPlugin: the window with the three panels side by side that the view page also uses, the FileViewer ringed."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, record, small

SHOTS = ["kind_viewer"]
WIDTH = 640  # the window as the section shows it, CSS px
RING = 4  # how far the ring stands out of the FileViewer, CSS px


def capture(app: App) -> None:
    scenes.view_main(app)


def compose() -> None:
    shot = load("view_main")
    im = small(shot, WIDTH)
    k = im.width / shot.width  # the shot's CSS px to the small picture's CSS px
    x, y, w, h = (v * k for v in record("view_main")["ContentViewerWidget"][0][:4])

    def draw(note, box):
        box(x - RING, y - RING, w + 2 * RING, h + 2 * RING)

    annotate(im, "kind_viewer", 500, draw)
