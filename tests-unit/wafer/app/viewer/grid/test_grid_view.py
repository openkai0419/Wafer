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


class MockItem:
    def __init__(self, w=0, h=0):
        self._pixmap = QtGui.QPixmap(w, h) if (w > 0 and h > 0) else QtGui.QPixmap()
        self.current_path = None

    def pixmap(self):
        return self._pixmap

    def set_image(self, image, current_path=None):
        self._pixmap = QtGui.QPixmap.fromImage(image)
        self.current_path = current_path

    def setGeometry(self, rect):
        pass

    def clear(self):
        self._pixmap = QtGui.QPixmap()
        self.current_path = None

    def show(self):
        pass

    def setToolTip(self, text):
        pass

    def update(self):
        pass


class TestNeedsReload:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self._needs_reload = GridView._needs_reload
        self._mock_self = MagicMock()

    def _call(self, item, cell_w, cell_h):
        return self._needs_reload(self._mock_self, item, QtCore.QSizeF(cell_w, cell_h))

    def test_pixmap_one_below_threshold_needs_reload(self):
        item = MockItem(200 - LOADER_MARGIN - 1, 200 - LOADER_MARGIN)
        assert self._call(item, 200, 200) is True

    def test_null_pixmap_no_reload(self):
        item = MockItem()
        assert self._call(item, 200, 200) is False

    def test_no_pixmap_attr_no_reload(self):
        item = MagicMock(spec=[])
        assert self._call(item, 200, 200) is False

    def test_width_insufficient_needs_reload(self):
        item = MockItem(100, 600)
        assert self._call(item, 600, 600) is True

    def test_height_insufficient_needs_reload(self):
        item = MockItem(600, 100)
        assert self._call(item, 600, 600) is True

    def test_both_dimensions_sufficient_no_reload(self):
        item = MockItem(800, 600)
        assert self._call(item, 600, 600) is False

    def test_margin_boundary_exact_match_no_reload(self):
        item = MockItem(600 - LOADER_MARGIN, 600 - LOADER_MARGIN)
        assert self._call(item, 600, 600) is False


class TestSetupCell:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def _make_fake(self, paths):
        fake = MagicMock()
        fake.items.paths = paths
        fake.widgets = {}
        fake._additional_widgets = {}
        fake._pipeline = MagicMock()
        fake._needs_reload = lambda item, size: self.GridView._needs_reload(fake, item, size)
        fake._content_size = lambda cell_size: self.GridView._content_size(fake, cell_size)
        fake.image_cache.get_if_sufficient.return_value = None
        return fake

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_sufficient_cached_skips_pipeline(self, mock_resolver):
        fake = self._make_fake(["img.jpg"])
        fake.rects = {0: QtCore.QRectF(0, 0, 200, 200)}
        sufficient = _make_image(200, 200)
        fake.image_cache.get_if_sufficient.return_value = sufficient
        mock_item = MockItem()
        fake.pixmap_item_pool.acquire.return_value = mock_item

        self.GridView._setup_cell(fake, 0)

        fake._pipeline.schedule_render.assert_called_once()
        assert mock_item.current_path == "img.jpg"

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_cached_original_is_shown_on_the_first_paint(self, mock_resolver):
        from wafer.core.files.image_cache import fullsize_key

        fake = self._make_fake(["img.jpg"])
        fake.rects = {0: QtCore.QRectF(0, 0, 200, 200)}
        original = _make_image(800, 800)
        fake.image_cache.get_if_sufficient.side_effect = lambda key, size: original if key == fullsize_key("img.jpg") else None
        fake.image_cache.get.return_value = None
        mock_item = MockItem()
        mock_item.set_image = MagicMock()
        fake.pixmap_item_pool.acquire.return_value = mock_item

        self.GridView._setup_cell(fake, 0)

        mock_item.set_image.assert_called_once_with(original, "img.jpg")

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_small_cached_sets_image_before_pipeline(self, mock_resolver):
        mock_resolver.resolve_chain.return_value = []
        fake = self._make_fake(["img.jpg"])
        fake.rects = {0: QtCore.QRectF(0, 0, 600, 600)}
        fake.image_cache.get.return_value = _make_image(100, 100)
        mock_item = MockItem()
        fake.pixmap_item_pool.acquire.return_value = mock_item

        self.GridView._setup_cell(fake, 0)

        assert mock_item.current_path == "img.jpg"
        fake._pipeline.schedule_render.assert_called_once()

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_existing_widget_not_recreated(self, mock_resolver):
        mock_resolver.resolve_chain.return_value = []
        fake = self._make_fake(["img.jpg"])
        rect = QtCore.QRectF(0, 0, 200, 200)
        fake.rects = {0: rect}
        existing = MagicMock()
        existing.geometry.return_value = rect
        fake.widgets = {0: existing}

        self.GridView._setup_cell(fake, 0)

        fake.pixmap_item_pool.acquire.assert_not_called()
        fake._pipeline.schedule_render.assert_not_called()

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_content_size_passed_to_pipeline(self, mock_resolver):
        mock_resolver.resolve_chain.return_value = []
        fake = self._make_fake(["img.jpg"])
        fake.rects = {0: QtCore.QRectF(0, 0, 200, 200)}
        fake.image_cache.get.return_value = None
        fake.pixmap_item_pool.acquire.return_value = MockItem()

        self.GridView._setup_cell(fake, 0)

        call_args = fake._pipeline.schedule_render.call_args
        size = call_args[0][2]
        expected = self.GridView._content_size(fake, fake.rects[0].size())
        assert size == expected


