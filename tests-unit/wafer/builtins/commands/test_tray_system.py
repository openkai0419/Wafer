from PySide6 import QtWidgets

from wafer.builtins.commands import tray_system


def test_quit_app_quits_the_application(monkeypatch):
    calls = []
    monkeypatch.setattr(QtWidgets.QApplication, "quit", staticmethod(lambda: calls.append(1)))
    tray_system.quit_app()
    assert calls == [1]
