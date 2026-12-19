"""Installing extensions: the Plugin Manager with its parts numbered."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load

SHOTS = ["plugin_manager"]


def capture(app: App) -> None:
    scenes.plugin_manager(app)


def compose() -> None:
    im = load("plugin_manager")
    w, h = im.width / 2, im.height / 2

    def draw(note, box):
        rows = (53, 213, 327)
        for y, bw in zip(rows, (88, 69, 65)):
            box(26, y - 4, bw, 28)
        note(1, -30, 190, [(20, y + 10) for y in rows])
        for y in rows:
            box(341, y - 5, 132, 34)
        note(2, w + 28, 190, [(479, y + 12) for y in rows])
        box(5, 686, 91, 41)
        note(3, -22, h + 16, (48, h + 5), k=0.85)

    annotate(im, "plugin_manager", 70, draw)