class TestSetupCellResize:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_resize_then_scroll_triggers_pipeline(self, mock_resolver):
        mock_resolver.resolve_chain.return_value = []
        fake = MagicMock()
        fake.items.paths = ["a.jpg"]
        fake.widgets = {}
        fake._additional_widgets = {}
        fake._pipeline = MagicMock()
        fake._needs_reload = lambda item, size: self.GridView._needs_reload(fake, item, size)
        fake._content_size = lambda cell_size: self.GridView._content_size(fake, cell_size)

        small_rect = QtCore.QRectF(0, 0, 200, 200)
        fake.rects = {0: small_rect}
        fake.image_cache.get.return_value = None
        fake.image_cache.get_if_sufficient.return_value = None
        fake.pixmap_item_pool.acquire.return_value = MockItem()

        self.GridView._setup_cell(fake, 0)
        assert fake._pipeline.schedule_render.call_count == 1

        fake._pipeline.schedule_render.reset_mock()

        big_rect = QtCore.QRectF(0, 0, 600, 600)
        fake.rects = {0: big_rect}
        fake.widgets = {}
        small_cached = _make_image(200 - LOADER_MARGIN, 200 - LOADER_MARGIN)
        fake.image_cache.get.return_value = small_cached
        fake.image_cache.get_if_sufficient.return_value = None
        fake.pixmap_item_pool.acquire.return_value = MockItem()

        self.GridView._setup_cell(fake, 0)

        fake._pipeline.schedule_render.assert_called_once()


class TestSetupCellAdditionalWidget:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def _make_fake(self, paths):
        fake = MagicMock()
        fake.items.paths = paths
        fake.widgets = {}
        fake._additional_widgets = {}
        fake._pipeline = MagicMock()
        fake._needs_reload = lambda item, size: self.GridView._needs_reload(fake, item, size)
        fake._content_size = lambda cell_size: self.GridView._content_size(fake, cell_size)
        fake.image_cache.get_if_sufficient.return_value = None
        return fake

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_widget_class_plugin_creates_pixmap_item_and_defers(self, mock_resolver):
        fake = self._make_fake(["test.mp4"])
        fake.rects = {0: QtCore.QRectF(0, 0, 200, 200)}
        fake.image_cache.get.return_value = None
        mock_item = MockItem()
        fake.pixmap_item_pool.acquire.return_value = mock_item

        self.GridView._setup_cell(fake, 0)

        fake.pixmap_item_pool.acquire.assert_called_once()
        assert 0 in fake.widgets
        assert 0 not in fake._additional_widgets
        fake._pipeline.schedule_render.assert_called_once()
        fake.additional_pool.acquire.assert_not_called()

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_existing_additional_widget_not_recreated(self, mock_resolver):
        from wafer.plugin.grid.base import WidgetGridPlugin

        class _StubWidgetPlugin(WidgetGridPlugin):
            NAME = "test_vid"
            EXTENSIONS = (".mp4",)
            WIDGET_CLASS = MagicMock

        mock_resolver.resolve_chain.return_value = [_StubWidgetPlugin]
        fake = self._make_fake(["test.mp4"])
        fake.rects = {0: QtCore.QRectF(0, 0, 200, 200)}
        fake._additional_widgets = {0: MagicMock()}

        self.GridView._setup_cell(fake, 0)

        fake.additional_pool.acquire.assert_not_called()
        fake._pipeline.schedule_render.assert_not_called()


