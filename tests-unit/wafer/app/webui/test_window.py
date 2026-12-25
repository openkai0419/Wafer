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


def _line_texts(window):
    return [edit.text() for edit in window.findChildren(QtWidgets.QLineEdit)]


def test_all_interfaces_also_shows_the_network_addresses(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    monkeypatch.setattr(window_module, "network_urls", lambda port: [("Ethernet", f"http://192.168.0.10:{port}")])
    server = MagicMock(browse_url="http://127.0.0.1:8787", host="0.0.0.0", port=8787)
    window = WebUIWindow(server, MagicMock())
    qtbot.addWidget(window)

    qtbot.waitUntil(lambda: "http://192.168.0.10:8787" in _line_texts(window))
    assert "http://127.0.0.1:8787" in _line_texts(window)


def test_local_only_shows_no_network_address(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    monkeypatch.setattr(window_module, "network_urls", lambda port: (_ for _ in ()).throw(AssertionError("should not look up addresses")))
    server = MagicMock(browse_url="http://127.0.0.1:8787", host="127.0.0.1", port=8787)
    window = WebUIWindow(server, MagicMock())
    qtbot.addWidget(window)

    assert _line_texts(window) == ["http://127.0.0.1:8787"]
