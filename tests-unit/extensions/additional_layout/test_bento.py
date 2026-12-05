import time

from extensions.additional_layout import bento
from extensions.additional_layout._geometry import edges
from extensions.additional_layout.bento import BentoCalculator

BASE = 200
SPACING = 4
CONTAINER = 1000


def layout(aspects, container=CONTAINER, orientation=0):
    calc = BentoCalculator(aspects, BASE, SPACING, container, container, orientation)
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


def big_rects(rects):
    cell = min(r.width() for r in rects)
    return [r for r in rects if r.width() > 1.5 * cell and abs(r.width() - r.height()) <= 1]


def band_pitch(rects):
    ys = sorted(r.y() for r in big_rects(rects))
    return (ys[-1] - ys[0]) / (len(ys) - 1)


def band_of(rects):
    pitch = band_pitch(rects)
    return [int(r.y() / pitch + 0.01) for r in rects]


def mixed_aspects(n):
    return [0.4 + (i * 7 % 11) * 0.2 for i in range(n)]


def test_empty():
    assert layout([]) == []


def test_bad_aspects():
    rects = layout([1.0, None, 0, -2, 0.7])
    assert len(rects) == 5
    assert all(r.width() > 0 and r.height() > 0 for r in rects)


def test_count_matches_for_every_n():
    for n in range(1, 41):
        assert len(layout(mixed_aspects(n))) == n


def test_no_overlap_inside_all_orientations():
    aspects = mixed_aspects(200)
    for orientation in range(4):
        assert_no_overlap_inside(layout(aspects, orientation=orientation), CONTAINER, orientation < 2)


def test_each_full_band_has_one_big_block():
    rects = layout([1.0] * 300)
    bands = band_of(rects)
    big_bands = [band for r, band in zip(rects, bands) if r in big_rects(rects)]
    for band in range(max(bands)):
        assert big_bands.count(band) == 1


def test_two_columns_skip_the_big_block():
    rects = layout([16 / 9] * 20, container=200)
    assert not all(abs(r.width() - r.height()) <= 1 for r in rects)


def test_infinite_aspect():
    assert len(layout([1.0, float("inf"), 1.0])) == 3


def test_blocks_without_tall_or_big_still_place_everything(monkeypatch):
    kept = tuple(block for block in bento.BLOCKS if block.name not in ("tall", "big"))
    monkeypatch.setattr(bento, "BLOCKS", kept)
    for n in range(1, 21):
        assert len(layout(mixed_aspects(n))) == n


def test_band_height_follows_blocks(monkeypatch):
    monkeypatch.setattr(bento, "BLOCKS", (bento.Block("single", 1, (bento.Slot(0, 0, 1, 1),)),))
    rects = layout([1.0] * 40)
    ys = sorted({r.y() for r in rects})
    assert all(b - a <= rects[0].height() + SPACING + 1 for a, b in zip(ys, ys[1:]))


def test_big_position_is_a_fraction_of_the_free_columns(monkeypatch):
    monkeypatch.setattr(bento, "BIG_POSITIONS", (1.0,))
    bigs = big_rects(layout([1.0] * 100))
    assert all(r.x() + r.width() == CONTAINER for r in bigs)


def test_big_block_position_cycles():
    rects = layout([1.0] * 300)
    bigs = sorted(big_rects(rects), key=lambda r: r.y())
    assert bigs[0].x() == 0
    assert bigs[1].x() + bigs[1].width() == CONTAINER


def test_order_is_kept():
    rects = layout(mixed_aspects(300))
    bands = band_of(rects)
    cell = min(r.width() for r in rects)
    for i in range(len(rects) - 1):
        assert bands[i] <= bands[i + 1]
        if bands[i] == bands[i + 1]:
            assert rects[i + 1].x() >= rects[i].x() - cell - SPACING - 1


def test_single_column():
    container = 120
    rects = layout(mixed_aspects(30), container=container)
    assert all(r.width() == container for r in rects)
    assert_no_overlap_inside(rects, container, True)


def test_portrait_images_prefer_tall():
    rects = layout([0.5] * 40)
    tall = [r for r in rects if r.height() > 1.8 * r.width()]
    assert len(tall) > len(rects) / 2


def test_hundred_thousand_items_is_fast():
    aspects = mixed_aspects(100_000)
    started = time.perf_counter()
    rects = layout(aspects)
    assert time.perf_counter() - started < 3.0
    assert len(rects) == len(aspects)


def test_edges_cover_length():
    result = edges(5, 1000, 10)
    assert result[0] == 0
    assert result[-1] == 1010
    assert all(a < b for a, b in zip(result, result[1:]))
    assert {b - a - 10 for a, b in zip(result, result[1:])} == {192}
