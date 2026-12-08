from wafer.app.viewer.preview.content_viewer import ContentViewerWidget
from wafer.plugin.viewer.handler import viewer_resolver
from wafer.qt.common.dpi import dpix


def test_the_content_viewer_can_be_made_small(qtbot):
    widget = ContentViewerWidget()
    qtbot.addWidget(widget)

    hint = widget.minimumSizeHint()

    assert hint.width() < dpix(200)
    assert hint.height() < dpix(200)


def test_switching_viewers_deactivates_the_old_one_and_shows_only_the_new_one(qtbot, monkeypatch):
    widget = ContentViewerWidget()
    qtbot.addWidget(widget)
    plugins = viewer_resolver.viewer_plugins()
    first, second = list(plugins)[:2]
    calls = []
    monkeypatch.setattr(viewer_resolver, "activate", lambda name: calls.append(("activate", name)))
    monkeypatch.setattr(viewer_resolver, "deactivate", lambda name: calls.append(("deactivate", name)))

    widget.switch_to(first)
    widget.switch_to(second)
    shown = [name for name in (first, second) if plugins[name].widget.isVisibleTo(widget)]
    widget.switch_to("missing_viewer")

    assert shown == [second]
    assert calls == [("activate", first), ("deactivate", first), ("activate", second), ("deactivate", second)]
    assert not any(plugins[name].widget.isVisibleTo(widget) for name in (first, second))
