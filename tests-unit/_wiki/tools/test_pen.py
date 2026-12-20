import math
import re

import pytest
from PIL import Image, ImageDraw, ImageFont
from wikitools.shoot import pen

PART = (200, 100, 80, 30)  # x, y, w, h
UP, DOWN, LEFT, RIGHT = -math.pi / 2, math.pi / 2, math.pi, 0.0


def faults_of(p: pen.Pen) -> list[list[str]]:
    return [pen.faults(start, box, tip, head, pointing, path, p.busy, p.avoided, p.light) for start, box, tip, head, pointing, path in p.aims]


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


VIEWER, WEBUI, TRAY = (117, 0, 210, 147), (117, 228, 210, 147), (170, 494, 104, 48)
DB, INDEXER = (476, 157, 72, 60), (656, 157, 72, 60)
TRAY_WHOLE, INDEXER_WHOLE = (170, 494, 104, 100.8), (656, 157, 72, 112.8)  # with the name and line below


def head_of(p: pen.Pen, k: int = 0) -> float:
    return p.aims[k][3]


def test_facing_sides_off_line_make_an_even_arc_that_leaves_leaning_toward_square():
    """Viewer to the database: one arc of ARC_RADIUS, leaving the Viewer flatter than it arrives."""
    p = pen.Pen(904, 597)
    pen.links(p, [(VIEWER, "right", DB, "left", False)], 1)
    (pts,) = p.lines
    assert pts[0] == pytest.approx((334, 73.5), abs=0.5)
    assert pts[-1] == pytest.approx((469, 187), abs=0.5)
    leave = math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])
    arrive = head_of(p)
    assert 0 < leave < arrive < math.radians(70)
    assert not pen.uneven(p.lines)
    p.ink()


def dark_picture_with_light_block(w: int, h: int, block: tuple[int, int, int, int]) -> Image.Image:
    """A flat dark picture (2x px) of w x h CSS px with a white block x, y, w, h (CSS px), such as a white photo."""
    im = Image.new("RGB", (w * 2, h * 2), (40, 40, 40))
    x, y, bw, bh = block
    ImageDraw.Draw(im).rectangle([x * 2, y * 2, (x + bw) * 2, (y + bh) * 2], fill=(245, 245, 245))
    return im


def test_an_arrow_running_along_a_light_part_of_the_picture_stops_the_ink():
    """Its white ink would vanish over a white photo, cutting the arrow in two."""
    p = pen.Pen(400, 300)
    p.over(dark_picture_with_light_block(400, 300, (60, 60, 200, 200)), 0, 0)
    pen.note(p, 1, 40, 280, (300, 40, 60, 30), 1)
    assert any("light part" in f for found in faults_of(p) for f in found)
    with pytest.raises(ValueError, match="light part"):
        p.ink()


def test_an_arrow_may_cross_a_narrow_light_part_and_thin_light_text():
    """A light bar narrower than LIGHT_RUN, and light text on a dark picture, which is no light area."""
    im = picture_with_text(400, 300, "Frame-by-frame playback for animated image formats.", 20, 200)
    ImageDraw.Draw(im).rectangle([200, 0, 220, 600], fill=(245, 245, 245))
    p = pen.Pen(400, 300)
    p.over(im, 0, 0)
    pen.note(p, 1, 20, 140, (300, 120, 60, 30), 1)
    assert entered_sides(p) == ["left"]
    p.ink()


def test_a_dark_picture_laid_over_a_light_one_is_not_light():
    """A menu laid over a white photo: the arrow runs over the menu, in front."""
    p = pen.Pen(400, 300)
    p.over(dark_picture_with_light_block(400, 300, (60, 60, 200, 200)), 0, 0)
    p.over(Image.new("RGB", (400, 400), (40, 40, 40)), 40, 40)
    pen.note(p, 1, 40, 220, (300, 40, 60, 30), 1)
    assert not any("light part" in f for found in faults_of(p) for f in found)


def test_a_plain_picture_laid_over_text_hides_it_from_the_arrows():
    """The arrow that runs over the text under the first name, once a plain picture lies in front of the text."""
    p = pen.Pen(400, 300)
    p.over(picture_with_text(400, 300, "Frame-by-frame playback for animated image formats.", 20, 62), 0, 0)
    p.over(Image.new("RGB", (800, 600), (40, 40, 40)), 0, 0)
    pen.note(p, 1, 40, 200, (30, 30, 88, 28), 1)
    assert entered_sides(p) == ["bottom"]
    p.ink()


def test_facing_sides_level_make_a_straight_line():
    p = pen.Pen(904, 597)
    pen.links(p, [(INDEXER, "left", DB, "right", False)], 1)
    assert {round(y, 6) for _, y in p.lines[0]} == {187}
    p.ink()


def test_lines_that_share_a_side_leave_it_spread_in_the_order_of_their_other_nodes():
    p = pen.Pen(904, 597)
    pen.links(p, [(WEBUI, "right", DB, "left", False), (VIEWER, "right", DB, "left", False)], 1)
    assert [pts[-1][1] for pts in p.lines] == pytest.approx([197, 177])
    p.ink()


