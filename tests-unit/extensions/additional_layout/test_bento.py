import math
import time

from extensions.additional_layout import bento
from extensions.additional_layout.bento import BentoCalculator, region_tilings

BASE = 200
SPACING = 4
CONTAINER = 1000


def layout(aspects, container=CONTAINER, orientation=0, base=BASE):
    calc = BentoCalculator(aspects, base, SPACING, container, container, orientation)
    calc.run()
    return [calc._result[i] for i in range(len(calc._result))], calc._result.total_extent


def rects_of(aspects, **kwargs):
    return layout(aspects, **kwargs)[0]


def mixed_aspects(n):
    return [0.4 + (i * 7 % 11) * 0.2 for i in range(n)]


def cell_size(rects):
    return min(min(r.width(), r.height()) for r in rects)


def grid_pitch(rects, container=CONTAINER):
    cols = round((container + SPACING) / ((cell_size(rects) + SPACING) / 2))
    return (container + SPACING) / cols


def tile_shape(rect, pitch):
    return round((rect.width() + SPACING) / pitch), round((rect.height() + SPACING) / pitch)


def assert_no_overlap_inside(rects, container, hz):
    for i, a in enumerate(rects):
        assert a.width() > 0 and a.height() > 0
        if hz:
            assert 0 <= a.x() and a.x() + a.width() <= container
        else:
            assert 0 <= a.y() and a.y() + a.height() <= container
        for j in range(i + 1, len(rects)):
            assert not a.intersects(rects[j]), f"{i} and {j} overlap"


def test_empty():
    assert rects_of([]) == []


def test_bad_aspects():
    rects = rects_of([1.0, None, 0, -2, float("inf"), float("nan"), 0.7])
    assert len(rects) == 7
    assert all(r.width() > 0 and r.height() > 0 for r in rects)


def test_count_matches_for_every_n():
    for n in range(1, 61):
        assert len(rects_of(mixed_aspects(n))) == n


def test_no_overlap_inside_all_orientations():
    aspects = mixed_aspects(200)
    for orientation in range(4):
        assert_no_overlap_inside(rects_of(aspects, orientation=orientation), CONTAINER, orientation < 2)


def test_any_column_count_is_filled_with_big_tiles_only():
    shapes = {(tile.width, tile.height) for tile in bento.TILES}
    for container in range(70, 1200, 61):
        rects, extent = layout(mixed_aspects(400), container=container)
        pitch = grid_pitch(rects, container)
        cols = round((container + SPACING) / pitch)
        full_rows = int((extent - bento.BAND_ROWS * pitch) / pitch)
        for row in range(full_rows):
            for col in range(cols):
                x, y = (col + 0.5) * pitch, (row + 0.5) * pitch
                assert any(r.contains(int(x), int(y)) for r in rects), f"container={container}: hole at col {col} row {row}"
        assert {tile_shape(r, pitch) for r in rects} <= shapes, f"container={container}"


def test_tilings_cover_the_region():
    shapes = {(tile.width, tile.height) for tile in bento.TILES}
    for width in bento.REGION_WIDTHS:
        found = region_tilings(width)
        assert len(found) >= 10
        for tiling in found:
            cells = set()
            for slot in tiling:
                assert (slot.width, slot.height) in shapes
                covered = {(slot.col + c, slot.row + r) for c in range(slot.width) for r in range(slot.height)}
                assert not cells & covered
                cells |= covered
            assert cells == {(c, r) for c in range(width) for r in range(bento.BAND_ROWS)}


def test_same_input_gives_same_layout():
    aspects = mixed_aspects(300)
    assert rects_of(aspects) == rects_of(aspects)


def test_portrait_images_prefer_tall_tiles():
    rects = rects_of([0.6] * 200)
    assert sum(1 for r in rects if r.height() > r.width()) > len(rects) / 2


def test_landscape_images_prefer_wide_tiles():
    rects = rects_of([1.7] * 200)
    assert sum(1 for r in rects if r.width() > r.height()) > len(rects) / 2


def test_sizes_vary():
    rects = rects_of(mixed_aspects(300))
    areas = sorted(r.width() * r.height() for r in rects)
    assert areas[-1] >= 2.0 * areas[0]


def test_images_match_the_scale():
    aspects = ([0.5] * 5 + [0.68] * 40 + [1.0] * 20 + [1.5] * 20 + [1.78] * 15) * 10
    for width, height in ((1600, 900), (900, 1400)):
        for base in (100, 200, 300):
            calc = BentoCalculator(aspects, base, SPACING, width, height, 0)
            calc.run()
            sides = sorted(math.sqrt(r.width() * r.height()) for r in (calc._result[i] for i in range(len(calc._result))))
            trim = len(sides) // 10
            kept = sides[trim : len(sides) - trim]
            ratio = sum(kept) / len(kept) / base
            assert 0.85 <= ratio <= 1.15, f"{width}x{height} base={base}: {ratio:.2f}"


def test_narrow_grid_keeps_landscape_images_out_of_tall_cells():
    rects = rects_of([1.78] * 40, container=600, base=900)
    assert sum(1 for r in rects if r.height() > r.width()) < len(rects) / 4


def test_order_is_kept():
    rects, _ = layout(mixed_aspects(300))
    pitch = grid_pitch(rects)
    band_pitch = bento.BAND_ROWS * pitch
    bands = [math.floor((r.y() + 1) / band_pitch) for r in rects]
    for i in range(len(rects) - 1):
        assert bands[i] <= bands[i + 1]
        if bands[i] == bands[i + 1]:
            assert rects[i + 1].x() >= rects[i].x() - max(bento.REGION_WIDTHS) * pitch


def test_hundred_thousand_items_is_fast():
    aspects = mixed_aspects(100_000)
    started = time.perf_counter()
    rects = rects_of(aspects)
    assert time.perf_counter() - started < 3.0
    assert len(rects) == len(aspects)
