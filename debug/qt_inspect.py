import enum
import inspect
import itertools
import os
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import shiboken6
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

from wafer.core.common.paths import get_plugin_dir
from wafer.core.logs import AppLogger
from wafer.plugin.kinds import PLUGIN_KIND_COMMAND, PLUGIN_KIND_PANEL
from wafer.plugin.loader import PluginLoader, get_command_registry, plugin_registries
from wafer.plugin.registry import plugin_title
from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.bridge import Command
from wafer.qt.commands.command.core import CommandMeta, CommandRegistry

MAIN_WINDOW_MODULE = "wafer.app.viewer.mainwindow"
REPO_ROOT = Path(__file__).resolve().parent.parent
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
DEFAULT_TREE_DEPTH = 3
DEFAULT_SCREENSHOT_SIDE = 1600
FIELD_TYPES = (QtWidgets.QLineEdit, QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox, QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)
WHEEL_NOTCH = 120
_wheel_times = itertools.count(1)  # each synthetic wheel gets its own time: the mouse bindings drop an event whose time they have seen
PANEL_NAME_PROPERTY = "layout_panel_name"
KEYABLE_CHARS = frozenset(map(chr, range(0x20, 0x7F)))
EXTENSION_PACKAGE_PREFIX = "_plugins_"
TRAY_INSTANCE = "Tray"
_folder_asked: list[str] = []  # the titles of the folder dialogs answer_folder_dialog answered
_pressed_widget: dict[str, QtWidgets.QWidget] = {}
MOUSE_BUTTONS = {
    "left": QtCore.Qt.LeftButton,
    "right": QtCore.Qt.RightButton,
    "middle": QtCore.Qt.MiddleButton,
    "x1": QtCore.Qt.XButton1,
    "x2": QtCore.Qt.XButton2,
}
MODIFIER_NAMES = {
    "ctrl": QtCore.Qt.ControlModifier,
    "control": QtCore.Qt.ControlModifier,
    "shift": QtCore.Qt.ShiftModifier,
    "alt": QtCore.Qt.AltModifier,
    "meta": QtCore.Qt.MetaModifier,
    "win": QtCore.Qt.MetaModifier,
}


class AmbiguousTargetError(LookupError):
    pass


def active_modal() -> QtWidgets.QWidget | None:
    return QtWidgets.QApplication.activePopupWidget() or QtWidgets.QApplication.activeModalWidget()


def screenshot(target: str | None = None, max_side: int | None = DEFAULT_SCREENSHOT_SIDE) -> bytes:
    if max_side is not None and max_side <= 0:
        raise ValueError(f"max_side must be positive, not {max_side}")
    widget = _default_window() if target is None else find_widget(target)
    pixmap = widget.grab()
    if max_side is not None and max(pixmap.width(), pixmap.height()) > max_side:
        pixmap = pixmap.scaled(max_side, max_side, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.WriteOnly)
    if not pixmap.save(buffer, "PNG"):
        raise RuntimeError(f"could not encode a screenshot of {_label(widget)} as PNG")
    buffer.close()
    return bytes(data.data())


def get_state() -> dict:
    window = _main_window()
    if window is None:
        return {}
    return {
        "database": window.database_name or "",
        "paths": list(window.folder_view.get_selected_paths()),
        "query": _plain(window.query_coord.capture()),
        "selected": list(window.grid_items.selected_paths()),
        "count": window.grid_items.count(),
    }


def widget_tree(root: str | None = None, depth: int = DEFAULT_TREE_DEPTH) -> list[dict]:
    roots = _visible_roots() if root is None else [find_widget(root)]
    return [_tree_node(widget, depth) for widget in roots]


def get_property(name: str, prop: str) -> Any:
    widget = find_widget(name)
    dynamic = {bytes(raw).decode() for raw in widget.dynamicPropertyNames()}
    if widget.metaObject().indexOfProperty(prop) >= 0 or prop in dynamic:
        return _plain(widget.property(prop))
    value = getattr(widget, prop)
    return _plain(value() if callable(value) else value)


def source_file(obj) -> str:
    """The file that defines `obj` (a class or a function, through its decorators), from the repository's root with "/";
    "" when it is not in the repository."""
    try:
        path = Path(inspect.getsourcefile(inspect.unwrap(obj)) or "").resolve()
    except TypeError:
        return ""
    return path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else ""


def command_files(groups: Iterable[type], commands: dict[str, Any]) -> dict[str, str]:
    """Command id -> the file of the command group class whose commands() adds it; a command no group adds (a panel's
    toggle the layout makes) has its function's file. Classes, not functions, are followed: @require and the drag and drop
    callbacks wrap or replace the functions."""
    from wafer.qt.commands.command.menu import normalize_command_meta, split_menu_path

    files: dict[str, str] = {}
    for group in groups:
        base = split_menu_path(group.NAME) if group.NAME else []
        for entry in group.commands():
            if isinstance(entry, CommandMeta):
                files.setdefault(normalize_command_meta(base, entry).id, source_file(group))
    return {command_id: files.get(command_id) or source_file(command.meta.func) for command_id, command in commands.items()}


