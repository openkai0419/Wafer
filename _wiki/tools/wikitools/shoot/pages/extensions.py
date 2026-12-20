"""Installing extensions: the Plugin Manager with its parts numbered."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, record

SHOTS = ["plugin_manager"]


def capture(app: App) -> None:
    scenes.plugin_manager(app)


def compose() -> None:
    """The recommended extensions before they are installed: their names (1) and Install buttons (2), and Restart (3)."""
    im = load("plugin_install")
    data = record("plugin_install")
    w, h = im.width / 2, im.height / 2
    labels = {box[4]: box for box in data["QLabel"]}
    named = [labels[name] for name in scenes.RECOMMENDED]
    buttons = sorted((box for box in data["status_btn"] if box[4] == "Install"), key=lambda box: box[1])

    def draw(note, box):
        names = [(26, y - 5, x + bw + 6 - 26, bh + 10) for x, y, bw, bh, _ in named]
        installs = [(x - 6, y - 5, bw + 12, bh + 10) for x, y, bw, bh, _ in buttons]
        for ring in names + installs:
            box(*ring)
        middle = (names[0][1] + names[-1][1] + names[-1][3]) / 2
        note(1, -30, middle, names, side="left", bend=0.55)
        note(2, w + 28, middle, installs, side="right", bend=0.55)
        x, y, bw, bh, _ = data["restart_btn"][0]
        restart = (x - 6, y - 6, bw + 12, bh + 13)
        box(*restart)
        note(3, -22, h + 16, restart, bend=0.85)

    annotate(im, "plugin_manager", 70, draw)
