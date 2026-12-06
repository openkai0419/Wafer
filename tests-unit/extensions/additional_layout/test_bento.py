import math
import random
import time
from collections import Counter, defaultdict

import pytest

from extensions.additional_layout import bento
from extensions.additional_layout.bento import MIN_SHARE, BentoCalculator, arrange, height, ideal_aspects, shares, width

BASE = 200
SPACING = 4
CONTAINER = 1000


def rects_of(aspects, container=CONTAINER, orientation=0, base=BASE):
    calc = BentoCalculator(aspects, base, SPACING, container, container, orientation)
    calc.run()
    return [calc._result[i] for i in range(len(calc._result))]


def mixed_aspects(n):
    return [0.4 + (i * 7 % 11) * 0.2 for i in range(n)]


def crop(aspect, region):
    return abs(math.log(aspect * height(region) / width(region)))


def test_empty():
    assert rects_of([]) == []


def test_bad_aspects():
    rects = rects_of([1.0, None, 0, -2, float("inf"), float("nan"), 0.7])
    assert len(rects) == 7
    assert all(r.width() > 0 and r.height() > 0 for r in rects)


def test_count_matches_for_every_n():
    for n in range(1, 61):
        assert len(rects_of(mixed_aspects(n))) == n


@pytest.mark.parametrize("orientation", range(4))
def test_no_overlap_inside_container(orientation):
    rects = rects_of(mixed_aspects(300), orientation=orientation)
    for i, a in enumerate(rects):
        if orientation < 2:
            assert 0 <= a.x() and a.x() + a.width() <= CONTAINER
        else:
            assert 0 <= a.y() and a.y() + a.height() <= CONTAINER
        for j in range(i + 1, len(rects)):
            assert not a.intersects(rects[j]), f"{i} and {j} overlap"


def test_same_input_gives_same_layout():
    aspects = mixed_aspects(300)
    assert rects_of(aspects) == rects_of(aspects)


@pytest.mark.parametrize("aspects", ([0.7, 1.3, 0.5], [1.8, 0.6, 1.0], [0.68, 0.68, 0.68]))
def test_region_of_the_ideal_aspect_fits_three_images_exactly(aspects):
    for shape, ideal in enumerate(ideal_aspects(aspects)):
        region = (0.0, 0.0, 1000.0 * ideal, 1000.0)
        slots = arrange(region, shape, aspects)
        assert len(slots) == 3
        assert math.isclose(sum(width(s) * height(s) for s in slots), width(region) * height(region))
        if min(min(width(s) / width(region), height(s) / height(region)) for s in slots) > MIN_SHARE + 1e-9:
            assert max(crop(a, s) for a, s in zip(aspects, slots)) < 1e-9


@pytest.mark.parametrize(("width", "base", "n"), ((1000, 200, 301), (2560, 80, 400)))
def test_every_frame_holds_three_images(monkeypatch, width, base, n):
    counts = []

    def counting(region, shape, aspects):
        counts.append(len(aspects))
        return arrange(region, shape, aspects)

    monkeypatch.setattr(bento, "arrange", counting)
    rects_of(mixed_aspects(n), container=width, base=base)
    assert sum(counts) == n
    assert set(counts[:-1]) == {3}


def test_portraits_get_tall_slots():
    rects = rects_of([0.6] * 300)
    assert sum(r.height() > r.width() for r in rects) / len(rects) > 0.8


def test_landscapes_get_wide_slots():
    rects = rects_of([1.7] * 300)
    assert sum(r.width() > r.height() for r in rects) / len(rects) > 0.8


def test_vertical_scroll_uses_the_other_axis_for_aspect():
    rects = rects_of([0.6] * 300, orientation=2)
    assert sum(r.height() > r.width() for r in rects) / len(rects) > 0.8


def test_sizes_vary():
    rects = rects_of(mixed_aspects(300))
    areas = sorted(r.width() * r.height() for r in rects)
    assert areas[-1] >= 4.0 * areas[0]


@pytest.mark.parametrize(("width", "base"), ((1000, 200), (1600, 120), (2560, 80)))
def test_tiles_follow_the_scale_on_wide_windows(width, base):
    rects = rects_of(mixed_aspects(600), container=width, base=base)
    sides = sorted(math.sqrt(r.width() * r.height()) for r in rects)
    kept = sides[len(sides) // 10 : -len(sides) // 10]
    assert 0.8 <= sum(kept) / len(kept) / base <= 1.2


def spread_aspects(n):
    rng = random.Random(1)
    return [2 ** rng.uniform(-1.3, 1.3) for _ in range(n)]


@pytest.mark.parametrize(("width", "base"), ((1000, 200), (1600, 120), (2560, 200), (2560, 80)))
def test_wide_windows_make_no_thinner_cells_than_narrow_ones(width, base):
    rects = rects_of(spread_aspects(3000), container=width, base=base)
    assert min(min(r.width(), r.height()) for r in rects) >= 0.2 * base


def neighbour_gaps(rects):
    gaps = Counter()
    for along_x in (True, False):
        by_start = defaultdict(list)
        for r in rects:
            by_start[r.x() if along_x else r.y()].append(r)
        for a in rects:
            end = a.x() + a.width() if along_x else a.y() + a.height()
            for gap in range(SPACING - 2, SPACING + 3):
                for b in by_start.get(end + gap, ()):
                    if along_x:
                        overlap = min(a.bottom(), b.bottom()) - max(a.top(), b.top())
                    else:
                        overlap = min(a.right(), b.right()) - max(a.left(), b.left())
                    if overlap >= 0:
                        gaps[gap] += 1
    return gaps


@pytest.mark.parametrize(("width", "base"), ((1601, 150), (1000, 200), (2560, 80)))
def test_every_gap_is_exactly_the_spacing(width, base):
    gaps = neighbour_gaps(rects_of(spread_aspects(3000), container=width, base=base))
    assert set(gaps) == {SPACING}


def test_shares_keep_every_part_above_the_minimum():
    fractions = shares([0.05, 1, 3])
    assert math.isclose(sum(fractions), 1)
    assert min(fractions) >= MIN_SHARE - 1e-9


@pytest.mark.parametrize(("width", "base"), ((1000, 200), (2560, 80)))
def test_hundred_thousand_items_is_fast(width, base):
    aspects = mixed_aspects(100_000)
    started = time.perf_counter()
    rects = rects_of(aspects, container=width, base=base)
    assert time.perf_counter() - started < 3.0
    assert len(rects) == len(aspects)
