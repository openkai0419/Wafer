from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6 import QtWidgets
from PySide6.QtCore import Signal

from ..registry import PluginBase
from ...qt.common.dpi import dpix
from ...qt.widgets.compact_controls import DropdownButton, line_edit, spinbox


@dataclass
class SegmentInfo:
    index: int
    total: int
    original_path: Path
    stem: str
    ext: str
    metadata: dict[str, str] = field(default_factory=dict)


class RenameConfigWidget(QtWidgets.QWidget):
    """Settings of one rename source. Emit `changed` after a value changes; `bind` does it for you."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(dpix(2))

    def bind(self, signal, target: Any, attr: str, *, convert: Callable[[Any], Any] | None = None, then: Callable[[], None] | None = None):
        def apply(value):
            setattr(target, attr, convert(value) if convert else value)
            if then:
                then()
            self.changed.emit()

        signal.connect(apply)

    def add_text(self, target: Any, attr: str, placeholder: str = "") -> QtWidgets.QLineEdit:
        edit = line_edit(getattr(target, attr), placeholder, self)
        self.bind(edit.textChanged, target, attr)
        self.layout().addWidget(edit)
        return edit

    def add_choice(self, label: str, choices: list[str], target: Any, attr: str, *, then=None) -> DropdownButton:
        button = DropdownButton(label, choices, getattr(target, attr), self)
        self.bind(button.value_changed, target, attr, then=then)
        self.layout().addWidget(button)
        return button

    def add_number(self, prefix: str, target: Any, attr: str, minimum: int, maximum: int, *, then=None) -> QtWidgets.QSpinBox:
        box = spinbox(prefix, getattr(target, attr), minimum, maximum, self)
        self.bind(box.valueChanged, target, attr, then=then)
        self.layout().addWidget(box)
        return box


class BaseRenameSourcePlugin(PluginBase, ABC):
    """One column of the Batch Renamer: turns a file into a piece of its new name."""

    DISPLAY_NAME: str = ""
    FOLLOWS_ROW_ORDER: bool = False

    @abstractmethod
    def evaluate(self, segment: SegmentInfo) -> str: ...

    def settings(self) -> dict[str, Any]:
        return {}

    def load_settings(self, settings: dict[str, Any]) -> None:
        pass

    def create_config_widget(self, parent: QtWidgets.QWidget | None = None, **context) -> RenameConfigWidget | None:
        return None
