import pytest
from PySide6 import QtCore
from wafer.plugin.layout import calc as calc_module
from wafer.plugin.layout.calc import LayoutData
from wafer.plugin.layout import BaseLayoutCalculator
from wafer.builtins.layouts import MasonryLayoutCalculator


def _make_layout(rects, hz=True):
    if not rects:
        return LayoutData.empty()
    if hz:
        total = max(r.bottom() for r in rects) + 5
    else:
        total = max(r.right() for r in rects) + 5
    return LayoutData(rects, total, hz)


def test_empty_layout_data():
    d = LayoutData.empty()
    assert len(d) == 0
    assert d.total_extent == 0
    assert not d


def test_len_and_bool():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(105, 0, 150, 100),
        QtCore.QRect(260, 0, 80, 100),
    ]
    d = _make_layout(rects)
    assert len(d) == 3
    assert d


def test_calculate_visible_indices_all():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(105, 0, 100, 100),
        QtCore.QRect(210, 0, 100, 100),
    ]
    d = _make_layout(rects)
    visible = d.calculate_visible_indices(0, 9999)
    assert set(visible) == {0, 1, 2}


def test_calculate_visible_indices_empty_layout():
    d = LayoutData.empty()
    visible = d.calculate_visible_indices(0, 1000)
    assert len(visible) == 0


def test_calculate_visible_indices_partial():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(105, 0, 100, 100),
        QtCore.QRect(210, 0, 100, 100),
        QtCore.QRect(0, 200, 100, 100),
        QtCore.QRect(105, 200, 100, 100),
        QtCore.QRect(210, 200, 100, 100),
    ]
    d = _make_layout(rects)
    visible = d.calculate_visible_indices(0, 150)
    assert 0 in visible
    assert 3 not in visible


def test_index_at_point():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(105, 0, 100, 100),
        QtCore.QRect(210, 0, 100, 100),
    ]
    d = _make_layout(rects)
    center = QtCore.QPoint(rects[0].center().x(), rects[0].center().y())
    assert d.index_at_point(center) == 0


def test_index_at_point_empty_space():
    rects = [QtCore.QRect(0, 0, 100, 100)]
    d = _make_layout(rects)
    result = d.index_at_point(QtCore.QPoint(9999, 9999))
    assert result is None


def test_nearest_index_to_point_uses_rect_edges():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(120, 0, 200, 100),
    ]
    d = _make_layout(rects)
    assert d.nearest_index_to_point(QtCore.QPoint(110, 50)) == 0
    assert d.nearest_index_to_point(QtCore.QPoint(116, 50)) == 1


def test_nearest_index_to_point_respects_candidates():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(120, 0, 100, 100),
        QtCore.QRect(240, 0, 100, 100),
    ]
    d = _make_layout(rects)
    assert d.nearest_index_to_point(QtCore.QPoint(250, 50), indices=[0, 1]) == 1


def test_nearest_index_to_point_empty_layout():
    assert LayoutData.empty().nearest_index_to_point(QtCore.QPoint(0, 0)) is None


def test_intersecting_indices():
    rects = [
        QtCore.QRect(0, 0, 100, 100),
        QtCore.QRect(105, 0, 100, 100),
        QtCore.QRect(210, 0, 100, 100),
    ]
    d = _make_layout(rects)
    rect = QtCore.QRect(0, 0, rects[1].right() + 1, 100)
    result = d.intersecting_indices(rect)
    assert 0 in result
    assert 1 in result


