import pytest
from PySide6 import QtCore, QtWidgets

from wafer.qt.commands.binding.key.sequence import KeySequence
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.bridge import ActionKit, Context, Menu
from wafer.qt.commands.command.core import CommandMeta, CommandParam, CommandRegistry
from wafer.qt.commands.command.menu import MenuGroup, MenuHub, MenuPath
from wafer.qt.commands.command.menu_builder import CommandMenuBuilder
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.commands.command.state import CommandOptionStore


class _Bound(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self, extras=None):
        super().__init__()
        self.extras = dict(extras or {})
        self.init_command_binding("T1MenuScope")

    def extend_context(self, ctx, cmd, event=None, key=None, source=None):
        return dict(self.extras)


@pytest.fixture
def runs(tmp_path):
    reg = CommandRegistry.instance()
    prev_commands = dict(reg._commands)
    prev_hub = MenuHub._instance
    MenuHub._instance = None
    prev_store = CommandOptionStore._instance, CommandOptionStore._default_path
    CommandOptionStore._instance = None
    CommandOptionStore.configure(tmp_path / "opts.json")
    CommandMenuBuilder.clear_menu_cache()
    calls = []
    yield calls
    CommandMenuBuilder.clear_menu_cache()
    CommandOptionStore._instance, CommandOptionStore._default_path = prev_store
    MenuHub._instance = prev_hub
    reg._commands = prev_commands


@pytest.fixture
def widget(qtbot):
    w = _Bound({"t1_value": "widget", "t1_widget_only": 1})
    qtbot.addWidget(w)
    return w


def _group(name, priority, items):
    return type(f"_T1_{name.replace('/', '_')}_{priority}", (MenuGroup,), {"NAME": name, "PRIORITY": priority, "commands": classmethod(lambda cls: list(items))}).register()


def _cmd(calls, path, display, **kw):
    cid = path.split("/")[-1]
    return CommandMeta(path=path, display=display, func=lambda ctx: calls.append((cid, ctx)), **kw)


def opened(menu):
    menu.aboutToShow.emit()
    return menu


def describe(menu):
    out = []
    for action in opened(menu).actions():
        if action.isSeparator():
            out.append("-")
        elif action.menu() is not None:
            out.append(f"{action.text()}>")
        elif isinstance(action, QtWidgets.QWidgetAction) and action.defaultWidget() is not None:
            out.append("|".join(label.text() for label in action.defaultWidget().findChildren(QtWidgets.QLabel) if label.text()))
        else:
            out.append(action.text())
    return out


def submenu(menu, title):
    return opened(next(action.menu() for action in opened(menu).actions() if action.menu() is not None and action.text() == title))


def rows(menu):
    return [action for action in opened(menu).actions() if isinstance(action, QtWidgets.QWidgetAction)]


def test_all_menu_lists_the_fixed_roots_in_order_then_the_others_and_hide_drops_a_root(runs, widget):
    first = MenuPath.ROOTS[0]
    _group("T1Extra", 5, [_cmd(runs, "t1.menu.extra", "Extra")])
    for priority, root in enumerate(reversed(MenuPath.ROOTS[1:])):
        _group(root, priority, [_cmd(runs, f"t1.menu.root{priority}", root)])
    _group(first, 30, [":Files", _cmd(runs, "t1.menu.open", "Open"), "-", _cmd(runs, "t1.menu.close", "Close")])

    menu = Menu.session(widget).all_roots().build()
    assert describe(menu) == [f"{root}>" for root in MenuPath.ROOTS] + ["T1Extra>"]
    assert describe(submenu(menu, first)) == ["Files", "Open", "-", "Close"]

    hidden = Menu.session(widget).all_roots().hide([first]).build()
    assert describe(hidden) == [f"{root}>" for root in MenuPath.ROOTS[1:]] + ["T1Extra>"]


def test_hiding_a_nested_folder_also_drops_its_heading_and_separators(runs, widget):
    _group("T1HideP", 10, [_cmd(runs, "t1.menu.keep", "Keep")])
    _group("T1HideP/Sub", 20, [":SubHead", _cmd(runs, "t1.menu.b", "B"), "-", _cmd(runs, "t1.menu.c", "C")])

    full = Menu.session(widget).all_roots().build()
    assert describe(submenu(full, "T1HideP")) == ["Keep", "-", "Sub>"]
    assert describe(submenu(submenu(full, "T1HideP"), "Sub")) == ["SubHead", "B", "-", "C"]

    hidden = Menu.session(widget).all_roots().hide(["T1HideP/Sub"]).build()
    assert describe(submenu(hidden, "T1HideP")) == ["Keep", "-"]


