import contextlib
from pathlib import Path

import pytest
from wikitools import lists
from wikitools.check import OPEN_MENUS
from wikitools.site import build

WIKI = Path(__file__).resolve().parents[3] / "_wiki"
WIDTHS = range(1920, 319, -20)

FAULTS = """() => {
  const faults = [];
  const shown = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const name = (el) => (el.closest('.mi[id]') || el.closest('.mi') || el).id + ' ' + el.tagName.toLowerCase() + '.' + el.className;
  const root = document.documentElement;
  if (root.scrollWidth > root.clientWidth) faults.push('page ' + root.scrollWidth + ' > ' + root.clientWidth);
  for (const menu of document.querySelectorAll('.menu')) {
    const box = menu.getBoundingClientRect();
    for (const el of menu.querySelectorAll('*')) {
      if (!shown(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.left < box.left - 0.5 || r.right > box.right + 0.5) faults.push('out of the menu: ' + name(el));
      const style = getComputedStyle(el);
      const over = el.scrollWidth - el.clientWidth;
      // Chrome trims the blank half of a full-width closing bracket at a line end (text-spacing-trim) but still counts it here.
      const trimmed = /[）」』】]/.test(el.innerText) && over <= parseFloat(style.fontSize) / 2;
      if (style.display !== 'inline' && el.clientWidth > 0 && over > 1 && !trimmed) faults.push('overflows: ' + name(el));
    }
    for (const row of menu.querySelectorAll('.mi')) {
      const parts = [...row.children].filter((el) => shown(el) && el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().height > 0);
      for (let i = 0; i < parts.length; i++) {
        for (let j = i + 1; j < parts.length; j++) {
          const a = parts[i].getBoundingClientRect();
          const b = parts[j].getBoundingClientRect();
          const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
          const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
          if (w > 1 && h > 1) faults.push('overlap: ' + name(parts[i]) + ' / ' + name(parts[j]));
        }
      }
    }
  }
  return faults;
}"""


def test_every_command_page_fits_from_1920_to_320_pixels_with_every_submenu_and_options_box_open(tmp_path):
    """Nothing runs past the page or the menu box, and no two parts of a row overlap, at every 20 px width."""
    playwright = pytest.importorskip("playwright.sync_api")
    build(WIKI, tmp_path / "site", version="1.0")
    pages = list(lists.command_pages(lists.load(WIKI)))
    faults = {}
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium: {exc}")
        page = browser.new_page(viewport={"width": WIDTHS[0], "height": 900})
        for ident in pages:
            page.goto((tmp_path / "site" / f"{ident}.html").as_uri())
            page.evaluate(OPEN_MENUS)
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900})
                found = page.evaluate(FAULTS)
                if found:
                    faults[(ident, width)] = sorted(set(found))[:5]
        browser.close()
    assert pages
    assert faults == {}


CONTENTS = """() => {
  const nav = document.getElementById('nav');
  const last = [...nav.querySelectorAll('a')].pop().getBoundingClientRect();
  const top = document.querySelector('.top').getBoundingClientRect().bottom;
  return { seen: last.top >= top && last.bottom <= innerHeight, page: scrollY, height: nav.scrollHeight };
}"""
AT_END = "() => { const nav = document.getElementById('nav'); return nav.scrollTop + nav.clientHeight >= nav.scrollHeight - 1; }"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("contents") / "site"
    build(WIKI, out, version="1.0")
    return out


def swipe_up(cdp, x, height):
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": height - 100}]})
    for step in range(1, 13):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": height - 100 - (height - 250) * step / 12}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


@pytest.mark.parametrize(("width", "height", "touch"), [(375, 812, True), (375, 812, False), (800, 1200, True), (800, 1200, False), (1440, 600, False)])
def test_contents_scroll_to_their_last_page_with_every_folder_open_and_leave_the_page_behind_still(site, width, height, touch):
    """A tall phone or window opens the contents over the page: they scroll on their own to the last page, by wheel and by touch."""
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium: {exc}")
        context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=touch and width < 768, has_touch=touch)
        page = context.new_page()
        page.goto((site / "intro.html").as_uri())
        page.evaluate("scrollTo(0, 500)")
        if page.is_visible("#menu"):
            page.evaluate("document.getElementById('menu').click()")
        page.evaluate("document.querySelectorAll('#nav details').forEach((d) => { d.open = true; })")
        before = page.evaluate(CONTENTS)
        if touch:
            cdp = context.new_cdp_session(page)
            for _ in range(before["height"] // (height - 250) + 2):
                swipe_up(cdp, width / 2, height)
        else:
            page.mouse.move(min(width / 2, 140), height / 2)
            for _ in range(before["height"] // 400 + 2):
                page.mouse.wheel(0, 400)
        with contextlib.suppress(playwright.TimeoutError):
            page.wait_for_function(AT_END, timeout=3000)
        after = page.evaluate(CONTENTS)
        browser.close()
    assert after["seen"]
    if width <= 900:
        assert after["page"] == before["page"]


HERE = """() => {
  const here = document.querySelector('#nav .here > a').getBoundingClientRect();
  const top = document.querySelector('.top').getBoundingClientRect().bottom;
  return here.top >= top && here.bottom <= innerHeight;
}"""


def test_contents_opened_on_a_phone_show_the_row_of_the_page_open_every_time(site):
    """The last page of the contents is below a phone's screen: opening them scrolls to its row, also after scrolling away."""
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium: {exc}")
        page = browser.new_page(viewport={"width": 375, "height": 700})
        page.goto((site / "feedback.html").as_uri())
        page.evaluate("document.getElementById('menu').click()")
        first = page.evaluate(HERE)
        page.evaluate("document.getElementById('nav').scrollTop = 0")
        page.evaluate("document.getElementById('menu').click()")
        page.evaluate("document.getElementById('menu').click()")
        again = page.evaluate(HERE)
        browser.close()
    assert first
    assert again