def list_commands(filter: str = "") -> list[dict]:
    needle = filter.lower()
    entries = []
    registered = CommandRegistry.instance().get_all_commands()
    files = command_files(get_command_registry().list_all(), registered)
    for command_id, command in sorted(registered.items()):
        meta = command.meta
        if needle and needle not in command_id.lower() and needle not in meta.display.lower():
            continue
        entries.append(
            {
                "id": command_id,
                "display": meta.display,
                "visibility": meta.visibility.value,
                "params": [{"name": p.name, "required": p.required, "description": p.description, "shown": p.description or p.name, "default": _shown_default(p)} for p in meta.params or []],
                "widgets": list(meta.target_widgets),
                "requires": _required_instances(meta),
                "file": files[command_id],
            }
        )
    return entries


def _required_instances(meta) -> list[str]:
    """The instances the command's functions take through @require, its drag and drop callbacks' included."""
    functions = [meta.func, *(meta.drag_callbacks or {}).values(), *(meta.drop_callbacks or {}).values()]
    return list(dict.fromkeys(name for function in functions for name in getattr(function, "required_instances", ())))


def _shown_default(param) -> Any:
    """The initial value the options dialog shows: the label of a choice, else the value."""
    items = param.choice_items()
    if items:
        return next((label for value, label in items if value == param.default), _plain(param.default))
    return _plain(param.default)


def show_not_installed(extensions: list[str]) -> list[str]:
    """Shows the Plugin Manager's cards of `extensions` as the Plugin Manager builds the card of an extension that is not
    installed: the Install button (CardStatus.NOT_INSTALLED) and no plugin rows, which it finds only once installed. Only
    the display changes, nothing on disk: rescan_extensions shows the real state again (the cards outlive a shut window).
    Returns the cards changed."""
    from wafer.builtins.plugin_manager.extensions_tab import CardStatus, _ExtensionCard

    cards = [w for w in QtWidgets.QApplication.allWidgets() if isinstance(w, _ExtensionCard) and w.folder_name in extensions]
    for card in cards:
        card.set_plugins([], None)
        card.set_status(CardStatus.NOT_INSTALLED)
    return sorted(card.folder_name for card in cards)


def answer_folder_dialog(path: str) -> None:
    """The next QFileDialog.getExistingDirectory returns `path` at once instead of opening the system's folder dialog, which
    no shot can take and the agent cannot answer; folder_dialog_asked tells what title the app gave it."""
    original = vars(QtWidgets.QFileDialog)["getExistingDirectory"]

    def answer(parent=None, caption="", *args, **kwargs):
        setattr(QtWidgets.QFileDialog, "getExistingDirectory", original)
        _folder_asked.append(caption)
        return path

    setattr(QtWidgets.QFileDialog, "getExistingDirectory", staticmethod(answer))


def folder_dialog_asked() -> list[str]:
    """The titles the folder dialogs answered by answer_folder_dialog were given since the last call, oldest first."""
    asked = list(_folder_asked)
    _folder_asked.clear()
    return asked


def rescan_extensions() -> int:
    """Has every Plugin Manager build its cards again from the extensions on disk, as it does when it opens the first time.
    Returns how many Plugin Managers began."""
    from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

    tabs = [w for w in QtWidgets.QApplication.allWidgets() if isinstance(w, ExtensionsTab)]
    for tab in tabs:
        tab._scan_extensions()
    return len(tabs)


def list_menus(shown: list[str] | tuple[str, ...] = ()) -> list[dict]:
    """Every row of the menus as the app builds them, in order: {menu, kind, ...} with `menu` the "/"-path of the menu it is in.
    kind is "command" (id, checked: None when it has no check mark, radio: one of a group), "action" (a plain action: text,
    checked, radio), "label", "separator" or "submenu" (name; its rows follow under menu + "/" + name). The hidden commands
    `shown` are in the menus where they are placed, as a released app shows those a debug profile hides. In the Tray, the
    menus its icon's menu hides are left out."""
    from wafer.qt.commands.command.maker import MenuMaker
    from wafer.qt.commands.command.menu import MenuHub, section_parts
    from wafer.qt.commands.command.menu_builder import MenuTree

    hidden = next((icon.HIDDEN_MENUS for icon in InstanceRegistry.instance().get_all(TRAY_INSTANCE) if isinstance(icon, QtWidgets.QSystemTrayIcon)), ())
    with MenuHub.instance().showing(shown):
        entries = MenuTree.layout(MenuMaker().all_roots().hide(hidden).items)
    registry = CommandRegistry.instance()
    rows: list[dict] = []

    def checks(source) -> dict:
        if not source.checkable:
            return {"checked": None, "radio": False}
        return {"checked": bool(source.checked()) if source.checked is not None else False, "radio": bool(getattr(source, "action_group", ""))}

    def visit(path: tuple[str, ...]) -> None:
        menu = "/".join(path)
        for entry in entries[path]:
            if isinstance(entry, tuple):
                rows.append({"menu": menu, "kind": "submenu", "name": entry[-1]})
                visit(entry)
            elif entry.kind == "sep":
                rows.append({"menu": menu, "kind": "separator"})
            elif entry.kind == "section":
                text = section_parts(entry.token)[-1] if entry.action is None else entry.action.display
                rows.append({"menu": menu, "kind": "label", "text": text})
            elif entry.kind == "action":
                rows.append({"menu": menu, "kind": "action", "text": entry.action.display or entry.action.path, **checks(entry.action)})
            elif entry.kind == "cmd" and (command := registry.get_command(entry.command_id)) is not None:
                rows.append({"menu": menu, "kind": "command", "id": entry.command_id, **checks(command.meta)})

    visit(())
    return rows


