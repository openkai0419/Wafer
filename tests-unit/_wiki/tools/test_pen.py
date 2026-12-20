import math

import pytest
from PIL import Image, ImageDraw, ImageFont
from wikitools.shoot import pen

PART = (200, 100, 80, 30)  # x, y, w, h
UP, DOWN, LEFT, RIGHT = -math.pi / 2, math.pi / 2, math.pi, 0.0


def faults_of(p: pen.Pen) -> list[list[str]]:
    return [pen.faults(start, box, tip, head, pointing, path, p.busy, p.avoided) for start, box, tip, head, pointing, path in p.aims]


def entered_sides(p: pen.Pen) -> list[str]:
    """The side each arrowhead of `p` enters, once the check has found nothing wrong with any."""
    assert not [f for f in faults_of(p) if f]
    return [pen.entered(box, tip) for _, box, tip, *_ in p.aims]


def picture_with_text(w: int, h: int, text: str, x: int, y: int) -> Image.Image:
    """A flat dark picture (2x px) of w x h CSS px with a line of text at x, y (CSS px)."""
    im = Image.new("RGB", (w * 2, h * 2), (40, 40, 40))
    ImageDraw.Draw(im).text((x * 2, y * 2), text, fill=(220, 220, 220), font=ImageFont.truetype("segoeui.ttf", 26))
    return im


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
    """Its underline would run past where the arrow enters, and the arrow would curl back into a hook."""
    with pytest.raises(ValueError, match="stands straight below"):
        pen.note(pen.Pen(500, 300), 1, 240, 220, PART, 1)


def test_a_bent_arrow_from_a_number_straight_below_its_part_stops_the_drawing_too():
    with pytest.raises(ValueError, match="stands straight below"):
        pen.note(pen.Pen(500, 300), 1, 240, 220, PART, 1, bend=0.85)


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


def test_bent_arrows_from_one_number_beside_a_column_enter_each_side_aslant():
    """The Plugin Manager: a number left of a column of names reaches each name's left side, the far ones aslant."""
    p = pen.Pen(400, 500)
    parts = [(100, 40, 80, 28), (100, 200, 80, 28), (100, 360, 80, 28)]
    pen.note(p, 1, 30, 215, parts, 1, side="left", bend=0.55)
    assert entered_sides(p) == ["left", "left", "left"]
    slants = [pen.turn(head, RIGHT) for _, _, _, head, _, _ in p.aims]
    assert max(slants) > math.radians(20)
    p.ink()


def test_a_bent_arrow_from_below_and_aside_enters_the_bottom_aslant():
    """Restart of the Plugin Manager: the number lower left, the arrow running right and turning up into the bottom."""
    p = pen.Pen(500, 400)
    ring = (60, 100, 91, 41)
    pen.note(p, 3, 30, 166, ring, 1, bend=0.85)
    assert entered_sides(p) == ["bottom"]
    assert pen.turn(p.aims[0][3], UP) > math.radians(10)
    p.ink()


@pytest.mark.parametrize(
    ("start", "box", "tip", "head", "fault"),
    [
        # the three the user disliked, as they were drawn: a number beside its part, the arrow upright
        ((-30, 123.5), (3, 34, 31, 27), (2, 66), math.radians(-82), "corner"),  # the menu button: at its corner
        ((-36, 69), (8, 30, 196, 3), (3, 31.5), math.radians(-73), "slides"),  # the collecting bar: up its left end
        ((337, 204), (185, 229, 115, 21), (307, 239), math.radians(106), "slides"),  # Quit All: down past its right side
        ((60, 115), (200, 100, 80, 30), (240, 93), DOWN, "turns away"),  # level on the left, over the top and down into it
        ((60, 115), (193, 103), None, RIGHT, "end"),  # into the left side at its top corner
        ((60, 115), (170, 115), None, RIGHT, "before"),  # stops far short of the part
        ((60, 115), (195, 95), None, RIGHT, "corner"),  # beyond two sides at once
    ],
)
def test_faults_name_an_arrowhead_that_does_not_point_at_its_part(start, box, tip, head, fault):
    if tip is None:
        box, tip = PART, box
    found = pen.faults(start, box, tip, head, True)
    assert any(fault in f for f in found), found


