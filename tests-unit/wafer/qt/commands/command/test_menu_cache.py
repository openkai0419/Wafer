import pytest
from PySide6 import QtCore, QtWidgets, QtGui

from wafer.qt.commands.command.core import (
    CommandMeta,
    CommandRegistry,
    MenuAction,
    register_command_defs,
)
from wafer.qt.commands.command.menu_builder import CommandMenuBuilder, MenuBuilder
from wafer.qt.commands.command.maker import MenuMaker
from wafer.qt.commands.command.state import CommandOptionStore
from wafer.core.lang.manager import translator


PREFIX = "_test_cache_"


def _make_id(name):
    return f"{PREFIX}{name}"


def _cleanup_registry():
    reg = CommandRegistry.instance()
    keys = [k for k in reg._commands if k.startswith(PREFIX)]
    for k in keys:
        del reg._commands[k]


@pytest.fixture(autouse=True)
def _reset_singletons(tmp_path):
    prev_instance = CommandOptionStore._instance
    prev_default = CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore._default_path = None
    CommandOptionStore.configure(tmp_path / "command_options.json")
    CommandMenuBuilder._menu_cache.clear()
    store = CommandOptionStore.instance()
    store._ensure_loaded()
    for k in [k for k in store._map if k.startswith(PREFIX) or k.startswith(f"__group__{PREFIX}")]:
        del store._map[k]
    for k in [k for k in store._buffer if k.startswith(PREFIX) or k.startswith(f"__group__{PREFIX}")]:
        del store._buffer[k]
    _cleanup_registry()
    yield
    CommandMenuBuilder._menu_cache.clear()
    store._ensure_loaded()
    for k in [k for k in store._map if k.startswith(PREFIX) or k.startswith(f"__group__{PREFIX}")]:
        del store._map[k]
    for k in [k for k in store._buffer if k.startswith(PREFIX) or k.startswith(f"__group__{PREFIX}")]:
        del store._buffer[k]
    _cleanup_registry()
    CommandOptionStore._instance = prev_instance
    CommandOptionStore._default_path = prev_default


def _register_checkable(cmd_id, display, checked=None, action_group=""):
    meta = CommandMeta(
        id=cmd_id,
        display=display,
        checked=checked if checked is not None else (lambda: False),
        action_group=action_group,
        func=lambda ctx: None,
    )
    register_command_defs([meta])
    return meta


def _register_normal(cmd_id, display):
    meta = CommandMeta(
        id=cmd_id,
        display=display,
        func=lambda ctx: None,
    )
    register_command_defs([meta])
    return meta


class TestTransientMenuAction:
    def test_action_can_skip_display_translation(self, qtbot):
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        maker = MenuMaker()
        dynamic_display = 'Remove "sample.png"'
        action = MenuAction(
            path=_make_id("raw_display_action"),
            display=dynamic_display,
            translate=False,
            func=lambda ctx: None,
        )

        before = set(translator.missing_keys)
        menu = MenuBuilder(maker, w).build(maker.menu([action]))
        row = menu.actions()[0].defaultWidget()

        assert row._tl.text() == dynamic_display
        assert translator.missing_keys == before

    def test_action_executes_without_global_registration_or_menu_cache(self, qtbot):
        reg = CommandRegistry.instance()
        before = set(reg._commands)
        calls = []
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)

        for i in range(3):
            maker = MenuMaker()
            action = MenuAction(
                path=_make_id(f"action_{i}"),
                display=f"Action {i}",
                func=lambda ctx, n=i: calls.append(n),
            )
            menu = MenuBuilder(maker, w).build(maker.menu([action]))
            menu.actions()[0].trigger()

        assert calls == [0, 1, 2]
        assert set(reg._commands) == before
        assert CommandMenuBuilder._menu_cache == {}

    def test_checkable_action_passes_menu_checked_state(self, qtbot):
        values = []
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        maker = MenuMaker()
        action = MenuAction(
            path=_make_id("checked_action"),
            display="Checked Action",
            checked=lambda: False,
            func=lambda ctx: values.append(ctx.get("checked")),
        )

        menu = MenuBuilder(maker, w).build(maker.menu([action]))
        act = menu.actions()[0]
        assert act.isCheckable()
        assert not act.isChecked()
        act.trigger()

        assert values == [True]


def _check_menu(widget, cmd_ids):
    return MenuBuilder(MenuMaker(), widget).build_names(cmd_ids)


def _shown(menu):
    menu.aboutToShow.emit()
    return menu


def _row(action):
    return action.defaultWidget()


class TestRefreshCheckStatesIndividual:
    def test_a_checkable_command_gets_a_checkable_row(self, qtbot):
        _register_checkable(_make_id("chk2"), "Check2")
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        [action] = _check_menu(w, [_make_id("chk2")]).actions()
        assert action.isCheckable()

    def test_showing_the_menu_reflects_resolver_change(self, qtbot):
        cmd_id = _make_id("chk3")
        state = {"on": False}
        _register_checkable(cmd_id, "Check3", checked=lambda: state["on"])
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        menu = _check_menu(w, [cmd_id])
        [widget_action] = menu.actions()
        assert widget_action.isChecked() is False
        assert _row(widget_action)._chk.text() == ""

        state["on"] = True
        _shown(menu)
        assert widget_action.isChecked() is True
        assert _row(widget_action)._chk.text() == "✓"

    def test_showing_the_menu_does_not_trigger_toggled(self, qtbot):
        cmd_id = _make_id("chk5")
        state = {"on": False}
        _register_checkable(cmd_id, "Check5", checked=lambda: state["on"])
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        menu = _check_menu(w, [cmd_id])
        toggle_calls = []
        [widget_action] = menu.actions()
        widget_action.toggled.connect(lambda s: toggle_calls.append(s))

        state["on"] = True
        _shown(menu)
        assert toggle_calls == []

    def test_normal_command_row_is_not_checkable(self, qtbot):
        cmd_id = _make_id("norm1")
        _register_normal(cmd_id, "Normal1")
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        [action] = _check_menu(w, [cmd_id]).actions()
        assert not action.isCheckable()