class TestReloadPaths:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def test_reloads_only_cells_showing_the_paths(self):
        fake = MagicMock()
        fake.items.path_at = {0: "a.png", 1: "b.png", 2: "c.gif", 3: "d.png"}.get
        fake.widgets = {0: MagicMock(), 1: MagicMock()}
        fake._additional_widgets = {2: MagicMock()}

        assert self.GridView.reload_paths(fake, ["a.png", "c.gif", "d.png"]) == 2

        assert [c.args[0] for c in fake._recycle_widget.call_args_list] == [0, 2]
        assert [c.args[0] for c in fake._setup_cell.call_args_list] == [0, 2]

    def test_nothing_shown_reloads_nothing(self):
        fake = MagicMock()
        fake.items.path_at = {0: "a.png"}.get
        fake.widgets = {0: MagicMock()}
        fake._additional_widgets = {}

        assert self.GridView.reload_paths(fake, ["z.png"]) == 0

        fake._recycle_widget.assert_not_called()


class TestRecycleWidget:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def test_recycle_pixmap_item(self):
        fake = MagicMock()
        fake.widgets = {0: MagicMock()}
        fake._additional_widgets = {}
        fake._pipeline = MagicMock()

        self.GridView._recycle_widget(fake, 0)

        fake.pixmap_item_pool.release.assert_called_once()
        assert 0 not in fake.widgets
        fake._pipeline.cancel_index.assert_called_once_with(0)

    def test_recycle_additional_widget_calls_unbind(self):
        fake = MagicMock()
        fake.widgets = {}
        widget = MagicMock()
        fake._additional_widgets = {0: widget}
        fake._pipeline = MagicMock()

        self.GridView._recycle_widget(fake, 0)

        fake._notifier.unbind.assert_called_once_with(0, widget)
        fake.additional_pool.release.assert_called_once_with(widget)
        assert 0 not in fake._additional_widgets
        fake._pipeline.cancel_index.assert_called_once_with(0)