def test_an_arc_between_far_offset_nodes_slides_its_ends_along_their_sides_to_lean_at_most_lean():
    """The Tray below and between the Viewer and the WebUI of the tall diagram."""
    p = pen.Pen(320, 682)
    viewer, tray = (32, 0, 116, 134), (108, 186, 104, 100.8)
    pen.links(p, [(tray, "top", viewer, "bottom", True)], 1)
    (s, *_, e) = p.lines[0]
    assert s[0] < 160 and e[0] > 90
    assert math.atan2(abs(e[0] - s[0]), s[1] - e[1]) <= pen.LEAN + 1e-6
    p.ink()


def test_a_line_from_sides_at_a_right_angle_turns_one_corner_of_corner_radius():
    p = pen.Pen(904, 597)
    pen.links(p, [(TRAY, "right", INDEXER_WHOLE, "bottom", True)], 1)
    assert pen.corners(p.lines[0]) == pytest.approx([pen.CORNER_RADIUS], rel=0.12)
    p.ink()


def test_a_line_between_the_same_sides_comes_around_with_two_corners_of_corner_radius():
    p = pen.Pen(904, 597)
    pen.links(p, [(TRAY, "left", VIEWER, "left", True)], 1)
    pts = p.lines[0]
    assert min(x for x, _ in pts) == pytest.approx(110 - pen.CORNER_RADIUS, abs=0.5)
    assert pen.corners(pts) == pytest.approx([pen.CORNER_RADIUS] * 2, rel=0.12)
    p.ink()


def test_a_line_that_comes_around_keeps_inside_the_picture_and_leaves_aslant_where_it_has_no_room():
    """The Viewer of the tall diagram stands 32 px from the left edge: its line cannot turn square."""
    p = pen.Pen(320, 682)
    pen.links(p, [((32, 0, 116, 81.2), "left", (74, 566, 72, 60), "left", False)], 1)
    pts = p.lines[0]
    assert min(x for x, _ in pts) == pytest.approx(pen.MARGIN, abs=0.5)
    leave = math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])
    assert math.radians(100) < leave < math.radians(170)
    assert pen.corners(pts)[-1] == pytest.approx(pen.CORNER_RADIUS, rel=0.12)
    p.ink()


def test_a_line_that_comes_around_from_a_node_too_near_the_edge_stops_where_it_has_no_room_to_leave():
    """The Viewer of the tall diagram 24 px from the left edge: its line would slide along its side."""
    with pytest.raises(ValueError, match="away from the edge of the picture"):
        pen.links(pen.Pen(320, 682), [((24, 0, 116, 81.2), "left", (74, 566, 72, 60), "left", False)], 1)


def test_facing_sides_turned_away_from_each_other_have_no_line():
    with pytest.raises(ValueError, match="does not face"):
        pen.links(pen.Pen(904, 597), [(DB, "right", VIEWER, "left", False)], 1)


def test_a_line_of_the_diagrams_over_another_node_stops_the_ink():
    p = pen.Pen(400, 200)
    a, other, b = (10, 80, 40, 40), (170, 70, 40, 60), (340, 80, 40, 40)
    for node in (a, other, b):
        p.avoid(node)
    pen.links(p, [(a, "right", b, "left", False)], 1)
    with pytest.raises(ValueError, match="runs over something else"):
        p.ink()


def test_a_line_of_the_diagrams_may_leave_and_reach_the_wider_boxes_of_its_own_nodes():
    """A node's box with its name and line below holds the picture the line leaves or points at."""
    p = pen.Pen(400, 200)
    p.avoid((10, 80, 40, 100))
    p.avoid((340, 80, 40, 100))
    pen.links(p, [((10, 80, 40, 40), "right", (340, 80, 40, 40), "left", True)], 1)
    p.ink()


@pytest.mark.parametrize(
    ("tip", "head", "fault"),
    [
        ((446, 164), math.radians(53), "the head stops 30 px before the node"),
        ((464, 164), math.radians(-45), "the head does not point into the node"),
        ((480, 180), 0.0, "the head stops inside the node"),
    ],
)
def test_a_line_of_the_diagrams_that_falls_short_of_its_node_or_heads_past_it_is_a_fault(tip, head, fault):
    assert fault in pen.faults(VIEWER, DB, tip, head, False)


def test_an_arc_that_bends_at_its_start_and_runs_straight_after_is_uneven():
    """Viewer to the database as it was drawn through hand-placed points: curving most just after it leaves."""
    (fault,) = pen.uneven([[(334, 73.5), (360, 84), (393, 105.5), (433, 136.5), (481, 177.7)]])
    assert "bends in one part and runs straight in another (turns 14, 4, 1°" in fault


def test_corners_of_one_diagram_turning_with_radii_far_apart_are_uneven():
    """Tray to Viewer as it was drawn through hand-placed points, two tight corners; Tray to Indexer one wide corner."""
    tight = [(163, 518), (123, 518), (50, 516), (42, 460), (41, 300), (42, 147), (60, 80), (70, 73.5), (110, 73.5)]
    wide = [(281, 518), (321, 518), (452, 518), (612, 516), (668, 500), (690, 462), (692, 316.8), (692, 276.8)]
    (fault,) = pen.uneven([tight, wide])
    assert re.search(r"corners turn with radii 3\d .* and 6\d ", fault)
