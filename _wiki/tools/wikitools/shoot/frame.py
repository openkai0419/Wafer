"""What surrounds a window on a real screen, drawn round a shot: a Windows 11 title bar, a browser, a phone, the right end of
the taskbar; and the folder dialog of Windows, which no shot can take. They are drawn as HTML in Chromium (Playwright), so
none of them shows a real product or the user's desktop."""

import json

import base64
import io
from functools import cache

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from wikitools.shoot.compose import MEDIA, THEMES, load, record, shots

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
PICKER_SIZE = (500, 340)  # CSS px of the drawn folder dialog: small enough to lie over the Database Manager
PICKER_PLACE = ("PC", "D:")  # where the drawn folder dialog stands: the drive of the neutral paths (compose.NEUTRAL_DRIVE)
PICKER_DATE = "2026/07/01 10:00"
PICKER_INK = {  # per theme: window, list, line, text, faint text, a field, the selected row, the button that chooses, its text
    "": ("#202020", "#191919", "#3a3a3a", "#ffffff", "#c5c5c5", "#2d2d2d", "#3d3d3d", "#4cc2ff", "#000000"),
    "-light": ("#f3f3f3", "#ffffff", "#e0e0e0", "#1b1b1b", "#5c5c5c", "#ffffff", "#cce8ff", "#005fb8", "#ffffff"),
}
FOLDER_ICON = '<svg class="fi" viewBox="0 0 16 16"><path d="M1.5 3.5h4.5l1.5 1.5h7v8.5h-13z" fill="#e8b84a"/><path d="M1.5 6h13v7.5h-13z" fill="#f5cf6b"/></svg>'
PICKER_CSS = """*{box-sizing:border-box;margin:0}body{font-family:"Segoe UI","Yu Gothic UI",sans-serif;font-size:12px}
div,span{display:flex;align-items:center;flex:none;white-space:nowrap}.w{flex-direction:column;align-items:stretch;width:100vw;height:100vh;border:1px solid var(--l);background:var(--bg);color:var(--t)}
.t{height:32px;padding-left:12px}.t svg{width:46px;height:10px;margin-left:auto;overflow:visible}
.n{height:40px;padding:0 10px;gap:12px}.n .i{width:14px;height:14px;fill:none;stroke:var(--t);stroke-width:1.4;stroke-linecap:round;stroke-linejoin:round}.off{opacity:.4}
.addr,.find{height:28px;padding:0 10px;border:1px solid var(--l);border-radius:4px;background:var(--f)}.addr{flex:1;gap:6px}.find{width:130px;color:var(--d)}
.c{height:36px;padding:0 14px;gap:22px;border-top:1px solid var(--l);border-bottom:1px solid var(--l)}
.b{flex:1;align-items:stretch}.side{width:120px;flex-direction:column;align-items:stretch;padding:6px 4px;gap:2px;border-right:1px solid var(--l)}
.nv{height:26px;padding:0 8px;gap:8px;border-radius:4px}.nv.on{background:var(--s)}.nv svg{width:16px;height:16px;fill:none;stroke:var(--t);stroke-width:1.2}
.list{flex:1;flex-direction:column;align-items:stretch;background:var(--lb)}.hd,.r{height:26px;padding:0 10px}.hd{color:var(--d);border-bottom:1px solid var(--l)}
.r{margin:2px 4px;padding:0 6px;border-radius:4px}.r.on{background:var(--s)}.nm{width:140px;gap:8px}.dt{width:120px}.fi{width:16px;height:16px}
.foot{flex-direction:column;align-items:stretch;padding:10px 14px;gap:10px;border-top:1px solid var(--l)}.fld{gap:10px}.in{flex:1;height:28px;padding:0 8px;border:1px solid var(--l);border-bottom-color:var(--d);border-radius:4px;background:var(--f)}
.k{justify-content:flex-end;gap:8px}.k div{height:30px;min-width:96px;padding:0 14px;justify-content:center;border-radius:4px;border:1px solid var(--l);background:var(--f)}.k .ok{background:var(--a);color:var(--at);border-color:var(--a)}"""
PICKER_WORDS = {"organize": "整理 ▾", "new": "新しいフォルダー", "find": "{place} の検索", "name": "名前", "date": "更新日時", "kind": "種類",
                "folder_kind": "ファイル フォルダー", "folder": "フォルダー:", "choose": "フォルダーの選択", "cancel": "キャンセル"}
EXPLORER_SIZE = (560, 300)  # CSS px of the drawn Explorer window: cut by the film's top left, so its list alone shows whole
MOSAIC = 8  # CSS px of a block of the mosaic over the drawn Explorer window, but for its list
PICKER_MEASURE = """(() => {
  const box = (e, text) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height, text] };
  return {rows: [...document.querySelectorAll('.r')].map(e => box(e, e.dataset.name)), list: box(document.querySelector('.list'), ''),
          QPushButton: [...document.querySelectorAll('.k div')].map(e => box(e, e.textContent))};
})()"""