class TestAutoScroll:
    def test_start_auto_scroll_stores_base_speed(self):
        gv = MagicMock()
        gv._scroll_speed = 100
        gv._autoscroll_base_speed = 50
        gv._speed_callback = None
        anim = MagicMock()
        gv._auto_scroll_anim = anim
        bar = MagicMock()
        bar.value.return_value = 0
        bar.minimum.return_value = 0
        bar.maximum.return_value = 10000
        gv._primary_bar.return_value = bar
        gv._is_primary_reversed.return_value = False

        from wafer.app.viewer.grid.grid_view import GridView

        GridView.start_auto_scroll(gv, speed=30, base_speed=100)
        assert gv._autoscroll_base_speed == 100
        assert gv._scroll_speed == 30

    def test_start_auto_scroll_default_base_speed(self):
        gv = MagicMock()
        gv._scroll_speed = 100
        gv._autoscroll_base_speed = 50
        gv._speed_callback = None
        anim = MagicMock()
        gv._auto_scroll_anim = anim
        bar = MagicMock()
        bar.value.return_value = 0
        bar.minimum.return_value = 0
        bar.maximum.return_value = 10000
        gv._primary_bar.return_value = bar
        gv._is_primary_reversed.return_value = False

        from wafer.app.viewer.grid.grid_view import GridView

        GridView.start_auto_scroll(gv, speed=25)
        assert gv._autoscroll_base_speed == 50

    def test_start_auto_scroll_updates_loop_flags_when_explicit(self):
        gv = MagicMock()
        gv._scroll_speed = 100
        gv._autoscroll_base_speed = 50
        gv._autoscroll_loop = False
        gv._autoscroll_query_on_loop = False

        from wafer.app.viewer.grid.grid_view import GridView

        GridView.start_auto_scroll(gv, speed=25, loop=True, query_on_loop=True)
        assert gv._autoscroll_loop is True
        assert gv._autoscroll_query_on_loop is True

    def test_start_auto_scroll_preserves_loop_flags_by_default(self):
        gv = MagicMock()
        gv._scroll_speed = 100
        gv._autoscroll_base_speed = 50
        gv._autoscroll_loop = True
        gv._autoscroll_query_on_loop = True

        from wafer.app.viewer.grid.grid_view import GridView

        GridView.start_auto_scroll(gv, speed=25)
        assert gv._autoscroll_loop is True
        assert gv._autoscroll_query_on_loop is True

    def test_stop_auto_scroll_clears_loop_flags(self):
        gv = MagicMock()
        gv._autoscroll_loop = True
        gv._autoscroll_query_on_loop = True
        gv._auto_scroll_anim = MagicMock()

        from wafer.app.viewer.grid.grid_view import GridView

        GridView.stop_auto_scroll(gv)
        assert gv._autoscroll_loop is False
        assert gv._autoscroll_query_on_loop is False
        gv._auto_scroll_anim.stop.assert_called_once_with()

    @patch("wafer.app.viewer.grid.grid_view.Command")
    def test_finished_restarts_from_top_when_loop_enabled(self, mock_command):
        gv = MagicMock()
        gv._autoscroll_loop = True
        gv._autoscroll_query_on_loop = False
        gv._is_at_scroll_end.return_value = True
        gv._is_primary_reversed.return_value = False
        gv._start_auto_scroll_from_current = MagicMock()
        bar = MagicMock()
        bar.minimum.return_value = 0
        bar.maximum.return_value = 100
        gv._primary_bar.return_value = bar

        from wafer.app.viewer.grid.grid_view import GridView

        GridView._on_auto_scroll_finished(gv)
        bar.setValue.assert_called_once_with(0)
        gv._start_auto_scroll_from_current.assert_called_once_with()
        mock_command.invoke.assert_not_called()

    @patch("wafer.app.viewer.grid.grid_view.Command")
    def test_finished_invokes_query_when_query_on_loop_enabled(self, mock_command):
        gv = MagicMock()
        gv._autoscroll_loop = True
        gv._autoscroll_query_on_loop = True
        gv._is_at_scroll_end.return_value = True
        gv._is_primary_reversed.return_value = False
        gv._start_auto_scroll_from_current = MagicMock()
        bar = MagicMock()
        bar.minimum.return_value = 0
        bar.maximum.return_value = 100
        gv._primary_bar.return_value = bar

        from wafer.app.viewer.grid.grid_view import GridView

        GridView._on_auto_scroll_finished(gv)
        mock_command.invoke.assert_called_once_with("qry.search", force=True)
        gv._start_auto_scroll_from_current.assert_called_once_with()

    @patch("wafer.app.viewer.grid.grid_view.Command")
    def test_finished_does_nothing_when_not_at_scroll_end(self, mock_command):
        gv = MagicMock()
        gv._autoscroll_loop = True
        gv._autoscroll_query_on_loop = True
        gv._is_at_scroll_end.return_value = False
        gv._start_auto_scroll_from_current = MagicMock()
        bar = MagicMock()
        gv._primary_bar.return_value = bar

        from wafer.app.viewer.grid.grid_view import GridView

        GridView._on_auto_scroll_finished(gv)
        bar.setValue.assert_not_called()
        gv._start_auto_scroll_from_current.assert_not_called()
        mock_command.invoke.assert_not_called()

    def test_get_adjusted_scroll_speed_scales_with_base(self):
        gv = MagicMock()
        gv.base_height = 100
        gv.screen_width = 1920

        from wafer.app.viewer.grid.grid_view import GridView

        slow = GridView.get_adjusted_scroll_speed(gv, 10)
        fast = GridView.get_adjusted_scroll_speed(gv, 100)
        assert fast > slow