class TestNearestInDirection:
    def test_forward_justified(self):
        rects = [
            QtCore.QRect(0, 0, 150, 100),
            QtCore.QRect(155, 0, 100, 100),
            QtCore.QRect(0, 110, 120, 100),
            QtCore.QRect(125, 110, 150, 100),
        ]
        d = _make_layout(rects)
        nxt = d.nearest_in_direction(0, True)
        assert nxt in (2, 3)
        assert d[nxt].y() >= d[0].y() + d[0].height()

    def test_backward_justified(self):
        rects = [
            QtCore.QRect(0, 0, 150, 100),
            QtCore.QRect(155, 0, 100, 100),
            QtCore.QRect(0, 110, 120, 100),
            QtCore.QRect(125, 110, 150, 100),
        ]
        d = _make_layout(rects)
        prev = d.nearest_in_direction(2, False)
        assert prev in (0, 1)
        assert d[prev].y() + d[prev].height() <= d[2].y()

    def test_inverted_t_backward(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(0, 105, 100, 100),
            QtCore.QRect(105, 0, 100, 210),
        ]
        d = _make_layout(rects)
        assert d.nearest_in_direction(1, False) == 0
        assert d.nearest_in_direction(2, False) is None

    def test_inverted_t_forward(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(0, 105, 100, 100),
            QtCore.QRect(105, 0, 100, 210),
        ]
        d = _make_layout(rects)
        assert d.nearest_in_direction(0, True) == 1

    def test_no_neighbor_single_item(self):
        rects = [QtCore.QRect(0, 0, 100, 100)]
        d = _make_layout(rects)
        assert d.nearest_in_direction(0, True) is None
        assert d.nearest_in_direction(0, False) is None

    def test_none_idx(self):
        rects = [QtCore.QRect(0, 0, 100, 100)]
        d = _make_layout(rects)
        assert d.nearest_in_direction(None, True) is None

    def test_prefers_same_column(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(110, 0, 100, 100),
            QtCore.QRect(220, 0, 100, 100),
            QtCore.QRect(0, 110, 100, 100),
            QtCore.QRect(110, 110, 100, 100),
            QtCore.QRect(220, 110, 100, 100),
        ]
        d = _make_layout(rects)
        assert d.nearest_in_direction(1, True) == 4
        assert d.nearest_in_direction(4, False) == 1

    def test_vertical_layout(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(0, 105, 100, 100),
            QtCore.QRect(110, 0, 100, 100),
            QtCore.QRect(110, 105, 100, 100),
        ]
        d = _make_layout(rects, hz=False)
        nxt = d.nearest_in_direction(0, True)
        assert nxt in (2, 3)
        assert d[nxt].x() >= d[0].x() + d[0].width()

    def test_masonry_varied_heights(self):
        aspects = [1.0, 0.5, 1.5, 0.8, 2.0, 0.7, 1.2, 0.6, 0.9, 1.1, 0.4, 1.8]
        calc = MasonryLayoutCalculator(aspects, 100, 5, 400, None, orientation=0)
        calc.run()
        layout = calc._result
        checked_fwd = checked_bwd = 0
        for i in range(len(layout)):
            fwd = layout.nearest_in_direction(i, True)
            bwd = layout.nearest_in_direction(i, False)
            if fwd is not None:
                assert (layout[fwd].y()) >= (layout[i].y() + layout[i].height())
                checked_fwd += 1
            if bwd is not None:
                assert (layout[bwd].y() + layout[bwd].height()) <= layout[i].y()
                checked_bwd += 1
        assert checked_fwd and checked_bwd

    def test_forward_chain_no_stall(self):
        aspects = [1.0, 0.5, 1.5, 0.8, 2.0, 0.7, 1.2, 0.6, 0.9, 1.1, 0.4, 1.8]
        calc = MasonryLayoutCalculator(aspects, 100, 5, 400, None, orientation=0)
        calc.run()
        layout = calc._result
        idx = 0
        steps = 0
        for _ in range(50):
            nxt = layout.nearest_in_direction(idx, True)
            if nxt is None:
                break
            assert nxt != idx
            idx = nxt
            steps += 1
        assert steps > 0

    def test_backward_chain_no_stall(self):
        aspects = [1.0, 0.5, 1.5, 0.8, 2.0, 0.7, 1.2, 0.6, 0.9, 1.1, 0.4, 1.8]
        calc = MasonryLayoutCalculator(aspects, 100, 5, 400, None, orientation=0)
        calc.run()
        layout = calc._result
        last_idx = len(layout) - 1
        idx = last_idx
        steps = 0
        for _ in range(50):
            prev = layout.nearest_in_direction(idx, False)
            if prev is None:
                break
            assert prev != idx
            idx = prev
            steps += 1
        assert steps > 0

    def test_roundtrip_consistency(self):
        aspects = [0.8, 1.2, 0.5, 1.5, 1.0, 0.7, 2.0, 0.6]
        calc = MasonryLayoutCalculator(aspects, 120, 5, 500, None, orientation=0)
        calc.run()
        layout = calc._result
        idx = 0
        forward_path = [idx]
        for _ in range(50):
            nxt = layout.nearest_in_direction(idx, True)
            if nxt is None:
                break
            idx = nxt
            forward_path.append(idx)
        backward_path = [idx]
        for _ in range(50):
            prev = layout.nearest_in_direction(idx, False)
            if prev is None:
                break
            idx = prev
            backward_path.append(idx)
        assert len(forward_path) > 1
        assert backward_path[-1] == forward_path[0]


