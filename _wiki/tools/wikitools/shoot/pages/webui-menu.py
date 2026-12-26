"""The WebUI's own settings: the menu of the list's ☰ button and the menu of the ☰ button while a file shows."""

from wikitools.shoot.app import App
from wikitools.shoot.compose import crop, load, record
from wikitools.shoot.webfilm import opened, snap

SHOTS = ["web_menu", "web_viewer_menu"]
FOLDER = "2025 Mountains"
SIZE = (880, 560)  # CSS px of the browser: wide enough for the toolbar to stay on one row
PHOTO = "#grid-canvas .cell[title^='photo_'] >> nth=0"
AROUND = 24  # CSS px of the screen kept round a menu


def capture(app: App) -> None:
    with opened(app, SIZE, folder=FOLDER) as page:
        page.locator("#toolbar-menu").click()
        page.wait_for_timeout(800)
        snap(app, page, "web_menu_shot", popup="#toolbar-menu-popup", button="#toolbar-menu")
        page.locator("#toolbar-menu").click()
        page.wait_for_timeout(500)
        page.locator(PHOTO).click()
        page.wait_for_timeout(1500)
        page.locator("#viewer-menu").click()
        page.wait_for_timeout(800)
        snap(app, page, "web_viewer_menu_shot", popup="#viewer-menu-popup", button="#viewer-menu", close="#viewer-close")


def compose() -> None:
    for name in SHOTS:
        shot = f"{name}_shot"
        boxes = record(shot)["boxes"]
        crop(load(shot), name, around(*boxes.values()))


def around(*boxes: list[float]) -> tuple[float, float, float, float]:
    """The box holding every box, AROUND px wider on each side."""
    left = min(b[0] for b in boxes) - AROUND
    top = min(b[1] for b in boxes) - AROUND
    right = max(b[0] + b[2] for b in boxes) + AROUND
    bottom = max(b[1] + b[3] for b in boxes) + AROUND
    return left, top, right - left, bottom - top
