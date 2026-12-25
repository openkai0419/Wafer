"""Films and pictures of the WebUI, and the Wafer WebUI window. Chromium (Playwright) opens the WebUI of the shooting profile in a desktop browser or a
phone; each step is shot whole with the boxes of the parts the film points at (shots/<name>.json "boxes", CSS px of the
viewport). Composing lays the steps on the mat with the arrow of the mouse over them, or, on a phone, a fingertip."""

import json
import socket
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from PIL import Image, ImageDraw
from playwright.sync_api import Page, sync_playwright

from wikitools.shoot import scenes
from wikitools.shoot.app import App, top_windows
from wikitools.shoot.compose import G, PATH_FONT, PATH_SIZE, SHOTS, THEMES, Move, click_ring, font, load, mat, poster, record, video
from wikitools.shoot.frame import TALL, phone

PC = (678, 420)  # CSS px of the desktop viewport of a film: the widest the text column takes, mat included
PHONE = (320, 560)  # CSS px of the phone's viewport
PHONE_RIM = 10  # 2x px of the phone's body round its screen (frame.phone)
PHONE_CUT = 10  # CSS px frame.phone takes off the height it is given
FINGER = 22  # 2x px: the radius of the fingertip drawn where a finger touches the phone
WAIT = 1500  # ms after a step for the WebUI to draw it


@contextmanager
def opened(app: App, size: tuple[int, int] = PC, mobile: bool = False, folder: str | None = None) -> Iterator[Page]:
    """The WebUI in a fresh browser of `size` (scenes.web_page); a phone's folder list is closed after `folder` opens."""
    url = app.webui()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield scenes.web_page(browser, url, *size, mobile, folder, mobile)
        finally:
            browser.close()


def box(page: Page, selector: str) -> list[float]:
    b = page.locator(selector).first.bounding_box()
    if b is None:
        raise RuntimeError(f"{selector} is not shown")
    return [b["x"], b["y"], b["width"], b["height"]]


def ring(*parts, side: float = 6) -> tuple[float, float, float, float]:
    """A loop around one part, or around several side by side, a little larger than they are (CSS px). A smaller
    `side` keeps the loops of parts packed in a row apart."""
    x, y = min(b[0] for b in parts), min(b[1] for b in parts)
    right, bottom = max(b[0] + b[2] for b in parts), max(b[1] + b[3] for b in parts)
    return x - side, y - 5, right - x + 2 * side, bottom - y + 10