class TestFindCenterIndexEffectiveScroll:
    def test_uses_scroll_target_when_animating(self):
        from wafer.app.viewer.grid.grid_view import GridView
        from wafer.plugin.layout.calc import LayoutData

        rects_raw = [
            QtCore.QRect(0, 0, 200, 100),
            QtCore.QRect(200, 0, 200, 100),
            QtCore.QRect(0, 110, 200, 100),
            QtCore.QRect(200, 110, 200, 100),
            QtCore.QRect(0, 220, 200, 100),
        ]
        layout = LayoutData(rects_raw, 320, True)

        gv = MagicMock()
        gv.rects = layout
        gv._hz = True
        gv.spacing = 10
        gv._primary_viewport_size.return_value = 200
        gv._effective_scroll_top.return_value = 110
        gv.mapToScene.return_value = QtCore.QPointF(100, 50)
        gv._scene_view_rect.return_value = QtCore.QRect(0, 110, 400, 200)

        idx = GridView._find_center_index(gv)
        assert idx in (2, 3)

    def test_uses_actual_pos_when_not_animating(self):
        from wafer.app.viewer.grid.grid_view import GridView
        from wafer.plugin.layout.calc import LayoutData

        rects_raw = [
            QtCore.QRect(0, 0, 200, 100),
            QtCore.QRect(200, 0, 200, 100),
            QtCore.QRect(0, 110, 200, 100),
        ]
        layout = LayoutData(rects_raw, 210, True)

        gv = MagicMock()
        gv.rects = layout
        gv._hz = True
        gv.spacing = 10
        gv._primary_viewport_size.return_value = 200
        gv._effective_scroll_top.return_value = 0
        gv.mapToScene.return_value = QtCore.QPointF(100, 50)
        gv._scene_view_rect.return_value = QtCore.QRect(0, 0, 400, 200)

        idx = GridView._find_center_index(gv)
        assert idx in (0, 1)

    def test_scroll_row_chains_through_rows(self):
        from wafer.app.viewer.grid.grid_view import GridView
        from wafer.plugin.layout.calc import LayoutData

        rects_raw = [
            QtCore.QRect(0, 0, 200, 100),
            QtCore.QRect(200, 0, 200, 100),
            QtCore.QRect(0, 110, 200, 100),
            QtCore.QRect(200, 110, 200, 100),
            QtCore.QRect(0, 220, 200, 100),
            QtCore.QRect(200, 220, 200, 100),
        ]
        layout = LayoutData(rects_raw, 320, True)

        gv = MagicMock()
        gv.rects = layout
        gv._hz = True
        gv.spacing = 10
        gv._scroll_anim = None
        gv._scroll_target = 0
        gv._primary_viewport_size.return_value = 200
        gv._is_primary_reversed.return_value = False
        gv._is_center_anchor.return_value = False
        gv.mapToScene.return_value = QtCore.QPointF(100, 50)
        gv._scene_view_rect.return_value = QtCore.QRect(0, 0, 400, 200)
        gv._effective_scroll_top.return_value = 0

        targets = []

        def capture_scroll_to(target, animated=True):
            targets.append(target)
            gv._scroll_target = target
            gv._effective_scroll_top.return_value = target

        gv._scroll_to = capture_scroll_to
        gv._find_center_index = lambda: GridView._find_center_index(gv)

        GridView._scroll_row(gv, forward=True, animated=False)
        GridView._scroll_row(gv, forward=True, animated=False)

        assert len(targets) == 2
        assert targets[1] > targets[0]


class TestNearestIndexAtPos:
    def test_uses_visible_candidates(self):
        from wafer.app.viewer.grid.grid_view import GridView
        from wafer.plugin.layout.calc import LayoutData

        layout = LayoutData(
            [
                QtCore.QRect(0, 0, 100, 100),
                QtCore.QRect(120, 0, 100, 100),
                QtCore.QRect(240, 0, 100, 100),
            ],
            340,
            True,
        )
        gv = MagicMock()
        gv.rects = layout
        gv.to_scene_pos.return_value = QtCore.QPoint(250, 50)
        gv._scene_view_rect.return_value = QtCore.QRect(0, 0, 220, 100)
        gv._calculate_visible_indices.return_value = [0, 1]

        assert GridView.nearest_index_at_pos(gv, QtCore.QPoint(10, 10)) == 1

    def test_falls_back_to_all_rects_without_visible_candidates(self):
        from wafer.app.viewer.grid.grid_view import GridView
        from wafer.plugin.layout.calc import LayoutData

        layout = LayoutData(
            [
                QtCore.QRect(0, 0, 100, 100),
                QtCore.QRect(120, 0, 100, 100),
                QtCore.QRect(240, 0, 100, 100),
            ],
            340,
            True,
        )
        gv = MagicMock()
        gv.rects = layout
        gv.to_scene_pos.return_value = QtCore.QPoint(250, 50)
        gv._scene_view_rect.return_value = QtCore.QRect(0, 0, 0, 0)
        gv._calculate_visible_indices.return_value = []

        assert GridView.nearest_index_at_pos(gv, QtCore.QPoint(10, 10)) == 2


