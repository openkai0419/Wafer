import math

import pytest
from wikitools.shoot import pen

PART = (200, 100, 80, 30)  # x, y, w, h
UP, DOWN, LEFT, RIGHT = -math.pi / 2, math.pi / 2, math.pi, 0.0


def entered_sides(p: pen.Pen) -> list[str]:
    """The side each arrowhead of `p` enters, once the check has found nothing wrong with any."""
    assert not [f for start, box, tip, head, pointing in p.aims if (f := pen.faults(start, box, tip, head, pointing))]
    return [pen.entered(box, tip) for _, box, tip, _, _ in p.aims]


@pytest.mark.parametrize(
    ("x", "y", "side"),
    [
        (60, 100, "left"),  # level with the part on its left: the number's underline is at y + 15.5, the part's middle
        (420, 100, "right"),
        (290, 220, "bottom"),
        (190, 230, "bottom"),  # below and a little to the left: still in front of the bottom side
        (300, -40, "top"),
    ],
)
def test_an_arrow_enters_the_side_of_its_part_that_faces_its_number_straight(x, y, side):
    p = pen.Pen(500, 300)
    pen.note(p, 1, x, y, PART, 1)
    assert entered_sides(p) == [side]
    p.ink()


def test_a_number_straight_below_its_part_stops_the_drawing():
    """Its underline would run past where the arrow enters, and the arrow would curl back."""
    with pytest.raises(ValueError, match="stands straight below"):
        pen.note(pen.Pen(500, 300), 1, 240, 220, PART, 1)


def test_an_arrow_without_a_number_is_held_to_the_same_rule():
    p = pen.Pen(500, 300)
    pen.note(p, None, 420, 100, PART, 1)
    assert entered_sides(p) == ["right"]


def test_each_of_several_arrows_from_one_number_enters_the_side_that_faces_it():
    p = pen.Pen(400, 500)
    parts = [(100, 40, 80, 28), (100, 200, 80, 28), (100, 360, 80, 28)]
    pen.note(p, 1, 30, 215, parts, 1)
    assert entered_sides(p) == ["bottom", "left", "top"]
    p.ink()


@pytest.mark.parametrize(
    ("start", "tip", "head", "fault"),
    [
        ((335, 60), (290, 115), DOWN, "aslant"),  # beside the right side, pointing down past it (Quit All)
        ((150, 200), (205, 138), UP, "end"),  # under the left end, pointing up at the part's corner (the menu button)
        ((60, 260), (193, 115), RIGHT, "front"),  # far below the left side, arriving level
        ((60, 115), (193, 115), DOWN, "aslant"),  # level on the left, arriving upright (the collecting bar)
        ((60, 115), (193, 103), RIGHT, "end"),  # into the left side at its top corner
        ((60, 115), (170, 115), RIGHT, "before"),  # stops far short of the part
        ((60, 115), (195, 95), RIGHT, "corner"),  # beyond two sides at once
    ],
)
def test_faults_name_an_arrowhead_that_does_not_point_straight_at_its_part(start, tip, head, fault):
    found = pen.faults(start, PART, tip, head, True)
    assert found
    assert any(fault in f for f in found)


def test_a_line_of_the_diagrams_may_come_around_but_still_enters_straight():
    p = pen.Pen(400, 400)
    a, b = (40, 300, 60, 40), (40, 40, 60, 40)
    pen.link(p, a, "left", b, "left", 1, via=[(10, 250), (10, 100)], both=True)
    assert entered_sides(p) == ["left", "left"]
    p.ink()


def test_ink_stops_on_an_arrowhead_that_does_not_point_straight_at_its_part():
    p = pen.Pen(400, 300)
    p.aim((335, 60), PART, (290, 115), (290, 105), True)  # Quit All: beside the right side, pointing down
    with pytest.raises(ValueError, match="do not point straight"):
        p.ink()
