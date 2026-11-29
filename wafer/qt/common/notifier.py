from PySide6 import QtCore, QtWidgets
from shiboken6 import isValid

from ...core.common.signal import Signal
from ...core.logs import AppLogger
from ..widgets.toast import show_toast

last_focused: QtWidgets.QWidget | None = None


class Notifier:
    on_info = Signal()
    on_warning = Signal()
    on_error = Signal()

    @staticmethod
    def info(text: str, source: QtWidgets.QWidget | None = None) -> None:
        Notifier.on_info.emit(text)
        notify(text, "info", source)

    @staticmethod
    def warning(text: str, source: QtWidgets.QWidget | None = None) -> None:
        Notifier.on_warning.emit(text)
        notify(text, "warning", source)

    @staticmethod
    def error(text: str, source: QtWidgets.QWidget | None = None) -> None:
        Notifier.on_error.emit(text)
        notify(text, "error", source)


def in_popup(widget: QtWidgets.QWidget) -> bool:
    return widget.window().windowType() == QtCore.Qt.Popup


def remember_focus(old: QtWidgets.QWidget | None, now: QtWidgets.QWidget | None) -> None:
    global last_focused
    if now is not None and not in_popup(now):
        last_focused = now


def install_notifier(app: QtWidgets.QApplication) -> None:
    app.focusChanged.connect(remember_focus)


def in_shown_window(widget: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    while widget is not None and not widget.window().isVisible():
        owner = widget.window().parentWidget()
        widget = None if owner is None else owner.window().focusWidget() or owner
    return widget


def notification_target(source: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    candidates = (source, QtWidgets.QApplication.focusWidget(), last_focused)
    start = next((widget for widget in candidates if widget is not None and isValid(widget) and not in_popup(widget)), None)
    widget = in_shown_window(start)
    while widget is not None and not widget.property("layout_panel_name") and not widget.isWindow():
        widget = widget.parentWidget()
    return widget


def notify(text: str, level: str, source: QtWidgets.QWidget | None) -> None:
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):
        log_notice(text, level)
    elif QtCore.QThread.currentThread() is app.thread():
        show_notice(text, level, source)
    else:
        QtCore.QTimer.singleShot(0, app, lambda: show_notice(text, level, source))


def show_notice(text: str, level: str, source: QtWidgets.QWidget | None) -> None:
    target = notification_target(source)
    if target is None or not target.isVisible():
        log_notice(text, level)
        return
    show_toast(target, text, level)


def log_notice(text: str, level: str) -> None:
    getattr(AppLogger, level)(text)
