from wafer.plugin import ViewerContext
from wafer.plugin.viewer.handler import viewer_resolver
from wafer.plugin.viewer.base import MultiWidgetViewerPlugin, WidgetViewerPlugin


def _context(path: str) -> ViewerContext:
    return ViewerContext(path=path, source=path, render_path=path)


def test_resolve_plan_widget_plugin():
    class Stub(WidgetViewerPlugin):
        NAME = "_stub_widget_viewer"
        EXTENSIONS = (".stubviewer",)
        PRIORITY = 1

    viewer_resolver.registry.register(Stub)
    plan = viewer_resolver.resolve_plan("sample.stubviewer")
    assert plan.handler.NAME == Stub.NAME


def test_render_passes_single_context_to_widget_plugin():
    class Stub(WidgetViewerPlugin):
        NAME = "_stub_single_render"
        EXTENSIONS = (".single_render",)
        PRIORITY = 1
        received = None

        def render(self, context):
            type(self).received = context

    first = _context("first.single_render")
    second = _context("second.single_render")
    viewer_resolver.registry.register(Stub)

    viewer_resolver.render((first, second), plugin_name=Stub.NAME)

    assert Stub.received == first


def test_render_passes_contexts_to_multi_widget_plugin():
    class Stub(MultiWidgetViewerPlugin):
        NAME = "_stub_multi_render"
        EXTENSIONS = (".multi_render",)
        PRIORITY = 1
        received = None

        def render_contexts(self, contexts):
            type(self).received = tuple(contexts)

    contexts = (_context("first.multi_render"), _context("second.multi_render"))
    viewer_resolver.registry.register(Stub)

    viewer_resolver.render(contexts, plugin_name=Stub.NAME)

    assert Stub.received == contexts
