from PySide6 import QtCore

from wafer.app.viewer.grid.scroll_keep import MAX_VISIBLE, LayoutShape, capture_view, resolve_scroll
from wafer.plugin.layout.calc import LayoutData

VP = 600
SHAPE = LayoutShape(base_height=100, secondary=800, orientation=0, layout_mode="justified", spacing=4)
ZOOMED = LayoutShape(base_height=160, secondary=800, orientation=0, layout_mode="justified", spacing=4)


def rows(n, h=100):
    return LayoutData([QtCore.QRectF(0, i * h, 800, h) for i in range(n)], n * h, True)


def columns(n, w=100):
    return LayoutData([QtCore.QRectF(i * w, 0, w, 600) for i in range(n)], n * w, False)


def names(n, prefix="p"):
    return [f"{prefix}{i}" for i in range(n)]


def visible(rects, value):
    return rects.calculate_visible_indices(value, value + VP)


def snap(paths, rects, value, selected=None, at_end=False, shape=SHAPE, hz=True, anchor=0.5):
    return capture_view(
        rects,
        visible(rects, value) if hz else rects.calculate_visible_indices(value, value + VP),
        lambda i: paths[i] if 0 <= i < len(paths) else None,
        selected,
        value,
        VP,
        at_end,
        shape,
        hz,
        anchor,
    )


def resolve(snapshot, mode, paths, rects, shape=SHAPE, hz=True, end_value=None):
    index = {p: i for i, p in enumerate(paths)}
    maximum = max(0, int(rects.total_extent) - VP)
    return resolve_scroll(
        snapshot,
        mode,
        rects,
        index.get,
        VP,
        shape,
        hz,
        lambda i: int((rects[i].center().y() if hz else rects[i].center().x()) - VP // 2),
        maximum if end_value is None else end_value,
        lambda v: max(0, min(int(v), maximum)),
    )


def screen_fraction(rects, i, value, hz=True):
    rect = rects[i]
    center = rect.center().y() if hz else rect.center().x()
    return (center - value) / VP


def test_view_keeps_item_at_same_fraction():
    paths, rects = names(40), rows(40)
    before = screen_fraction(rects, 22, 1950)
    s = snap(paths, rects, 1950)
    new_paths, new_rects = ["n0", "n1", "n2"] + paths, rows(43)
    value = resolve(s, "view", new_paths, new_rects)
    assert screen_fraction(new_rects, 25, value) == before


def test_view_uses_next_nearest_when_center_item_gone():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1950)
    nearest = s.visible[1][0]
    fraction = s.visible[1][1]
    new_paths = [p for p in paths if p != s.visible[0][0]]
    new_rects = rows(len(new_paths))
    value = resolve(s, "view", new_paths, new_rects)
    assert screen_fraction(new_rects, new_paths.index(nearest), value) == fraction


def test_view_falls_back_to_value_when_all_gone():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1950)
    new_paths, new_rects = names(30, "q"), rows(30)
    assert resolve(s, "view", new_paths, new_rects) == 1950


def test_view_keeps_fraction_when_rows_grow():
    paths, rects = names(40), rows(40)
    before = screen_fraction(rects, 22, 1950)
    s = snap(paths, rects, 1950)
    grown = rows(40, 160)
    value = resolve(s, "view", paths, grown, shape=ZOOMED)
    assert screen_fraction(grown, 22, value) == before


def test_selection_visible_keeps_fraction():
    paths, rects = names(40), rows(40)
    before = screen_fraction(rects, 20, 1950)
    s = snap(paths, rects, 1950, selected=20)
    new_paths, new_rects = ["n0", "n1"] + paths, rows(42)
    value = resolve(s, "selection", new_paths, new_rects)
    assert screen_fraction(new_rects, 22, value) == before


def test_selection_offscreen_uses_index_value():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1950, selected=2)
    new_paths, new_rects = ["n0"] + paths, rows(41)
    value = resolve(s, "selection", new_paths, new_rects)
    assert value == max(0, int(new_rects[3].center().y() - VP // 2))


def test_selection_missing_falls_back_to_view():
    paths, rects = names(40), rows(40)
    before = screen_fraction(rects, 22, 1950)
    s = snap(paths, rects, 1950, selected=2)
    new_paths = [p for p in paths if p != "p2"]
    new_rects = rows(len(new_paths))
    value = resolve(s, "selection", new_paths, new_rects)
    assert screen_fraction(new_rects, new_paths.index("p22"), value) == before


def test_selection_none_behaves_as_view():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1950)
    new_paths, new_rects = ["n0"] + paths, rows(41)
    assert resolve(s, "selection", new_paths, new_rects) == resolve(s, "view", new_paths, new_rects)


def test_scrollbar_same_shape_keeps_value():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1950, selected=22)
    new_paths, new_rects = ["n0", "n1", "n2"] + paths, rows(43)
    assert resolve(s, "scrollbar", new_paths, new_rects) == 1950


def test_scrollbar_at_end_returns_end_value():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 3400, at_end=True)
    new_paths, new_rects = paths + names(10, "x"), rows(50)
    assert resolve(s, "scrollbar", new_paths, new_rects) == 4400


def test_scrollbar_shape_changed_behaves_as_view():
    paths, rects = names(40), rows(40)
    before = screen_fraction(rects, 22, 1950)
    s = snap(paths, rects, 1950)
    grown = rows(40, 160)
    value = resolve(s, "scrollbar", paths, grown, shape=ZOOMED)
    assert screen_fraction(grown, 22, value) == before


def test_capture_orders_visible_by_anchor_distance():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1900, anchor=0.0)
    assert s.visible[0][0] == "p19"
    s = snap(paths, rects, 1900, anchor=0.5)
    assert s.visible[0][0] in ("p21", "p22")


def test_capture_limits_visible_to_max():
    paths = names(400)
    rects = rows(400, 1)
    s = snap(paths, rects, 0)
    assert len(s.visible) == MAX_VISIBLE


def test_capture_horizontal_uses_x():
    paths, rects = names(40), columns(40)
    before = screen_fraction(rects, 22, 1950, hz=False)
    s = snap(paths, rects, 1950, hz=False)
    new_paths, new_rects = ["n0"] + paths, columns(41)
    value = resolve(s, "view", new_paths, new_rects, hz=False)
    assert screen_fraction(new_rects, 23, value, hz=False) == before


def test_capture_records_selection_visibility():
    paths, rects = names(40), rows(40)
    assert snap(paths, rects, 1950, selected=20).selected == ("p20", screen_fraction(rects, 20, 1950), True)
    assert snap(paths, rects, 1950, selected=2).selected[2] is False