def list_panels() -> list[dict]:
    """The Viewer's panels in the Panel menu's order, each with the PanelPlugin that adds it and its file."""
    window = _main_window()
    if window is None:
        raise LookupError("no Viewer window is open, so there are no panels to list")
    plugins = {cls.display_name(): cls for cls in plugin_registries()[PLUGIN_KIND_PANEL].list_all()}
    return [panel_entry(name, plugins.get(name)) for name in window.layout_manager.panel_names()]


def panel_entry(name: str, plugin: type | None) -> dict:
    """A panel of the Panel menu: the PanelPlugin that adds it and that plugin's file ("" for both for the window's own)."""
    return {"id": name, "title": name, "plugin": plugin_title(plugin) if plugin else "", "file": source_file(plugin) if plugin else ""}


def list_plugins() -> list[dict]:
    """Every plugin the app has, loaded or not: the registered ones, then those its extensions hold but leave disabled."""
    registries = {**plugin_registries(), PLUGIN_KIND_COMMAND: get_command_registry()}
    registered = [(kind, cls) for kind, registry in registries.items() for cls in registry.list_all()]
    loaded = {cls for _, cls in registered}
    entries: dict[tuple, dict] = {}
    for kind, cls in registered + _extension_plugins():
        entry = {"kind": kind, "name": plugin_title(cls), "extension": _extension_of(cls), "enabled": cls in loaded}
        entries.setdefault((kind, entry["name"], entry["extension"]), entry)
    return list(entries.values())


def _extension_plugins() -> list[tuple[str, type]]:
    root = get_plugin_dir()
    if not os.path.isdir(root):
        return []
    found: list[tuple[str, type]] = []
    for name in sorted(os.listdir(root)):
        folder = os.path.join(root, name)
        if os.path.isdir(folder) and not name.startswith(".") and name != "__pycache__":
            found.extend(PluginLoader.discover_extension(folder))
    return found


def _extension_of(cls: type) -> str:
    package = cls.__module__.split(".", 1)[0]
    return package.removeprefix(EXTENSION_PACKAGE_PREFIX) if package.startswith(EXTENSION_PACKAGE_PREFIX) else ""


def run_command(id: str, args: dict | None = None) -> dict:
    if not CommandRegistry.instance().has_command(id):
        raise LookupError(f"command {id!r} is not registered")
    kwargs = dict(args or {})
    QtCore.QTimer.singleShot(0, lambda: _invoke_command(id, kwargs))
    return {"started": True}


def modal_state() -> dict | None:
    modal = active_modal()
    if modal is None:
        return None
    widgets = _visible_widgets(modal)
    if isinstance(modal, QtWidgets.QMenu):
        title = _plain_text(modal.title())
        buttons = [_action_state(action) for action in modal.actions() if not action.isSeparator() and action.isVisible()]
    else:
        title = modal.windowTitle()
        buttons = [_button_state(w) for w in widgets if isinstance(w, QtWidgets.QAbstractButton)]
    return {
        "id": shiboken6.getCppPointer(modal)[0],
        "title": title,
        "class": type(modal).__name__,
        "object_name": modal.objectName(),
        "labels": [w.text() for w in widgets if isinstance(w, QtWidgets.QLabel) and w.text()],
        "fields": [_field_state(w) for w in widgets if _is_field(w)],
        "buttons": buttons,
    }


def modal_input(field: str, value: str) -> dict:
    _require_modal()
    widget = _input_widget(find_widget(field, _blocking_roots(), FIELD_TYPES))
    if isinstance(widget, QtWidgets.QAbstractButton) and widget.isCheckable():
        _require_enabled(widget.isEnabled(), field)
        if widget.isChecked() != (value.strip().lower() in TRUE_VALUES):
            _later(widget, widget.click, f"modal_input {field!r}")
            return {**_describe(widget), "deferred": True}
        return _describe(widget)
    _enter_value(widget, value)
    return _describe(widget)


