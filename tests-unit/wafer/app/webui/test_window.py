from unittest.mock import MagicMock

from PySide6 import QtCore, QtWidgets

from wafer.app.webui import window as window_module
from wafer.app.webui.window import WebUIWindow


def test_the_lock_follows_the_native_window_when_qt_recreates_it(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    server = MagicMock(browse_url="http://127.0.0.1:8787/")
    lock = MagicMock()
    window = WebUIWindow(server, lock)
    qtbot.addWidget(window)

    handle = int(window.winId())
    QtWidgets.QApplication.sendEvent(window, QtCore.QEvent(QtCore.QEvent.LayoutRequest))

    lock.set_window.assert_called_once_with(handle)


def test_the_window_does_not_handle_events_in_python():
    assert "event" not in vars(WebUIWindow)