@cache
def icon() -> str:
    return "data:image/png;base64," + base64.b64encode((MEDIA / "icon@2x.png").read_bytes()).decode()


def bar_html(kind: str, title: str) -> str:
    if kind == "viewer":
        return f'<div class="bar"><img src="{icon()}">{title}{CAPTION}</div>'
    if kind == "browser":
        close = f'<svg viewBox="0 0 10 10"><path {LINE} d="m1 1 8 8m0-8-8 8"/></svg>'
        return f'<div class="tabs"><div class="tab"><img src="{icon()}">Wafer WebUI{close}</div>{CAPTION}</div><div class="tools">{ARROWS}<div class="url">127.0.0.1:8787</div></div>'
    return f'<div class="phone" style="display:block"><div class="status">12:00{BATTERY}</div><div class="tools"><div class="url" style="justify-content:center">111.222.333.444:8787</div></div></div>'


def render(html: str, width_css: int, height: int, measure: str | None = None) -> tuple[Image.Image, float | None]:
    """HTML drawn at 2x in Chromium; measure is a script whose number is returned with the picture."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": width_css, "height": height}, device_scale_factor=2)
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


def framed(shot: Image.Image, kind: str, logical: int, width_css: int, height: int | None = None, title: str = "") -> Image.Image:
    """A shot below its bar, both reduced by the same factor. logical is the width the window had on the screen, width_css the width on the page; height cuts the whole."""
    k = width_css * 2 / logical
    bar = strip(kind, logical, title).resize((width_css * 2, round(TALL[kind] * k)), Image.LANCZOS)
    page = shot.resize((width_css * 2, round(shot.height * width_css * 2 / shot.width)), Image.LANCZOS)
    whole = Image.new("RGB", (width_css * 2, bar.height + page.height))
    whole.paste(bar, (0, 0))
    whole.paste(page, (0, bar.height))
    return whole.crop((0, 0, whole.width, min(whole.height, height * 2) if height else whole.height // 2 * 2))


def phone(shot: Image.Image, logical: int, width_css: int, height: int) -> Image.Image:
    """The same inside the body of a phone, with round corners."""
    rim, radius = 10, 44
    screen = framed(shot, "phone", logical, width_css, height - rim)
    body = Image.new("RGB", (screen.width + rim * 2, screen.height + rim * 2), "#08090a")
    m = Image.new("L", (screen.width * 4, screen.height * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, m.width - 1, m.height - 1), (radius - rim) * 4, fill=255)
    body.paste(screen, (rim, rim), m.resize(screen.size, Image.LANCZOS))
    return body


def taskbar(width_css: int) -> tuple[Image.Image, float]:
    """The right end of a Windows 11 taskbar (2x) with the Wafer icon, and the CSS x of the icon's middle."""
    s = TRAY_STROKE
    html = f"""<style>{TRAY_CSS}</style><div class="bar"><div class="b"><svg viewBox="0 0 16 16"><path {s} d="m4 10 4-4 4 4"/></svg></div>
<div class="b on"><img src="{icon()}"></div>
<div class="b sys"><svg viewBox="0 0 16 16"><path {s} d="M2 6.5a9 9 0 0 1 12 0M4.2 9a6 6 0 0 1 7.6 0M6.4 11.4a3 3 0 0 1 3.2 0"/><circle cx="8" cy="13.4" r=".9" fill="#fff"/></svg>
<svg viewBox="0 0 16 16"><path {s} d="M2.5 6h2.5l3.5-3v10L5 10H2.5zM11 5.5a3.5 3.5 0 0 1 0 5M12.8 3.6a6 6 0 0 1 0 8.8"/></svg>
<svg viewBox="0 0 16 16"><rect {s} x="1.5" y="4.5" width="11.5" height="7" rx="1.5"/><path {s} d="M14.6 6.8v2.4"/><rect x="3" y="6" width="6.5" height="4" rx=".6" fill="#fff"/></svg></div>
<div class="b clock"><span>12:00</span><span>2026/01/01</span></div></div>"""
    return render(html, width_css, TASKBAR_HEIGHT, "(() => { const r = document.querySelector('.on').getBoundingClientRect(); return r.left + r.width / 2 })()")