def test_blocks_of_one_folder_are_split_by_separators_except_between_single_submenu_blocks(runs, widget):
    _group("T1Blocks", 10, [":Head", _cmd(runs, "t1.menu.a", "A")])
    _group("T1Blocks", 20, [_cmd(runs, "t1.menu.b", "B")])
    _group("T1Blocks/SubA", 30, [_cmd(runs, "t1.menu.c", "C")])
    _group("T1Blocks/SubB", 40, [_cmd(runs, "t1.menu.d", "D")])

    menu = Menu.session(widget).from_folder("T1Blocks").build()

    assert describe(menu) == ["Head", "A", "-", "B", "-", "SubA>", "SubB>"]
    assert describe(submenu(menu, "SubA")) == ["C"]
    assert describe(submenu(menu, "SubB")) == ["D"]


def test_a_check_row_shows_the_live_state_when_the_menu_is_shown_again(runs, widget):
    state = {"on": False}
    _group("T1Check", 10, [_cmd(runs, "t1.menu.toggle", "Toggle", checked=lambda: state["on"])])

    first = Menu.session(widget).from_folder("T1Check").build()
    [row] = rows(first)
    assert row.isCheckable() and not row.isChecked()
    assert describe(first) == ["Toggle"]

    state["on"] = True
    again = Menu.session(widget).from_folder("T1Check").build()
    [row] = rows(again)
    assert row.isChecked()
    assert describe(again) == ["✓|Toggle"]

    state["on"] = False
    row.trigger()
    [(cid, ctx)] = runs
    assert (cid, ctx.get("checked")) == ("t1.menu.toggle", False)


def test_a_submenu_gets_its_rows_when_it_is_first_shown(runs, widget):
    _group("T1Lazy/Sub", 10, [_cmd(runs, "t1.menu.lazy", "Lazy")])

    menu = Menu.session(widget).from_folder("T1Lazy").build()
    [sub] = [action.menu() for action in menu.actions() if action.menu() is not None]

    assert sub.actions() == []
    assert describe(sub) == ["Lazy"]


def test_a_reused_menu_shows_the_live_state_in_a_submenu_built_before(runs, widget):
    state = {"on": False}
    _group("T1LazyCheck/Sub", 10, [_cmd(runs, "t1.menu.lazy_toggle", "Toggle", checked=lambda: state["on"])])

    menu = Menu.session(widget).from_folder("T1LazyCheck").build()
    assert describe(submenu(menu, "Sub")) == ["Toggle"]

    state["on"] = True
    again = Menu.session(widget).from_folder("T1LazyCheck").build()

    assert again is menu
    assert describe(submenu(again, "Sub")) == ["✓|Toggle"]


def test_a_submenu_that_fails_to_build_is_logged_as_a_warning(runs, widget, monkeypatch):
    def broken():
        raise RuntimeError("gone")

    _group("T1Broken/Sub", 10, [_cmd(runs, "t1.menu.broken", "Broken", checked=broken)])
    warnings = []
    monkeypatch.setattr("wafer.qt.commands.command.menu_builder.AppLogger.warning", lambda msg, *a, **k: warnings.append(msg))
    menu = Menu.session(widget).from_folder("T1Broken").build()

    submenu(menu, "Sub")

    assert warnings == ["Failed to show menu: Sub"]


def test_a_menu_without_a_parent_shows_the_live_state_each_time_it_is_shown(runs, qtbot):
    state = {"on": False}
    _group("T1Tray", 10, [_cmd(runs, "t1.menu.tray_toggle", "Toggle", checked=lambda: state["on"])])
    menu = Menu.session(None).from_folder("T1Tray").build()
    qtbot.addWidget(menu)
    assert describe(menu) == ["Toggle"]

    state["on"] = True

    assert describe(menu) == ["✓|Toggle"]