def modal_click(text: str) -> dict:
    modal = _require_modal()
    wanted = _plain_text(text)
    if isinstance(modal, QtWidgets.QMenu):
        action = next((a for a in modal.actions() if a.isVisible() and _plain_text(a.text()) == wanted), None)
        if action is None:
            raise LookupError(f"the open menu has no item {text!r}")
        _require_enabled(action.isEnabled(), text)
        _later(modal, lambda: _trigger_menu_action(modal, action), f"modal_click {text!r}")
        return {"class": "QAction", "object_name": action.objectName(), "text": action.text(), "deferred": True}
    button = next((w for w in _visible_widgets(modal) if isinstance(w, QtWidgets.QAbstractButton) and _plain_text(w.text()) == wanted), None)
    if button is None:
        raise LookupError(f"the modal {modal.windowTitle()!r} has no button {text!r}")
    _require_enabled(button.isEnabled(), text)
    _later(button, button.click, f"modal_click {text!r}")
    return {**_describe(button), "deferred": True}


def tray_menu(x: int, y: int) -> dict:
    """Opens the menu of this process's tray icon at (x, y) on the screen, as a right click on the icon does."""
    icons = [icon for icon in InstanceRegistry.instance().get_all(TRAY_INSTANCE) if isinstance(icon, QtWidgets.QSystemTrayIcon)]
    menu = icons[0].contextMenu() if icons else None
    if menu is None:
        raise LookupError("this process has no tray icon with a menu")
    _later(menu, lambda: menu.popup(QtCore.QPoint(x, y)), "tray_menu")
    return {"items": [_action_state(action) for action in menu.actions() if not action.isSeparator() and action.isVisible()], "deferred": True}


def click(target: str) -> dict:
    widget = _reachable_widget(target, (QtWidgets.QAbstractButton,))
    _require_enabled(widget.isEnabled(), target)
    if isinstance(widget, QtWidgets.QAbstractButton):
        _later(widget, widget.click, f"click {target!r}")
    else:
        _later(widget, lambda: QTest.mouseClick(widget, QtCore.Qt.LeftButton), f"click {target!r}")
    return {**_describe(widget), "deferred": True}


def type_text(target: str, text: str) -> dict:
    runs = _typing_runs(text)
    widget = _text_receiver(_input_widget(_reachable_widget(target, FIELD_TYPES)))
    widget.setFocus()
    _type_runs(widget, runs)
    return _describe(widget)


def key(target: str | None, sequence: str) -> dict:
    keys = QtGui.QKeySequence(sequence)
    if keys.isEmpty():
        raise ValueError(f"{sequence!r} is not a key sequence")
    widget = _key_receiver() if target is None else _reachable_widget(target, FIELD_TYPES)
    _later(widget, lambda: QTest.keySequence(widget, keys), f"key {sequence!r}")
    return {**_describe(widget), "deferred": True}


def mouse(target: str, kind: str = "click", button: str = "left", x: int | None = None, y: int | None = None, modifiers: str = "") -> dict:
    send = MOUSE_KINDS.get(kind)
    if send is None:
        raise ValueError(f"kind must be one of {sorted(MOUSE_KINDS)}, not {kind!r}")
    qt_button = MOUSE_BUTTONS.get(button)
    if qt_button is None:
        raise ValueError(f"button must be one of {sorted(MOUSE_BUTTONS)}, not {button!r}")
    qt_modifiers = _modifiers(modifiers)
    widget, point, receiver, local = _pointer_target(target, x, y)
    receiver, local = _follow_press(kind, widget, point, receiver, local)
    _later(receiver, lambda: _as_if_mouse_at(receiver.mapToGlobal(local), receiver, lambda: send(receiver, qt_button, qt_modifiers, local)), f"mouse {kind} {target!r}")
    in_window = widget.mapTo(widget.window(), point)
    return {**_describe(widget), "position": [point.x(), point.y()], "window_position": [in_window.x(), in_window.y()], "deferred": True}


def _as_if_mouse_at(spot: QtCore.QPoint, under: QtWidgets.QWidget, action: Callable[[], Any]) -> None:
    """As if the real mouse stood at `spot` over `under` while `action` runs: replaces QCursor.pos (it answers `spot`) and
    BindingManager.find_binding_widget_at (at `spot` it finds `under`, the widget the input went to), while the synthetic input
    is handled (and the menus it opens stay open), as they would be under a real mouse: a menu opened at the
    cursor opens where the input went, and a window that covers `under` on the screen (the bindings ask the screen through
    QApplication.widgetAt) does not take the input. The real cursor never moves."""
    real_pos, real_find = vars(QtGui.QCursor)["pos"], BindingManager.find_binding_widget_at
    QtGui.QCursor.pos = staticmethod(lambda *screen: real_pos(*screen) if screen else QtCore.QPoint(spot))
    BindingManager.find_binding_widget_at = lambda manager, at: manager.find_registered_ancestor(under) if at == spot else real_find(manager, at)
    try:
        action()
    finally:
        QtGui.QCursor.pos, BindingManager.find_binding_widget_at = real_pos, real_find


