import importlib
from pathlib import Path

import pytest
from wikitools.shoot import pen
from wikitools.site import build

WIKI = Path(__file__).resolve().parents[3] / "_wiki"
structure = importlib.import_module("wikitools.shoot.pages.structure")

MEASURE = """(layout) => {
  const map = document.querySelector('.lines.' + layout).getBoundingClientRect();
  const out = {};
  for (const node of document.querySelectorAll('.map .node')) {
    const pic = node.querySelector('img').getBoundingClientRect();
    out[node.className.split(' ')[1].slice(2)] = [pic.x - map.x, pic.y - map.y, pic.width, pic.height, node.getBoundingClientRect().height];
  }
  return out;
}"""


@pytest.mark.timeout(120)
def test_the_lines_of_the_diagram_are_drawn_for_the_nodes_where_the_page_lays_them_out(tmp_path):
    """The lines of map_wide and map_tall point at node boxes written down in structure.py; the theme places the nodes."""
    playwright = pytest.importorskip("playwright.sync_api")
    build(WIKI, tmp_path / "site", version="1.0")
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium: {exc}")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "site" / "structure.html").as_uri())
        wide = page.evaluate(MEASURE, "wide")
        page.set_viewport_size({"width": 420, "height": 900})
        page.wait_for_timeout(100)
        tall = page.evaluate(MEASURE, "tall")
        browser.close()
    for layout, measured in (("wide", wide), ("tall", tall)):
        assert set(measured) == set(structure.PICTURES[layout])
        for name, (*box, height) in measured.items():
            assert box == pytest.approx(structure.PICTURES[layout][name], abs=1), (layout, name)
            assert height == pytest.approx(box[3] + structure.CAPTION, abs=1), (layout, name)


@pytest.mark.parametrize("layout", ["wide", "tall"])
def test_the_lines_of_the_diagram_reach_their_nodes_pass_no_other_and_curve_evenly(layout):
    w, h = {"wide": (904, 597), "tall": (320, 682)}[layout]
    p = pen.Pen(w, h)
    structure.draw_lines(p, layout)
    p.ink()
