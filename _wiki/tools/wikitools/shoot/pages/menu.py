"""Using the menu: the menu opened by its button, and Widgets opened from it."""

from wikitools.shoot import pen, scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import G, annotate, load, menu, menus_with_ring, popup_over
from wikitools.shoot.photos import photo

SHOTS = ["menu", "menu_choose"]
CORNER = (0, 0, 1040, 560)  # the top left of the window, 2x px
MENU_AT = (56, 112)  # where the menu stands over the corner, 2x px
MANAGER_GROUP = 321 - 4  # the height of the Manager group of the Widgets menu, 2x px
WIDGETS_DROP = 144  # how far the Widgets menu stands below the top of the menu, 2x px


def capture(app: App) -> None:
    if "menu_root" not in app.taken:
        app.at_scale(2.0)
        app.size(*scenes.OUTER)
        app.layout(scenes.STANDARD, dormant=False)
        app.clear_query()
        app.open(photo(18))
        app.idle()
        app.shot("m_button")
        app.mouse("MainWindow", *scenes.MENU_BUTTON)
        if not scenes.wait_menu(app):
            raise RuntimeError("the menu button opened no menu")
        app.shot("menu_root", scenes.MENU)
        app.close_menus()
    scenes.main_menu(app, "wmenu", "Widgets", keys=("Right",))


def compose() -> None:
    window = popup_over(load("m_button").crop(CORNER), menu("menu_root"), *MENU_AT)

    def draw(note, box):
        ring = (3, 34, 31, 27)
        box(*ring)
        note(None, -50, ring[1] + ring[3] / 2 - 15.5, ring)

    annotate(window, "menu", 400, draw)
    a, b = menu("wmenu_1"), menu("wmenu_0")
    b = b.crop((0, 0, b.width, MANAGER_GROUP))
    pb = (G * 2 + a.width + 12, G * 2 + WIDGETS_DROP)

    def ring(p):
        pen.loop(p, pb[0] / 2 + 26, pb[1] / 2 + 21, 100, 22, 230)

    size = ((a.width + b.width) // 2 + 6 + 2 * G, (WIDGETS_DROP + b.height) // 2 + 8 + 2 * G)
    menus_with_ring("menu_choose", [(a, (G * 2, G * 2)), (b, pb)], size, ring, 230)