def wheel(target: str, dy: int = 0, dx: int = 0, x: int | None = None, y: int | None = None, modifiers: str = "") -> dict:
    if not dy and not dx:
        raise ValueError("wheel needs dy or dx (notches; negative dy scrolls down)")
    qt_modifiers = _modifiers(modifiers)
    widget, point, receiver, local = _pointer_target(target, x, y)
    delta = QtCore.QPoint(dx * WHEEL_NOTCH, dy * WHEEL_NOTCH)
    _later(receiver, lambda: _send_wheel(receiver, local, delta, qt_modifiers), f"wheel {target!r}")
    return {**_describe(widget), "position": [point.x(), point.y()], "deferred": True}


def find_widget(target: str, roots: list[QtWidgets.QWidget] | None = None, prefer: tuple[type, ...] = ()) -> QtWidgets.QWidget:
    roots = _search_roots() if roots is None else roots
    for root in roots:
        for widget in _visible_widgets(root):
            if widget.objectName() == target:
                return widget
    for matches_target in _loose_matchers(target):
        for root in roots:
            matches = [w for w in _visible_widgets(root) if matches_target(w)]
            if matches:
                return _single_match(target, matches, prefer)
    raise LookupError(f"no visible widget has the objectName, panel name, class name or text {target!r}")


def _loose_matchers(target: str) -> list[Callable[[QtWidgets.QWidget], bool]]:
    wanted = _plain_text(target)
    return [
        lambda w: w.property(PANEL_NAME_PROPERTY) == target,
        lambda w: type(w).__name__ == target,
        lambda w: wanted in _texts(w),
    ]


def _single_match(target: str, matches: list[QtWidgets.QWidget], prefer: tuple[type, ...]) -> QtWidgets.QWidget:
    if len(matches) > 1 and prefer:
        matches = [w for w in matches if isinstance(w, prefer)] or matches
    if len(matches) > 1:
        names = ", ".join(f"{type(w).__name__} {w.objectName()!r}" for w in matches)
        raise AmbiguousTargetError(f"{target!r} matches more than one widget ({names}); use an objectName, or x and y on a panel or window")
    return matches[0]


def _reachable_widget(target: str, prefer: tuple[type, ...]) -> QtWidgets.QWidget:
    roots = _blocking_roots()
    if not roots:
        return find_widget(target, prefer=prefer)
    try:
        return find_widget(target, roots, prefer)
    except AmbiguousTargetError:
        raise
    except LookupError as missing:
        if not _exists(target):
            raise
        raise LookupError(f"{target!r} is blocked by {_blocker_name(roots)}") from missing


def _blocking_roots() -> list[QtWidgets.QWidget]:
    app = QtWidgets.QApplication
    return [w for w in (app.activePopupWidget(), app.activeModalWidget()) if w is not None]


def _blocker_name(roots: list[QtWidgets.QWidget]) -> str:
    modal = QtWidgets.QApplication.activeModalWidget()
    if modal is not None:
        return f"modal {modal.windowTitle() or type(modal).__name__!r}"
    return f"popup {type(roots[0]).__name__}"


def _exists(target: str) -> bool:
    matchers = [lambda w: w.objectName() == target, *_loose_matchers(target)]
    return any(match(w) for root in _search_roots() for w in _visible_widgets(root) for match in matchers)


def _inside(widget: QtWidgets.QWidget, roots: list[QtWidgets.QWidget]) -> bool:
    current = widget
    while current is not None:
        if current in roots:
            return True
        current = current.parentWidget()
    return False


def _search_roots() -> list[QtWidgets.QWidget]:
    app = QtWidgets.QApplication
    roots: list[QtWidgets.QWidget] = []
    for widget in [app.activePopupWidget(), app.activeModalWidget(), app.activeWindow(), *app.topLevelWidgets()]:
        if widget is not None and widget.isVisible() and widget not in roots:
            roots.append(widget)
    return roots


def _visible_roots() -> list[QtWidgets.QWidget]:
    return [w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible()]


def _visible_widgets(root: QtWidgets.QWidget) -> list[QtWidgets.QWidget]:
    return [root, *(w for w in root.findChildren(QtWidgets.QWidget) if w.isVisible())]


def _default_window() -> QtWidgets.QWidget:
    window = active_modal() or QtWidgets.QApplication.activeWindow()
    if window is not None:
        return window
    roots = _visible_roots()
    if not roots:
        raise LookupError("no window is visible")
    return roots[0]


def _main_window() -> QtWidgets.QMainWindow | None:
    module = sys.modules.get(MAIN_WINDOW_MODULE)
    if module is None:
        return None
    windows = [w for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, module.MainWindow)]
    active = QtWidgets.QApplication.activeWindow()
    if active in windows:
        return active
    visible = [w for w in windows if w.isVisible()]
    return (visible or windows or [None])[0]


def _require_modal() -> QtWidgets.QWidget:
    modal = active_modal()
    if modal is None:
        raise LookupError("no modal dialog or popup is open")
    return modal


def _require_enabled(enabled: bool, target: str) -> None:
    if not enabled:
        raise ValueError(f"{target!r} is disabled")


