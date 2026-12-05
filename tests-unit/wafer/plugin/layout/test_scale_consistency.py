import math

import pytest

from wafer.plugin.layout.handler import layout_registry

SCREENS = ((1600, 900), (900, 1400))
BASES = (100, 200, 300)
SPACING = 4
ASPECTS = ([0.5] * 5 + [0.68] * 40 + [1.0] * 20 + [1.5] * 20 + [1.78] * 15) * 10
SMALLEST_ONLY = {"goldenSpiral"}


def run_layout(cls, base, width, height):
    calc = cls.create_calculator(ASPECTS, base, SPACING, width, height, 0)
    calc.run()
    return [calc._result[i] for i in range(len(calc._result))]


def typical_side_ratio(rects, base):
    sides = sorted(math.sqrt(r.width() * r.height()) for r in rects)
    trim = len(sides) // 10
    kept = sides[trim : len(sides) - trim]
    return sum(kept) / len(kept) / base


KNOWN_DEVIATIONS = {
    "justified": "rows always scale up to fill the width, so few images per row grow to 1.5x",
}


def layout_names():
    return [
        pytest.param(name, marks=pytest.mark.xfail(reason=KNOWN_DEVIATIONS[name], strict=True)) if name in KNOWN_DEVIATIONS else name
        for name in sorted(cls.NAME for cls in layout_registry.list_all())
    ]


def test_known_layouts_are_registered():
    names = {cls.NAME for cls in layout_registry.list_all()}
    assert {"justified", "masonry", "bento", "goldenSpiral", "multiSpan", "multiSpanTiling"} <= names


@pytest.mark.parametrize("name", layout_names())
def test_images_average_the_scale(name):
    cls = layout_registry.get(name)
    for width, height in SCREENS:
        for base in BASES:
            rects = run_layout(cls, base, width, height)
            if name in SMALLEST_ONLY:
                smallest = min(min(r.width(), r.height()) for r in rects) / base
                assert 0.5 <= smallest <= 2.0, f"{name} {width}x{height} base={base}: smallest {smallest:.2f}"
            else:
                ratio = typical_side_ratio(rects, base)
                assert 0.75 <= ratio <= 1.25, f"{name} {width}x{height} base={base}: average {ratio:.2f}"
