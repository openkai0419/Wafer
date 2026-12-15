import pytest
from unittest.mock import MagicMock, call, patch
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.common.dpi import dpix


@pytest.fixture(autouse=True, scope="module")
def _configure_command_store(tmp_path_factory):
    from wafer.qt.commands.command.state import CommandOptionStore

    prev = CommandOptionStore._instance, CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore._default_path = None
    CommandOptionStore.configure(tmp_path_factory.mktemp("grid") / "cmd.json")
    yield
    CommandOptionStore._instance, CommandOptionStore._default_path = prev


class TestSelectionOverlay:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import _SelectionOverlay

        self._cls = _SelectionOverlay

    def test_paint_no_crash_empty_state(self, qtbot):
        grid = MagicMock()
        grid.rects = None
        grid._rect_select_dragging = False
        grid._drop_preview_rect = None
        grid._half_pos = 2.0
        grid._selection_pen = QtGui.QPen()
        grid._selection_pen.setWidth(1)
        grid.items.selected_indices.return_value = set()
        grid.visible_indices = set()
        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)
        overlay = self._cls(grid, parent)
        overlay.resize(100, 100)
        pixmap = overlay.grab()
        assert not pixmap.isNull()

    def test_selection_overlay_passes_the_paint_region(self, qtbot):
        grid = MagicMock()
        grid.rects = None
        grid._rect_select_dragging = False
        grid._drop_preview_rect = None
        grid.items.selected_indices.return_value = set()
        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)
        overlay = self._cls(grid, parent)
        overlay.resize(100, 100)
        region = QtGui.QRegion(QtCore.QRect(10, 10, 20, 20)) + QtGui.QRegion(QtCore.QRect(60, 60, 10, 10))

        overlay.render(QtGui.QPixmap(100, 100), QtCore.QPoint(), region)

        clip = grid._paint_grid_overlays.call_args.args[2]
        assert clip == region


