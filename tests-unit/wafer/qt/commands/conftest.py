import json
from types import SimpleNamespace

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.qt.commands.binding.key import store as key_store_module
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.binding.mouse import store as mouse_store_module
from wafer.qt.commands.binding.mouse.store import MouseBindingStore
from wafer.qt.commands.bridge import Settings
from wafer.qt.commands.command.core import CommandRegistry
from wafer.qt.commands.command.state import CommandOptionStore


class ScopedWidget(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self, scope: str, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.init_command_binding(scope)


@pytest.fixture
def fresh_bindings(monkeypatch):
    monkeypatch.setattr(BindingManager, "_instance", None)
    monkeypatch.setattr(CommandOptionStore, "_instance", None)
    monkeypatch.setattr(CommandOptionStore, "_default_path", None)
    key_store = KeyBindingStore.instance()
    mouse_store = MouseBindingStore.instance()
    key_data = key_store.get_all()
    mouse_data = mouse_store.get_all()
    yield
    key_store.set_all(key_data)
    mouse_store.set_all(mouse_data)


@pytest.fixture
def binding_files(tmp_path, fresh_bindings):
    paths = {
        "mouse_bindings": tmp_path / "binding" / "mouse_bindings.json",
        "key_bindings": tmp_path / "binding" / "key_bindings.json",
        "command_options": tmp_path / "binding" / "command_options.json",
    }
    Settings.configure(**paths)
    Settings.activate()
    return SimpleNamespace(**paths)


@pytest.fixture
def preset_bindings(binding_files, tmp_path, monkeypatch):
    def use(*, key=(), mouse=()):
        for name, items, module, getter in (
            ("key", key, key_store_module, "get_key_preset_path"),
            ("mouse", mouse, mouse_store_module, "get_mouse_preset_path"),
        ):
            path = tmp_path / "preset" / f"{name}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"items": list(items)}), encoding="utf-8")
            monkeypatch.setattr(module, getter, lambda path=str(path): path)
        Settings.activate()

    return use


@pytest.fixture
def register_commands(monkeypatch):
    registry = CommandRegistry.instance()
    monkeypatch.setattr(registry, "_commands", registry.get_all_commands())

    def register(*metas):
        for meta in metas:
            registry.register(meta)

    return register


@pytest.fixture
def scoped_host(qtbot):
    host = QtWidgets.QWidget()
    qtbot.addWidget(host)

    def add(scope: str) -> ScopedWidget:
        return ScopedWidget(scope, host)

    return SimpleNamespace(widget=host, add=add)


def _run_when(find, open_it, use, close):
    seen = {}

    def step():
        if "done" in seen:
            return
        target = find()
        if target is None:
            QtCore.QTimer.singleShot(0, step)
            return
        seen["done"] = True
        try:
            seen["result"] = use(target)
        finally:
            if target.isVisible():
                close(target)

    QtCore.QTimer.singleShot(0, step)
    open_it()
    seen["done"] = True
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert "result" in seen, "open_it() showed no modal dialog or popup"
    return seen["result"]


def menu_label(action: QtGui.QAction) -> str:
    widget = action.defaultWidget() if isinstance(action, QtWidgets.QWidgetAction) else None
    if widget is not None:
        labels = [label.text() for label in widget.findChildren(QtWidgets.QLabel) if label.objectName() != "checkMark" and label.text()]
        if labels:
            return labels[0]
    return action.text()


def popup_entries(popup: QtWidgets.QMenu) -> list[str]:
    return ["---" if action.isSeparator() else menu_label(action) for action in popup.actions()]


def trigger_entry(popup: QtWidgets.QMenu, label: str) -> None:
    action = next(a for a in popup.actions() if not a.isSeparator() and menu_label(a) == label)
    popup.close()
    action.trigger()


@pytest.fixture
def ui():
    return SimpleNamespace(
        run_modal=lambda open_it, use: _run_when(QtWidgets.QApplication.activeModalWidget, open_it, use, lambda d: d.reject()),
        run_popup=lambda show, use: _run_when(QtWidgets.QApplication.activePopupWidget, show, use, lambda p: p.close()),
        popup_entries=popup_entries,
        trigger_entry=trigger_entry,
        menu_label=menu_label,
    )
