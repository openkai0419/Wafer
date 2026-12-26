"""CommandPlugin: the Widgets menu, whose last submenus come from extensions, with the Video one open."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, menu, record, scene

SHOTS = ["kind_command"]
PATH = ("Widgets", "Video")


def capture(app: App) -> None:
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(scenes.STANDARD, "justified", 90)
    app.idle()
    scenes.main_menu(app, "km", *PATH, tall=True)


def compose() -> None:
    """The menus as they stood on the screen, the deepest submenu in front."""
    rects = record("km")["popups"]
    left, top = min(r[0] for r in rects), min(r[1] for r in rects)
    parts = [(menu(f"km_{k}"), round(G + (r[0] - left) / 2), round(G + (r[1] - top) / 2), 12) for k, r in enumerate(rects)]
    w, h = max(x + im.width / 2 for im, x, _, _ in parts), max(y + im.height / 2 for im, _, y, _ in parts)
    scene("kind_command", round(w + G), round(h + G), parts[::-1])
