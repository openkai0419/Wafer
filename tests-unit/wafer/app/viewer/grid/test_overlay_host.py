from PySide6 import QtCore, QtGui

from wafer.app.viewer.grid import overlay_host as overlay_host_module
from wafer.plugin.grid_overlay.base import BaseBadgeOverlayPlugin, BaseCellOverlayPlugin, OverlayBadge


class _Helper:
    def __init__(self):
        self.calls = []

    def refresh(self, paths=None, *, force=False):
        self.calls.append((paths, force))


def _make_host(monkeypatch):
    monkeypatch.setattr(overlay_host_module.grid_overlay_registry, "list_all", lambda: [])
    host = overlay_host_module.GridOverlayHost(lambda: None, lambda: "test_db")
    helper = _Helper()
    host._helpers = {"test": helper}
    return host, helper


def test_reload_refreshes_overlay_helpers_without_visible_path_filter(monkeypatch):
    host, helper = _make_host(monkeypatch)

    host.reload()

    assert helper.calls == [(None, True)]


class _Items:
    def __init__(self, paths):
        self.paths = paths
        self.sources = paths


class _Grid:
    def __init__(self, rects, scroll=QtCore.QPoint()):
        self.rects = rects
        self.scroll = scroll
        self.visible_indices = set(range(len(rects)))
        self.items = _Items([f"f{i}.gif" for i in range(len(rects))])

    def _scene_view_rect(self):
        return QtCore.QRect(self.scroll, QtCore.QSize(10000, 10000))

    def mapToScene(self, rect):
        return QtGui.QPolygonF(QtCore.QRectF(rect.translated(self.scroll)))

    def map_rect(self, scene_rect):
        return QtCore.QRectF(scene_rect).translated(-QtCore.QPointF(self.scroll))


def _row_of_cells(count=3, size=100, spacing=4):
    return [QtCore.QRect(i * (size + spacing), 0, size, size) for i in range(count)]


def _context_indices(host, clip):
    grid = _Grid(_row_of_cells())
    context = host._build_context(grid, grid.map_rect, clip)
    return [cell.index for cell in context.cells]


def test_build_context_skips_cells_outside_clip(monkeypatch):
    host, _helper = _make_host(monkeypatch)

    assert _context_indices(host, None) == [0, 1, 2]
    assert _context_indices(host, QtGui.QRegion(QtCore.QRect(110, 10, 5, 5))) == [1]
    two_cells = QtGui.QRegion(QtCore.QRect(10, 10, 5, 5)) + QtGui.QRegion(QtCore.QRect(220, 10, 5, 5))
    assert _context_indices(host, two_cells) == [0, 2]


def test_overlay_outside_cell_is_repainted_with_neighbour(monkeypatch):
    host, _helper = _make_host(monkeypatch)
    bleed = overlay_host_module.OVERLAY_BLEED
    assert bleed >= 1

    inside_bleed = QtGui.QRegion(QtCore.QRect(100 + bleed - 1, 10, 1, 5))
    past_bleed = QtGui.QRegion(QtCore.QRect(100 + bleed, 10, 1, 5))

    assert _context_indices(host, inside_bleed) == [0]
    assert _context_indices(host, past_bleed) == []


class _CellOverlay(BaseCellOverlayPlugin):
    NAME = "test_cell_overlay"

    def __init__(self):
        self.painted = []

    def paint_cell(self, painter, rect, cell, context):
        self.painted.append(cell.index)


def test_cell_overlay_plugins_still_get_every_visible_cell(monkeypatch):
    host, _helper = _make_host(monkeypatch)
    plugin = _CellOverlay()
    host._plugins = [plugin]
    image = QtGui.QImage(400, 200, QtGui.QImage.Format_ARGB32_Premultiplied)
    clip = QtGui.QRegion(QtCore.QRect(110, 10, 5, 5))
    painter = QtGui.QPainter(image)
    try:
        host.paint(painter, _Grid(_row_of_cells()), lambda r: QtCore.QRectF(r), clip)
        host.set_cell_overlay_visible(plugin.NAME, False)
        host.paint(painter, _Grid(_row_of_cells()), lambda r: QtCore.QRectF(r), clip)
    finally:
        painter.end()

    assert plugin.painted == [0, 1, 2]


class _AllPathsHelper:
    def values_for(self, path):
        return ("a", "b", "c", "d", "e", "f", "g", "h", "i", "j")


class _BleedingBadge(BaseBadgeOverlayPlugin):
    NAME = "test_bleeding_badge"
    KEY_PREFIX = "test."

    def badge_for_value(self, value, context):
        def paint(painter, rect):
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 0, 0), 3))
            painter.setBrush(QtGui.QColor(0, 0, 255, 128))
            painter.drawEllipse(rect.adjusted(-40, -40, 40, 40))

        return OverlayBadge(paint=paint)


def _render(host, grid, size, scale, clip):
    image = QtGui.QImage(round(size.width() * scale), round(size.height() * scale), QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QtGui.QPainter(image)
    try:
        painter.scale(scale, scale)
        if clip is not None:
            painter.setClipRegion(clip)
        host.paint(painter, grid, grid.map_rect, clip)
    finally:
        painter.end()
    return image


def _pixels_in(image, clip, scale):
    device = QtGui.QTransform.fromScale(scale, scale).map(clip).boundingRect()
    return [image.pixel(x, y) for x in range(device.left(), device.right() + 1) for y in range(device.top(), device.bottom() + 1) if clip.contains(QtCore.QPoint(int(x / scale), int(y / scale)))]


def test_clipped_paint_matches_full_paint_inside_the_clip(monkeypatch, qtbot):
    host, _helper = _make_host(monkeypatch)
    host._plugins = [_BleedingBadge()]
    host._helpers = {_BleedingBadge.NAME: _AllPathsHelper()}
    host._badge_radius = 30
    rects = [QtCore.QRect(x * 61, y * 61, 57, 57) for y in range(4) for x in range(5)]
    size = QtCore.QSize(300, 240)
    clips = [
        QtCore.QRect(57, 0, 4, 240),
        QtCore.QRect(56, 20, 1, 1),
        QtCore.QRect(57, 20, 1, 1),
        QtCore.QRect(60, 20, 1, 1),
        QtCore.QRect(61, 61, 57, 57),
        QtCore.QRect(100, 100, 3, 50),
        QtCore.QRect(0, 57, 300, 4),
    ]
    for scroll in (QtCore.QPoint(), QtCore.QPoint(13, 29)):
        grid = _Grid(rects, scroll)
        for scale in (1.0, 1.25, 1.5):
            full = _render(host, grid, size, scale, None)
            for rect in clips:
                clip = QtGui.QRegion(rect)
                clipped = _render(host, grid, size, scale, clip)
                assert _pixels_in(clipped, clip, scale) == _pixels_in(full, clip, scale), (scroll, scale, rect)
