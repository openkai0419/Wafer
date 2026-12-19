"""What surrounds a window on a real screen, drawn round a shot: a Windows 11 title bar, a browser, a phone, the right end of
the taskbar. They are drawn as HTML in Chromium (Playwright), so none of them shows a real product or the user's desktop."""

import base64
import io
from functools import cache

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from wikitools.shoot.compose import MEDIA, load, record

LINE = 'fill="none" stroke="currentColor" stroke-width="1"'
CAPTION = (
    f'<span class="cap"><svg viewBox="0 0 10 10"><path {LINE} d="M0 5h10"/></svg>'
    f'<svg viewBox="0 0 10 10"><rect {LINE} x=".5" y=".5" width="9" height="9" rx="1"/></svg>'
    f'<svg viewBox="0 0 10 10"><path {LINE} d="m.5.5 9 9m0-9-9 9"/></svg></span>'
)
ARROWS = (
    '<svg class="i" viewBox="0 0 16 16"><path d="M13 8H3m4-4L3 8l4 4"/></svg>'
    '<svg class="i off" viewBox="0 0 16 16"><path d="M3 8h10M9 4l4 4-4 4"/></svg>'
    '<svg class="i" viewBox="0 0 16 16"><path d="M13 8a5 5 0 1 1-1.6-3.7M13 2.5V5h-2.5"/></svg>'
)
CSS = """*{box-sizing:border-box;margin:0}body{background:transparent;font-family:"Segoe UI",sans-serif;color:#fff}div,span{display:flex;align-items:center;flex:none;white-space:nowrap}
.bar{height:31px;background:#202020;padding-left:16px;font-size:12px}.bar img,.tab img{width:16px;height:16px;margin-right:6px}
.cap{margin-left:auto;align-self:stretch}.cap svg{width:46px;height:10px;overflow:visible}
.tabs{height:36px;background:#202124;padding-left:8px;font-size:12px}.tab{align-self:flex-end;width:190px;height:29px;padding:0 10px;border-radius:8px 8px 0 0;background:#3b3d42}.tab svg{width:8px;margin-left:auto}
.tools{height:38px;padding:0 12px;gap:12px;background:#3b3d42}.i{width:16px;height:16px;fill:none;stroke:#e4e6ea;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}.off{opacity:.45}
.url{flex:1;height:26px;padding:0 14px;border-radius:13px;background:#202124;color:#e4e6ea;font-size:13px}
.status{height:26px;padding:0 18px;background:#3b3d42;font-size:12px;font-weight:600}.status svg{width:20px;margin-left:auto}.phone .tools{height:40px;padding:0 10px 8px}"""
BATTERY = (
    '<svg viewBox="0 0 20 10"><rect x=".5" y=".5" width="16" height="9" rx="2" fill="none" stroke="currentColor"/>'
    '<rect x="2.5" y="2.5" width="9" height="5" fill="currentColor"/><path d="M18.5 3.5v3" stroke="currentColor" stroke-width="1.6"/></svg>'
)
TALL = {"viewer": 31, "browser": 74, "phone": 66}
TRAY_STROKE = 'fill="none" stroke="#fff" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"'
TRAY_CSS = """*{box-sizing:border-box;margin:0}body{background:transparent;font-family:"Segoe UI",sans-serif;color:#fff}
.bar{display:flex;align-items:center;justify-content:flex-end;gap:2px;height:48px;padding:0 10px 0 6px;background:#1c1c1c;border-top:1px solid #2e2e2e}
.b{display:flex;align-items:center;justify-content:center;height:40px;min-width:32px;padding:0 6px;border-radius:4px}.b svg{width:16px;height:16px}.on{background:#2d2d2d}
.b img{width:18px;height:18px}.sys{gap:10px;padding:0 10px}.clock{flex-direction:column;align-items:flex-end;font-size:12px;line-height:16px;padding:0 8px}"""
TASKBAR_HEIGHT = 48


@cache
def icon() -> str:
    return "data:image/png;base64," + base64.b64encode((MEDIA / "icon@2x.png").read_bytes()).decode()


