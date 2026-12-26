"""PanelPlugin: the Panel Menu, the panels that extensions add marked below its Plugin."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import annotate, menu, record
from wikitools.shoot.pages import layout

SHOTS = ["kind_panel"]
RIM = 2  # CSS px compose.menu() cuts off a menu's left and top


def capture(app: App) -> None:
    if "kp_m_0" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, "justified", 90)
    app.idle()
    layout.panel_menu(app, "kp_m")
    app.close_menus()


def compose() -> None:
    im = menu("kp_m_0")
    items = sorted((b for boxes in record("kp_m_0").values() if isinstance(boxes, list) for b in boxes if isinstance(b, list) and len(b) > 4), key=lambda b: b[1])
    first, last = scenes.menu_item("kp_m_0", "Plugin"), items[-1]

    def draw(note, box, brace):
        brace(None, "right", im.width / 2, first[1] - RIM + 2, last[1] + last[3] - RIM - 2)

    annotate(im, "kind_panel", 990, draw)