class TestOnLayoutReadyWidgetRerender:
    @pytest.fixture(autouse=True)
    def _import(self, qtbot):
        from wafer.app.viewer.grid.grid_view import GridView

        self.GridView = GridView

    def _make_fake(self, paths):
        fake = MagicMock()
        fake.items.paths = paths
        fake.widgets = {}
        fake._additional_widgets = {}
        fake._pipeline = MagicMock()
        fake._notifier = MagicMock()
        fake.visible_indices = set()
        fake.is_scrolling.return_value = False
        fake.last_selections = []
        fake._pending_scroll_index = None
        fake._content_size = lambda cell_size: self.GridView._content_size(fake, cell_size)
        fake._primary_viewport_size.return_value = 600
        fake.rects = []
        return fake

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_widget_cell_rerendered_on_size_increase(self, mock_resolver):
        from wafer.plugin.grid.base import WidgetGridPlugin
        from wafer.plugin.layout.calc import LayoutData

        class _Stub(WidgetGridPlugin):
            NAME = "stub"
            EXTENSIONS = (".gif",)
            WIDGET_CLASS = MagicMock

        stub_instance = _Stub()
        mock_resolver.registry.instance.return_value = stub_instance

        fake = self._make_fake(["anim.gif"])
        widget = MagicMock()
        widget.size.return_value = QtCore.QSize(200, 200)
        fake._additional_widgets = {0: widget}
        fake.visible_indices = {0}
        fake._notifier.plugin_name.return_value = "stub"

        layout = LayoutData([QtCore.QRect(0, 0, 400, 400)], 400, True)

        self.GridView._on_layout_ready(fake, layout)

        fake._pipeline.schedule_render.assert_called_once()
        args = fake._pipeline.schedule_render.call_args[0]
        assert args[0] == 0
        assert args[1] == "anim.gif"
        assert args[3] is stub_instance

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_widget_cell_not_rerendered_on_same_size(self, mock_resolver):
        from wafer.plugin.layout.calc import LayoutData

        for widget_side in (200, 400):
            fake = self._make_fake(["anim.gif"])
            widget = MagicMock()
            widget.size.return_value = QtCore.QSize(widget_side, widget_side)
            fake._additional_widgets = {0: widget}
            fake.visible_indices = {0}

            layout = LayoutData([QtCore.QRect(0, 0, 200, 200)], 200, True)

            self.GridView._on_layout_ready(fake, layout)

            fake._pipeline.schedule_render.assert_not_called()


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
            view.resize(800, 600)
            view.show()
            QtWidgets.QApplication.processEvents()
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

    def test_default_mode_is_center_index(self, gv):
        assert gv.keep_mode == "center_index"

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
        assert gv.visible_indices
        gv.set_grid_active(False)
        assert gv._active is False
        assert gv.visible_indices == set()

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
    def test_update_visible_items_empties_when_inactive(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        self._prepare(gv, qtbot, 20)
        gv._active = False
        gv._update_visible_items()
        assert gv.visible_indices == set()

    @patch("wafer.app.viewer.grid.grid_view.grid_resolver")
    def test_same_state_is_noop(self, mock_resolver, qtbot):
        gv = self.GridView(MagicMock())
        self._prepare(gv, qtbot, 20)
        gv._update_visible_items = MagicMock()
        gv.set_grid_active(True)
        gv._update_visible_items.assert_not_called()

    def test_deactivate_suspends_and_reactivate_resumes_autoscroll(self):
        gv = MagicMock()
        gv._active = True
        gv._autoscroll_resume = False
        gv.is_scrolling.return_value = True
        gv._auto_scroll_anim = MagicMock()
        gv.widgets = {}
        gv._additional_widgets = {}
        self.GridView.set_grid_active(gv, False)
        assert gv._active is False
        assert gv._autoscroll_resume is True
        gv._auto_scroll_anim.stop.assert_called_once()
        gv.is_scrolling.return_value = False
        self.GridView.set_grid_active(gv, True)
        assert gv._active is True
        assert gv._autoscroll_resume is False
        gv._start_auto_scroll_from_current.assert_called_once()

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
