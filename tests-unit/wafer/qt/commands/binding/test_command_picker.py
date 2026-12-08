import pytest
from PySide6 import QtCore, QtWidgets

from wafer.qt.commands.command.core import (
    CommandMeta,
    CommandRegistry,
    register_command_defs,
)
from wafer.qt.commands.command.menu_builder import CommandMenuBuilder, MenuBuilder
from wafer.qt.commands.command.maker import MenuMaker
from wafer.qt.commands.command.menu import MenuHub
from wafer.qt.commands.command.state import CommandOptionStore
from wafer.qt.commands.binding.editors_common import (
    ScopedPayloadSectionBase,
)


PREFIX = "_test_picker_"


def _make_id(name):
    return f"{PREFIX}{name}"


def close_next_popup():
    def close_popup():
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is None:
            QtCore.QTimer.singleShot(0, close_popup)
            return
        popup.close()

    QtCore.QTimer.singleShot(0, close_popup)


def open_menu(show):
    close_next_popup()
    show()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def menu_objects(widget):
    return {kind.__name__: len(widget.findChildren(kind)) for kind in (QtWidgets.QMenu, QtWidgets.QWidgetAction, QtWidgets.QWidget)}


def objects_after_opening(widget, show, times):
    for _ in range(times):
        open_menu(show)
    return menu_objects(widget)


def _cleanup_registry():
    reg = CommandRegistry.instance()
    keys = [k for k in reg._commands if k.startswith(PREFIX)]
    for k in keys:
        del reg._commands[k]


def _menu_action_label(action):
    widget = action.defaultWidget() if isinstance(action, QtWidgets.QWidgetAction) else None
    if widget is not None:
        labels = [label.text() for label in widget.findChildren(QtWidgets.QLabel) if label.objectName() != "checkMark" and label.text()]
        if labels:
            return labels[0]
    return action.text()


def _menu_labels(menu):
    return [_menu_action_label(action) for action in menu.actions() if not action.isSeparator() and _menu_action_label(action)]


@pytest.fixture(autouse=True)
def _isolated_menu_hub(monkeypatch):
    monkeypatch.setattr(MenuHub, "_instance", None)


@pytest.fixture(autouse=True)
def _reset_singletons(tmp_path):
    prev_instance = CommandOptionStore._instance
    prev_default = CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore._default_path = None
    CommandOptionStore.configure(tmp_path / "command_options.json")
    CommandMenuBuilder._menu_cache.clear()
    _cleanup_registry()
    yield
    CommandMenuBuilder._menu_cache.clear()
    _cleanup_registry()
    CommandOptionStore._instance = prev_instance
    CommandOptionStore._default_path = prev_default


def _register(cmd_id, display, folder="Test"):
    meta = CommandMeta(
        id=cmd_id,
        display=f"{folder}/{display}",
        func=lambda ctx: None,
    )
    register_command_defs([meta])
    menu_path = f"{folder}/{cmd_id}"
    MenuHub.instance().register_paths(type(f"_Menu_{cmd_id}", (), {}), {cmd_id: menu_path}, items=[menu_path])
    return meta


class TestPickerMenuNoCacheWithSelectionCallback:
    def test_selection_callback_returns_fresh_menu_each_time(self, qtbot):
        _register(_make_id("a"), "CmdA")
        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)
        maker = MenuMaker()
        menus = []
        for _ in range(3):
            builder = MenuBuilder(maker, parent)
            menu = builder.build_all_roots(
                selection_callback=lambda cid: None,
            )
            menus.append(menu)
        assert menus[0] is not menus[1]
        assert menus[1] is not menus[2]

    def test_no_selection_callback_returns_cached_menu(self, qtbot):
        _register(_make_id("b"), "CmdB")
        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)
        maker = MenuMaker()
        builder1 = MenuBuilder(maker, parent)
        menu1 = builder1.build_all_roots(selection_callback=None)
        builder2 = MenuBuilder(maker, parent)
        menu2 = builder2.build_all_roots(selection_callback=None)
        assert menu1 is menu2


def _find_command_actions(menu):
    result = []
    for a in menu.actions():
        if a.data():
            result.append(a)
        sub = a.menu()
        if sub is not None:
            sub.aboutToShow.emit()
            result.extend(_find_command_actions(sub))
    return result


class TestScopeCallbackIsolation:
    def test_different_scopes_build_independent_menus(self, qtbot):
        _register(_make_id("d"), "CmdD")
        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)

        received = []

        def on_select(scope, cid):
            received.append((scope, cid))

        for scope in ["*", "GridView", "ImageView"]:
            maker = MenuMaker()
            builder = MenuBuilder(maker, parent)
            menu = builder.build_all_roots(
                selection_callback=lambda cid, sc=scope: on_select(sc, cid),
            )

            cmd_actions = _find_command_actions(menu)
            if cmd_actions:
                cmd_actions[0].trigger()

        assert len(received) == 3
        assert received[0][0] == "*"
        assert received[1][0] == "GridView"
        assert received[2][0] == "ImageView"

    def test_cached_menu_does_not_carry_old_callback(self, qtbot):
        _register(_make_id("e"), "CmdE")
        parent = QtWidgets.QWidget()
        qtbot.addWidget(parent)

        received_scopes = []

        maker = MenuMaker()

        builder1 = MenuBuilder(maker, parent)
        builder1.build_all_roots(
            selection_callback=lambda cid: received_scopes.append("first"),
        )

        builder2 = MenuBuilder(maker, parent)
        menu2 = builder2.build_all_roots(
            selection_callback=lambda cid: received_scopes.append("second"),
        )

        cmd_actions = _find_command_actions(menu2)
        if cmd_actions:
            cmd_actions[0].trigger()

        assert received_scopes == ["second"]


class TestScopedPayloadSectionPickCmd:
    def _make_section(self, qtbot, scopes):
        section = ScopedPayloadSectionBase(
            None,
            scopes,
            header_button_text="Command",
        )
        qtbot.addWidget(section)
        return section

    def test_override_menu_excludes_existing_overrides(self, qtbot):
        section = self._make_section(qtbot, ["GridView", "ImageView"])

        section._add_override("GridView")
        section._refresh_overrides_menu()

        menu_texts = _menu_labels(section._build_overrides_menu())
        assert "GridView" not in menu_texts
        assert "ImageView" in menu_texts

    def test_override_menu_shows_no_more_when_all_added(self, qtbot):
        section = self._make_section(qtbot, ["GridView"])

        section._add_override("GridView")
        section._refresh_overrides_menu()

        assert section._build_overrides_menu() is None
        assert not section.btn_overrides.isEnabled()


def test_opening_the_override_menu_again_adds_nothing(qtbot):
    section = ScopedPayloadSectionBase(None, ["GridView"], header_button_text="Command")
    qtbot.addWidget(section)
    first = objects_after_opening(section, section._show_overrides_menu, 1)
    assert objects_after_opening(section, section._show_overrides_menu, 10) == first