def snap(app: App, page: Page, name: str, **parts: str) -> None:
    """shots/<name>.png of the whole viewport and shots/<name>.json: what scenes.web_record keeps, plus the boxes of `parts`
    (key: CSS selector, the first shown)."""
    page.screenshot(path=str(SHOTS / f"{name}.png"))
    data = scenes.web_record(page, page.viewport_size["width"])
    data["boxes"] = {key: box(page, selector) for key, selector in parts.items()}
    (SHOTS / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    app.taken.add(name)


def add_box(name: str, key: str, b: dict) -> None:
    """Adds to shots/<name>.json the box of a part measured apart from snap (a row before the click selects it, a fingertip)."""
    path = SHOTS / f"{name}.json"
    data = json.loads(path.read_text("utf-8"))
    data["boxes"][key] = [b["x"], b["y"], b["width"], b["height"]]
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def at(name: str, key: str, dx: float | None = None, dy: float | None = None) -> tuple[int, int]:
    """A part of a desktop shot on its mat (2x px): its middle, or dx, dy CSS px from its top left."""
    x, y, w, h = record(name)["boxes"][key]
    return round((G + x + (w / 2 if dx is None else dx)) * 2), round((G + y + (h / 2 if dy is None else dy)) * 2)


def matted(names: list[str]) -> Callable[[str], list[Image.Image]]:
    """The frames of a desktop film: each shot on the mat of the theme."""
    return lambda theme: [mat(load(n), theme) for n in names]


def phone_top() -> int:
    """2x px from the top of a phone frame (in_phone) to its viewport: the mat, the body's rim and the bar."""
    return G * 2 + PHONE_RIM + TALL["phone"] * 2


def on_phone(name: str, key: str, dx: float | None = None, dy: float | None = None) -> tuple[int, int]:
    """A part of a phone shot on its framed picture (2x px)."""
    x, y, w, h = record(name)["boxes"][key]
    return round(G * 2 + PHONE_RIM + (x + (w / 2 if dx is None else dx)) * 2), round(phone_top() + (y + (h / 2 if dy is None else dy)) * 2)


def in_phone(names: list[str]) -> Callable[[str], list[Image.Image]]:
    """The frames of a phone film: each shot inside the phone's body, on the mat of the theme, at 1:1."""
    def frames(theme: str) -> list[Image.Image]:
        out = []
        for n in names:
            shot = load(n)
            body = phone(shot, shot.width // 2, shot.width // 2, shot.height // 2 + TALL["phone"] + PHONE_CUT)
            frame = Image.new("RGB", (body.width + G * 4, body.height + G * 4), THEMES[theme][0])
            frame.paste(body, (G * 2, G * 2))
            out.append(frame)
        return out

    return frames


def fingertip(frame: Image.Image, x: float, y: float) -> None:
    layer = Image.new("RGBA", frame.size)
    ImageDraw.Draw(layer).ellipse((x - FINGER, y - FINGER, x + FINGER, y + FINGER), fill=(255, 255, 255, 110), outline=(20, 20, 20, 150), width=3)
    frame.paste(layer, (0, 0), layer)


def touch_film(name: str, frames: Callable[[str], list[Image.Image]], plan: list[Move], fps: int = 30) -> None:
    """media/<name>{theme}.mp4 and its poster, as compose.mouse_film, with a fingertip instead of the arrow: it shows while the
    finger touches (`lit`), moves with it, and a tap (`click`) spreads the ring of a click from it."""
    for theme in THEMES:
        pictures = frames(theme)
        first = None
        with video(f"{name}{theme}", pictures[0].size, fps=fps) as write:
            for move in plan:
                m = round(move.seconds * fps)
                for j in range(m):
                    t = (j + 1) / m
                    e = t * t * (3 - 2 * t)
                    x = move.start[0] + (move.end[0] - move.start[0]) * e
                    y = move.start[1] + (move.end[1] - move.start[1]) * e
                    frame = pictures[move.frame].copy()
                    if move.lit:
                        fingertip(frame, x, y)
                    if move.click:
                        ring = click_ring(FINGER + 22 * t)
                        frame.paste(ring, (int(x - 100), int(y - 100)), ring)
                    if first is None:
                        first = frame
                    write(frame)
        poster(first, f"{name}{theme}")



WINDOW = "WebUIWindow"
ADDRESS = "http://127.0.0.1:8787"  # the address the wiki shows: a debug profile's WebUI takes a free port
WINDOW_TIMEOUT = 30.0  # s for the WebUI window to show after its server answers
PC_NAME = "MY-PC"  # the name of the PC the wiki shows in place of this machine's


def webui_target(app: App) -> str:
    """The debug target of the WebUI's process, started if it is not running."""
    app.webui()
    return f"webui:{app.processes('webui')[0]['pid']}"


def webui_window(app: App, size: tuple[int, int]) -> str:
    """The Wafer WebUI window `size` screen px large (frame included), its log cleared; returns the debug target."""
    target = webui_target(app)
    pid = int(target.split(":")[1])
    deadline = time.monotonic() + WINDOW_TIMEOUT
    while not (hwnd := next((h for h, title in top_windows(pid) if title.endswith("Wafer WebUI")), None)):
        if time.monotonic() > deadline:
            raise TimeoutError(f"the Wafer WebUI window did not show within {WINDOW_TIMEOUT:g}s")
        time.sleep(0.5)
    time.sleep(1)
    app.size(*size, hwnd)
    app.op("click", process=target, target="Clear")
    time.sleep(0.8)
    return target


def repaint(name: str, box: tuple[float, float, float, float], text: str) -> None:
    """Writes `text` over what the part `box` (CSS px) of shots/<name>.png shows, in the part's own ground and ink."""
    s = record(name)["scale"]
    x, y, w, h = box
    image = Image.open(SHOTS / f"{name}.png").convert("RGB")
    inner = (round(x * s), round(y * s), round((x + w) * s), round((y + h) * s))
    colors = Counter(image.crop(inner).getdata())
    ground = colors.most_common(1)[0][0]
    ink = max(colors, key=lambda c: sum(abs(a - b) for a, b in zip(c, ground)))
    draw = ImageDraw.Draw(image)
    draw.rectangle((inner[0], inner[1], inner[2] - 1, inner[3] - 1), fill=ground)
    draw.text(((x + 3) * s, (y + h / 2) * s), text, font=font(PATH_FONT, PATH_SIZE * s), fill=ink, anchor="lm")
    image.save(SHOTS / f"{name}.png")


def readdress(name: str) -> None:
    """Writes ADDRESS over the text of the address field (the first QLineEdit) of shots/<name>.png; the line below it stays."""
    x, y, w, h, _ = record(name)["QLineEdit"][0]
    repaint(name, (x + 2, y + 2, w - 4, h - 5), ADDRESS)


def rename_host(name: str) -> None:
    """Writes PC_NAME over this machine's name in the rows of a list of shots/<name>.png (Allowed hosts names it)."""
    host = socket.gethostname()
    for x, y, w, h, text in record(name).get("QListWidgetItem", []):
        if host in text:
            repaint(name, (x, y, w, h), text.replace(host, PC_NAME))
