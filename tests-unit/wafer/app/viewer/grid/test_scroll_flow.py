import random
from itertools import pairwise

import pytest
from PySide6 import QtCore

from wafer.app.viewer.grid.scroll_flow import flow_scroll_value, line_of
from wafer.plugin.layout.calc import LayoutData
from wafer.plugin.layout.handler import layout_registry

VIEWPORT = 600


def rows_layout(counts, height=100, width=800):
    rects = []
    for row, count in enumerate(counts):
        cell = width // count
        rects += [QtCore.QRect(col * cell, row * height, cell, height) for col in range(count)]
    return LayoutData(rects, len(counts) * height, True)


def center_value(rects):
    return lambda i: rects[i].center().y() - VIEWPORT // 2


def flow_values(rects):
    value_at = center_value(rects)
    return [flow_scroll_value(rects, i, True, VIEWPORT, value_at) for i in range(len(rects))]


def test_a_row_takes_as_long_as_its_images():
    rects = rows_layout([4] * 5)
    values = flow_values(rects)

    steps = [b - a for a, b in pairwise(values[2:18])]

    assert steps == [25] * 15
    assert values[6] == center_value(rects)(6)


def test_rows_of_different_lengths_never_go_back():
    values = flow_values(rows_layout([1, 20, 3, 1, 8]))

    assert values == sorted(values)


def test_speed_is_constant_between_two_row_middles():
    values = flow_values(rows_layout([4, 6]))

    steps = [b - a for a, b in pairwise(values[2:8])]
    assert max(steps) - min(steps) <= 1


def test_the_flow_runs_the_other_way_in_a_reversed_axis():
    rects = rows_layout([4] * 5)
    forward = center_value(rects)

    def value_at(i):
        return -forward(i)

    values = [flow_scroll_value(rects, i, True, VIEWPORT, value_at) for i in range(20)]

    assert values == sorted(values, reverse=True)
    assert values[2] - values[3] == 25


def anchored_value(rects, anchor, orientation):
    def value_at(i):
        start, size = line_of(rects[i], orientation <= 1)
        if anchor == "center":
            return int(start + size / 2 - VIEWPORT / 2)
        return start + size - VIEWPORT if orientation == 3 else start

    return value_at


def stands_in_a_row(rects, index, horizontal):
    line = line_of(rects[index], horizontal)
    center = line[0] + line[1] / 2
    others = (line_of(rects[i], horizontal) for i in rects.calculate_visible_indices(center, center))
    return all(other == line for other in others if other[0] <= center < other[0] + other[1])


@pytest.mark.parametrize("orientation", range(4))
@pytest.mark.parametrize("anchor", ["top", "center"])
@pytest.mark.parametrize("layout", ["masonry", "bento", "multiSpan", "multiSpanTiling", "spiral"])
def test_the_shown_image_stays_on_screen(layout, anchor, orientation):
    rng = random.Random(7)
    aspects = [rng.choice([0.5, 0.68, 1.0, 1.5, 1.78]) for _ in range(500)]
    horizontal = orientation <= 1
    container = (1000, VIEWPORT) if horizontal else (VIEWPORT, 1000)
    calc = layout_registry.get(layout).create_calculator(aspects, 150, 4, *container, orientation)
    calc.run()
    rects = calc._result
    value_at = anchored_value(rects, anchor, orientation)

    for i in range(len(rects)):
        start, size = line_of(rects[i], horizontal)
        flowed = flow_scroll_value(rects, i, horizontal, VIEWPORT, value_at)
        if size > VIEWPORT:
            assert flowed == value_at(i), f"#{i}"
        elif stands_in_a_row(rects, i, horizontal):
            assert flowed < start + size and start < flowed + VIEWPORT, f"#{i}"
        else:
            assert flowed - 1 <= start and start + size <= flowed + VIEWPORT + 1, f"#{i}"


def test_a_single_image_and_the_last_image_have_a_position():
    single = rows_layout([1])
    rects = rows_layout([3, 3])

    assert flow_scroll_value(single, 0, True, VIEWPORT, center_value(single)) == center_value(single)(0)
    assert flow_scroll_value(rects, 5, True, VIEWPORT, center_value(rects)) == center_value(rects)(5)


def test_an_index_beyond_the_layout_has_no_flow_of_its_own():
    rects = rows_layout([3, 3])

    assert flow_scroll_value(rects, 9, True, VIEWPORT, lambda i: 123) == 123