def folder_picker(name: str, title: str, folders: list[str], chosen: str | None = None) -> None:
    """The folder dialog of Windows as Wafer opens it (its + of a list, Add Folder), drawn in both themes: shots/<name>.png and
    <name>-light.png, and in shots/<name>.json its rows ("rows"), list ("list") and buttons ("QPushButton"), CSS px. `title` is
    the one the app gave the dialog, `folders` the ones it shows at PICKER_PLACE, `chosen` the one selected. No logo of Windows
    is drawn."""
    words = PICKER_WORDS
    foot = (f'<div class="foot"><div class="fld"><span>{words["folder"]}</span><div class="in">{chosen or ""}</div></div>'
            f'<div class="k"><div class="ok">{words["choose"]}</div><div>{words["cancel"]}</div></div></div>')
    draw_window(name, title, PICKER_PLACE, folders, chosen, foot, PICKER_SIZE)


def explorer(name: str, path: tuple[str, ...], folders: list[str]) -> None:
    """An Explorer window at `path` (under PICKER_PLACE) showing `folders`, drawn in both themes as folder_picker draws,
    all but its list under a mosaic: it only shows that the folders are still on the PC, and nothing of a real one is drawn."""
    draw_window(name, path[-1], (*PICKER_PLACE, *path), folders, None, "", EXPLORER_SIZE)
    x, y, w, h, _ = json.loads((shots() / f"{name}.json").read_text("utf-8"))["list"]
    for theme in THEMES:
        image = Image.open(shots() / f"{name}{theme}.png")
        keep = image.crop(box := tuple(round(v * 2) for v in (x, y, x + w, y + h)))
        blocks = image.resize((image.width // (MOSAIC * 2), image.height // (MOSAIC * 2)), Image.BOX)
        image = blocks.resize(image.size, Image.NEAREST)
        image.paste(keep, box[:2])
        image.save(shots() / f"{name}{theme}.png")


def draw_window(name: str, title: str, place: tuple[str, ...], folders: list[str], chosen: str | None, foot: str, size: tuple[int, int]) -> None:
    """A window of Windows' files at `place` showing `folders` (folder_picker, explorer): shots/<name>{theme}.png and the
    places of its parts in shots/<name>.json."""
    words = PICKER_WORDS
    drive = PICKER_PLACE[-1]
    rows = "".join(
        f'<div class="r{" on" if folder == chosen else ""}" data-name="{folder}"><span class="nm">{FOLDER_ICON}{folder}</span>'
        f'<span class="dt">{PICKER_DATE}</span><span>{words["folder_kind"]}</span></div>'
        for folder in folders
    )
    icons = ('<svg viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="9" rx="1"/><path d="M5.5 14h5M8 11.5V14"/></svg>',
             '<svg viewBox="0 0 16 16"><rect x="1.5" y="4.5" width="13" height="7" rx="1"/><path d="M4 9.5h3"/></svg>')
    side = "".join(f'<div class="nv{" on" if label == drive else ""}">{icon}{label}</div>' for label, icon in zip(PICKER_PLACE, icons))
    arrows = ARROWS.split("</svg>")[:2]  # back and forward, with nowhere to go
    arrows = "".join(a.replace('class="i"', 'class="i off"') + "</svg>" for a in arrows)
    up = '<svg class="i" viewBox="0 0 16 16"><path d="M8 13V3M4 7l4-4 4 4"/></svg>'
    close = f'<svg viewBox="0 0 10 10"><path {LINE} d="m.5.5 9 9m0-9-9 9"/></svg>'
    body = (
        f'<div class="w"><div class="t">{title}{close}</div>'
        f'<div class="n">{arrows}{up}<div class="addr">{" › ".join(place)}</div><div class="find">{words["find"].format(place=place[-1])}</div></div>'
        f'<div class="c"><span>{words["organize"]}</span><span>{words["new"]}</span></div>'
        f'<div class="b"><div class="side">{side}</div><div class="list"><div class="hd"><span class="nm">{words["name"]}</span>'
        f'<span class="dt">{words["date"]}</span><span>{words["kind"]}</span></div>{rows}</div></div>{foot}</div>'
    )
    measured = None
    for theme in THEMES:
        bg, lb, line, text, faint, field, selected, accent, accent_text = PICKER_INK[theme]
        ink = f":root{{--bg:{bg};--lb:{lb};--l:{line};--t:{text};--d:{faint};--f:{field};--s:{selected};--a:{accent};--at:{accent_text}}}.cap,svg{{color:{text}}}"
        image, measured = render(f"<style>{PICKER_CSS}{ink}</style>{body}", *size, PICKER_MEASURE)
        image.save(shots() / f"{name}{theme}.png")
    (shots() / f"{name}.json").write_text(json.dumps(measured), "utf-8")


def viewer(name: str, width_css: int, height: int | None = None) -> Image.Image:
    """A whole-window shot below the Viewer's title bar, width_css wide on the page."""
    data = record(name)
    return framed(load(name), "viewer", data["MainWindow"][0][2], width_css, height, data["title"])


def web(name: str) -> tuple[Image.Image, int]:
    """A WebUI shot and the width of the browser's viewport."""
    return load(name), record(name)["viewport"]