def _later(widget: QtWidgets.QWidget, action: Callable[[], Any], what: str) -> None:
    def run():
        if not shiboken6.isValid(widget):
            AppLogger.warning(f"[debug] {what}: the widget was deleted before the input was sent")
            return
        try:
            action()
        except Exception as e:
            AppLogger.warning(f"[debug] {what} failed", exc=e)

    QtCore.QTimer.singleShot(0, run)


def _modifiers(text: str) -> QtCore.Qt.KeyboardModifier:
    combined = QtCore.Qt.NoModifier
    for name in filter(None, (part.strip().lower() for part in text.split("+"))):
        modifier = MODIFIER_NAMES.get(name)
        if modifier is None:
            raise ValueError(f"unknown modifier {name!r}; use {'/'.join(sorted(MODIFIER_NAMES))} joined by '+'")
        combined |= modifier
    return combined


def _pointer_target(target: str, x: int | None, y: int | None) -> tuple[QtWidgets.QWidget, QtCore.QPoint, QtWidgets.QWidget, QtCore.QPoint]:
    widget = _reachable_widget(target, ())
    point = _point_in(widget, x, y)
    _require_enabled(widget.isEnabled(), target)
    receiver, local = _pointer_receiver(widget, point)
    return widget, point, receiver, local


def _point_in(widget: QtWidgets.QWidget, x: int | None, y: int | None) -> QtCore.QPoint:
    if (x is None) != (y is None):
        raise ValueError("give both x and y, or neither for the center")
    if x is None:
        return widget.rect().center()
    point = QtCore.QPoint(x, y)
    if not widget.rect().contains(point):
        raise ValueError(f"({x}, {y}) is outside {_label(widget)} (size {widget.width()}x{widget.height()})")
    return point


def _pointer_receiver(widget: QtWidgets.QWidget, point: QtCore.QPoint) -> tuple[QtWidgets.QWidget, QtCore.QPoint]:
    child = widget.childAt(point)
    if child is None:
        return widget, point
    return child, child.mapFrom(widget, point)


def _follow_press(kind: str, widget: QtWidgets.QWidget, point: QtCore.QPoint, receiver: QtWidgets.QWidget, local: QtCore.QPoint) -> tuple[QtWidgets.QWidget, QtCore.QPoint]:
    pressed = _pressed_widget.get("widget")
    if pressed is not None and not shiboken6.isValid(pressed):
        pressed = None
    if kind in ("move", "release") and pressed is not None:
        receiver, local = pressed, pressed.mapFromGlobal(widget.mapToGlobal(point))
    if kind == "press":
        _pressed_widget["widget"] = receiver
    elif kind != "move":
        _pressed_widget.pop("widget", None)
    return receiver, local


def _mouse_click(widget: QtWidgets.QWidget, button: QtCore.Qt.MouseButton, modifiers: QtCore.Qt.KeyboardModifier, point: QtCore.QPoint) -> None:
    QTest.mousePress(widget, button, modifiers, point)
    _mouse_release(widget, button, modifiers, point)


def _mouse_double(widget: QtWidgets.QWidget, button: QtCore.Qt.MouseButton, modifiers: QtCore.Qt.KeyboardModifier, point: QtCore.QPoint) -> None:
    QTest.mousePress(widget, button, modifiers, point)
    QTest.mouseRelease(widget, button, modifiers, point)
    QTest.mouseDClick(widget, button, modifiers, point)
    QTest.mouseRelease(widget, button, modifiers, point)


def _mouse_release(widget: QtWidgets.QWidget, button: QtCore.Qt.MouseButton, modifiers: QtCore.Qt.KeyboardModifier, point: QtCore.QPoint) -> None:
    QTest.mouseRelease(widget, button, modifiers, point)
    if button == QtCore.Qt.RightButton and shiboken6.isValid(widget):
        event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, point, widget.mapToGlobal(point), modifiers)
        QtWidgets.QApplication.sendEvent(widget, event)


def _mouse_move(widget: QtWidgets.QWidget, button: QtCore.Qt.MouseButton, modifiers: QtCore.Qt.KeyboardModifier, point: QtCore.QPoint) -> None:
    QTest.mouseMove(widget, point)


MOUSE_KINDS = {"click": _mouse_click, "double": _mouse_double, "press": QTest.mousePress, "release": _mouse_release, "move": _mouse_move}


def _send_wheel(receiver: QtWidgets.QWidget, local: QtCore.QPoint, delta: QtCore.QPoint, modifiers: QtCore.Qt.KeyboardModifier) -> None:
    widget, point = receiver, local
    timestamp = next(_wheel_times)
    while True:
        event = QtGui.QWheelEvent(QtCore.QPointF(point), QtCore.QPointF(widget.mapToGlobal(point)), QtCore.QPoint(), delta, QtCore.Qt.NoButton, modifiers, QtCore.Qt.NoScrollPhase, False)
        event.setTimestamp(timestamp)
        QtWidgets.QApplication.sendEvent(widget, event)
        parent = widget.parentWidget()
        if event.isAccepted() or parent is None or widget.isWindow() or widget.testAttribute(QtCore.Qt.WA_NoMousePropagation):
            return
        point = widget.mapToParent(point)
        widget = parent