def test_picking_a_radio_row_unchecks_the_others(runs, widget):
    selected = {"id": "t1.menu.r1"}
    _group(
        "T1Radio",
        10,
        [
            _cmd(runs, "t1.menu.r1", "R1", checked=lambda: selected["id"] == "t1.menu.r1", action_group="t1.mode"),
            _cmd(runs, "t1.menu.r2", "R2", checked=lambda: selected["id"] == "t1.menu.r2", action_group="t1.mode"),
        ],
    )

    menu = Menu.session(widget).from_folder("T1Radio").build()
    r1, r2 = rows(menu)
    assert describe(menu) == ["✓|R1", "R2"]

    r2.trigger()

    assert (r1.isChecked(), r2.isChecked()) == (False, True)
    assert checkmarks(menu) == ["", "✓"]
    [(cid, ctx)] = runs
    assert (cid, ctx.get("checked")) == ("t1.menu.r2", True)


def test_a_row_shows_the_widget_key_binding(runs, widget):
    _group("T1Keys", 10, [_cmd(runs, "t1.menu.a", "A"), _cmd(runs, "t1.menu.b", "B")])
    widget.set_shortcut_bindings({KeySequence(["Control", "K"]): CommandPayload("t1.menu.a")})

    menu = Menu.session(widget).from_folder("T1Keys").build()

    assert describe(menu) == ["A|Ctrl+K", "B"]


def test_showing_the_menu_gives_all_hotkeys_one_width(runs, widget):
    _group("T1Width", 10, [_cmd(runs, "t1.menu.a", "A"), _cmd(runs, "t1.menu.b", "B")])
    widget.set_shortcut_bindings({KeySequence(["Control", "K"]): CommandPayload("t1.menu.a"), KeySequence(["Control", "Shift", "Alt", "X"]): CommandPayload("t1.menu.b")})

    menu = Menu.session(widget).from_folder("T1Width").build()
    hotkeys = [entry.split("|")[1] for entry in describe(menu)]
    labels = [next(label for label in row.defaultWidget().findChildren(QtWidgets.QLabel) if label.text() == hotkey) for row, hotkey in zip(rows(menu), hotkeys)]

    assert [label.minimumWidth() == label.maximumWidth() for label in labels] == [True, True]
    assert labels[0].maximumWidth() == labels[1].maximumWidth()
    assert labels[0].maximumWidth() >= labels[1].fontMetrics().horizontalAdvance(labels[1].text())


def test_a_row_click_invokes_the_command_with_a_menu_context(runs, widget):
    _group("T1Ctx", 10, [_cmd(runs, "t1.menu.a", "A")])

    [row] = rows(Menu.session(widget).from_folder("T1Ctx").build())
    row.trigger()

    [(cid, ctx)] = runs
    assert cid == "t1.menu.a"
    assert ctx._source == "menu"
    assert ctx._widget is widget
    assert ctx.get("t1_value") == "widget"
    assert ctx.get("checked") is None


def test_a_menu_opened_from_a_context_keeps_its_position_and_extras(runs, widget):
    _group("T1Seed", 10, [_cmd(runs, "t1.menu.a", "A")])
    seed = Context.create_context(widget, extras={"t1_value": "seed", "t1_seed_only": 2})
    seed.pos = QtCore.QPoint(3, 4)
    seed.global_pos = widget.mapToGlobal(QtCore.QPoint(3, 4))

    [row] = rows(Menu.from_context(seed).from_folder("T1Seed").build())
    row.trigger()

    [(_, ctx)] = runs
    assert ctx._source == "menu"
    assert ctx.pos == QtCore.QPoint(3, 4)
    assert ctx.global_pos == widget.mapToGlobal(QtCore.QPoint(3, 4))
    assert ctx.get("t1_value") == "seed"
    assert ctx.get("t1_seed_only") == 2
    assert ctx.get("t1_widget_only") == 1


def test_only_rows_of_commands_with_params_have_an_options_button(runs, widget):
    _group("T1Opts", 10, [_cmd(runs, "t1.menu.opt", "Opt", params=[CommandParam(name="n", value=1)]), _cmd(runs, "t1.menu.plain", "Plain")])

    menu = Menu.session(widget).from_folder("T1Opts").build()

    assert [len(row.defaultWidget().findChildren(QtWidgets.QToolButton)) for row in rows(menu)] == [1, 0]


