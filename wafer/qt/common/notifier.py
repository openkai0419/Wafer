import threading

from PySide6 import QtCore, QtWidgets
from shiboken6 import isValid

from ...core.common.signal import Signal
from ...core.logs import AppLogger
from ..widgets.toast import MAX_TOASTS, show_toast

RECENT_PANELS = 8

last_focused: QtWidgets.QWidget | None = None
recent_panels: list[QtWidgets.QWidget] = []
pending: list[tuple[str, str, QtWidgets.QWidget | None]] = []
pending_lock = threading.Lock()


class Notifier:
    on_info = Signal()
    on_warning = Signal()
    on_error = Signal()

    @staticmethod
    def info(text: str, source: QtWidgets.QWidget | None = None, detail: str = "") -> None:
        Notifier.on_info.emit(text)
        notify(text, "info", source, detail)

    @staticmethod
    def warning(text: str, source: QtWidgets.QWidget | None = None, detail: str = "", exc: BaseException | None = None) -> None:
        Notifier.on_warning.emit(text)
        notify(text, "warning", source, detail, exc)

    @staticmethod
    def error(text: str, source: QtWidgets.QWidget | None = None, detail: str = "", exc: BaseException | None = None) -> None:
        Notifier.on_error.emit(text)
        notify(text, "error", source, detail, exc)


def in_popup(widget: QtWidgets.QWidget) -> bool:
    return widget.window().windowType() == QtCore.Qt.Popup


def panel_of(widget: QtWidgets.QWidget) -> QtWidgets.QWidget | None:
    while not widget.property("layout_panel_name"):
        if widget.isWindow():
            return None
        widget = widget.parentWidget()
    return widget


def accepts_notices(panel: QtWidgets.QWidget) -> bool:
    return panel.property("shows_notices") is not False


def remember_focus(old: QtWidgets.QWidget | None, now: QtWidgets.QWidget | None) -> None:
    global last_focused
    if now is None or in_popup(now):
        return
    last_focused = now
    panel = panel_of(now)
    if panel is not None and accepts_notices(panel):
        others = [recent for recent in recent_panels if recent is not panel and isValid(recent)]
        recent_panels[:] = [panel, *others[: RECENT_PANELS - 1]]


def install_notifier(app: QtWidgets.QApplication) -> None:
    app.focusChanged.connect(remember_focus)


def in_shown_window(widget: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    while widget is not None and not widget.window().isVisible():
        owner = widget.window().parentWidget()
        widget = None if owner is None else owner.window().focusWidget() or owner
    return widget


def notification_target(source: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    if source is not None and not isValid(source):
        return None
    candidates = (source, QtWidgets.QApplication.focusWidget(), last_focused)
    start = next((widget for widget in candidates if widget is not None and isValid(widget) and not in_popup(widget)), None)
    widget = in_shown_window(start)
    if widget is None:
        return None
    panel = panel_of(widget)
    if panel is None:
        return widget.window()
    if accepts_notices(panel):
        return panel
    return accepting_panel_near(panel.window())


def accepting_panel_near(window: QtWidgets.QWidget) -> QtWidgets.QWidget:
    current = window
    while current is not None:
        found = accepting_panel_in(current)
        if found is not None:
            return found
        owner = current.parentWidget()
        current = None if owner is None else owner.window()
    return window


def accepting_panel_in(window: QtWidgets.QWidget) -> QtWidgets.QWidget | None:
    def shown_here(panel: QtWidgets.QWidget) -> bool:
        return panel.isVisible() and panel.window() is window

    recent = next((panel for panel in recent_panels if isValid(panel) and shown_here(panel)), None)
    if recent is not None:
        return recent
    panels = [widget for widget in window.findChildren(QtWidgets.QWidget) if widget.property("layout_panel_name") and accepts_notices(widget) and shown_here(widget)]
    return max(panels, key=lambda panel: panel.width() * panel.height(), default=None)


def notify(text: str, level: str, source: QtWidgets.QWidget | None, detail: str = "", exc: BaseException | None = None) -> None:
    log_notice(text, level, detail, exc)
    app = QtWidgets.QApplication.instance()
    if not isinstance(app, QtWidgets.QApplication):
        return
    with pending_lock:
        pending.append((text, level, source))
        first = len(pending) == 1
    if first:
        QtCore.QTimer.singleShot(0, app, show_pending)


def show_pending() -> None:
    with pending_lock:
        notices = pending[:]
        pending.clear()
    by_target: dict[QtWidgets.QWidget, list[tuple[str, str]]] = {}
    for text, level, source in notices:
        target = shown_target(source)
        if target is not None:
            by_target.setdefault(target, []).append((text, level))
    for target, target_notices in by_target.items():
        for text, level in target_notices[-MAX_TOASTS:]:
            show_toast(target, text, level)


def shown_target(source: QtWidgets.QWidget | None) -> QtWidgets.QWidget | None:
    target = notification_target(source)
    if target is None or not target.isVisible() or minimized(target):
        return None
    return target


def minimized(widget: QtWidgets.QWidget) -> bool:
    window = widget.window()
    while not window.isMinimized():
        owner = window.parentWidget()
        if owner is None:
            return False
        window = owner.window()
    return True


def log_notice(text: str, level: str, detail: str, exc: BaseException | None) -> None:
    line = f"{text} — {detail}" if detail else text
    if level == "info":
        AppLogger.info(line)
    else:
        getattr(AppLogger, level)(line, exc=exc)
