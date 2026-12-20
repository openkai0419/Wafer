import math

import pytest
from wikitools.shoot import pen


def head_of(p: pen.Pen) -> float:
    (_, _, head), *rest = p.aims
    assert not rest
    return head


def turn(a: float, b: float) -> float:
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def test_an_arrow_from_beside_its_target_arrives_level():
    p = pen.Pen(400, 200)
    pen.note(p, None, 20, 110, (260, 80), 1)
    assert turn(head_of(p), 0) < math.radians(15)
    p.ink()


def test_an_arrow_from_below_its_target_arrives_upright():
    p = pen.Pen(400, 200)
    pen.note(p, 1, 120, 160, (100, 40), 1, k=0.85)
    assert turn(head_of(p), -math.pi / 2) < math.radians(30)
    p.ink()


def test_each_ray_points_the_way_its_target_lies():
    p = pen.Pen(400, 400)
    pen.note(p, 1, 30, 200, [(90, 60), (90, 210), (90, 340)], 1)
    assert len(p.aims) == 3
    assert not [a for a in p.aims if pen.misaimed(*a)]


@pytest.mark.parametrize(("to", "head", "wrong"), [((100, -40), -math.pi / 2, True), ((100, -40), 0, False), ((30, -100), -math.pi / 2, False), ((30, -100), 0, True), ((-100, 10), 0, True)])
def test_misaimed_compares_the_head_with_the_way_to_the_target(to, head, wrong):
    assert pen.misaimed((0, 0), to, head) is wrong


def test_ink_stops_on_an_arrow_that_points_away_from_its_target():
    p = pen.Pen(200, 200)
    p.aim((10, 100), (150, 90), (150, 140))  # beside its target, arriving upright
    with pytest.raises(ValueError, match="do not point"):
        p.ink()
