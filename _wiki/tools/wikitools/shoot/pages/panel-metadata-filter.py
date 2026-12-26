"""The Metadata Filter: its window with a key chosen, its parts numbered."""

import time

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, load, record
from wikitools.shoot.pages import metadata

SHOTS = ["mfilter_screen"]
SIZE = (1356, 1000)  # screen px: the text column less its mat, at the scale of 2
CHOSEN = 1  # the key whose values it shows, from the top


def capture(app: App) -> None:
    if "mfp_1" in app.taken:
        return
    metadata.main_view(app)
    metadata.close_filter(app)
    try:
        scenes.show_window(app, metadata.FILTER, "setting.metadata_filter")
        app.size_window(metadata.FILTER, *SIZE)
        metadata.floating(app, "mfp_0")
        metadata.click_in(app, metadata.tab(record("mfp_0"), metadata.FILTER_TAB))
        metadata.floating(app, "mfp_t")
        keys = sorted((b for b in record("mfp_t")["QTreeItem"] if b[4].split("\t")[-1]), key=lambda b: b[1])
        x, y, w, h = keys[CHOSEN][:4]
        app.mouse("FloatingWindow", x + w // 2 if w > 60 else x + 60, y + h // 2)
        time.sleep(1.5)
        app.idle()
        metadata.floating(app, "mfp_1")
    finally:
        metadata.close_filter(app)


def compose() -> None:
    """The window, its parts numbered: the tabs above it, the values at its right, Save and Revert below, the rest at its left."""
    data, im = record("mfp_1"), load("mfp_1")
    width, height = im.width / 2, im.height / 2
    tabs = data["QTabBarTab"]
    mode, search, table = (data[name][0][:4] for name in ("QComboBox", "QLineEdit", "QTableWidget"))
    label = next(b for b in data["QLabel"] if b[4] == "Filter Mode:")
    tree = data["QTreeWidget"][0][:4]
    check, save, revert = (metadata.button("mfp_1", text) for text in ("Check All", "Save", "Revert"))

    def draw(note, box, brace):
        brace(1, "top", 0, tabs[0][0] + 3, min(width, tabs[-1][0] + tabs[-1][2]) - 3)
        note(2, -30, mode[1] + mode[3] / 2 - 15.5, (label[0], mode[1], mode[0] + mode[2] - label[0], mode[3]))
        note(3, width + 30, check[1] + check[3] / 2 - 15.5, tuple(check[:4]))
        note(4, -30, search[1] + search[3] / 2 - 15.5, tuple(search))
        brace(5, "left", 0, tree[1] + 3, tree[1] + tree[3] - 3)
        brace(6, "right", width, table[1] + 3, table[1] + table[3] - 3)
        brace(7, "bottom", height, min(save[0], revert[0]) + 3, max(save[0] + save[2], revert[0] + revert[2]) - 3)

    annotate(im, "mfilter_screen", 760, draw)
