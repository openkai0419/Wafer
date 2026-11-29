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


def notification_target(source: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    candidates = (source, QtWidgets.QApplication.focusWidget(), last_focused)
    start = next((widget for widget in candidates if widget is not None and isValid(widget) and not in_popup(widget)), None)
    if start is None:
        return None
    widget = start
    while widget is not None:
        if widget.property("layout_panel_name"):
            return widget
        widget = widget.parentWidget()
    return start.window()


def notify(text: str, level: str, source: QtWidgets.QWidget | None) -> None:
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):
        AppLogger.info(text)
    elif QtCore.QThread.currentThread() is app.thread():
        show_notice(text, level, source)
    else:
        QtCore.QTimer.singleShot(0, app, lambda: show_notice(text, level, source))


def show_notice(text: str, level: str, source: QtWidgets.QWidget | None) -> None:
    target = notification_target(source)
    if target is None:
        AppLogger.info(text)
        return
    show_toast(target, text, level)