class TestGridViewOverlayIntegration:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def test_overlay_resizes_with_viewport(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(400, 300)
            QtWidgets.QApplication.processEvents()
            assert gv._overlay.size() == gv.viewport().size()

    @staticmethod
    def _count_paints(widget):
        class Counter(QtCore.QObject):
            paints = 0

            def eventFilter(self, obj, event):
                if event.type() == QtCore.QEvent.Paint:
                    Counter.paints += 1
                return False

        counter = Counter(widget)
        widget.installEventFilter(counter)
        return Counter

    @staticmethod
    def _settle():
        for _ in range(20):
            QtWidgets.QApplication.processEvents()

    def test_an_idle_grid_stops_repainting(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(400, 300)
            gv.show()
            qtbot.waitExposed(gv)
            self._settle()
            viewport = self._count_paints(gv.viewport())
            overlay = self._count_paints(gv._overlay)

            self._settle()

            assert (viewport.paints, overlay.paints) == (0, 0)
            gv.close()

    def test_updating_the_viewport_repaints_the_overlay(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(400, 300)
            gv.show()
            qtbot.waitExposed(gv)
            self._settle()
            overlay = self._count_paints(gv._overlay)

            gv.viewport().update()
            qtbot.waitUntil(lambda: overlay.paints > 0)
            gv.close()


class TestGridViewScrollRange:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def test_justified_reverse_vertical_has_horizontal_scroll_range(self, qtbot):
        from wafer.builtins.layouts import JustifiedLayoutCalculator

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(320, 240)
            gv.show()
            QtWidgets.QApplication.processEvents()
            gv.set_orientation(3)

            calc = JustifiedLayoutCalculator(
                [1.5, 1.0, 0.8, 1.2, 2.0, 0.9, 1.1, 1.4],
                100,
                5,
                500,
                200,
                orientation=3,
            )
            calc.run()

            gv._on_layout_ready(calc._result)
            QtWidgets.QApplication.processEvents()

            assert gv.horizontalScrollBar().maximum() > 0


class TestZoomFollowsWidth:
    @pytest.fixture
    def gv(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            view.min_height = 90
            view.max_height = 1000
            view.resize(800, 600)
            view.show()
            QtWidgets.QApplication.processEvents()
            yield view
            view.close()

    @staticmethod
    def width(gv):
        return gv.viewport().width()

    @staticmethod
    def resize_width(gv, width):
        gv.resize(width, 600)
        QtWidgets.QApplication.processEvents()

    def test_tiles_scale_with_the_width(self, gv):
        gv.base_height = 200
        wide = self.width(gv)
        self.resize_width(gv, 600)
        assert gv.base_height == round(200 * self.width(gv) / wide)

    def test_a_clamped_size_comes_back_when_the_grid_widens_again(self, gv):
        gv.base_height = 100
        self.resize_width(gv, 300)
        assert gv.base_height == 90
        self.resize_width(gv, 800)
        assert gv.base_height == 100

    def test_round_trips_do_not_drift(self, gv):
        gv.base_height = 101
        for _ in range(10):
            self.resize_width(gv, 613)
            self.resize_width(gv, 800)
        assert gv.base_height == 101

    def test_a_restored_ratio_does_not_depend_on_the_width_at_restore(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            view.resize(400, 600)
            view.show()
            QtWidgets.QApplication.processEvents()
            view.zoom_ratio = 0.2
            self.resize_width(view, 900)
            assert view.base_height == round(0.2 * self.width(view))
            view.close()

    def test_the_first_width_takes_the_default_size(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            default = view.base_height
            view.resize(800, 600)
            view.show()
            QtWidgets.QApplication.processEvents()
            assert view.base_height == default
            assert view.zoom_ratio == pytest.approx(default / self.width(view))
            view.close()

    def test_switching_orientation_keeps_the_tile_size(self, gv):
        gv.base_height = 150
        gv.set_orientation(1)
        assert gv.base_height == 150

    @pytest.mark.parametrize("orientation", [2, 3])
    def test_orientation_restored_before_the_first_show_keeps_the_default_size(self, qtbot, orientation):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            default = view.base_height
            view.set_orientation(orientation)
            view.resize(1600, 1000)
            view.show()
            QtWidgets.QApplication.processEvents()
            assert view.base_height == default
            view.close()

    def test_ratio_restored_after_the_orientation_applies_to_the_shown_size(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            view.set_orientation(2)
            view.zoom_ratio = 0.1
            view.resize(1600, 1000)
            view.show()
            QtWidgets.QApplication.processEvents()
            assert view.zoom_ratio == 0.1
            assert view.base_height == min(view.max_height, max(view.min_height, round(0.1 * view.viewport().height())))
            view.close()


class TestOverlayCoordinateMapping:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def test_map_rect_identity_no_scroll(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(800, 600)
            QtWidgets.QApplication.processEvents()
            gv._scene.setSceneRect(0, 0, 800, 600)
            scene_rect = QtCore.QRectF(10, 20, 100, 80)
            mapped = gv._overlay._map_rect(scene_rect)
            assert abs(mapped.left() - 10) < 2
            assert abs(mapped.top() - 20) < 2
            assert abs(mapped.width() - 100) < 2
            assert abs(mapped.height() - 80) < 2

    def test_map_rect_with_scroll(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(800, 600)
            QtWidgets.QApplication.processEvents()
            gv._scene.setSceneRect(0, 0, 800, 3000)
            gv.verticalScrollBar().setValue(500)
            scene_rect = QtCore.QRectF(10, 600, 100, 80)
            mapped = gv._overlay._map_rect(scene_rect)
            assert abs(mapped.top() - 100) < 2
            assert abs(mapped.width() - 100) < 2
            assert abs(mapped.height() - 80) < 2

    def test_overlay_pos_stays_zero_after_scroll(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.show()
            gv.resize(800, 600)
            QtWidgets.QApplication.processEvents()
            gv._scene.setSceneRect(0, 0, 800, 5000)
            QtWidgets.QApplication.processEvents()
            for scroll_y in [0, 200, 1000, 3000]:
                gv.verticalScrollBar().setValue(scroll_y)
                QtWidgets.QApplication.processEvents()
                assert gv._overlay.pos() == QtCore.QPoint(0, 0), f"overlay pos drifted to {gv._overlay.pos()} at scroll={scroll_y}"
                assert gv._overlay.size() == gv.viewport().size()

    def test_overlay_geometry_reset_in_paint(self, qtbot):
        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = self.GridView(MagicMock())
            qtbot.addWidget(gv)
            gv.resize(800, 600)
            QtWidgets.QApplication.processEvents()
            gv._scene.setSceneRect(0, 0, 800, 5000)
            gv.verticalScrollBar().setValue(2000)
            QtWidgets.QApplication.processEvents()
            gv._overlay.grab()
            assert gv._overlay.pos() == QtCore.QPoint(0, 0)


def _make_image(w, h):
    return QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32)


LOADER_MARGIN = dpix(3) * 2


def _square(side):
    from wafer.plugin.layout.calc import LayoutData

    return LayoutData([QtCore.QRectF(0, 0, side, side)], side, True)


@pytest.fixture
def resolver():
    with patch("wafer.app.viewer.grid.grid_view.grid_resolver") as mock:
        yield mock


@pytest.fixture
def grid(qtbot, resolver):
    from wafer.app.viewer.grid.grid_view import GridView

    view = GridView(MagicMock())
    qtbot.addWidget(view)
    view._pipeline.schedule_render = MagicMock()
    view._pipeline.request_layout = MagicMock()
    view.resize(800, 600)
    view.show()
    QtWidgets.QApplication.processEvents()
    yield view
    view.image_cache.discard_paths(view.items.paths)
    view.close()


@pytest.fixture
def widget_plugin(resolver):
    from wafer.plugin.grid.base import WidgetGridPlugin

    class StubWidgetPlugin(WidgetGridPlugin):
        NAME = "stub_widget"
        EXTENSIONS = (".mp4",)
        WIDGET_CLASS = QtWidgets.QWidget

    plugin = StubWidgetPlugin()
    resolver.registry.get.return_value = StubWidgetPlugin
    resolver.registry.instance.return_value = plugin
    return plugin


def show_paths(grid, paths, layout):
    grid.set_paths(paths, paths, [1.0] * len(paths))
    grid._on_layout_ready(layout)
    QtWidgets.QApplication.processEvents()


def renders(grid):
    return [c.args for c in grid._pipeline.schedule_render.call_args_list]


class TestCells:
    PATH = "/cells/a.png"

    def test_a_shown_file_gets_a_cell_and_a_render(self, grid):
        show_paths(grid, [self.PATH], _square(200))

        assert list(grid.widgets) == [0]
        assert [r[:2] for r in renders(grid)] == [(0, self.PATH)]

    @pytest.mark.parametrize("cached_side", [100, 200, 800])
    def test_a_cached_image_is_shown_before_the_render(self, grid, cached_side):
        grid.image_cache[self.PATH] = _make_image(cached_side, cached_side)

        show_paths(grid, [self.PATH], _square(200))

        cell = grid.widgets[0]
        assert cell.current_path == self.PATH
        assert cell.pixmap().width() == cached_side
        assert [r[0] for r in renders(grid)] == [0]

    def test_the_cached_original_is_shown_on_the_first_paint(self, grid):
        from wafer.core.files.image_cache import fullsize_key

        grid.image_cache[fullsize_key(self.PATH)] = _make_image(800, 800)
        grid.image_cache[self.PATH] = _make_image(100, 100)

        show_paths(grid, [self.PATH], _square(200))

        assert grid.widgets[0].pixmap().width() == 800

    @pytest.mark.parametrize(
        "image, new_side, rerendered",
        [
            ((200 - LOADER_MARGIN, 200 - LOADER_MARGIN), 200, False),
            ((200 - LOADER_MARGIN - 1, 200 - LOADER_MARGIN), 200, True),
            ((200 - LOADER_MARGIN, 200 - LOADER_MARGIN - 1), 200, True),
            ((200 - LOADER_MARGIN, 200 - LOADER_MARGIN), 600, True),
            ((200 - LOADER_MARGIN, 200 - LOADER_MARGIN), 100, False),
            (None, 600, False),
        ],
    )
    def test_relayout_renders_a_cell_again_only_when_its_image_is_smaller_than_the_cell(self, grid, image, new_side, rerendered):
        if image is not None:
            grid.image_cache[self.PATH] = _make_image(*image)
        show_paths(grid, [self.PATH], _square(200))
        cell = grid.widgets[0]
        grid._pipeline.schedule_render.reset_mock()

        grid._on_layout_ready(_square(new_side))

        assert grid.widgets[0] is cell
        assert [r[0] for r in renders(grid)] == ([0] if rerendered else [])

    def test_a_point_between_cells_picks_the_nearest_cell(self, grid):
        from wafer.plugin.layout.calc import LayoutData

        assert grid.nearest_index_at_pos(QtCore.QPoint(0, 0)) is None
        layout = LayoutData([QtCore.QRectF(0, 0, 100, 100), QtCore.QRectF(300, 0, 100, 100)], 100, True)
        show_paths(grid, ["/cells/a.png", "/cells/b.png"], layout)

        for visible_only in (True, False):
            assert grid.nearest_index_at_pos(QtCore.QPoint(120, 50), visible_only=visible_only) == 0
            assert grid.nearest_index_at_pos(QtCore.QPoint(280, 50), visible_only=visible_only) == 1


class TestWidgetCells:
    PATH = "/cells/a.mp4"

    @pytest.mark.parametrize("new_side, rerendered", [(400, True), (200, False), (100, False)])
    def test_a_widget_cell_is_rendered_again_only_when_it_grows(self, grid, widget_plugin, new_side, rerendered):
        show_paths(grid, [self.PATH], _square(200))
        grid._promote_to_widget(0, widget_plugin.NAME)
        grid._pipeline.schedule_render.reset_mock()

        grid._on_layout_ready(_square(new_side))

        assert 0 not in grid.widgets
        expected = [(0, self.PATH, widget_plugin)] if rerendered else []
        assert [(r[0], r[1], r[3]) for r in renders(grid)] == expected

    def test_reload_renders_again_only_the_cells_showing_the_paths(self, grid, widget_plugin):
        paths = ["/cells/a.png", "/cells/b.png", self.PATH]
        show_paths(grid, paths, _rows(3))
        grid._promote_to_widget(2, widget_plugin.NAME)
        grid._pipeline.schedule_render.reset_mock()

        assert grid.reload_paths(["/cells/a.png", self.PATH, "/cells/z.png"]) == 2

        assert sorted(r[0] for r in renders(grid)) == [0, 2]
        assert sorted(grid.widgets) == [0, 1, 2]

    def test_reload_of_paths_not_shown_does_nothing(self, grid):
        show_paths(grid, ["/cells/a.png"], _rows(1))
        grid._pipeline.schedule_render.reset_mock()

        assert grid.reload_paths(["/cells/z.png"]) == 0

        assert renders(grid) == []


class TestScrollRow:
    def test_next_row_while_scrolling_continues_from_where_the_scroll_is_going(self, grid, qtbot):
        from wafer.plugin.layout.calc import LayoutData

        rects = [QtCore.QRectF(col * 210, row * 110, 200, 100) for row in range(30) for col in range(2)]
        paths = [f"/cells/{i}.png" for i in range(len(rects))]
        show_paths(grid, paths, LayoutData(rects, 30 * 110, True))
        bar = grid._primary_bar()
        grid.scroll_to_next_row(animated=False)
        one_row = bar.value()
        grid.scroll_to_next_row(animated=False)
        two_rows = bar.value()
        assert bar.minimum() < one_row < two_rows

        bar.setValue(bar.minimum())
        grid.scroll_to_next_row()
        grid.scroll_to_next_row()

        qtbot.waitUntil(lambda: bar.value() == two_rows, timeout=2000)


class TestAutoScroll:
    @pytest.fixture
    def gv(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            view._pipeline.schedule_render = MagicMock()
            view._pipeline.request_layout = MagicMock()
            view.resize(800, 600)
            view.show()
            QtWidgets.QApplication.processEvents()
            paths = [f"/img/{i}.png" for i in range(20)]
            view.set_paths(paths, paths, [1.0] * 20)
            view._on_layout_ready(_rows(20))
            QtWidgets.QApplication.processEvents()
            yield view
            view.stop_auto_scroll()
            view.close()

    @staticmethod
    def finish_at_the_end(gv):
        bar = gv._primary_bar()
        bar.setValue(bar.maximum())
        gv._auto_scroll_anim.finished.emit()
        return bar

    def test_loop_restarts_from_the_top_and_a_restart_keeps_it(self, gv):
        gv.start_auto_scroll(speed=30, loop=True)
        gv.start_auto_scroll(speed=25)

        bar = self.finish_at_the_end(gv)

        assert bar.value() == bar.minimum()
        assert gv.is_scrolling()

    @pytest.mark.parametrize("query_on_loop", [True, False])
    def test_query_on_loop_searches_again_at_the_end(self, gv, query_on_loop):
        gv.start_auto_scroll(speed=30, loop=True, query_on_loop=query_on_loop)

        with patch("wafer.app.viewer.grid.grid_view.Command") as command:
            self.finish_at_the_end(gv)

        assert command.invoke.called is query_on_loop

    def test_finish_before_the_end_does_not_loop(self, gv):
        gv.start_auto_scroll(speed=30, loop=True)
        bar = gv._primary_bar()
        bar.setValue(bar.maximum() // 2)

        gv._auto_scroll_anim.finished.emit()

        assert bar.value() == bar.maximum() // 2

    def test_without_loop_the_end_stays_put(self, gv):
        gv.start_auto_scroll(speed=30, loop=False)

        bar = self.finish_at_the_end(gv)

        assert bar.value() == bar.maximum()

    def test_stop_ends_scrolling_and_the_loop(self, gv):
        gv.start_auto_scroll(speed=30, loop=True)
        gv.stop_auto_scroll()

        bar = self.finish_at_the_end(gv)

        assert not gv.is_scrolling()
        assert bar.value() == bar.maximum()

    def test_collapsing_the_grid_pauses_scrolling_until_it_opens_again(self, gv):
        gv.start_auto_scroll(speed=30)

        gv.set_grid_active(False)
        paused = gv.is_scrolling()
        gv.set_grid_active(True)

        assert not paused
        assert gv.is_scrolling()

    def test_smaller_tiles_scroll_slower_up_to_the_given_speed(self, gv):
        reference = gv.screen_width / 10
        gv.base_height = reference / 2
        small = gv.get_adjusted_scroll_speed(50)
        gv.base_height = reference * 2
        large = gv.get_adjusted_scroll_speed(50)
        assert small < large == 50


class TestRecalcLayoutEmptyGuard:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_no_layout_started_when_empty(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        qtbot.addWidget(gv)
        gv.items.clear()
        signals = []
        gv.layout_started.connect(lambda: signals.append("started"))
        gv._recalc_layout()
        assert "started" not in signals

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_layout_started_when_items_present(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        qtbot.addWidget(gv)
        gv.items.set_items(["a.png"], ["a.png"], [1.0])
        gv.resize(400, 300)
        signals = []
        gv.layout_started.connect(lambda: signals.append("started"))
        gv._recalc_layout()
        assert "started" in signals


def _rows(n, h=100, width=800):
    from wafer.plugin.layout.calc import LayoutData

    return LayoutData([QtCore.QRectF(0, i * h, width, h) for i in range(n)], n * h, True)


def _columns(n, w=100, height=500):
    from wafer.plugin.layout.calc import LayoutData

    return LayoutData([QtCore.QRectF(i * w, 0, w, height) for i in range(n)], n * w, False)


class TestScrollKeep:
    PATHS = [f"/img/{i}.png" for i in range(40)]

    @pytest.fixture
    def gv(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            view._pipeline.schedule_render = MagicMock()
            view._pipeline.request_layout = MagicMock()
            # The resize relayout is debounced; let it run now, or on a slow run it re-snapshots the view mid-test.
            with qtbot.waitSignal(view.base_height_changed):
                view.resize(800, 600)
                view.show()
            view.set_paths(self.PATHS, self.PATHS, [1.0] * 40)
            view._on_layout_ready(_rows(40))
            view._primary_bar().setValue(1950)
            QtWidgets.QApplication.processEvents()
            yield view
            view.close()

    @staticmethod
    def fraction(gv, path):
        index = gv.items.index_of_path(path)
        rect = gv.rects[index]
        center = rect.center().y() if gv._hz else rect.center().x()
        return (center - gv._primary_bar().value()) / gv._primary_viewport_size()

    @staticmethod
    def center_index(gv):
        value = gv._primary_bar().value()
        vs = gv._primary_viewport_size()
        on_screen = [i for i in range(len(gv.rects)) if gv.rects[i].bottom() > value and gv.rects[i].top() < value + vs]
        return min(on_screen, key=lambda i: (abs((gv.rects[i].center().y() - value) / vs - 0.5), i))

    @classmethod
    def anchor_path(cls, gv):
        return gv.items.path_at(cls.center_index(gv))

    @staticmethod
    def fraction_at(gv, index):
        rect = gv.rects[index]
        center = rect.center().y() if gv._hz else rect.center().x()
        return (center - gv._primary_bar().value()) / gv._primary_viewport_size()

    def assert_kept(self, gv, path, before):
        assert self.fraction(gv, path) == pytest.approx(before, abs=1.5 / gv._primary_viewport_size())

    def assert_index_kept(self, gv, index, before):
        assert self.fraction_at(gv, index) == pytest.approx(before, abs=1.5 / gv._primary_viewport_size())

    @staticmethod
    def relayout(gv, cause):
        if cause == "update":
            paths = ["/img/n0.png", "/img/n1.png", "/img/n2.png"] + TestScrollKeep.PATHS
            gv.set_paths(paths, paths, [1.0] * len(paths))
            gv._on_layout_ready(_rows(len(paths)))
        elif cause == "reorder":
            paths = list(reversed(TestScrollKeep.PATHS))
            gv.set_paths(paths, paths, [1.0] * len(paths))
            gv._on_layout_ready(_rows(len(paths)))
        elif cause == "zoom":
            gv.base_height = 160
            gv._recalc_layout()
            gv._on_layout_ready(_rows(40, 160))
        elif cause == "orientation":
            gv.set_orientation(1)
            gv._on_layout_ready(_rows(40))
        elif cause == "layout_mode":
            gv.set_layout_mode("masonry")
            gv._on_layout_ready(_rows(40))
        QtWidgets.QApplication.processEvents()

    @pytest.mark.parametrize("mode", ["center_index", "center_path", "selection"])
    @pytest.mark.parametrize("cause", ["update", "reorder", "zoom", "orientation", "layout_mode"])
    @pytest.mark.parametrize("selection", ["none", "visible", "offscreen"])
    def test_keep_matrix(self, gv, mode, cause, selection):
        gv.set_keep_mode(mode)
        selected = {"none": None, "visible": "/img/20.png", "offscreen": "/img/35.png"}[selection]
        if selected is not None:
            gv.items.set_selected([gv.items.index_of_path(selected)])
        center = self.center_index(gv)
        center_path = gv.items.path_at(center)
        center_before = self.fraction_at(gv, center)
        selected_before = self.fraction(gv, selected) if selected else None

        self.relayout(gv, cause)

        if mode == "selection" and selection == "visible":
            self.assert_kept(gv, selected, selected_before)
        elif mode == "selection" and selection == "offscreen":
            self.assert_kept(gv, selected, 0.5)
        elif mode == "center_path":
            self.assert_kept(gv, center_path, center_before)
        else:
            self.assert_index_kept(gv, center, center_before)

    @pytest.mark.parametrize("unknown", ["bogus", "view", "scrollbar"])
    def test_set_keep_mode_ignores_unknown(self, gv, unknown):
        gv.set_keep_mode("selection")
        gv.set_keep_mode(unknown)
        assert gv.keep_mode == "selection"

    def test_requery_that_moves_the_center_file_stays_at_the_index(self, gv):
        value = gv._primary_bar().value()
        paths = self.PATHS[30:] + self.PATHS[:30]
        gv.set_paths(paths, paths, [1.0] * len(paths))
        gv._on_layout_ready(_rows(len(paths)))
        assert gv._primary_bar().value() == value

    def test_second_relayout_after_update_keeps_the_center(self, gv):
        gv.items.set_selected([2])
        center = self.center_index(gv)
        before = self.fraction_at(gv, center)
        paths = ["/img/n0.png"] + self.PATHS
        gv.set_paths(paths, paths, [1.0] * len(paths))
        gv._on_layout_ready(_rows(len(paths)))
        gv._recalc_layout()
        gv._on_layout_ready(_rows(len(paths)))
        self.assert_index_kept(gv, center, before)

    def test_layout_arriving_without_request_keeps_view(self, gv):
        gv.items.set_selected([2])
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv._on_layout_ready(_rows(40))
        self.assert_kept(gv, anchor, before)

    def test_empty_result_in_between_keeps_view(self, gv):
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv.set_paths([], [], [])
        gv.set_paths(self.PATHS, self.PATHS, [1.0] * 40)
        gv._on_layout_ready(_rows(40))
        self.assert_kept(gv, anchor, before)

    def test_identical_set_paths_then_zoom_keeps_view(self, gv):
        gv.items.set_selected([2])
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv.set_paths(list(self.PATHS), list(self.PATHS), [1.0] * 40)
        gv.base_height = 160
        gv._recalc_layout()
        gv._on_layout_ready(_rows(40, 160))
        self.assert_kept(gv, anchor, before)

    def test_identical_folder_change_then_zoom_keeps_view(self, gv):
        gv.items.set_selected([2])
        gv._primary_bar().setValue(2500)
        QtWidgets.QApplication.processEvents()
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv.set_paths(list(self.PATHS), list(self.PATHS), [1.0] * 40, keep_scroll=False)
        gv.base_height = 160
        gv._recalc_layout()
        gv._on_layout_ready(_rows(40, 160))
        self.assert_kept(gv, anchor, before)

    def test_center_index_does_not_follow_the_end(self, gv):
        bar = gv._primary_bar()
        bar.setValue(bar.maximum())
        value = bar.value()
        paths = self.PATHS + [f"/img/x{i}.png" for i in range(10)]
        gv.set_paths(paths, paths, [1.0] * len(paths))
        gv._on_layout_ready(_rows(len(paths)))
        assert bar.maximum() > value
        assert bar.value() == value

    def test_pending_scroll_index_wins(self, gv):
        gv.set_pending_scroll_index(5)
        paths = ["/img/n0.png"] + self.PATHS
        gv.set_paths(paths, paths, [1.0] * len(paths))
        gv._on_layout_ready(_rows(len(paths)))
        assert gv.get_center_image_index() == 5

    def test_folder_change_goes_to_selection(self, gv):
        gv.items.set_selected([30])
        gv.set_paths(list(reversed(self.PATHS)), list(reversed(self.PATHS)), [1.0] * 40, keep_scroll=False)
        gv._on_layout_ready(_rows(40))
        assert gv.items.path_at(gv.get_center_image_index()) == "/img/30.png"

    def test_folder_change_without_selection_goes_to_start(self, gv):
        gv.set_paths(list(reversed(self.PATHS)), list(reversed(self.PATHS)), [1.0] * 40, keep_scroll=False)
        gv._on_layout_ready(_rows(40))
        assert gv._primary_bar().value() == gv._primary_bar().minimum()

    def test_real_resize_keeps_view(self, gv):
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv.resize(800, 900)
        QtWidgets.QApplication.processEvents()
        gv._on_layout_ready(_rows(40))
        self.assert_kept(gv, anchor, before)

    def test_real_resize_near_end_keeps_view_on_screen(self, gv):
        bar = gv._primary_bar()
        bar.setValue(bar.maximum() - 50)
        QtWidgets.QApplication.processEvents()
        anchor = self.anchor_path(gv)
        gv.resize(800, 900)
        QtWidgets.QApplication.processEvents()
        gv._on_layout_ready(_rows(40))
        rect = gv.rects[gv.items.index_of_path(anchor)]
        assert rect.bottom() > bar.value()
        assert rect.top() < bar.value() + gv._primary_viewport_size()

    OTHER = [f"/other/{i}.png" for i in range(40)]

    def test_empty_folder_in_between_starts_the_new_folder_at_the_top(self, gv):
        gv._primary_bar().setValue(2500)
        gv.set_paths([], [], [], keep_scroll=False)
        gv.set_paths(self.OTHER, self.OTHER, [1.0] * 40)
        gv._on_layout_ready(_rows(40))
        assert gv._primary_bar().value() == gv._primary_bar().minimum()

    def test_restore_index_with_folder_change_does_not_jump_on_the_next_zoom(self, gv):
        gv.set_pending_scroll_index(20)
        gv.set_paths(self.OTHER, self.OTHER, [1.0] * 40, keep_scroll=False)
        gv._on_layout_ready(_rows(40))
        assert gv.get_center_image_index() == 20
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv.base_height = 160
        gv._recalc_layout()
        gv._on_layout_ready(_rows(40, 160))
        self.assert_kept(gv, anchor, before)

    def test_collapsing_and_expanding_keeps_view(self, gv):
        anchor = self.anchor_path(gv)
        before = self.fraction(gv, anchor)
        gv.setMinimumSize(0, 0)
        gv.resize(800, 0)
        QtWidgets.QApplication.processEvents()
        gv._on_layout_ready(_rows(40))
        gv.resize(800, 600)
        QtWidgets.QApplication.processEvents()
        gv._on_layout_ready(_rows(40))
        self.assert_kept(gv, anchor, before)

    def test_relayout_during_animated_scroll_keeps_the_target(self, gv, qtbot):
        gv._scroll_to(2500, animated=True)
        gv.base_height = 160
        gv._recalc_layout()
        gv._on_layout_ready(_rows(40, 160))
        kept = gv._primary_bar().value()
        qtbot.waitUntil(lambda: gv._scroll_anim.state() != QtCore.QAbstractAnimation.Running, timeout=2000)
        assert gv._primary_bar().value() == kept


class TestScrollKeepReversed:
    PATHS = [f"/img/{i}.png" for i in range(40)]

    @pytest.mark.parametrize("mode, kept", [("center_path", "/img/22.png"), ("center_index", "/img/21.png")])
    def test_reversed_orientation_keeps_the_center(self, qtbot, mode, kept):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            gv = GridView(MagicMock())
            qtbot.addWidget(gv)
            gv._pipeline.schedule_render = MagicMock()
            gv._pipeline.request_layout = MagicMock()
            with qtbot.waitSignal(gv.base_height_changed):
                gv.resize(800, 600)
                gv.show()
            gv.set_orientation(3)
            gv.set_keep_mode(mode)
            QtWidgets.QApplication.processEvents()
            gv.set_paths(self.PATHS, self.PATHS, [1.0] * 40)
            gv._on_layout_ready(_columns(40))
            bar = gv._primary_bar()
            bar.setValue(1950)
            QtWidgets.QApplication.processEvents()
            vs = gv._primary_viewport_size()

            def fraction(path):
                rect = gv.rects[gv.items.index_of_path(path)]
                return (rect.center().x() - bar.value()) / vs

            before = fraction("/img/22.png")
            paths = ["/img/n0.png"] + self.PATHS
            gv.set_paths(paths, paths, [1.0] * len(paths))
            gv._on_layout_ready(_columns(len(paths)))
            assert fraction(kept) == pytest.approx(before, abs=1.5 / vs)
            gv.close()


class TestGridActive:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def _make_layout(self, n, item_h=100, width=800):
        from wafer.plugin.layout.calc import LayoutData

        rects = [QtCore.QRectF(0, i * item_h, width, item_h) for i in range(n)]
        return LayoutData(rects, n * item_h, True)

    def _prepare(self, gv, qtbot, n=20):
        qtbot.addWidget(gv)
        gv._pipeline.schedule_render = MagicMock()
        gv._pipeline.request_layout = MagicMock()
        gv.resize(800, 600)
        gv.show()
        QtWidgets.QApplication.processEvents()
        paths = [f"/img/{i}.png" for i in range(n)]
        gv.items.set_items(paths, ["s"] * n, [1.0] * n)
        gv._on_layout_ready(self._make_layout(n))
        QtWidgets.QApplication.processEvents()
        return paths

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_deactivate_releases_all_visible_cells(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        self._prepare(gv, qtbot, 20)
        assert gv.visible_indices and gv.widgets
        gv.set_grid_active(False)
        assert gv._active is False
        assert gv.visible_indices == set()
        assert gv.widgets == {}

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_reactivate_restores_visible_cells(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        self._prepare(gv, qtbot, 20)
        gv.set_grid_active(False)
        assert gv.visible_indices == set()
        gv.set_grid_active(True)
        QtWidgets.QApplication.processEvents()
        assert gv._active is True
        assert gv.visible_indices

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_collapse_via_splitter_deactivates(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        splitter.setChildrenCollapsible(True)
        splitter.addWidget(gv)
        splitter.addWidget(QtWidgets.QWidget())
        gv.setMinimumSize(0, 0)
        qtbot.addWidget(splitter)
        gv._pipeline.schedule_render = MagicMock()
        gv._pipeline.request_layout = MagicMock()
        splitter.resize(1000, 600)
        splitter.show()
        qtbot.waitExposed(splitter)
        paths = [f"/img/{i}.png" for i in range(20)]
        gv.items.set_items(paths, ["s"] * 20, [1.0] * 20)
        gv._on_layout_ready(self._make_layout(20))
        qtbot.waitUntil(lambda: gv._visibility.is_visible() and gv._active is True and bool(gv.visible_indices))

        splitter.setSizes([0, 1000])
        qtbot.waitUntil(lambda: gv._active is False)
        assert gv.visible_indices == set()

        splitter.setSizes([500, 500])
        qtbot.waitUntil(lambda: gv._active is True and bool(gv.visible_indices))


class TestSelectionAnchorOnRelayout:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def _make_layout(self, n):
        from wafer.plugin.layout.calc import LayoutData

        return LayoutData([QtCore.QRectF(0, i * 100, 800, 100) for i in range(n)], n * 100, True)

    def _prepare(self, qtbot, paths):
        gv = self.GridView(MagicMock())
        qtbot.addWidget(gv)
        gv._pipeline.schedule_render = MagicMock()
        gv._pipeline.request_layout = MagicMock()
        gv.items.set_items(paths, paths, [1.0] * len(paths))
        gv._on_layout_ready(self._make_layout(len(paths)))
        return gv

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_relayout_keeps_the_anchor(self, mock_resolver, qtbot):
        paths = [f"/img/{i}.png" for i in range(12)]
        gv = self._prepare(qtbot, paths)
        gv.items.toggle_selection(5)
        gv.items.toggle_selection(3)

        gv._on_layout_ready(self._make_layout(12))

        assert gv.items.last_selected_index() == 3
        assert gv.items.selected_indices() == {3, 5}

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_new_paths_keep_the_anchor_at_its_new_index(self, mock_resolver, qtbot):
        paths = [f"/img/{i}.png" for i in range(12)]
        gv = self._prepare(qtbot, paths)
        gv.items.toggle_selection(5)
        gv.items.toggle_selection(3)
        new_paths = ["/img/new.png"] + paths

        gv.set_paths(new_paths, new_paths, [1.0] * len(new_paths))
        gv._on_layout_ready(self._make_layout(len(new_paths)))

        assert gv.items.last_selected_index() == 4
        assert gv.items.selected_indices() == {4, 6}

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_selection_change_notifies_only_changed_widgets(self, mock_resolver, qtbot):
        paths = [f"/img/{i}.png" for i in range(12)]
        gv = self._prepare(qtbot, paths)
        gv.items.set_selected(list(range(12)), last=-1)
        widgets = {1: MagicMock(), 2: MagicMock()}
        gv._additional_widgets = widgets
        gv._notifier = MagicMock()

        gv.items.toggle_selection(1)
        gv.items.toggle_selection(1)

        assert gv._notifier.deselect.call_args_list == [call(1, widgets[1])]
        assert gv._notifier.select.call_args_list == [call(1, widgets[1])]

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_command_context_reads_the_selection_on_demand(self, mock_resolver, qtbot):
        from wafer.qt.commands.command.context import CommandContext

        paths = [f"/img/{i}.png" for i in range(12)]
        gv = self._prepare(qtbot, paths)
        gv.items.set_selected([2, 5], last=-1)
        gv.items.selected_paths = MagicMock(wraps=gv.items.selected_paths)
        ctx = CommandContext().merge(gv.extend_context(None, None))

        gv.items.selected_paths.assert_not_called()
        assert sorted(ctx.get("paths")) == ["/img/2.png", "/img/5.png"]
        assert sorted(ctx.get("sources")) == ["/img/2.png", "/img/5.png"]
        assert ctx.get("path") == "/img/5.png"
        ctx.get("paths")
        gv.items.selected_paths.assert_called_once()


class TestAnimatedScroll:
    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_animated_scrolls_reuse_one_animation(self, mock_resolver, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        gv = GridView(MagicMock())
        qtbot.addWidget(gv)
        bar = gv._primary_bar()
        bar.setRange(0, 10000)
        before = len(gv.findChildren(QtCore.QPropertyAnimation))

        for target in (500, 1500, 3000, 200):
            gv._scroll_to(target, animated=True)

        assert len(gv.findChildren(QtCore.QPropertyAnimation)) - before == 1
        assert gv._scroll_anim.endValue() == 200
        gv._scroll_anim.stop()


@pytest.mark.parametrize("layout_mode", ["justified", "masonry", "multiSpan"])
@pytest.mark.parametrize("orientation", [0, 2])
def test_layout_receives_the_base_height_unchanged_in_every_orientation(qtbot, layout_mode, orientation):
    from wafer.app.viewer.grid.grid_view import GridView

    with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
        gv = GridView(MagicMock())
        qtbot.addWidget(gv)
        gv._pipeline.schedule_render = MagicMock()
        gv._pipeline.request_layout = MagicMock()
        gv.resize(800, 600)
        gv.show()
        gv.base_height = 160
        gv.set_layout_mode(layout_mode)
        gv.set_orientation(orientation)
        paths = [f"/img/{i}.png" for i in range(10)]
        gv.set_paths(paths, paths, [0.5] * 10)
        assert gv._pipeline.request_layout.call_args.args[1] == 160
        gv.close()


def _tiles(n, per_row, height=200, width=800, mirrored=False):
    from wafer.plugin.layout.calc import LayoutData

    cell = width // per_row
    groups = -(-n // per_row)
    rects = []
    for i in range(n):
        group = i // per_row
        group = groups - 1 - group if mirrored else group
        rects.append(QtCore.QRect(i % per_row * cell, group * height, cell, height))
    return LayoutData(rects, groups * height, True)


def _stacks(n, per_stack, width=200, height=500):
    from wafer.plugin.layout.calc import LayoutData

    groups = -(-n // per_stack)
    cell = height // per_stack
    rects = [QtCore.QRect((groups - 1 - i // per_stack) * width, i % per_stack * cell, width, cell) for i in range(n)]
    return LayoutData(rects, groups * width, False)


class TestFlow:
    PATHS = [f"/img/{i}.png" for i in range(40)]

    @pytest.fixture
    def gv(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        with patch("wafer.app.viewer.grid.grid_view.grid_resolver"):
            view = GridView(MagicMock())
            qtbot.addWidget(view)
            view._pipeline.schedule_render = MagicMock()
            view._pipeline.request_layout = MagicMock()
            with qtbot.waitSignal(view.base_height_changed):
                view.resize(800, 600)
                view.show()
            view.set_paths(self.PATHS, self.PATHS, [1.0] * 40)
            view._on_layout_ready(_tiles(40, 4))
            QtWidgets.QApplication.processEvents()
            yield view
            view.stop_scroll_animation()
            view.close()

    @staticmethod
    def wheel_context(gv):
        ctx = MagicMock()
        ctx.get_instance.return_value = gv
        ctx.get.side_effect = lambda key, default=None: 1 if key == "wheel_steps" else default
        return ctx

    @staticmethod
    def running(gv):
        return gv._scroll_anim is not None and gv._scroll_anim.state() == QtCore.QAbstractAnimation.Running

    def test_flow_reaches_the_position_at_constant_speed(self, gv):
        bar = gv._primary_bar()
        bar.setValue(0)
        between_rows = (gv.index_scroll_value(16) + gv.index_scroll_value(20)) // 2

        gv.flow_to_index(20, 1000)
        anim = gv._scroll_anim
        anim.setCurrentTime(500)
        halfway = bar.value()
        anim.setCurrentTime(1000)

        assert bar.value() == pytest.approx(between_rows, abs=1)
        assert halfway == pytest.approx(between_rows / 2, abs=1)

    def test_flow_distance_is_how_far_the_image_starts_from_here(self, gv):
        bar = gv._primary_bar()
        bar.setValue(100)
        between_rows = (gv.index_scroll_value(16) + gv.index_scroll_value(20)) // 2

        assert gv.flow_distance(20) == pytest.approx(between_rows - 100, abs=1)

    def test_an_index_beyond_the_layout_is_left_alone(self, gv):
        gv.flow_to_index(999, 1000)

        assert gv.flow_distance(999) == 0
        assert not self.running(gv)

    def test_flow_in_a_reversed_orientation_moves_toward_the_next_file(self, gv):
        gv.set_orientation(3)
        gv._on_layout_ready(_stacks(40, 2))
        QtWidgets.QApplication.processEvents()
        bar = gv._primary_bar()
        bar.setValue(gv.index_scroll_value(10))
        start = bar.value()

        gv.flow_to_index(14, 1000)
        anim = gv._scroll_anim
        anim.setCurrentTime(500)
        halfway = bar.value()
        anim.setCurrentTime(1000)

        assert bar.value() < halfway < start

    def test_the_wheel_stops_a_running_flow(self, gv, qtbot):
        from wafer.builtins.commands.grid import GridViewCommands

        gv.flow_to_index(30, 5000)
        gv._scroll_anim.setCurrentTime(100)

        GridViewCommands.wheel_scroll_down(self.wheel_context(gv))
        value = gv._primary_bar().value()
        qtbot.wait(100)

        assert not self.running(gv)
        assert gv._primary_bar().value() == value

    def test_dragging_the_scrollbar_stops_a_running_flow(self, gv, qtbot):
        bar = gv._primary_bar()
        gv.flow_to_index(30, 5000)
        gv._scroll_anim.setCurrentTime(100)

        bar.triggerAction(QtWidgets.QAbstractSlider.SliderPageStepAdd)
        value = bar.value()
        qtbot.wait(100)

        assert not self.running(gv)
        assert bar.value() == value

    def test_a_relayout_during_a_flow_keeps_what_is_on_screen(self, gv):
        bar = gv._primary_bar()
        gv.flow_to_index(38, 5000)
        gv._scroll_anim.setCurrentTime(1000)
        shown = bar.value()

        gv.invalidate()
        gv._on_layout_ready(_tiles(40, 4))

        assert 0 < shown < bar.maximum()
        assert bar.value() == pytest.approx(shown, abs=1)

    def test_a_relayout_during_a_single_move_goes_to_its_end(self, gv):
        gv.scroll_to_index(20, animated=True)
        gv._scroll_anim.setCurrentTime(50)

        gv.invalidate()
        gv._on_layout_ready(_tiles(40, 4))

        assert gv._primary_bar().value() == pytest.approx(gv.index_scroll_value(20), abs=1)

    def test_a_repeated_scroll_to_the_same_place_does_not_restart(self, gv):
        gv.scroll_to_index(30, animated=True)
        gv._scroll_anim.setCurrentTime(150)

        gv.scroll_to_index(30, animated=True)

        assert gv._scroll_anim.currentTime() == 150

    def test_auto_scroll_takes_over_from_a_flow(self, gv):
        gv.flow_to_index(30, 5000)
        gv._scroll_anim.setCurrentTime(100)
        from_here = gv._primary_bar().value()

        gv.start_auto_scroll(speed=30)

        assert not self.running(gv)
        assert gv.is_scrolling()
        assert gv._auto_scroll_anim.startValue() == from_here
        gv.stop_auto_scroll()

    def test_can_scroll_to_items_is_false_until_the_new_layout_arrives(self, gv):
        assert gv.can_scroll_to_items()

        gv.invalidate()
        waiting = gv.can_scroll_to_items()
        gv._on_layout_ready(_tiles(40, 4))

        assert not waiting
        assert gv.can_scroll_to_items()

    def test_a_collapsed_grid_cannot_scroll_and_announces_when_it_opens(self, gv, qtbot):
        gv.set_grid_active(False)
        assert not gv.can_scroll_to_items()

        with qtbot.waitSignal(gv.activated):
            gv.set_grid_active(True)

        assert gv.can_scroll_to_items()
        with qtbot.assertNotEmitted(gv.activated):
            gv.set_grid_active(True)
