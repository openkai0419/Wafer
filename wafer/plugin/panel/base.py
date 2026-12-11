from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar, TYPE_CHECKING

from PySide6 import QtCore, QtWidgets

from ..registry import PluginBase

if TYPE_CHECKING:
    from ..config import PluginConfig


class _HideWatcher(QtCore.QObject):
    def __init__(self, plugin: BasePanelPlugin, widget: QtWidgets.QWidget):
        super().__init__(widget)
        self._plugin = plugin

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Hide and obj is self._plugin.ui_state_widget:
            self._plugin.capture_ui_state()
        return False


class BasePanelPlugin(PluginBase, ABC):
    DISPLAY_NAME: str = ""
    CLOSABLE: bool = True
    SHOWS_NOTICES: bool = True
    SOURCE: str = "Plugin"
    STANDALONE_AVAILABLE: bool = False
    STANDALONE_SIZE: tuple[int, int] | None = None

    plugin_config: ClassVar[PluginConfig | None] = None

    ui_state: dict[str, Any] | None = None
    ui_state_widget: QtWidgets.QWidget | None = None

    @abstractmethod
    def create_widget(self) -> QtWidgets.QWidget: ...

    def startup(self) -> None:
        pass

    def keep_ui_state(self, widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
        """Save widget.save_state() with the window and give it back through widget.restore_state(state).

        Call from create_widget(). The state is also taken when the widget hides, so a closed panel keeps it.
        """
        self.ui_state_widget = widget
        widget.installEventFilter(_HideWatcher(self, widget))
        widget.destroyed.connect(lambda: self._forget_widget(widget))
        if self.ui_state:
            widget.restore_state(dict(self.ui_state))
        return widget

    def capture_ui_state(self) -> None:
        if self.ui_state_widget is not None:
            self.ui_state = self.ui_state_widget.save_state()

    def save_ui_state(self) -> dict[str, Any]:
        self.capture_ui_state()
        return dict(self.ui_state or {})

    def restore_ui_state(self, state: dict[str, Any]) -> None:
        self.ui_state = dict(state or {})
        if self.ui_state_widget is not None:
            self.ui_state_widget.restore_state(dict(self.ui_state))

    def _forget_widget(self, widget):
        if self.ui_state_widget is widget:
            self.ui_state_widget = None
