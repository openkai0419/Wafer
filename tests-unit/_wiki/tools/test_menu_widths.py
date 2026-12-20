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
