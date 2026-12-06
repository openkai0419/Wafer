import math

import pytest

from extensions.additional_layout.bento_trial import BentoTrialLayout, BentoTrialThreeLayout, shares

BASE = 200
SPACING = 4
CONTAINER = 1000
LAYOUTS = (BentoTrialLayout, BentoTrialThreeLayout)


def rects_of(layout, aspects, container=CONTAINER, orientation=0, base=BASE):
    calc = layout.create_calculator(aspects, base, SPACING, container, container, orientation)
    calc.run()
    return [calc._result[i] for i in range(len(calc._result))]


def mixed_aspects(n):
    return [0.4 + (i * 7 % 11) * 0.2 for i in range(n)]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_empty(layout):
    assert rects_of(layout, []) == []


@pytest.mark.parametrize("layout", LAYOUTS)
def test_bad_aspects(layout):
    rects = rects_of(layout, [1.0, None, 0, -2, float("inf"), float("nan"), 0.7])
    assert len(rects) == 7
    assert all(r.width() > 0 and r.height() > 0 for r in rects)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_count_matches_for_every_n(layout):
    for n in range(1, 60):
        assert len(rects_of(layout, mixed_aspects(n))) == n


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("orientation", range(4))
def test_no_overlap_inside_container(layout, orientation):
    rects = rects_of(layout, mixed_aspects(300), orientation=orientation)
    hz = orientation < 2
    for i, a in enumerate(rects):
        if hz:
            assert 0 <= a.x() and a.x() + a.width() <= CONTAINER
        else:
            assert 0 <= a.y() and a.y() + a.height() <= CONTAINER
        for j in range(i + 1, len(rects)):
            assert not a.intersects(rects[j]), f"{i} and {j} overlap"


@pytest.mark.parametrize("layout", LAYOUTS)
def test_same_input_same_layout(layout):
    aspects = mixed_aspects(200)
    assert rects_of(layout, aspects) == rects_of(layout, aspects)


@pytest.mark.parametrize(("layout", "least_fitting"), ((BentoTrialLayout, 0.8), (BentoTrialThreeLayout, 0.5)))
@pytest.mark.parametrize("container", (1000, 1600, 2560))
def test_portraits_get_tall_slots(layout, least_fitting, container):
    aspects = [0.68] * 300
    rects = rects_of(layout, aspects, container=container, base=150)
    crops = [abs(math.log(0.68 * r.height() / r.width())) for r in rects]
    assert sum(c < math.log(1.25) for c in crops) / len(crops) > least_fitting


@pytest.mark.parametrize("layout", LAYOUTS)
def test_vertical_scroll_uses_the_other_axis_for_aspect(layout):
    rects = rects_of(layout, [0.68] * 200, orientation=2)
    assert sum(r.height() > r.width() for r in rects) / len(rects) > 0.8


def test_shares_keep_every_part_above_the_minimum():
    fractions = shares([0.05, 1, 3])
    assert math.isclose(sum(fractions), 1)
    assert min(fractions) >= 0.2 - 1e-9