def bar_html(kind: str, title: str) -> str:
    if kind == "viewer":
        return f'<div class="bar"><img src="{icon()}">{title}{CAPTION}</div>'
    if kind == "browser":
        close = f'<svg viewBox="0 0 10 10"><path {LINE} d="m1 1 8 8m0-8-8 8"/></svg>'
        return f'<div class="tabs"><div class="tab"><img src="{icon()}">Wafer WebUI{close}</div>{CAPTION}</div><div class="tools">{ARROWS}<div class="url">127.0.0.1:8787</div></div>'
    return f'<div class="phone" style="display:block"><div class="status">12:00{BATTERY}</div><div class="tools"><div class="url" style="justify-content:center">192.168.0.10:8787</div></div></div>'


def render(html: str, width: int, height: int, measure: str | None = None) -> tuple[Image.Image, float | None]:
    """HTML drawn at 2x in Chromium; measure is a script whose number is returned with the picture."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=2)
            page.set_content(html)
            page.wait_for_timeout(150)
            image = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
            return image, page.evaluate(measure) if measure else None
        finally:
            browser.close()


@cache
def strip(kind: str, logical: int, title: str = "") -> Image.Image:
    """The bar alone at 2x, as wide as the shot window was on the screen."""
    return render(f"<style>{CSS}</style>{bar_html(kind, title)}", logical, TALL[kind])[0]


def framed(shot: Image.Image, kind: str, logical: int, width: int, height: int | None = None, title: str = "") -> Image.Image:
    """A shot below its bar, both reduced by the same factor. logical is the width the window had on the screen, width the width on the page; height cuts the whole."""
    k = width * 2 / logical
    bar = strip(kind, logical, title).resize((width * 2, round(TALL[kind] * k)), Image.LANCZOS)
    page = shot.resize((width * 2, round(shot.height * width * 2 / shot.width)), Image.LANCZOS)
    whole = Image.new("RGB", (width * 2, bar.height + page.height))
    whole.paste(bar, (0, 0))
    whole.paste(page, (0, bar.height))
    return whole.crop((0, 0, whole.width, min(whole.height, height * 2) if height else whole.height // 2 * 2))


def phone(shot: Image.Image, logical: int, width: int, height: int) -> Image.Image:
    """The same inside the body of a phone, with round corners."""
    rim, radius = 10, 44
    screen = framed(shot, "phone", logical, width, height - rim)
    body = Image.new("RGB", (screen.width + rim * 2, screen.height + rim * 2), "#08090a")
    m = Image.new("L", (screen.width * 4, screen.height * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, m.width - 1, m.height - 1), (radius - rim) * 4, fill=255)
    body.paste(screen, (rim, rim), m.resize(screen.size, Image.LANCZOS))
    return body


def taskbar(width: int) -> tuple[Image.Image, float]:
    """The right end of a Windows 11 taskbar (2x) with the Wafer icon, and the CSS x of the icon's middle."""
    s = TRAY_STROKE
    html = f"""<style>{TRAY_CSS}</style><div class="bar"><div class="b"><svg viewBox="0 0 16 16"><path {s} d="m4 10 4-4 4 4"/></svg></div>
<div class="b on"><img src="{icon()}"></div>
<div class="b sys"><svg viewBox="0 0 16 16"><path {s} d="M2 6.5a9 9 0 0 1 12 0M4.2 9a6 6 0 0 1 7.6 0M6.4 11.4a3 3 0 0 1 3.2 0"/><circle cx="8" cy="13.4" r=".9" fill="#fff"/></svg>
<svg viewBox="0 0 16 16"><path {s} d="M2.5 6h2.5l3.5-3v10L5 10H2.5zM11 5.5a3.5 3.5 0 0 1 0 5M12.8 3.6a6 6 0 0 1 0 8.8"/></svg>
<svg viewBox="0 0 16 16"><rect {s} x="1.5" y="4.5" width="11.5" height="7" rx="1.5"/><path {s} d="M14.6 6.8v2.4"/><rect x="3" y="6" width="6.5" height="4" rx=".6" fill="#fff"/></svg></div>
<div class="b clock"><span>12:00</span><span>2026/01/01</span></div></div>"""
    return render(html, width, TASKBAR_HEIGHT, "(() => { const r = document.querySelector('.on').getBoundingClientRect(); return r.left + r.width / 2 })()")


def viewer(name: str, width: int, height: int | None = None) -> Image.Image:
    """A whole-window shot below the Viewer's title bar, width CSS px wide on the page."""
    data = record(name)
    return framed(load(name), "viewer", data["MainWindow"][0][2], width, height, data["title"])


def web(name: str) -> tuple[Image.Image, int]:
    """A WebUI shot and the width of the browser's viewport."""
    return load(name), record(name)["viewport"]