def test_an_arrowhead_may_enter_aslant_as_far_as_it_still_heads_into_the_part():
    assert pen.faults((60, 160), PART, (193, 115), math.radians(-40), True) == []
    assert pen.faults((60, 160), PART, (193, 115), math.radians(-50), True)


def test_ink_stops_on_an_arrowhead_that_does_not_point_at_its_part():
    p = pen.Pen(400, 300)
    p.aim((337, 60), PART, (287, 115), (284, 105), True, [(337, 60), (284, 105)])  # Quit All: beside the right side, pointing down
    with pytest.raises(ValueError, match="do not point at their part"):
        p.ink()


def test_an_arrow_over_text_of_the_picture_stops_the_ink():
    """A number below a column of names, its arrow running up over the line of text under the first name."""
    p = pen.Pen(400, 300)
    p.over(picture_with_text(400, 300, "Frame-by-frame playback for animated image formats.", 20, 62), 0, 0)
    pen.note(p, 1, 40, 200, (30, 30, 88, 28), 1)
    assert any("runs over something else" in f for found in faults_of(p) for f in found)
    with pytest.raises(ValueError, match="runs over something else"):
        p.ink()


def test_an_arrow_beside_the_text_or_across_a_thin_line_is_free_to_pass():
    """The same name pointed at from its left, and a line (a border, a scroll bar) crossed on the way."""
    im = picture_with_text(400, 300, "Frame-by-frame playback for animated image formats.", 40, 62)
    ImageDraw.Draw(im).line([(24, 0), (24, 600)], fill=(200, 200, 200), width=3)
    p = pen.Pen(400, 300)
    p.over(im, 0, 0)
    pen.note(p, 1, -10, 150, [(44, 30, 88, 28)], 1, side="left", bend=0.55)
    assert entered_sides(p) == ["left"]
    p.ink()


def test_a_line_of_the_diagrams_may_come_around_but_still_enters_straight():
    p = pen.Pen(400, 400)
    a, b = (40, 300, 60, 40), (40, 40, 60, 40)
    pen.link(p, a, "left", b, "left", 1, via=[(10, 250), (10, 100)], both=True)
    assert entered_sides(p) == ["left", "left"]
    p.ink()


def test_a_smooth_line_of_the_diagrams_enters_aslant():
    """Viewer to the database in the diagram: one curve from the right of one node down into the left of the other."""
    p = pen.Pen(600, 300)
    viewer, db = (117, 0, 210, 147), (488, 163, 48, 49)
    pen.link(p, viewer, "right", db, "left", 1, via=[(360, 84), (393, 105.5), (433, 136.5)], b_at=0.3, square=False)
    assert entered_sides(p) == ["left"]
    assert pen.turn(p.aims[0][3], RIGHT) > math.radians(30)
    p.ink()


def test_a_straight_slanting_line_of_the_diagrams_enters_both_ends_aslant():
    p = pen.Pen(320, 300)
    pen.link(p, (108, 186, 104, 48), "top", (32, 0, 116, 134), "bottom", 1, a_at=0.27, b_at=0.66, both=True, square=False)
    assert entered_sides(p) == ["bottom", "top"]
    p.ink()


def test_a_line_of_the_diagrams_over_another_node_stops_the_ink():
    p = pen.Pen(400, 200)
    a, other, b = (10, 80, 40, 40), (170, 70, 40, 60), (340, 80, 40, 40)
    for node in (a, other, b):
        p.avoid(node)
    pen.link(p, a, "right", b, "left", 1)
    with pytest.raises(ValueError, match="runs over something else"):
        p.ink()


def test_a_line_of_the_diagrams_may_leave_and_reach_the_wider_boxes_of_its_own_nodes():
    """A node's box with its name and line below holds the drawing the line leaves or points at."""
    p = pen.Pen(400, 200)
    a, b = (10, 80, 40, 40), (340, 80, 40, 40)
    p.avoid((0, 70, 60, 100))
    p.avoid((330, 70, 60, 100))
    pen.link(p, a, "right", b, "left", 1, both=True)
    p.ink()
