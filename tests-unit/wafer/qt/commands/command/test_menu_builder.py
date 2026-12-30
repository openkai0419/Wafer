from types import SimpleNamespace

import pytest
from PySide6 import QtCore, QtWidgets
from PySide6.QtTest import QTest

from wafer.qt.commands.command.core import CommandMeta, CommandRegistry, register_command_defs
from wafer.qt.commands.command.menu import MenuHub
from wafer.qt.commands.command.menu_builder import CommandMenuBuilder
from wafer.qt.commands.command.state import CommandOptionStore
from wafer.qt.commands.bridge import Menu


@pytest.fixture(autouse=True)
def _isolate(tmp_path):
    reg = CommandRegistry.instance()
    prev_commands = dict(reg._commands)
    hub = MenuHub.instance()
    prev_paths, prev_by_menu, prev_items = dict(hub._all_paths), dict(hub._by_menu), dict(hub._menu_items)
    prev_store = CommandOptionStore._instance, CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore.configure(tmp_path / "opts.json")
    CommandMenuBuilder._menu_cache.clear()
    yield
    CommandMenuBuilder._menu_cache.clear()
    CommandOptionStore._instance, CommandOptionStore._default_path = prev_store
    reg._commands = prev_commands
    hub._all_paths, hub._by_menu, hub._menu_items = prev_paths, prev_by_menu, prev_items
    hub._index_dirty = True


@pytest.mark.parametrize(
    "extra",
    [{"display": ""}, {"display": "Head", "func": lambda ctx: None}, {"display": "Head", "checked": lambda: True}],
)
def test_a_header_action_needs_a_display_and_takes_no_func_or_checked(extra):
    from wafer.qt.commands.bridge import ActionKit
    from wafer.qt.commands.command.maker import MenuMaker

    with pytest.raises(ValueError):
        MenuMaker._action_to_resolved(ActionKit.Action(path="Sub/:inline.head", **extra))


def test_a_failing_command_is_logged_with_its_traceback(qtbot, monkeypatch):
    def boom(ctx):
        raise AttributeError("boom")

    register_command_defs([CommandMeta(id="exec_fail", display="exec_fail", func=boom)])
    warnings = []
    monkeypatch.setattr("wafer.qt.commands.command.menu_builder.AppLogger.warning", lambda msg, *a, **k: warnings.append(k.get("exc")))

    CommandMenuBuilder.instance()._execute("exec_fail")

    assert len(warnings) == 1 and isinstance(warnings[0], AttributeError)


def test_a_section_header_uses_the_theme_text_color(qtbot):
    from wafer.qt.theme import ThemeManager

    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)

    action = CommandMenuBuilder.instance()._create_section_action(parent, "Head")
    label = action.defaultWidget().findChild(QtWidgets.QLabel)

    assert "gray" not in label.styleSheet()
    assert ThemeManager.instance().palette.text_secondary in label.styleSheet()


@pytest.fixture
def nested(qtbot):
    from wafer.qt.commands.bridge import ActionKit

    state = SimpleNamespace(on=False, ran=[])

    def run(name):
        def func(ctx):
            state.ran.append(name)
            if name.endswith("check"):
                state.on = not state.on

        return func

    register_command_defs(
        [
            CommandMeta(id="nested_check", display="Nested Check", func=run("nested_check"), checked=lambda: state.on),
            CommandMeta(id="nested_plain", display="Nested Plain", func=run("nested_plain")),
            CommandMeta(id="top_plain", display="Top Plain", func=run("top_plain")),
        ]
    )
    paths = {"nested_check": "NestedRoot/NestedSub/nested_check", "nested_plain": "NestedRoot/NestedSub/nested_plain", "top_plain": "TopRoot/top_plain"}
    MenuHub.instance().register_paths(type("NestedGroup", (), {}), paths, list(paths.values()))
    parent = QtWidgets.QWidget()
    qtbot.addWidget(parent)
    parent.resize(300, 200)
    parent.show()
    qtbot.waitExposed(parent)
    items = {
        "command": ["NestedRoot", "top_plain"],
        "action": [
            ActionKit.Action(path="NestedRoot/NestedSub/inline_check", display="Nested Check", func=run("inline_check"), checked=lambda: state.on),
            ActionKit.Action(path="NestedRoot/NestedSub/inline_plain", display="Nested Plain", func=run("inline_plain")),
            "top_plain",
        ],
    }
    yield SimpleNamespace(parent=parent, state=state, items=items)
    parent.close()


def click_row(qtbot, ui, nested, kind, submenus, label):
    def use(root):
        chain, menu = [root], root
        for title in submenus:
            opener = next(a for a in menu.actions() if a.text() == title)
            QTest.mouseClick(menu, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, menu.actionGeometry(opener).center())
            qtbot.waitUntil(lambda: opener.menu().isVisible())
            menu = opener.menu()
            chain.append(menu)
        row = next(a for a in menu.actions() if ui.menu_label(a) == label)
        before = row.isChecked()
        center = menu.actionGeometry(row).center()
        under_cursor = menu.childAt(center)
        QTest.mouseClick(under_cursor, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, under_cursor.mapFrom(menu, center))
        qtbot.waitUntil(lambda: bool(nested.state.ran))
        return before, row.isChecked(), [m.isVisible() for m in chain]

    session = Menu.session(nested.parent).menu(nested.items[kind])
    return ui.run_popup(lambda: session.exec(nested.parent.mapToGlobal(QtCore.QPoint(10, 10))), use)


@pytest.mark.parametrize("kind", ["command", "action"])
def test_clicking_a_checkable_row_in_a_submenu_toggles_it_and_keeps_the_parent_menus_open(qtbot, ui, nested, kind):
    before, after, visible = click_row(qtbot, ui, nested, kind, ["NestedRoot", "NestedSub"], "Nested Check")

    assert (before, after, nested.state.on) == (False, True, True)
    assert visible == [True, True, False]


@pytest.mark.parametrize("kind", ["command", "action"])
def test_clicking_a_plain_row_in_a_submenu_runs_it_and_keeps_the_parent_menus_open(qtbot, ui, nested, kind):
    _, _, visible = click_row(qtbot, ui, nested, kind, ["NestedRoot", "NestedSub"], "Nested Plain")

    assert nested.state.ran == [{"command": "nested_plain", "action": "inline_plain"}[kind]]
    assert visible == [True, True, False]


@pytest.mark.parametrize("kind", ["command", "action"])
def test_clicking_a_row_in_the_root_menu_runs_it_and_closes_the_menu(qtbot, ui, nested, kind):
    _, _, visible = click_row(qtbot, ui, nested, kind, [], "Top Plain")

    assert nested.state.ran == ["top_plain"]
    assert visible == [False]
