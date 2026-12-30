from PySide6 import QtGui, QtWidgets

from wafer.builtins.commands import tools


def shown_lines(html: str) -> list[str]:
    document = QtGui.QTextDocument()
    document.setHtml(html)
    return [line.strip() for line in document.toPlainText().replace("\u2028", "\n").splitlines() if line.strip()]


def open_about(qtbot, monkeypatch) -> tuple[QtWidgets.QDialog, list[str]]:
    notices = []
    monkeypatch.setattr(tools.Notifier, "info", lambda text, *args, **kwargs: notices.append(text))
    dialog = tools.AboutDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    return dialog, notices


def button(dialog: QtWidgets.QDialog, text: str) -> QtWidgets.QPushButton:
    (found,) = [b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == text]
    return found


def test_copy_puts_what_the_window_shows_on_the_clipboard_and_keeps_it_open(qtbot, monkeypatch):
    QtGui.QGuiApplication.clipboard().setText("before")
    dialog, notices = open_about(qtbot, monkeypatch)
    button(dialog, "Copy").click()
    assert QtGui.QGuiApplication.clipboard().text().splitlines() == shown_lines(dialog.message_label.text())
    assert any(line.startswith("Version: ") for line in shown_lines(dialog.message_label.text()))
    assert notices == ["Copied"]
    assert dialog.isVisible()


def test_ok_closes_without_touching_the_clipboard(qtbot, monkeypatch):
    QtGui.QGuiApplication.clipboard().setText("before")
    dialog, notices = open_about(qtbot, monkeypatch)
    button(dialog, "OK").click()
    assert not dialog.isVisible()
    assert QtGui.QGuiApplication.clipboard().text() == "before"
    assert notices == []


def test_copy_stands_left_of_ok(qtbot, monkeypatch):
    dialog, _ = open_about(qtbot, monkeypatch)
    assert button(dialog, "Copy").x() < button(dialog, "OK").x()


def test_enter_presses_ok(qtbot, monkeypatch):
    dialog, _ = open_about(qtbot, monkeypatch)
    assert button(dialog, "OK").isDefault()


def test_wiki_opens_the_published_site_in_the_browser(monkeypatch):
    opened = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toString())))
    (command,) = [row for row in tools.HelpCommands.commands() if getattr(row, "path", None) == "help.wiki"]
    assert command.display == "Open Wiki"
    command.func(None)
    assert opened == ["https://openkai0419.github.io/Wafer/"]
