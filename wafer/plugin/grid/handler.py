from PySide6 import QtCore, QtGui

from ...core.files.render_target import RenderPlan, ResolveContext, SURFACE_GRID
from ...core.logs import AppLogger
from ...core.profiling import profiler
from ...qt.common.image import suffix_reader
from ..registry import FilePluginRegistry
from ..imageloader.base import BaseImageLoader
from .base import WidgetGridPlugin

VIEWER_THUMBNAIL_DEFAULT_SIZE = 512

WIDGET = "widget"
IMAGE = "image"


class GridResolver:
    def __init__(self):
        self.registry = FilePluginRegistry()
        self.thumbnail_size = VIEWER_THUMBNAIL_DEFAULT_SIZE

    def resolve_merged_chain(self, path: str) -> list[tuple[type, str]]:
        from ..imageloader.handler import image_loader_resolver

        widget_chain = [cls for cls in self.registry.resolve_chain(path) if issubclass(cls, WidgetGridPlugin)]
        loader_chain = image_loader_resolver.registry.resolve_chain(path)
        merged = []
        next_loader = 0
        for widget_cls in widget_chain:
            while next_loader < len(loader_chain) and loader_chain[next_loader].PRIORITY > widget_cls.PRIORITY:
                merged.append((loader_chain[next_loader], IMAGE))
                next_loader += 1
            merged.append((widget_cls, WIDGET))
        merged.extend((cls, IMAGE) for cls in loader_chain[next_loader:])
        return merged

    def resolve_plan(self, path: str, context: ResolveContext | None = None) -> RenderPlan[WidgetGridPlugin | BaseImageLoader]:
        from ..imageloader.handler import image_loader_resolver

        context = context or ResolveContext.create(path, surface=SURFACE_GRID, resolver=self.resolve_plan)
        for plugin_cls, kind in self.resolve_merged_chain(path):
            if kind == WIDGET:
                instance = self.registry.instance(plugin_cls.NAME)
            else:
                instance = image_loader_resolver.registry.instance(plugin_cls.NAME)
            if not isinstance(instance, (WidgetGridPlugin, BaseImageLoader)):
                continue
            try:
                plan = instance.resolve(path, context)
            except Exception as exc:
                AppLogger.warning(f"[GridResolver] resolve failed: plugin={plugin_cls.NAME} path={path} error={type(exc).__name__}: {exc}", exc=exc)
                continue
            if isinstance(plan, RenderPlan) and isinstance(plan.handler, (WidgetGridPlugin, BaseImageLoader)):
                return plan
        raise LookupError(f"no grid plugin resolved: {path}")

    @profiler.profile
    def load(self, path: str, size: QtCore.QSize | None = None, *, enlarge: bool = True) -> QtGui.QImage | None:
        from ..imageloader.handler import image_loader_resolver

        if not enlarge and size is not None and _decode_unscaled(path, size):
            qimage = image_loader_resolver.load_qimage(path)
            if qimage is not None and (qimage.width() > size.width() or qimage.height() > size.height()):
                qimage = qimage.scaled(size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            return qimage
        int_size = max(size.width(), size.height()) if size is not None else self.thumbnail_size
        qimage = image_loader_resolver.load_qimage(path, int_size)
        if qimage is None or qimage.isNull():
            return None
        if size is not None:
            qimage = qimage.scaled(size, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        return qimage


def _decode_unscaled(path: str, size: QtCore.QSize) -> bool:
    """True when the source fits in size, or when Qt has a plugin for the suffix but cannot read the
    header (the content does not match the suffix): then only the decoded image knows its size."""
    from ..imageloader.handler import image_loader_resolver

    plan = image_loader_resolver.resolve_plan(path)
    if plan is None:
        return False
    reader = suffix_reader(plan.resolved_path)
    source = reader.size()
    if not source.isValid():
        return reader.error() != QtGui.QImageReader.ImageReaderError.UnsupportedFormatError
    return source.width() <= size.width() and source.height() <= size.height()


grid_resolver = GridResolver()


def load_thumbnail(path: str, size=None):
    return grid_resolver.load(path, size, enlarge=False)


class WidgetNotifier:
    def __init__(self, registry: FilePluginRegistry):
        self._registry = registry
        self._names: dict[int, str] = {}

    def plugin_name(self, index: int) -> str | None:
        return self._names.get(index)

    @profiler.profile
    def _notify(self, index: int, method: str, widget):
        name = self._names.get(index)
        if not name:
            return
        instance = self._registry.instance(name)
        if isinstance(instance, WidgetGridPlugin):
            getattr(instance, method)(widget)

    @profiler.profile
    def bind(self, index: int, plugin_name: str):
        self._names[index] = plugin_name

    def require_thumbnail(self, plugin_name: str) -> bool:
        instance = self._registry.instance(plugin_name)
        if isinstance(instance, WidgetGridPlugin):
            return instance.REQUIRE_THUMBNAIL
        return False

    @profiler.profile
    def on_thumb_loaded(self, index: int, widget, image):
        name = self._names.get(index)
        if not name:
            return
        instance = self._registry.instance(name)
        if isinstance(instance, WidgetGridPlugin):
            instance.on_thumb_loaded(widget, image)

    @profiler.profile
    def unbind(self, index: int, widget):
        name = self._names.pop(index, None)
        if not name:
            return
        instance = self._registry.instance(name)
        if isinstance(instance, WidgetGridPlugin):
            if widget.isVisible():
                instance.disappear(widget)
            instance.release(widget)

    @profiler.profile
    def appear(self, index: int, widget):
        self._notify(index, "appear", widget)

    @profiler.profile
    def disappear(self, index: int, widget):
        self._notify(index, "disappear", widget)

    @profiler.profile
    def select(self, index: int, widget):
        self._notify(index, "select", widget)

    @profiler.profile
    def deselect(self, index: int, widget):
        self._notify(index, "deselect", widget)

    def clear(self):
        self._names.clear()
