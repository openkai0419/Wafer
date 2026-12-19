from unittest.mock import MagicMock

from PySide6 import QtGui, QtWidgets

from wafer.builtins.commands import tools


def shown_lines(html: str) -> list[str]:
    document = QtGui.QTextDocument()
    document.setHtml(html)
    return [line.strip() for line in document.toPlainText().replace(" ", "\n").splitlines() if line.strip()]


def open_about(monkeypatch, press: str) -> tuple[list[str], list[str]]:
    shown, notices = [], []

    def fake_exec(box):
        shown.append(box.text())
        next(b for b in box.buttons() if b.text() == press).click()

    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(tools.Notifier, "info", lambda text, *args, **kwargs: notices.append(text))
    ctx = MagicMock()
    ctx.get_instance.return_value = None
    tools.show_about(ctx)
    return shown, notices


def test_copy_puts_what_the_window_shows_on_the_clipboard(qtbot, monkeypatch):
    QtGui.QGuiApplication.clipboard().setText("before")
    shown, notices = open_about(monkeypatch, "Copy")
    assert QtGui.QGuiApplication.clipboard().text().splitlines() == shown_lines(shown[0])
    assert any(line.startswith("Version: ") for line in shown_lines(shown[0]))
    assert notices == ["Copied"]


def test_ok_leaves_the_clipboard_alone(qtbot, monkeypatch):
    QtGui.QGuiApplication.clipboard().setText("before")
    _, notices = open_about(monkeypatch, "OK")
    assert QtGui.QGuiApplication.clipboard().text() == "before"
    assert notices == []
