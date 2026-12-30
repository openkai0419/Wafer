"""Showing the WebUI on other devices: the film of Settings, Host and Save & Restart, the WebUI on a phone, and the WebUI
Settings dialog. Save & Restart is not pressed: it would open the shooting WebUI to the network and ask the firewall; the film
draws the restart as the windows fading (compose.restarting), and the dialog is cancelled."""

import time

from wikitools.shoot.app import App
from wikitools.shoot.compose import G, Dialogs, Script, crop, load, mouse_film, record, restarting, scene
from wikitools.shoot.frame import TALL, phone
from wikitools.shoot.webfilm import PHONE, PHONE_CUT, WINDOW, opened, readdress, rename_host, snap, webui_window

SHOTS = ["webui_allow", "webui_phone", "webui_settings"]
FILM_WINDOW = (1240, 1060)  # screen px of the WebUI window, frame included: tall enough for the dialog with All interfaces
DIALOG = "QDialog"
HOST_ALL = "All interfaces (0.0.0.0)"
PHONE_W = 240  # CSS px of the phone's screen on the page
FPS, FIRST, OPENED, SHOWN = 30, 1.2, 0.8, 1.2


def capture(app: App) -> None:
    target = webui_window(app, FILM_WINDOW)
    app.shot("wa_0", WINDOW, process=target)
    readdress("wa_0")
    app.op("click", process=target, target="Settings")
    time.sleep(1.5)
    try:
        app.shot("wa_dlg0", DIALOG, process=target)
        app.op("modal_input", process=target, field="QComboBox", value=HOST_ALL)
        time.sleep(0.8)
        app.shot("wa_dlg1", DIALOG, process=target)
        rename_host("wa_dlg1")
    finally:
        app.op("modal_click", process=target, text="Cancel")
        time.sleep(0.5)
    with opened(app, PHONE, mobile=True, folder="2025 Mountains") as page:
        snap(app, page, "wp_phone")


def compose() -> None:
    allow_film()
    crop(load("wa_dlg0"), "webui_settings", (0, 0, *record("wa_dlg0")[DIALOG][0][2:4]))
    phone_still()


def button(shot: str, text: str) -> list:
    return next(b[:4] for b in record(shot)["QPushButton"] if b[4].replace("&&", "&") == text)


def allow_film() -> None:
    """The window; Settings clicked: the dialog; Host clicked: All interfaces chosen (its list is left out); Save & Restart
    clicked: the window fades as the WebUI restarts."""
    im = load("wa_0")
    film = Dialogs("wa_0", (0, 0, im.width / 2, im.height / 2), top=40)
    s = Script(film.spot(im.width / 2 * 0.7, im.height / 2 * 0.8))
    window, local, every = film.add("wa_0"), film.add("wa_0", "wa_dlg0"), film.add("wa_0", "wa_dlg1")
    s.hold(window, FIRST)
    s.click(window, film.middle(button("wa_0", "Settings")))
    s.hold(local, OPENED)
    s.click(local, film.point_in("wa_dlg0", record("wa_dlg0")["QComboBox"][0][:4]))
    s.hold(every, SHOWN)
    s.click(every, film.point_in("wa_dlg1", button("wa_dlg1", "Save & Restart")))
    restarting(film, s, "wa_0", FPS)
    mouse_film("webui_allow", film.frames, s.plan, FPS)


def phone_still() -> None:
    shot = load("wp_phone")
    body = phone(shot, PHONE[0], PHONE_W, round((PHONE[1] + TALL["phone"]) * PHONE_W / PHONE[0]) + PHONE_CUT)
    scene("webui_phone", body.width // 2 + 2 * G, body.height // 2 + 2 * G, [(body, G, G, 44)])
