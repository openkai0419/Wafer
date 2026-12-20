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
        names = [(26, y - 4, bw, 28) for y, bw in zip(rows, (88, 69, 65))]
        states = [(341, y - 5, 132, 34) for y in rows]
        for ring in names + states:
            box(*ring)
        note(1, -30, 190, names)
        note(2, w + 28, 190, states)
        restart = (5, 686, 91, 41)
        box(*restart)
        note(3, restart[0] + restart[2] + 4, h + 18, restart)

    annotate(im, "plugin_manager", 70, draw)
