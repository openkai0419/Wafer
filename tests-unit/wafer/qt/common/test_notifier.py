import threading

import pytest
from PySide6 import QtCore, QtWidgets

from wafer.core.logs import AppLogger
from wafer.qt.common import notifier
from wafer.qt.common.notifier import Notifier, install_notifier, notification_target
from wafer.qt.widgets.toast import Toast


@pytest.fixture(autouse=True)
def quiet_signals():
    saved = {signal: list(signal._callbacks) for signal in (Notifier.on_info, Notifier.on_warning, Notifier.on_error)}
    for signal in saved:
        signal._callbacks.clear()
    yield
    for signal, callbacks in saved.items():
        signal._callbacks = callbacks


@pytest.fixture(scope="module")
def installed(qapp):
    install_notifier(qapp)
    yield
    qapp.focusChanged.disconnect(notifier.remember_focus)


@pytest.fixture
def focus_memory(installed, monkeypatch):
    monkeypatch.setattr(notifier, "last_focused", None)


def make_window(qtbot, *panel_names):
    window = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(window)
    panels = []
    for name in panel_names:
        panel = QtWidgets.QWidget()
        panel.setProperty("layout_panel_name", name)
        QtWidgets.QVBoxLayout(panel).addWidget(QtWidgets.QLineEdit())
        layout.addWidget(panel)
        panels.append(panel)
    window.resize(400, 200)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window, panels


def editor_of(panel):
    return panel.findChild(QtWidgets.QLineEdit)


def focus(qtbot, widget):
    widget.window().activateWindow()
    widget.setFocus()
    qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is widget, timeout=3000)


def toasts_on(target):
    return [toast for toast in target.window().findChildren(Toast) if toast.target is target and toast.isVisible()]


def test_signals_still_carry_the_text(focus_memory):
    infos, warnings, errors = [], [], []
    Notifier.on_info.connect(infos.append)
    Notifier.on_warning.connect(warnings.append)
    Notifier.on_error.connect(errors.append)

    Notifier.info("i")
    Notifier.warning("w")
    Notifier.error("e")

    assert (infos, warnings, errors) == (["i"], ["w"], ["e"])


def test_target_is_the_panel_that_holds_focus(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))

    assert notification_target(None) is right

    Notifier.info("saved")
    assert [toast.text for toast in toasts_on(right)] == ["saved"]
    assert toasts_on(left) == []
    window.close()


def test_source_wins_over_focus(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))

    Notifier.warning("from the left", source=editor_of(left))

    assert notification_target(editor_of(left)) is left
    assert [toast.text for toast in toasts_on(left)] == ["from the left"]
    assert toasts_on(right) == []
    window.close()


def test_last_focused_panel_is_used_when_app_is_inactive(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(left))
    editor_of(left).clearFocus()
    qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is None, timeout=3000)

    assert notification_target(None) is left
    window.close()


def test_popup_menu_focus_falls_back_to_the_previous_panel(qtbot, focus_memory):
    window, (left, _right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(left))
    popup = QtWidgets.QWidget(window, QtCore.Qt.Popup)
    popup_editor = QtWidgets.QLineEdit(popup)
    popup.show()
    focus(qtbot, popup_editor)

    assert notification_target(None) is left
    assert notification_target(popup_editor) is left
    popup.close()
    window.close()


def test_widget_outside_panels_targets_its_window(qtbot, focus_memory):
    window = QtWidgets.QWidget()
    editor = QtWidgets.QLineEdit(window)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    focus(qtbot, editor)

    assert notification_target(None) is window
    assert notification_target(editor) is window
    window.close()


def test_dialog_on_a_panel_gets_its_own_notice(qtbot, focus_memory):
    window, (left, _right) = make_window(qtbot, "Left", "Right")
    dialog = QtWidgets.QDialog(left)
    field = QtWidgets.QLineEdit(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    focus(qtbot, field)

    assert notification_target(None) is dialog

    Notifier.info("saved from the dialog")
    assert [toast.text for toast in toasts_on(dialog)] == ["saved from the dialog"]
    assert toasts_on(left) == []
    dialog.close()
    window.close()


def test_accepted_dialog_returns_the_notice_to_the_panel(qtbot, focus_memory, monkeypatch):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))
    dialog = QtWidgets.QDialog(window)
    field = QtWidgets.QLineEdit(dialog)
    QtWidgets.QVBoxLayout(dialog).addWidget(field)

    def accept_once_focused():
        if QtWidgets.QApplication.focusWidget() is field:
            dialog.accept()
        else:
            field.setFocus()
            QtCore.QTimer.singleShot(20, accept_once_focused)

    QtCore.QTimer.singleShot(0, accept_once_focused)
    dialog.exec()
    monkeypatch.setattr(QtWidgets.QApplication, "focusWidget", staticmethod(lambda: None))
    monkeypatch.setattr(notifier, "last_focused", field)

    assert notification_target(field) is right
    assert notification_target(None) is right

    Notifier.info("Renamed")
    assert [toast.text for toast in toasts_on(right)] == ["Renamed"]
    assert toasts_on(left) == []
    window.close()


def toast_count():
    return sum(isinstance(widget, Toast) for widget in QtWidgets.QApplication.allWidgets())


@pytest.mark.parametrize("level", ["info", "warning", "error"])
def test_no_target_logs_instead(qtbot, focus_memory, level):
    window, (left,) = make_window(qtbot, "Left")
    focus(qtbot, editor_of(left))
    remembered = editor_of(left)
    destroyed = []
    remembered.destroyed.connect(lambda: destroyed.append(True))
    window.close()
    window.deleteLater()
    qtbot.waitUntil(lambda: bool(destroyed), timeout=3000)
    qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is None, timeout=3000)
    assert notifier.last_focused is remembered
    before = toast_count()
    logged = {name: [] for name in ("info", "warning", "error")}
    for name, lines in logged.items():
        getattr(AppLogger, f"on_{name}").connect(lines.append)
    try:
        getattr(Notifier, level)("nobody to show this")
    finally:
        for name, lines in logged.items():
            getattr(AppLogger, f"on_{name}").disconnect(lines.append)

    assert notification_target(None) is None
    assert logged == {name: ["nobody to show this"] if name == level else [] for name in logged}
    assert toast_count() == before


def test_hidden_panel_logs_instead(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))
    left.hide()
    logged = []
    AppLogger.on_warning.connect(logged.append)
    try:
        Notifier.warning("left is hidden", source=editor_of(left))
    finally:
        AppLogger.on_warning.disconnect(logged.append)

    assert logged == ["left is hidden"]
    assert left.findChildren(Toast) == [] and toasts_on(left) == []
    assert not any(toast.target is left for toast in window.findChildren(Toast))
    window.close()


def test_call_from_worker_thread_shows_on_main_thread(qtbot, focus_memory):
    window, (left,) = make_window(qtbot, "Left")
    focus(qtbot, editor_of(left))
    errors = []

    def work():
        try:
            Notifier.warning("finished in the background")
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=work)
    worker.start()
    worker.join()

    qtbot.waitUntil(lambda: [toast.text for toast in toasts_on(left)] == ["finished in the background"], timeout=3000)
    assert errors == []
    window.close()
