import pytest
import shiboken6

from wafer.plugin.viewer.handler import viewer_resolver


@pytest.fixture(autouse=True)
def keep_shared_viewer_widgets():
    yield
    for plugin in viewer_resolver.viewer_plugins().values():
        widget = plugin._widget
        if widget is not None and shiboken6.isValid(widget):
            widget.setParent(None)
