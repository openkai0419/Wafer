"""Installing extensions: the Plugin Manager with its parts numbered, before the install and after it."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, record

SHOTS = ["plugin_manager", "plugin_settings"]
FIRST_CARD = "animated"  # the card at the top, whose plugin rows are ringed


def capture(app: App) -> None:
    scenes.plugin_manager(app)


def compose() -> None:
    installing()
    settings()


def settings() -> None:
    """The Plugin Manager as it is: the plugin rows of the first card (1), Default for New Databases (2) and
    Per-Database Assignment (3) of the Collectors tab, and Save (4)."""
    im = load("plugin_manager")
    data = record("plugin_manager")
    w, h = im.width / 2, im.height / 2
    card = min(data["extension_card"], key=lambda box: box[1])
    if not any(box[4] == FIRST_CARD and card[1] < box[1] < card[1] + card[3] for box in data["QLabel"]):
        raise RuntimeError(f"the first card of the Plugin Manager is not {FIRST_CARD}")
    rows = [box for box in data["_PluginRow"] if card[1] < box[1] < card[1] + card[3]]
    defaults = next(box for box in data["QGroupBox"] if box[4] == "Default for New Databases")
    per_db = next(box for box in data["section_header"] if box[4] == "Per-Database Assignment")
    collectors = next(box for box in data["QGroupBox"] if box[4] == "Collectors")

    def draw(note, box, brace):
        left, top = rows[0][0], rows[0][1]
        right = max(x + bw for x, _, bw, _, _ in rows)
        bottom = max(y + bh for _, y, _, bh, _ in rows)
        ring = (left - 2, top - 4, right - left + 4, bottom - top + 8)
        box(*ring)
        note(1, -30, ring[1] + ring[3] / 2 - 15.5, ring, side="left")
        _, y, _, gh, _ = defaults
        brace(2, "right", w, y + 3, y + gh - 3)
        brace(3, "right", w, per_db[1], collectors[1] + collectors[3] - 3)
        x, y, bw, bh, _ = data["save_btn"][0]
        save = (x - 3, y - 3, bw + 6, bh + 6)
        box(*save)
        note(4, x - 24, h + 18, save)

    annotate(im, "plugin_settings", 80, draw)


def installing() -> None:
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