def _invoke_command(command_id: str, kwargs: dict) -> None:
    try:
        Command.invoke(command_id, parent=QtWidgets.QApplication.activeWindow(), **kwargs)
    except Exception as e:
        AppLogger.warning(f"[debug] run_command {command_id!r} failed", exc=e)


def _trigger_menu_action(menu: QtWidgets.QMenu, action: QtGui.QAction) -> None:
    menu.setActiveAction(action)
    QTest.keyClick(menu, QtCore.Qt.Key_Return)


def _input_widget(widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
    if not isinstance(widget, QtWidgets.QLabel):
        return widget
    if widget.buddy() is not None:
        return widget.buddy()
    parent = widget.parentWidget()
    layout = parent.layout() if parent is not None else None
    if isinstance(layout, QtWidgets.QFormLayout):
        for row in range(layout.rowCount()):
            label = layout.itemAt(row, QtWidgets.QFormLayout.LabelRole)
            field = layout.itemAt(row, QtWidgets.QFormLayout.FieldRole)
            if label is not None and label.widget() is widget and field is not None and field.widget() is not None:
                return field.widget()
    raise LookupError(f"the label {widget.text()!r} has no input field")


def _text_receiver(widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
    if isinstance(widget, QtWidgets.QComboBox) and widget.isEditable():
        return widget.lineEdit()
    return widget


def _key_receiver() -> QtWidgets.QWidget:
    focus = QtWidgets.QApplication.focusWidget()
    top = active_modal()
    if top is not None:
        return focus if focus is not None and _inside(focus, [top]) else top
    widget = focus or QtWidgets.QApplication.activeWindow()
    if widget is None:
        raise LookupError("no widget has the keyboard focus")
    return widget


def _enter_value(widget: QtWidgets.QWidget, value: str) -> None:
    if isinstance(widget, QtWidgets.QComboBox) and not widget.isEditable():
        index = widget.findText(value)
        if index < 0:
            items = [widget.itemText(i) for i in range(widget.count())]
            raise ValueError(f"{value!r} is not one of {items}")
        widget.setCurrentIndex(index)
        return
    runs = _typing_runs(value)
    receiver = _text_receiver(widget)
    if not isinstance(receiver, (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox, QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)):
        raise TypeError(f"cannot enter a value into {type(widget).__name__}")
    receiver.setFocus()
    QTest.keyClick(receiver, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    if value:
        _type_runs(receiver, runs)
    else:
        QTest.keyClick(receiver, QtCore.Qt.Key_Delete)


def _typing_runs(text: str) -> list[tuple[bool, str]]:
    controls = sorted({ch for ch in text if ch < " " or ch == "\x7f"})
    if controls:
        raise ValueError(f"cannot type the control characters {controls}; send keys such as Enter or Tab with key")
    return [(keyable, "".join(run)) for keyable, run in itertools.groupby(text, KEYABLE_CHARS.__contains__)]


def _type_runs(widget: QtWidgets.QWidget, runs: list[tuple[bool, str]]) -> None:
    for keyable, run in runs:
        if keyable:
            QTest.keyClicks(widget, run)
        else:
            _commit_text(widget, run)


def _commit_text(widget: QtWidgets.QWidget, text: str) -> None:
    event = QtGui.QInputMethodEvent()
    event.setCommitString(text)
    QtWidgets.QApplication.sendEvent(widget, event)


def _is_field(widget: QtWidgets.QWidget) -> bool:
    if isinstance(widget, QtWidgets.QLineEdit):
        return not isinstance(widget.parentWidget(), (QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox))
    return isinstance(widget, FIELD_TYPES)


def _field_state(widget: QtWidgets.QWidget) -> dict:
    if isinstance(widget, QtWidgets.QComboBox):
        text = widget.currentText()
    elif isinstance(widget, (QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)):
        text = widget.toPlainText()
    else:
        text = widget.text()
    placeholder = widget.placeholderText() if hasattr(widget, "placeholderText") else ""
    return {"object_name": widget.objectName(), "class": type(widget).__name__, "text": text, "placeholder": placeholder}


def _button_state(button: QtWidgets.QAbstractButton) -> dict:
    return {"text": _plain_text(button.text()), "enabled": button.isEnabled(), "checked": button.isChecked() if button.isCheckable() else None}


def _action_state(action: QtGui.QAction) -> dict:
    return {"text": _plain_text(action.text()), "enabled": action.isEnabled(), "checked": action.isChecked() if action.isCheckable() else None}


def _tree_node(widget: QtWidgets.QWidget, depth: int) -> dict:
    children = widget.findChildren(QtWidgets.QWidget, options=QtCore.Qt.FindDirectChildrenOnly) if depth > 0 else []
    geometry = widget.geometry()
    return {
        "class": type(widget).__name__,
        "object_name": widget.objectName(),
        "text": next(iter(_texts(widget)), ""),
        "visible": widget.isVisible(),
        "geometry": [geometry.x(), geometry.y(), geometry.width(), geometry.height()],
        "children": [_tree_node(child, depth - 1) for child in children] + (_menu_items(widget) + _list_items(widget) + _tree_items(widget) + _tabs(widget) if depth > 0 else []),
    }


def _item_node(kind: str, text: str, box: QtCore.QRect) -> dict:
    return {"class": kind, "object_name": "", "text": text, "visible": True, "geometry": [box.x(), box.y(), box.width(), box.height()], "children": []}


def _tree_items(widget: QtWidgets.QWidget) -> list[dict]:
    """The rows of a tree in sight, from the top down, with the box of their first column in the tree: a click there picks
    the row, or its check box when the first column holds one. Its text is the texts of its columns, a tab between them."""
    if not isinstance(widget, QtWidgets.QTreeView) or widget.model() is None:
        return []
    viewport = widget.viewport()
    sight = viewport.rect()
    model = widget.model()
    items = []
    index = widget.indexAt(QtCore.QPoint(1, 1))
    while index.isValid():
        box = widget.visualRect(index)
        if box.top() > sight.bottom():
            break
        if not box.isEmpty():
            box.translate(viewport.pos())
            row = index.siblingAtColumn(0)
            texts = (model.data(row.siblingAtColumn(c)) for c in range(model.columnCount(row.parent())))
            items.append(_item_node("QTreeItem", "\t".join("" if text is None else str(text) for text in texts), box))
        index = widget.indexBelow(index)
    return items


def _tabs(widget: QtWidgets.QWidget) -> list[dict]:
    """The tabs of a tab bar, with their boxes in the bar."""
    if not isinstance(widget, QtWidgets.QTabBar):
        return []
    return [_item_node("QTabBarTab", _plain_text(widget.tabText(k)), widget.tabRect(k)) for k in range(widget.count()) if widget.isTabVisible(k)]


def _list_items(widget: QtWidgets.QWidget) -> list[dict]:
    """The rows of a list in sight, which are items rather than widgets, with their boxes in the list: a picture of the
    list can then rewrite the paths they show."""
    if not isinstance(widget, QtWidgets.QListWidget):
        return []
    viewport = widget.viewport()
    sight = viewport.rect()
    items = []
    for row in range(widget.count()):
        item = widget.item(row)
        box = widget.visualItemRect(item)
        if item.isHidden() or not box.intersects(sight):
            continue
        box.translate(viewport.pos())
        items.append(_item_node("QListWidgetItem", item.text(), box))
    return items


def _menu_items(widget: QtWidgets.QWidget) -> list[dict]:
    """The items of a menu, which are actions rather than widgets, with their boxes in the menu."""
    if not isinstance(widget, QtWidgets.QMenu):
        return []
    items = []
    for action in widget.actions():
        if action.isSeparator() or not action.isVisible():
            continue
        box = widget.actionGeometry(action)
        items.append(
            {"class": "QAction", "object_name": action.objectName(), "text": _plain_text(action.text()), "visible": True, "geometry": [box.x(), box.y(), box.width(), box.height()], "children": []}
        )
    return items


def _texts(widget: QtWidgets.QWidget) -> list[str]:
    texts = []
    if isinstance(widget, (QtWidgets.QAbstractButton, QtWidgets.QLabel)):
        texts.append(widget.text())
    if isinstance(widget, (QtWidgets.QLineEdit, QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit)):
        texts.append(widget.placeholderText())
    if isinstance(widget, QtWidgets.QGroupBox):
        texts.append(widget.title())
    if widget.isWindow():
        texts.append(widget.windowTitle())
    return [plain for plain in (_plain_text(text) for text in texts) if plain]


def _plain_text(text: str) -> str:
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&").strip()


def _describe(widget: QtWidgets.QWidget) -> dict:
    return {"class": type(widget).__name__, "object_name": widget.objectName(), "text": next(iter(_texts(widget)), "")}


def _label(widget: QtWidgets.QWidget) -> str:
    return widget.objectName() or type(widget).__name__


def _plain(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str, bytes)):
        return value
    if isinstance(value, enum.Enum):
        return value.name
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(v) for v in value]
    if isinstance(value, (QtCore.QPoint, QtCore.QPointF)):
        return [value.x(), value.y()]
    if isinstance(value, (QtCore.QSize, QtCore.QSizeF)):
        return [value.width(), value.height()]
    if isinstance(value, (QtCore.QRect, QtCore.QRectF)):
        return [value.x(), value.y(), value.width(), value.height()]
    if isinstance(value, QtGui.QColor):
        return value.name(QtGui.QColor.HexArgb)
    if isinstance(value, QtCore.QByteArray):
        return bytes(value.data())
    return repr(value)
