from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from ..common.dpi import dpix
from ..common.geometry import constrain_to_screens
from .tree import FloatingState

FLOATING_SIZE = (400, 300)
DRAG_POLL_MS = 50


def floating_size() -> tuple[int, int]:
    width, height = FLOATING_SIZE
    return dpix(width), dpix(height)


class PanelDockWidget(QtWidgets.QDockWidget):
    closed = QtCore.Signal(str)

    def __init__(self, name: str, parent: QtWidgets.QMainWindow | None = None, *, closable: bool = True):
        super().__init__(name, parent)
        self.panel_name = name
        self.setObjectName(f"panel_dock_{name}")
        features = QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetFloatable
        if closable:
            features |= QtWidgets.QDockWidget.DockWidgetClosable
        self.setFeatures(features)
        self.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea | QtCore.Qt.RightDockWidgetArea | QtCore.Qt.TopDockWidgetArea | QtCore.Qt.BottomDockWidgetArea)
        self.geometry_before_maximized: QtCore.QRect | None = None
        self.topLevelChanged.connect(self._float_at_size_before_maximized)

    def closeEvent(self, event):
        self.closed.emit(self.panel_name)
        event.accept()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.WindowStateChange and self.isFloating():
            self.geometry_before_maximized = self.normalGeometry() if self.isMaximized() else None

    def _float_at_size_before_maximized(self, floating: bool):
        if floating and self.geometry_before_maximized is not None:
            geometry, self.geometry_before_maximized = self.geometry_before_maximized, None
            self.setGeometry(constrain_to_screens(geometry))

    def showEvent(self, event):
        super().showEvent(event)
        if self._lacks_window_buttons():
            QtCore.QTimer.singleShot(0, self, self._add_window_buttons)

    def _lacks_window_buttons(self) -> bool:
        return self.isFloating() and not self.windowFlags() & (QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowMaximizeButtonHint)

    def _add_window_buttons(self):
        if not self.isVisible() or not self._lacks_window_buttons():
            return
        if QtWidgets.QWidget.mouseGrabber() is self:
            QtCore.QTimer.singleShot(DRAG_POLL_MS, self, self._add_window_buttons)
            return
        flags = QtCore.Qt.Window | QtCore.Qt.CustomizeWindowHint | QtCore.Qt.WindowTitleHint | QtCore.Qt.WindowSystemMenuHint | QtCore.Qt.WindowMinMaxButtonsHint
        if self.features() & QtWidgets.QDockWidget.DockWidgetClosable:
            flags |= QtCore.Qt.WindowCloseButtonHint
        geometry = self.geometry()
        self.setWindowFlags(flags)
        self.setGeometry(geometry)
        self.show()


class FloatingWindow(QtWidgets.QWidget):
    closed = QtCore.Signal(str)

    def __init__(self, name: str, widget: QtWidgets.QWidget, parent: QtWidgets.QWidget | None = None, *, closable: bool = True):
        super().__init__(
            parent,
            QtCore.Qt.Window | QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowMinimizeButtonHint | QtCore.Qt.WindowMaximizeButtonHint,
        )
        self.panel_name = name
        self.closable = closable
        self.setWindowTitle(name)
        layout = QtWidgets.QVBoxLayout(self)
        m = dpix(5)
        layout.setContentsMargins(m, m, m, m)
        widget.setParent(self)
        layout.addWidget(widget)

    def closeEvent(self, event):
        if not self.closable:
            event.ignore()
            return
        self.closed.emit(self.panel_name)
        event.accept()

    def force_close(self):
        self.closable = True
        try:
            self.closed.disconnect()
        except (RuntimeError, TypeError):
            pass
        self.close()


def create_dock(
    name: str,
    widget: QtWidgets.QWidget,
    window: QtWidgets.QMainWindow,
    area: QtCore.Qt.DockWidgetArea = QtCore.Qt.LeftDockWidgetArea,
    *,
    closable: bool = True,
) -> PanelDockWidget:
    dock = PanelDockWidget(name, window, closable=closable)
    widget.setParent(dock)
    dock.setWidget(widget)
    window.addDockWidget(area, dock)
    return dock


def apply_floating(
    name: str,
    widget: QtWidgets.QWidget,
    state: FloatingState | None = None,
    parent: QtWidgets.QWidget | None = None,
    *,
    closable: bool = True,
) -> FloatingWindow:
    win = FloatingWindow(name, widget, parent, closable=closable)
    if state:
        show_floating(win, state)
    else:
        win.resize(*floating_size())
        win.show()
    return win


def show_floating(window: QtWidgets.QWidget, state: FloatingState) -> None:
    window.setGeometry(constrain_to_screens(QtCore.QRect(state.x, state.y, state.width, state.height)))
    if state.maximized:
        window.showMaximized()
    else:
        window.show()


def capture_floating_state(widget: QtWidgets.QWidget) -> FloatingState:
    maximized = widget.isMaximized()
    geo = widget.normalGeometry() if maximized else widget.geometry()
    return FloatingState(geo.x(), geo.y(), geo.width(), geo.height(), maximized)
