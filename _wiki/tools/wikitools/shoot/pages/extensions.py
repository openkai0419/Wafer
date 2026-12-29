"""Installing extensions: the Plugin Manager with its parts numbered before the install; a plugin turned off and saved,
and Wafer restarting."""

import time

from wikitools.shoot import kept, scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import Dialogs, Script, annotate, load, mouse_film, record, restarting

SHOTS = ["plugin_manager", "plugin_settings"]
FIRST_CARD = "animated"  # the card at the top, whose first plugin the film turns off
FPS, FIRST, MOVE, RING, OPENED, STEP = 30, 1.2, 0.6, 0.18, 0.5, 0.8  # s: the first picture, a move of the mouse, a click's ring, a window just opened, a step's result
DIALOG_TOP = 300  # CSS px from the top of the Plugin Manager to the window its Save opens: over its middle


def capture(app: App) -> None:
    scenes.plugin_manager(app)
    switched_on(app)


def first_plugin(data: dict) -> list:
    """The check box of the first plugin of the first card."""
    card = min(data["extension_card"], key=lambda box: box[1])
    if not any(box[4] == FIRST_CARD and card[1] < box[1] < card[1] + card[3] for box in data["QLabel"]):
        raise RuntimeError(f"the first card of the Plugin Manager is not {FIRST_CARD}")
    row = min((box for box in data["_PluginRow"] if card[1] < box[1] < card[1] + card[3]), key=lambda box: box[1])
    return next(box for box in data["QCheckBox"] if row[1] <= box[1] < row[1] + row[3])


def shoot(app: App, name: str) -> None:
    app.shot(name, "FloatingWindow", depth=scenes.PLUGIN_DEPTH)


def open_manager(app: App, name: str) -> None:
    """The Plugin Manager opened and sized as the films show it: shots/<name>.png."""
    app.at_scale(2.0)
    scenes.show_window(app, "Plugin Manager", "setting.plugin_manager")
    app.size_window("Plugin Manager", *scenes.PLUGIN_MANAGER)
    shoot(app, name)


def click_and_save(app: App, box: list, save: list) -> None:
    """A click on a plugin's check box, then on Save: the call to restart is left open."""
    app.mouse("FloatingWindow", *scenes.middle(box))
    time.sleep(1)
    app.mouse("FloatingWindow", *scenes.middle(save))
    if not scenes.wait_menu(app):
        raise RuntimeError("the Save of the Plugin Manager asked nothing")


def switched_on(app: App) -> None:
    """The first plugin of the first card turned off and saved before the shots, and Wafer restarted; the Plugin Manager
    with it off (shots/ext_0.png), the plugin checked (ext_1) and the call to restart its Save makes (ext_ask). Not Now, and
    Wafer restarted: the plugin is on as before, and no call to restart is left over."""
    if "ext_ask" in app.taken:
        return
    with kept.plugins_kept(app):
        open_manager(app, "ext_on")
        if scenes.is_checked("ext_on", first_plugin(record("ext_on"))):  # off already, if a shoot stopped before turning it on
            click_and_save(app, first_plugin(record("ext_on")), record("ext_on")["save_btn"][0])
            app.op("modal_click", text="Not Now")
            scenes.restart(app)
        open_manager(app, "ext_0")
        box, save = first_plugin(record("ext_0")), record("ext_0")["save_btn"][0]
        if scenes.is_checked("ext_0", box):
            raise RuntimeError("the first plugin is still on")
        app.mouse("FloatingWindow", *scenes.middle(box))
        time.sleep(1)
        shoot(app, "ext_1")
        app.mouse("FloatingWindow", *scenes.middle(save))
        if not scenes.wait_menu(app):
            raise RuntimeError("the Save of the Plugin Manager asked nothing")
        app.shot("ext_ask", "QMessageBox")
        app.op("modal_click", text="Not Now")
        scenes.restart(app)


def compose() -> None:
    installing()
    settings_film()


def settings_film() -> None:
    """The first plugin of the first card, off, checked; Save clicked and Restart in its call: the window closes as Wafer
    restarts."""
    data = record("ext_0")
    im = load("ext_0")
    film = Dialogs("ext_0", (0, 0, im.width / 2, im.height / 2), top=DIALOG_TOP)
    rest = film.spot(im.width / 4, im.height * 0.4)
    s = Script(rest, MOVE, RING)
    before, checked = film.add("ext_0"), film.add("ext_1")
    s.hold(before, FIRST)
    s.click(before, film.middle(first_plugin(data)))
    s.hold(checked, STEP)
    s.click(checked, film.middle(data["save_btn"][0]))
    ask = film.add("ext_1", "ext_ask")
    s.hold(ask, OPENED)
    s.click(ask, film.point_in("ext_ask", next(b for b in record("ext_ask")["QPushButton"] if b[4] == "Restart")))
    restarting(film, s, "ext_1", FPS)
    mouse_film("plugin_settings", film.frames, s.plan, FPS)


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
