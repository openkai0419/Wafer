from itertools import pairwise

import pytest

LAYOUTS = ("justified", "masonry")

MEASURE = """async ([name, aspects, width, size]) => {
  const { layoutRects } = await import('/js/layouts.js');
  const { x, y, w, h, height } = layoutRects(name, aspects, width, size);
  return { cells: [...x].map((_, i) => [x[i], y[i], w[i], h[i]]), height };
}"""
ASPECTS = [0.5, 1.5, 1.0, 0.75, 2.0, 1.33, 0.66] * 12
CELLS = "() => [...document.querySelectorAll('#grid-canvas .cell')].map((c) => [c.offsetLeft, c.offsetTop, c.offsetWidth, c.offsetHeight])"


def _overlaps(cells):
    return [(a, b) for i, a in enumerate(cells) for b in cells[i + 1 :] if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]]


def _choose_layout(page, name):
    page.click("#toolbar-menu")
    page.wait_for_selector("#toolbar-menu-popup:not(.hidden)")
    page.select_option("#grid-layout", name)
    page.keyboard.press("Escape")
    page.wait_for_selector("#toolbar-menu-popup.hidden", state="attached")


@pytest.mark.parametrize("name", LAYOUTS)
@pytest.mark.parametrize("width", [100, 367, 1200])
def test_cells_fill_the_width_without_overlapping(ready_page, name, width):
    result = ready_page.evaluate(MEASURE, [name, ASPECTS, width, 160])
    cells = result["cells"]
    assert len(cells) == len(ASPECTS)
    assert not _overlaps(cells)
    assert min(x for x, _, _, _ in cells) == 4
    assert max(x + w for x, _, w, _ in cells) == 4 + width
    assert result["height"] == max(y + h for _, y, _, h in cells) + 4
    assert all(a[1] <= b[1] for a, b in pairwise(cells)), "the grid finds visible cells by their sorted tops"


def test_masonry_keeps_aspects_in_equal_columns(ready_page):
    cells = ready_page.evaluate(MEASURE, ["masonry", ASPECTS, 1200, 160])["cells"]
    assert len({x for x, _, _, _ in cells}) == 7
    widths = [w for _, _, w, _ in cells]
    assert max(widths) - min(widths) <= 1
    for (_, _, w, h), aspect in zip(cells, ASPECTS):
        assert abs(h - w / aspect) <= 1


@pytest.mark.parametrize("name", LAYOUTS)
def test_no_files_and_missing_aspects(ready_page, name):
    assert ready_page.evaluate(MEASURE, [name, [], 500, 160]) == {"cells": [], "height": 4}
    cells = ready_page.evaluate(MEASURE, [name, [None, 0, 100, 0.001], 500, 160])["cells"]
    assert all(w > 0 and h > 0 for _, _, w, h in cells)


def test_choosing_masonry_rearranges_the_grid_and_survives_a_reload(ready_page):
    page = ready_page
    justified = page.evaluate(CELLS)

    _choose_layout(page, "masonry")
    masonry = page.evaluate(CELLS)
    assert len(masonry) == len(justified)
    assert masonry != justified
    assert len({w for _, _, w, _ in masonry}) <= 2

    page.reload()
    page.wait_for_selector("#grid-canvas .cell")
    assert page.input_value("#grid-layout") == "masonry"
    assert page.evaluate(CELLS) == masonry

    _choose_layout(page, "justified")
    assert page.evaluate(CELLS) == justified


def test_an_unknown_saved_layout_falls_back_to_justified(ready_page):
    page = ready_page
    justified = page.evaluate(CELLS)
    page.evaluate("localStorage.setItem('wafer.ui', JSON.stringify({ layout: 'gone' }))")
    page.reload()
    page.wait_for_selector("#grid-canvas .cell")
    assert page.input_value("#grid-layout") == "justified"
    assert page.evaluate(CELLS) == justified


@pytest.mark.parametrize("name", LAYOUTS)
def test_only_a_width_change_rearranges_the_grid(ready_page, name):
    result = ready_page.evaluate(
        """async ([name, aspects]) => {
          const { Grid } = await import('/js/grid.js');
          const { save } = await import('/js/store.js');
          save('layout', name);
          const scroll = document.createElement('div');
          scroll.style.cssText = 'position:fixed;left:0;top:0;width:600px;height:100px;overflow-y:scroll';
          const canvas = document.createElement('div');
          canvas.style.position = 'relative';
          scroll.append(canvas);
          document.body.append(scroll);
          const grid = new Grid(scroll, canvas, () => {});
          grid.setQuery({ id: 't', items: async () => ({ items: [] }) }, aspects);
          const settle = () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
          await settle();
          const rects = grid.cellRects, first = grid.cells.get(0), shown = grid.cells.size;
          scroll.style.height = '400px';
          await settle();
          const taller = { kept: grid.cellRects === rects && grid.cells.get(0) === first, more: grid.cells.size > shown };
          scroll.style.width = '400px';
          await settle();
          return { taller, narrowerKept: grid.cellRects === rects };
        }""",
        [name, ASPECTS],
    )
    assert result["taller"] == {"kept": True, "more": True}
    assert result["narrowerKept"] is False


@pytest.mark.parametrize("name", LAYOUTS)
def test_scrolling_renders_exactly_the_cells_near_the_screen(ready_page, name):
    page = ready_page
    result = page.evaluate(
        """async ([name, aspects]) => {
          const { Grid } = await import('/js/grid.js');
          const { save } = await import('/js/store.js');
          save('layout', name);
          const scroll = document.createElement('div');
          scroll.style.cssText = 'position:fixed;left:0;top:0;width:600px;height:200px;overflow-y:scroll';
          const canvas = document.createElement('div');
          canvas.style.position = 'relative';
          scroll.append(canvas);
          document.body.append(scroll);
          const grid = new Grid(scroll, canvas, () => {});
          const client = { id: 't', items: async () => ({ items: [] }) };
          grid.setQuery(client, aspects);
          const { y, h } = grid.cellRects;
          return [0, 1500, canvas.offsetHeight].map((top) => {
            scroll.scrollTop = top;
            grid.render();
            const from = scroll.scrollTop - 200, to = scroll.scrollTop + 400;
            return {
              shown: [...grid.cells.keys()].sort((a, b) => a - b),
              expected: aspects.map((_, i) => i).filter((i) => y[i] + h[i] >= from && y[i] <= to),
            };
          });
        }""",
        [name, ASPECTS],
    )
    for step in result:
        assert step["expected"]
        assert step["shown"] == step["expected"]