class TestRefreshCheckStatesGroup:
    def test_group_refresh_after_state_change(self, qtbot):
        gid = _make_id("grp2")
        a_id = _make_id("g2a")
        b_id = _make_id("g2b")
        sel = {"id": a_id}
        _register_checkable(a_id, "A", action_group=gid, checked=lambda: sel["id"] == a_id)
        _register_checkable(b_id, "B", action_group=gid, checked=lambda: sel["id"] == b_id)
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        menu = _check_menu(w, [a_id, b_id])
        wa_a, wa_b = menu.actions()
        assert wa_a.isChecked() is True
        assert wa_b.isChecked() is False

        sel["id"] = b_id

        _shown(menu)
        assert wa_a.isChecked() is False
        assert wa_b.isChecked() is True
        assert (_row(wa_a)._chk.text(), _row(wa_b)._chk.text()) == ("", "✓")


class TestMenuBuilderCache:
    def test_cache_key_includes_parent(self, qtbot):
        cmd_id = _make_id("par1")
        _register_normal(cmd_id, "Par1")
        w1 = QtWidgets.QWidget()
        w2 = QtWidgets.QWidget()
        qtbot.addWidget(w1)
        qtbot.addWidget(w2)
        maker = MenuMaker()
        menu1 = MenuBuilder(maker, w1).build(maker.menu([cmd_id]))
        menu2 = MenuBuilder(maker, w2).build(maker.menu([cmd_id]))
        assert menu1 is not menu2
        assert MenuBuilder(maker, w1).build(maker.menu([cmd_id])) is menu1

    def test_applying_bindings_rebuilds_cached_menus(self, qtbot):
        from wafer.qt.commands.binding.manager import BindingManager

        cmd_id = _make_id("rebind")
        _register_normal(cmd_id, "Rebind")
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        maker = MenuMaker()
        first = MenuBuilder(maker, w).build(maker.menu([cmd_id]))
        assert MenuBuilder(maker, w).build(maker.menu([cmd_id])) is first

        BindingManager().apply_registered()

        assert MenuBuilder(maker, w).build(maker.menu([cmd_id])) is not first

    def test_menu_without_parent_is_not_cached(self, qtbot):
        cmd_id = _make_id("noparent")
        _register_normal(cmd_id, "NoParent")
        maker = MenuMaker()
        for _ in range(3):
            MenuBuilder(maker, None).build(maker.menu([cmd_id]))
        assert CommandMenuBuilder._menu_cache == {}

    def test_destroying_the_parent_drops_its_cached_menu(self, qtbot):
        cmd_id = _make_id("destroyed")
        _register_normal(cmd_id, "Destroyed")
        w = QtWidgets.QWidget()
        maker = MenuMaker()
        MenuBuilder(maker, w).build(maker.menu([cmd_id]))
        assert len(CommandMenuBuilder._menu_cache) == 1

        w.deleteLater()
        qtbot.waitUntil(lambda: CommandMenuBuilder._menu_cache == {}, timeout=2000)

    def test_rebuilding_after_a_cache_clear_does_not_add_destroy_handlers(self, qtbot):
        cmd_id = _make_id("rebuild")
        _register_normal(cmd_id, "Rebuild")
        w = QtWidgets.QWidget()
        qtbot.addWidget(w)
        maker = MenuMaker()
        destroyed = QtCore.SIGNAL("destroyed(QObject*)")
        MenuBuilder(maker, w).build(maker.menu([cmd_id]))
        receivers = w.receivers(destroyed)

        for _ in range(5):
            CommandMenuBuilder.clear_menu_cache()
            MenuBuilder(maker, w).build(maker.menu([cmd_id]))

        assert w.receivers(destroyed) == receivers
        assert len(CommandMenuBuilder._menu_cache) == 1

    def test_destroying_the_parent_drops_every_menu_cached_for_it(self, qtbot):
        first_id, second_id = _make_id("first"), _make_id("second")
        for cmd_id in (first_id, second_id):
            _register_normal(cmd_id, cmd_id)
        maker = MenuMaker()

        for _ in range(2):
            w = QtWidgets.QWidget()
            MenuBuilder(maker, w).build(maker.menu([first_id]))
            CommandMenuBuilder.clear_menu_cache()
            MenuBuilder(maker, w).build(maker.menu([first_id]))
            MenuBuilder(maker, w).build(maker.menu([second_id]))
            assert len(CommandMenuBuilder._menu_cache) == 2

            w.deleteLater()
            qtbot.waitUntil(lambda: CommandMenuBuilder._menu_cache == {}, timeout=2000)
