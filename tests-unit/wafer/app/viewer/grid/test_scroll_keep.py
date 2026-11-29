from PySide6 import QtCore

from wafer.app.viewer.grid.scroll_keep import ViewSnapshot, capture_view, resolve_scroll
from wafer.plugin.layout.calc import LayoutData

VP = 600


def rows(n, h=100, per_row=1):
    width = 800 / per_row
    rects = [QtCore.QRectF((i % per_row) * width, (i // per_row) * h, width, h) for i in range(n)]
    return LayoutData(rects, -(-n // per_row) * h, True)


def columns(n, w=100):
    return LayoutData([QtCore.QRectF(i * w, 0, w, 600) for i in range(n)], n * w, False)


def names(n, prefix="p"):
    return [f"{prefix}{i}" for i in range(n)]


def snap(paths, rects, value, selected=None, hz=True):
    return capture_view(
        rects,
        rects.calculate_visible_indices(value, value + VP),
        lambda i: paths[i] if 0 <= i < len(paths) else None,
        selected,
        value,
        VP,
        hz,
    )


def maximum(rects):
    return max(0, int(rects.total_extent) - VP)


def resolve(snapshot, mode, paths, rects, hz=True):
    index = {p: i for i, p in enumerate(paths)}
    top = maximum(rects)
    return resolve_scroll(
        snapshot,
        mode,
        rects,
        index.get,
        VP,
        hz,
        lambda i: int((rects[i].center().y() if hz else rects[i].center().x()) - VP // 2),
        lambda v: max(0, min(int(v), top)),
    )


def screen_fraction(rects, i, value, hz=True):
    rect = rects[i]
    center = rect.center().y() if hz else rect.center().x()
    return (center - value) / VP


def test_capture_picks_the_item_nearest_the_screen_center():
    paths, rects = names(40), rows(40)
    assert snap(paths, rects, 1960).center == ("p22", 22, screen_fraction(rects, 22, 1960))


def test_capture_breaks_ties_in_a_row_by_the_lower_index():
    paths, rects = names(120), rows(120, per_row=3)
    assert snap(paths, rects, 1950).center[1] == 66


def test_capture_horizontal_uses_x():
    paths, rects = names(40), columns(40)
    assert snap(paths, rects, 1950, hz=False).center[1] == 22


def test_capture_without_items_on_screen_has_no_center():
    paths, rects = names(40), rows(40)
    assert snap(paths, rects, 10000).center is None


def test_capture_records_selection_visibility():
    paths, rects = names(40), rows(40)
    assert snap(paths, rects, 1950, selected=20).selected == ("p20", screen_fraction(rects, 20, 1950), True)
    assert snap(paths, rects, 1950, selected=2).selected[2] is False


def test_center_index_keeps_the_index_when_items_are_prepended():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    new_paths, new_rects = ["n0", "n1", "n2"] + paths, rows(43)
    value = resolve(s, "center_index", new_paths, new_rects)
    assert screen_fraction(new_rects, 22, value) == s.center[2]


def test_center_index_stays_when_a_requery_moves_the_center_file_far_away():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    new_paths = list(reversed(paths))
    value = resolve(s, "center_index", new_paths, rows(40))
    assert value == 1960


def test_center_index_uses_the_last_item_when_the_list_shrinks():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    small = rows(15)
    value = resolve(s, "center_index", names(15, "q"), small)
    assert value == min(maximum(small), round(small[14].center().y() - s.center[2] * VP))


def test_center_index_keeps_the_fraction_when_rows_grow():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    grown = rows(40, 160)
    value = resolve(s, "center_index", paths, grown)
    assert screen_fraction(grown, 22, value) == s.center[2]


def test_center_path_follows_the_file():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    new_paths = list(reversed(paths))
    value = resolve(s, "center_path", new_paths, rows(40))
    assert screen_fraction(rows(40), new_paths.index("p22"), value) == s.center[2]


def test_center_path_falls_back_to_the_index_when_the_file_is_gone():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    new_paths = [p for p in paths if p != "p22"]
    new_rects = rows(len(new_paths))
    value = resolve(s, "center_path", new_paths, new_rects)
    assert screen_fraction(new_rects, 22, value) == s.center[2]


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


def test_selection_missing_falls_back_to_center_index():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960, selected=2)
    new_paths = [p for p in paths if p != "p2"]
    new_rects = rows(len(new_paths))
    value = resolve(s, "selection", new_paths, new_rects)
    assert screen_fraction(new_rects, 22, value) == s.center[2]


def test_selection_none_behaves_as_center_index():
    paths, rects = names(40), rows(40)
    s = snap(paths, rects, 1960)
    new_paths, new_rects = ["n0"] + paths, rows(41)
    assert resolve(s, "selection", new_paths, new_rects) == resolve(s, "center_index", new_paths, new_rects)


def test_without_a_center_the_value_is_kept():
    rects = rows(40)
    assert resolve(ViewSnapshot(None, None, 1950), "center_index", names(40), rects) == 1950
