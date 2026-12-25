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


def _shown_texts(window):
    return [edit.text() for edit in window.findChildren(QtWidgets.QLineEdit) if edit.isVisibleTo(window)]


def test_the_other_network_addresses_show_only_when_expanded(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    monkeypatch.setattr(window_module, "network_urls", lambda port: [("Ethernet", "http://192.168.0.10:1"), ("Tailscale", "http://100.1.2.3:1")])
    server = MagicMock(browse_url="http://127.0.0.1:1", host="0.0.0.0", port=1)
    window = WebUIWindow(server, MagicMock())
    qtbot.addWidget(window)
    qtbot.waitUntil(lambda: "http://192.168.0.10:1" in _line_texts(window))

    assert _shown_texts(window) == ["http://127.0.0.1:1", "http://192.168.0.10:1"]
    qtbot.mouseClick(window.expand_button, QtCore.Qt.LeftButton)
    assert _shown_texts(window) == ["http://127.0.0.1:1", "http://192.168.0.10:1", "http://100.1.2.3:1"]
    qtbot.mouseClick(window.expand_button, QtCore.Qt.LeftButton)
    assert _shown_texts(window) == ["http://127.0.0.1:1", "http://192.168.0.10:1"]


def test_expanding_leaves_the_first_network_address_in_place(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    monkeypatch.setattr(window_module, "network_urls", lambda port: [("LAN", "http://192.168.0.10:1"), ("A much longer adapter name", "http://100.1.2.3:1")])
    server = MagicMock(browse_url="http://127.0.0.1:1", host="0.0.0.0", port=1)
    window = WebUIWindow(server, MagicMock())
    qtbot.addWidget(window)
    window.show()
    qtbot.waitUntil(lambda: "http://192.168.0.10:1" in _shown_texts(window))
    first = next(edit for edit in window.findChildren(QtWidgets.QLineEdit) if edit.text() == "http://192.168.0.10:1")
    qtbot.waitUntil(lambda: first.isVisible())
    folded = first.geometry()

    window.show_other_addresses(True)
    window.layout().activate()

    assert first.geometry() == folded
    window.close()


def test_a_single_network_address_has_nothing_to_expand(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    monkeypatch.setattr(window_module, "network_urls", lambda port: [("Ethernet", "http://192.168.0.10:1")])
    server = MagicMock(browse_url="http://127.0.0.1:1", host="0.0.0.0", port=1)
    window = WebUIWindow(server, MagicMock())
    qtbot.addWidget(window)
    qtbot.waitUntil(lambda: "http://192.168.0.10:1" in _line_texts(window))

    assert window.expand_button is None


def test_local_only_shows_no_network_address(qtbot, monkeypatch):
    monkeypatch.setattr(window_module, "LogPanelPlugin", lambda: MagicMock(create_widget=QtWidgets.QWidget))
    monkeypatch.setattr(window_module, "network_urls", lambda port: (_ for _ in ()).throw(AssertionError("should not look up addresses")))
    server = MagicMock(browse_url="http://127.0.0.1:8787", host="127.0.0.1", port=8787)
    window = WebUIWindow(server, MagicMock())
    qtbot.addWidget(window)

    assert _line_texts(window) == ["http://127.0.0.1:8787"]
