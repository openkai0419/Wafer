import time

from extensions.additional_layout.golden_spiral import PAGE_SIZE_RATIO, PHI, GoldenSpiralCalculator, spiral_cells

BASE = 200
SPACING = 4
CONTAINER = round(2 * (BASE * PAGE_SIZE_RATIO + SPACING) - SPACING) + 30


def layout(aspects, container=CONTAINER, orientation=0):
    calc = GoldenSpiralCalculator(aspects, BASE, SPACING, container, container, orientation)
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
        assert_no_overlap_inside(layout([1.0] * 200, orientation=orientation), CONTAINER, orientation < 2)


def test_narrow_container():
    rects = layout([1.0] * 20, container=50)
    assert len(rects) == 20
    assert_no_overlap_inside(rects, 50, True)


def test_hundred_thousand_items_is_fast():
    started = time.perf_counter()
    rects = layout([1.0] * 100_000)
    assert time.perf_counter() - started < 3.0
    assert len(rects) == 100_000


def test_cells_shrink():
    width, height = 900, 900 / PHI
    cells = spiral_cells(width, height, SPACING, 60, 99)
    assert len(cells) >= 4
    areas = [w * h for _, _, w, h in cells[:-1]]
    assert all(a > b for a, b in zip(areas, areas[1:]))
    for i, (x, y, w, h) in enumerate(cells):
        assert 0 <= x and x + w <= width + 1e-6 and 0 <= y and y + h <= height + 1e-6
        assert all(disjoint(cells[i], other) for other in cells[i + 1 :])


def test_first_cell_is_square():
    _, _, w, h = spiral_cells(900, 900 / PHI, SPACING, 60, 99)[0]
    assert abs(w - h) <= 1


def test_limit_stops_early():
    full = spiral_cells(900, 900 / PHI, SPACING, 60, 99)
    assert len(spiral_cells(900, 900 / PHI, SPACING, 60, 2)) == 2
    assert len(full) < 99


def test_pages_fill_the_width():
    rects = layout([1.0] * 100)
    first_row = [r for r in rects if r.y() < rects[0].height()]
    assert max(r.x() + r.width() for r in first_row) == CONTAINER


def test_alternate_pages_are_mirrored():
    rects = layout([1.0] * 100)
    first = rects[0]
    second_page_first = next(r for r in rects[1:] if abs(r.width() - first.width()) <= 1)
    assert first.x() == 0
    assert second_page_first.x() + second_page_first.width() == CONTAINER
