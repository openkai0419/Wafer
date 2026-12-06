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


def test_same_frame_gives_same_tilings():
    frame_tilings.cache_clear()
    first = frame_tilings(9, 9, "fine")
    frame_tilings.cache_clear()
    assert frame_tilings(9, 9, "fine") == first


def test_coarse_frame_can_be_one_tile():
    assert frame_tilings(6, 6, "coarse") == ((Slot(0, 0, 6, 6),),)
