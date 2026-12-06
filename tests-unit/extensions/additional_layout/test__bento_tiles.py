from extensions.additional_layout import _bento_tiles as tiles
from extensions.additional_layout._bento_seams import Slot
from extensions.additional_layout._bento_tiles import (
    GRAINS,
    TILINGS_PER_FRAME,
    frame_tilings,
    grain_for,
)


def assert_covers(tiling, width, height, shapes):
    cells = set()
    for s in tiling:
        assert (s.width, s.height) in shapes
        covered = {(s.col + c, s.row + r) for c in range(s.width) for r in range(s.height)}
        assert not cells & covered
        cells |= covered
    assert cells == {(c, r) for c in range(width) for r in range(height)}
    assert list(tiling) == sorted(tiling, key=lambda s: (s.row, s.col))


def test_every_frame_size_and_grain_is_covered():
    for width in range(4, 10):
        for height in range(4, 10):
            for grain in GRAINS:
                used = grain_for(width, height, grain)
                shapes = {(t.width, t.height) for t in GRAINS[used]}
                found = frame_tilings(width, height, grain)
                assert 1 <= len(found) <= TILINGS_PER_FRAME
                for tiling in found:
                    assert_covers(tiling, width, height, shapes)


def test_grain_falls_back_when_it_cannot_split():
    assert grain_for(5, 6, "medium") == "fine"
    assert grain_for(7, 8, "coarse") == "medium"
    assert grain_for(8, 8, "coarse") == "coarse"


def test_large_frames_are_split_into_leaves():
    for grain in GRAINS:
        for width, height in ((36, 36), (36, 16), (18, 27), (10, 10)):
            used = grain_for(width, height, grain)
            shapes = {(t.width, t.height) for t in GRAINS[used]}
            for tiling in frame_tilings(width, height, grain):
                assert_covers(tiling, width, height, shapes)


def test_coarse_frame_can_be_one_tile():
    assert frame_tilings(6, 6, "coarse") == ((Slot(0, 0, 6, 6),),)


def clear_caches():
    frame_tilings.cache_clear()
    tiles.leaf_tilings.cache_clear()


def test_same_frame_gives_same_tilings():
    for width, height in ((9, 9), (36, 36)):
        clear_caches()
        first = frame_tilings(width, height, "fine")
        clear_caches()
        assert frame_tilings(width, height, "fine") == first


def test_thin_frames_are_covered_by_every_grain():
    for width, height in ((2, 8), (3, 8), (8, 2), (8, 3)):
        for grain in GRAINS:
            shapes = {(t.width, t.height) for t in GRAINS[grain_for(width, height, grain)]}
            for tiling in frame_tilings(width, height, grain):
                assert_covers(tiling, width, height, shapes)


def test_large_frame_has_several_tilings():
    assert len(frame_tilings(36, 36, "fine")) > 1


def test_striped_fallback_covers_when_search_finds_nothing(monkeypatch):
    monkeypatch.setattr(tiles, "random_tiling", lambda *args: None)
    clear_caches()
    try:
        for grain in GRAINS:
            shapes = {(t.width, t.height) for t in GRAINS[grain]}
            for tiling in tiles.leaf_tilings(9, 9, grain):
                assert_covers(tiling, 9, 9, shapes)
    finally:
        clear_caches()


def test_pinwheel_parts_cover_the_region():
    import random

    sides = tiles.sides_of("fine")
    parts = tiles.pinwheel(0, 0, 18, 18, sides, random.Random(1))
    assert len(parts) == 5
    cells = set()
    for x, y, w, h in parts:
        assert tiles.tileable(w, sides) and tiles.tileable(h, sides)
        covered = {(x + c, y + r) for c in range(w) for r in range(h)}
        assert not cells & covered
        cells |= covered
    assert cells == {(c, r) for c in range(18) for r in range(18)}
