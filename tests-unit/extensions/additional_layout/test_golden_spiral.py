import time
from itertools import pairwise

from extensions.additional_layout.golden_spiral import PHI, GoldenSpiralCalculator, spiral_cells

BASE = 200
SPACING = 4
WIDTH = 1300
HEIGHT = 800


def layout(aspects, width=WIDTH, height=HEIGHT, orientation=0, base=BASE):
    calc = GoldenSpiralCalculator(aspects, base, SPACING, width, height, orientation)
    calc.run()
    return [calc._result[i] for i in range(len(calc._result))]


def assert_no_overlap_inside(rects, container, hz):
    for i, a in enumerate(rects):
        assert a.width() > 0 and a.height() > 0
        if hz:
            assert 0 <= a.x() and a.x() + a.width() <= container
        else:
            assert 0 <= a.y() and a.y() + a.height() <= container
        for j in range(i + 1, len(rects)):
            assert not a.intersects(rects[j]), f"{i} and {j} overlap"


def disjoint(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay


def first_page(rects, extent):
    return [r for r in rects if r.y() < extent]


def test_empty():
    assert layout([]) == []


def test_bad_aspects():
    rects = layout([1.0, None, 0, -2, 0.7])
    assert len(rects) == 5
    assert all(r.width() > 0 and r.height() > 0 for r in rects)


def test_count_matches_for_every_n():
    for n in range(1, 41):
        assert len(layout([1.0] * n)) == n


def test_no_overlap_inside_all_orientations():
    for orientation in range(4):
        container = WIDTH if orientation < 2 else HEIGHT
        assert_no_overlap_inside(layout([1.0] * 200, orientation=orientation), container, orientation < 2)


def test_hundred_thousand_items_is_fast():
    started = time.perf_counter()
    rects = layout([1.0] * 100_000, base=100)
    assert time.perf_counter() - started < 3.0
    assert len(rects) == 100_000


def test_page_is_the_viewport():
    page = first_page(layout([1.0] * 200), HEIGHT)
    assert min(r.x() for r in page) == 0 and min(r.y() for r in page) == 0
    assert max(r.x() + r.width() for r in page) == WIDTH
    assert max(r.y() + r.height() for r in page) == HEIGHT


def test_smaller_scale_goes_deeper():
    deep = first_page(layout([1.0] * 500, base=100), HEIGHT)
    shallow = first_page(layout([1.0] * 500, base=300), HEIGHT)
    assert len(deep) > len(shallow) >= 3


def test_smallest_cell_follows_the_scale():
    for base in (100, 200, 300):
        smallest = min(min(r.width(), r.height()) for r in first_page(layout([1.0] * 500, base=base), HEIGHT))
        assert 0.5 * base <= smallest <= 2.0 * base


def test_pieces_follow_golden_ratio():
    x, y, w, h = spiral_cells(1000, 700, SPACING, 50, 99)[0]
    assert abs(w - (1000 - SPACING) / PHI) <= 1
    assert h == 700


def test_cells_shrink():
    cells = spiral_cells(1000, 700, SPACING, 50, 99)
    areas = [w * h for _, _, w, h in cells[:-1]]
    assert len(cells) >= 5
    assert all(a > b for a, b in pairwise(areas))
    for i, (x, y, w, h) in enumerate(cells):
        assert 0 <= x and x + w <= 1000 + 1e-6 and 0 <= y and y + h <= 700 + 1e-6
        assert all(disjoint(cells[i], other) for other in cells[i + 1 :])


def test_without_viewport_height():
    calc = GoldenSpiralCalculator([1.0] * 50, BASE, SPACING, WIDTH, None, 0)
    calc.run()
    page = [calc._result[i] for i in range(len(calc._result)) if calc._result[i].y() < WIDTH / PHI]
    assert max(r.y() + r.height() for r in page) == round(WIDTH / PHI)


def test_tall_screen_keeps_the_long_side_across():
    rects = layout([1.0] * 200, width=452, height=656)
    page_height = round(452 / PHI)
    assert max(r.y() + r.height() for r in first_page(rects, page_height)) == page_height
    assert rects[0].x() == 0 and rects[0].y() == 0 and rects[0].height() == page_height


def test_short_screen_keeps_a_spiral_shape():
    rects = layout([1.0] * 200, width=1600, height=120, base=192)
    page_height = round(1600 / PHI**2)
    assert max(r.y() + r.height() for r in first_page(rects, page_height)) == page_height


def test_vertical_pages_lay_the_long_side_across():
    rects = layout([1.0] * 200, orientation=2)
    page_width = round(HEIGHT / PHI)
    page = [r for r in rects if r.x() < page_width]
    assert max(r.x() + r.width() for r in page) == page_width
    assert max(r.y() + r.height() for r in page) == HEIGHT


def test_page_along_the_scroll_is_at_least_the_scale():
    rects = layout([1.0] * 20, width=1600, height=120, orientation=2, base=192)
    assert (rects[0].width(), rects[0].height()) == (192, 120)


def test_alternate_pages_are_mirrored():
    rects = layout([1.0] * 500)
    first = rects[0]
    second_page = [r for r in rects if r.y() >= HEIGHT + SPACING]
    assert first.x() == 0
    assert second_page[0].x() + second_page[0].width() == WIDTH
