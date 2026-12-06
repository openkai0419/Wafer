import random

from extensions.additional_layout._bento_frames import (
    BAND_UNITS,
    FRAME_SIDES,
    MAX_BAND_UNITS,
    PATTERNS_PER_WIDTH,
    band_patterns,
    pack_band,
)
from extensions.additional_layout._bento_seams import SeamGrid, Slot


def covers_band(frames, units):
    cells = set()
    for f in frames:
        assert f.width in FRAME_SIDES and f.height in FRAME_SIDES
        covered = {(f.col + c, f.row + r) for c in range(f.width) for r in range(f.height)}
        assert not cells & covered
        cells |= covered
    return cells == {(c, r) for c in range(units) for r in range(BAND_UNITS)}


def test_pack_band_fills_the_band_within_the_limit():
    frames = pack_band(12, 18, random.Random(0), 20000)
    assert covers_band(frames, 12)
    grid = SeamGrid(12, BAND_UNITS)
    for owner, f in enumerate(frames):
        grid.fill(f, owner)
    assert max(grid.longest()) <= 18
    assert list(frames) == sorted(frames, key=lambda f: (f.row, f.col))


def test_shipped_patterns_are_valid_for_every_width():
    for units in range(4, MAX_BAND_UNITS + 1):
        patterns, limit = band_patterns(units)
        assert len(patterns) == PATTERNS_PER_WIDTH
        assert limit < BAND_UNITS
        for frames in patterns:
            assert covers_band(frames, units)
            grid = SeamGrid(units, BAND_UNITS)
            for owner, f in enumerate(frames):
                grid.fill(f, owner)
            assert max(grid.longest()) <= limit


def test_narrow_band_uses_full_width_frames():
    patterns, _ = band_patterns(3)
    assert patterns == ((Slot(0, 0, 3, 8), Slot(0, 8, 3, 8), Slot(0, 16, 3, 8)),)