def test_inline_actions_get_ctx_and_checked_and_a_header_action_can_skip_translation(runs, widget):
    got = []
    menu = Menu.session(widget).menu(
        [
            ActionKit.Action(path=":t1.inline.head", display="User / Name", translate=False),
            ActionKit.Action(path="t1.inline.plain", display="Plain", func=lambda ctx, checked: got.append(("plain", ctx._source, ctx.get("t1_value"), checked))),
            ActionKit.Action(path="t1.inline.check", display="Check", checked=lambda: False, func=lambda ctx, checked: got.append(("check", checked, ctx.get("checked")))),
        ]
    ).build()

    assert describe(menu) == ["User / Name", "Plain", "Check"]
    _, plain, check = rows(menu)
    plain.trigger()
    check.trigger()

    assert got == [("plain", "menu", "widget", None), ("check", True, True)]
    assert runs == []


def test_a_placed_id_without_a_registered_command_is_skipped(runs, widget):
    _group("T1Ghost", 10, [_cmd(runs, "t1.menu.real", "Real"), "t1.menu.ghost"])

    menu = Menu.session(widget).from_folder("T1Ghost").build()

    assert describe(menu) == ["Real"]


def test_a_selection_callback_gets_the_payload_instead_of_running_the_command(runs, widget):
    _group("T1Pick", 10, [_cmd(runs, "t1.menu.a", "A"), _cmd(runs, "t1.menu.b", "B")])
    picked = []

    menu = Menu.session(widget).from_folder("T1Pick").build(selection_callback=picked.append)
    rows(menu)[1].trigger()

    assert [(p.id, p.args) for p in picked] == [("t1.menu.b", {})]
    assert runs == []


def checkmarks(menu):
    return [action.defaultWidget().findChild(QtWidgets.QLabel, "checkMark").text() for action in menu.actions() if isinstance(action, QtWidgets.QWidgetAction) and action.isCheckable()]


def exec_and_close(spec):
    def close_popup():
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is None:
            QtCore.QTimer.singleShot(0, close_popup)
            return
        popup.close()

    QtCore.QTimer.singleShot(0, close_popup)
    spec.exec(QtCore.QPoint(0, 0))
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def menu_objects(widget):
    return {kind.__name__: len(widget.findChildren(kind)) for kind in (QtWidgets.QMenu, QtWidgets.QWidgetAction, QtWidgets.QWidget)}


def _folder_spec(runs, widget):
    _group("T1Life", 10, [":Head", _cmd(runs, "t1.menu.life_a", "A"), "-", _cmd(runs, "Sub/t1.menu.life_b", "B")])
    return lambda: Menu.session(widget).from_folder("T1Life")


def _inline_spec(runs, widget):
    return lambda: Menu.session(widget).menu(
        [
            ":Head",
            ActionKit.Action(path="t1.inline.life_a", display="A", func=lambda ctx: None),
            "-",
            ActionKit.Action(path="Sub/t1.inline.life_b", display="B", func=lambda ctx: None),
        ]
    )


@pytest.mark.parametrize("make_spec", [_folder_spec, _inline_spec], ids=["cached", "inline"])
def test_opening_a_menu_again_and_again_leaves_nothing_behind_under_the_widget(runs, widget, make_spec):
    spec = make_spec(runs, widget)
    exec_and_close(spec())
    after_first = menu_objects(widget)

    for _ in range(10):
        exec_and_close(spec())

    assert menu_objects(widget) == after_first


def test_a_radio_row_still_works_after_another_widgets_menu_is_gone(runs, qtbot):
    selected = {"id": "t1.menu.g1"}
    _group(
        "T1Radio2",
        10,
        [
            _cmd(runs, "t1.menu.g1", "G1", checked=lambda: selected["id"] == "t1.menu.g1", action_group="t1.mode2"),
            _cmd(runs, "t1.menu.g2", "G2", checked=lambda: selected["id"] == "t1.menu.g2", action_group="t1.mode2"),
        ],
    )
    first = _Bound()
    qtbot.addWidget(first)
    gone = _Bound()
    menu = Menu.session(first).from_folder("T1Radio2").build()
    Menu.session(gone).from_folder("T1Radio2").build()
    gone.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    g1, g2 = rows(menu)

    with qtbot.capture_exceptions() as errors:
        g2.trigger()

    assert [str(e[1]) for e in errors] == []
    assert (g1.isChecked(), g2.isChecked()) == (False, True)
    assert checkmarks(menu) == ["", "✓"]