class TestSecondaryAxisFilter:
    def test_primary_only_returns_all_columns(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(500, 0, 100, 100),
            QtCore.QRect(1000, 0, 100, 100),
        ]
        d = _make_layout(rects)
        visible = d.calculate_visible_indices(0, 200)
        assert set(visible) == {0, 1, 2}

    def test_secondary_filter_excludes_offscreen(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(500, 0, 100, 100),
            QtCore.QRect(1000, 0, 100, 100),
        ]
        d = _make_layout(rects)
        visible = d.calculate_visible_indices(0, 200, s_start=0, s_end=200)
        assert 0 in visible
        assert 1 not in visible
        assert 2 not in visible

    def test_secondary_filter_partial(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(500, 0, 100, 100),
            QtCore.QRect(1000, 0, 100, 100),
        ]
        d = _make_layout(rects)
        visible = d.calculate_visible_indices(0, 200, s_start=400, s_end=700)
        assert 0 not in visible
        assert 1 in visible
        assert 2 not in visible

    def test_bsp_like_large_rects(self):
        rects = [
            QtCore.QRect(0, 0, 500, 5000),
            QtCore.QRect(505, 0, 500, 2500),
            QtCore.QRect(505, 2505, 500, 2500),
            QtCore.QRect(0, 5005, 1005, 5000),
        ]
        d = _make_layout(rects)
        visible_no_filter = d.calculate_visible_indices(0, 800)
        visible_filtered = d.calculate_visible_indices(0, 800, s_start=0, s_end=1100)
        assert len(visible_no_filter) >= len(visible_filtered)
        for i in visible_filtered:
            r = rects[i]
            assert r.y() < 800 and r.y() + r.height() > 0
            assert r.x() < 1100 and r.x() + r.width() > 0

    def test_secondary_filter_vertical_layout(self):
        rects = [
            QtCore.QRect(0, 0, 100, 100),
            QtCore.QRect(0, 500, 100, 100),
            QtCore.QRect(0, 1000, 100, 100),
        ]
        d = _make_layout(rects, hz=False)
        visible = d.calculate_visible_indices(0, 200, s_start=0, s_end=200)
        assert 0 in visible
        assert 1 not in visible


class FixedCountCalculator(BaseLayoutCalculator):
    def __init__(self, total, shown):
        super().__init__([1.0] * total, 10, 0, 100, 100)
        self.shown = shown

    def run(self):
        self._emit([QtCore.QRect(0, i * 10, 10, 10) for i in range(self.shown)], self.shown * 10, True)


def test_scroll_limit_warns_once_while_counts_stay_the_same(monkeypatch):
    warnings = []
    monkeypatch.setattr(calc_module.AppLogger, "warning", staticmethod(lambda text, exc=None: warnings.append(text)))
    monkeypatch.setattr(calc_module, "last_scroll_limit", None)
    FixedCountCalculator(10, 10).run()
    assert warnings == []
    FixedCountCalculator(10, 4).run()
    FixedCountCalculator(10, 4).run()
    assert len(warnings) == 1
    FixedCountCalculator(12, 4).run()
    assert len(warnings) == 2
    FixedCountCalculator(12, 12).run()
    FixedCountCalculator(12, 4).run()
    assert len(warnings) == 3
