import pytest

from PySide6 import QtCore, QtWidgets

from wafer.qt.layout.manager import LayoutManager, MODE_EDIT, MODE_LOCKED
from wafer.qt.layout.tree import FloatingState, LayoutTree, SplitNode, insert_panel


def _make_panel(name: str) -> QtWidgets.QWidget:
    w = QtWidgets.QWidget()
    w.setMinimumSize(50, 50)
    w.setObjectName(f"panel_{name}")
    return w


_DEFAULT_STATE = {
    "mode": MODE_LOCKED,
    "tree": {
        "root": {
            "type": "split",
            "orientation": "horizontal",
            "children": [
                {"type": "leaf", "panel": "folder"},
                {"type": "leaf", "panel": "grid"},
                {"type": "leaf", "panel": "viewer"},
            ],
            "sizes": [200, 400, 400],
        },
        "floating": {},
    },
}


@pytest.fixture
def layout_env(qtbot):
    win = QtWidgets.QMainWindow()
    win.resize(1200, 700)
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)

    mgr = LayoutManager(win)
    panels = {}
    for name in ["folder", "grid", "viewer"]:
        w = _make_panel(name)
        panels[name] = w
        mgr.register(name, lambda w=w: w)

    mgr.restore_state(_DEFAULT_STATE)
    QtWidgets.QApplication.processEvents()
    return mgr, win, panels


def dock_of(mgr, name):
    widget = mgr.panel_widget(name)
    while widget is not None and not isinstance(widget, QtWidgets.QDockWidget):
        widget = widget.parentWidget()
    return widget


def floating_window_of(mgr, name):
    widget = mgr.panel_widget(name)
    top = widget.window()
    if top is widget or isinstance(top, (QtWidgets.QMainWindow, QtWidgets.QDockWidget)):
        return None
    return top


def last_floating_of(mgr, name):
    saved = mgr.save_state().get("dormant", {}).get(name)
    return FloatingState.from_dict(saved) if saved else None


def _register_floating(mgr, name, widget):
    mgr.register(name, lambda w=widget: w)
    mgr.toggle_panel(name)


def saved_tree(mgr) -> LayoutTree:
    return LayoutTree.from_dict(mgr.save_state()["tree"])


def _dock_panel(mgr, name):
    tree = saved_tree(mgr)
    tree.root = insert_panel(tree.root, name)
    mgr.restore_state({"mode": mgr.mode, "tree": tree.to_dict()})


def _register_docked(mgr, name, widget):
    mgr.register(name, lambda w=widget: w)
    _dock_panel(mgr, name)


def _process(count=5):
    for _ in range(count):
        QtWidgets.QApplication.processEvents()


def root_splitter(win):
    central = win.centralWidget()
    if isinstance(central, QtWidgets.QSplitter) or central is None:
        return central
    return central.findChild(QtWidgets.QSplitter, options=QtCore.Qt.FindDirectChildrenOnly)


def _get_splitter_sizes(win):
    splitter = root_splitter(win)
    return None if splitter is None else splitter.sizes()


class TestModeSwitch:
    def test_toggle_mode_switches(self, layout_env):
        mgr, win, panels = layout_env
        mgr.toggle_mode()
        assert mgr.mode == MODE_EDIT
        mgr.toggle_mode()
        assert mgr.mode == MODE_LOCKED

    def test_mode_changed_signal(self, layout_env):
        mgr, win, panels = layout_env
        received = []
        mgr.mode_changed.connect(lambda m: received.append(m))
        mgr.set_mode(MODE_EDIT)
        mgr.set_mode(MODE_LOCKED)
        assert received == [MODE_EDIT, MODE_LOCKED]

    def test_set_same_mode_is_noop(self, layout_env):
        mgr, win, panels = layout_env
        received = []
        mgr.mode_changed.connect(lambda m: received.append(m))
        mgr.set_mode(MODE_LOCKED)
        _process()
        assert received == []

    def test_toggle_during_switch_is_ignored(self, layout_env):
        mgr, win, panels = layout_env
        received = []
        mgr.mode_changed.connect(received.append)
        QtCore.QTimer.singleShot(0, mgr.toggle_mode)
        mgr.toggle_mode()
        _process()
        docks = [d for d in win.findChildren(QtWidgets.QDockWidget) if d.parent() is win]
        assert mgr.mode == MODE_EDIT
        assert received == [MODE_EDIT]
        assert sorted(d.objectName() for d in docks) == sorted(dock_of(mgr, name).objectName() for name in mgr.panel_names())

    def test_restore_during_switch_runs_after_it(self, layout_env):
        mgr, win, panels = layout_env
        QtCore.QTimer.singleShot(0, lambda: mgr.restore_state(_DEFAULT_STATE))
        mgr.toggle_mode()
        _process()
        docks = [d for d in win.findChildren(QtWidgets.QDockWidget) if d.parent() is win]
        assert mgr.mode == MODE_LOCKED
        assert docks == []
        assert all(w.isVisible() for w in panels.values())


class TestPanelPreservation:
    def test_all_panels_survive_lock_edit_lock(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        for name in panels:
            assert name in mgr.panel_names()
            assert mgr.is_panel_visible(name)

    def test_docked_names_stable_after_roundtrip(self, layout_env):
        mgr, win, panels = layout_env
        initial_docked = set(saved_tree(mgr).docked_names())

        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        assert set(saved_tree(mgr).docked_names()) == initial_docked

    def test_mode_switch_preserves_widget_instances(self, layout_env):
        mgr, win, panels = layout_env
        widgets_before = {name: mgr.panel_widget(name) for name in mgr.panel_names()}

        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        for name, w in widgets_before.items():
            assert mgr.panel_widget(name) is w


class TestPanelWidget:
    def test_panel_widget_returns_visible_docked_widgets(self, layout_env, qtbot):
        mgr, win, panels = layout_env
        qtbot.waitUntil(lambda: all(panels[name].isVisible() for name in panels), timeout=2000)

        for name, w in panels.items():
            assert mgr.is_panel_visible(name)
            assert mgr.panel_widget(name) is w

    def test_panel_widget_creates_widget_for_dormant_panel_after_empty_restore(self, qtbot):
        win = QtWidgets.QMainWindow()
        win.resize(800, 600)
        qtbot.addWidget(win)
        mgr = LayoutManager(win)
        w = _make_panel("x")
        mgr.register("x", lambda: w)
        mgr.restore_state({"mode": MODE_LOCKED, "tree": {"root": None, "floating": {}}})
        win.show()
        qtbot.waitExposed(win)

        assert "x" in mgr.dormant_panels()
        assert mgr.panel_widget("x") is w
        assert mgr.panel_widget("missing") is None
        win.close()


class TestFloatingTracking:
    def test_register_floating_creates_window_in_locked(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None
        assert "dyn" in saved_tree(mgr).floating

    def test_floating_survives_lock_to_edit(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.set_mode(MODE_EDIT)
        _process()

        entry = "dyn"
        assert mgr.is_panel_visible("dyn")
        assert dock_of(mgr, entry) is not None
        assert dock_of(mgr, entry).isFloating()

    def test_floating_panel_keeps_painting_after_lock_to_edit(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.set_mode(MODE_EDIT)
        _process()

        dock = dock_of(mgr, "dyn")
        assert dock.isFloating()
        assert dock.updatesEnabled()
        assert w.updatesEnabled()

    def test_floating_panel_keeps_painting_when_restored_in_edit(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        mgr.register("dyn", lambda: w)
        state = {**_DEFAULT_STATE, "mode": MODE_EDIT, "tree": {**_DEFAULT_STATE["tree"], "floating": {"dyn": {"x": 100, "y": 100, "width": 300, "height": 200}}}}

        mgr.restore_state(state)
        _process()

        dock = dock_of(mgr, "dyn")
        assert dock.isFloating()
        assert dock.updatesEnabled()
        assert w.updatesEnabled()

    def test_floating_survives_lock_edit_lock(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        entry = "dyn"
        assert mgr.is_panel_visible("dyn")
        assert floating_window_of(mgr, entry) is not None
        assert "dyn" in saved_tree(mgr).floating

    def test_close_floating_windows_closes_and_clears(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        window = floating_window_of(mgr, "dyn")
        assert window is not None

        mgr.close_floating_windows()
        _process()

        assert not window.isVisible()
        assert "dyn" in mgr.panel_names()

    def test_close_floating_windows_survives_severed_transient_parent(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        window = floating_window_of(mgr, "dyn")
        handle = window.windowHandle()
        if handle is not None:
            handle.setTransientParent(None)

        mgr.close_floating_windows()
        _process()

        assert not window.isVisible()


class TestDynamicPanels:
    def test_dynamic_panel_registers_floating(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dynamic_1")
        _register_floating(mgr, "dynamic_1", w)
        _process()

        assert "dynamic_1" in mgr.panel_names()
        assert "dynamic_1" in saved_tree(mgr).floating

    def test_dynamic_panel_survives_mode_switch(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dynamic_1")
        _register_floating(mgr, "dynamic_1", w)
        _process()

        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        assert mgr.is_panel_visible("dynamic_1")
        assert "dynamic_1" in saved_tree(mgr).floating

    def test_dynamic_panel_in_edit_mode(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        w = _make_panel("dynamic_1")
        _register_floating(mgr, "dynamic_1", w)
        _process()

        assert mgr.is_panel_visible("dynamic_1")
        entry = "dynamic_1"
        assert dock_of(mgr, entry) is not None
        assert mgr.mode == MODE_EDIT


class TestToggleCollapse:
    def test_toggle_collapses_docked_panel(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        assert mgr.is_panel_visible("viewer")
        mgr.toggle_panel("viewer")
        _process()

        assert not mgr.is_panel_visible("viewer")
        assert mgr.is_panel_collapsed("viewer")
        assert "viewer" in saved_tree(mgr).collapsed
        assert "viewer" in set(saved_tree(mgr).docked_names())

    def test_toggle_expands_collapsed_panel(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        mgr.toggle_panel("viewer")
        _process()
        mgr.toggle_panel("viewer")
        _process()

        assert mgr.is_panel_visible("viewer")
        assert not mgr.is_panel_collapsed("viewer")
        assert "viewer" not in saved_tree(mgr).collapsed

    def test_collapsed_panel_has_zero_size(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        mgr.toggle_panel("viewer")
        _process(10)

        widget = panels["viewer"]
        parent = widget.parent()
        if isinstance(parent, QtWidgets.QSplitter):
            idx = parent.indexOf(widget)
            sizes = parent.sizes()
            assert sizes[idx] == 0

    def test_collapsed_survives_mode_roundtrip(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        mgr.toggle_panel("viewer")
        _process()
        assert mgr.is_panel_collapsed("viewer")

        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        assert mgr.is_panel_collapsed("viewer")

    def test_multiple_panels_collapsed(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        mgr.toggle_panel("folder")
        mgr.toggle_panel("viewer")
        _process()

        assert mgr.is_panel_collapsed("folder")
        assert mgr.is_panel_collapsed("viewer")
        assert mgr.is_panel_visible("grid")

    def test_ensure_panel_visible_expands_collapsed_panel(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        mgr.toggle_panel("viewer")
        _process()
        assert not mgr.is_panel_visible("viewer")

        mgr.ensure_panel_visible("viewer")
        _process()

        assert mgr.is_panel_visible("viewer")
        assert not mgr.is_panel_collapsed("viewer")

    def test_ensure_panel_visible_keeps_a_panel_floated_after_it_was_hidden(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)
        mgr.toggle_panel("viewer")
        mgr.set_mode(MODE_EDIT)
        _process()
        dock_of(mgr, "viewer").setFloating(True)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()
        assert panels["viewer"].isVisible()

        mgr.ensure_panel_visible("viewer")
        _process()

        assert panels["viewer"].isVisible()
        assert "viewer" not in mgr.dormant_panels()


class TestPanelSolo:
    def test_solo_collapses_other_docked_panels(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        assert mgr.solo_panel("grid")
        _process()

        assert mgr.is_panel_visible("grid")
        assert mgr.is_panel_collapsed("folder")
        assert mgr.is_panel_collapsed("viewer")

    def test_solo_again_expands_all_docked_panels(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)
        mgr.toggle_panel("folder")
        _process()

        assert mgr.solo_panel("grid")
        _process()
        assert mgr.solo_panel("grid")
        _process()

        assert saved_tree(mgr).collapsed == set()

    def test_solo_shows_target_that_was_collapsed_then_expands_all(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)
        mgr.toggle_panel("grid")
        _process()

        assert mgr.solo_panel("grid")
        _process()

        assert mgr.is_panel_visible("grid")
        assert mgr.is_panel_collapsed("folder")
        assert mgr.is_panel_collapsed("viewer")

        assert mgr.solo_panel("grid")
        _process()
        assert saved_tree(mgr).collapsed == set()

    def test_solo_switches_target(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)
        mgr.toggle_panel("folder")
        _process()

        assert mgr.solo_panel("grid")
        _process()
        assert mgr.solo_panel("viewer")
        _process()

        assert mgr.is_panel_visible("viewer")
        assert mgr.is_panel_collapsed("folder")
        assert mgr.is_panel_collapsed("grid")

        assert mgr.solo_panel("viewer")
        _process()
        assert saved_tree(mgr).collapsed == set()

    def test_solo_survives_save_restore_and_re_solo_expands(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        assert mgr.solo_panel("grid")
        _process()
        soloed = set(saved_tree(mgr).collapsed)

        mgr.restore_state(mgr.save_state())
        _process(10)

        assert saved_tree(mgr).collapsed == soloed
        assert mgr.is_panel_visible("grid")

        assert mgr.solo_panel("grid")
        _process()
        assert saved_tree(mgr).collapsed == set()

    def test_solo_collapses_nested_sibling_branch(self, qtbot):
        win = QtWidgets.QMainWindow()
        win.resize(1200, 700)
        qtbot.addWidget(win)
        win.show()
        qtbot.waitExposed(win)

        mgr = LayoutManager(win)
        for name in ["a", "b", "c", "d"]:
            w = _make_panel(name)
            mgr.register(name, lambda w=w: w)

        mgr.restore_state(
            {
                "mode": MODE_LOCKED,
                "tree": {
                    "root": {
                        "type": "split",
                        "orientation": "horizontal",
                        "children": [
                            {
                                "type": "split",
                                "orientation": "vertical",
                                "children": [
                                    {"type": "leaf", "panel": "a"},
                                    {"type": "leaf", "panel": "b"},
                                ],
                                "sizes": [300, 300],
                            },
                            {
                                "type": "split",
                                "orientation": "vertical",
                                "children": [
                                    {"type": "leaf", "panel": "c"},
                                    {"type": "leaf", "panel": "d"},
                                ],
                                "sizes": [300, 300],
                            },
                        ],
                        "sizes": [500, 500],
                    },
                    "floating": {},
                },
            }
        )
        _process(10)

        assert mgr.solo_panel("c")
        _process(10)

        root_sizes = root_splitter(win).sizes()
        right_sizes = root_splitter(win).widget(1).sizes()
        assert root_sizes[0] == 0
        assert root_sizes[1] > 0
        assert right_sizes[0] > 0
        assert right_sizes[1] == 0

    def test_solo_dormant_panel_is_noop(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        mgr.register("dyn", lambda: w)
        before = set(saved_tree(mgr).collapsed)

        assert not mgr.solo_panel("dyn")
        _process()

        assert saved_tree(mgr).collapsed == before
        assert "dyn" in mgr.dormant_panels()

    def test_solo_floating_panel_maximizes_without_collapsing_docked_panels(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()
        before = set(saved_tree(mgr).collapsed)

        assert mgr.solo_panel("dyn")
        _process()

        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None
        assert floating_window_of(mgr, entry).windowState() & QtCore.Qt.WindowMaximized
        assert saved_tree(mgr).collapsed == before

    def test_panel_at_widget_resolves_locked_panel_descendant(self, layout_env):
        mgr, win, panels = layout_env
        child = QtWidgets.QWidget(panels["viewer"])

        assert mgr.panel_at_widget(child) == "viewer"
        assert mgr.panel_at_widget(win) is None

    def test_panel_at_widget_resolves_floating_panel_descendant(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        child = QtWidgets.QWidget(w)

        assert mgr.panel_at_widget(child) == "dyn"

    def test_manual_toggle_after_solo_expands_panel(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)
        assert mgr.solo_panel("grid")
        _process()
        assert mgr.is_panel_collapsed("folder")

        mgr.toggle_panel("folder")
        _process()

        assert mgr.is_panel_visible("folder")


class TestToggleEditMode:
    def test_toggle_in_edit_switches_to_locked(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        mgr.toggle_panel("viewer")
        _process()

        assert mgr.mode == MODE_LOCKED
        assert mgr.is_panel_collapsed("viewer")

    def test_toggle_collapsed_in_edit_switches_to_locked_and_expands(self, layout_env):
        mgr, win, panels = layout_env
        mgr.toggle_panel("viewer")
        _process()
        assert mgr.is_panel_collapsed("viewer")

        mgr.set_mode(MODE_EDIT)
        _process()

        mgr.toggle_panel("viewer")
        _process()

        assert mgr.mode == MODE_LOCKED
        assert mgr.is_panel_visible("viewer")


class TestToggleFloating:
    def test_toggle_floating_makes_dormant(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.toggle_panel("dyn")
        _process()

        assert not mgr.is_panel_visible("dyn")
        assert "dyn" in mgr.dormant_panels()
        entry = "dyn"
        assert floating_window_of(mgr, entry) is None

    def test_toggle_floating_preserves_position(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None

        mgr.toggle_panel("dyn")
        _process()

        assert last_floating_of(mgr, entry) is not None

    def test_toggle_floating_shows_and_hides(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        for _ in range(3):
            mgr.toggle_panel("dyn")
            _process()
            assert not mgr.is_panel_visible("dyn")
            mgr.toggle_panel("dyn")
            _process()
            assert mgr.is_panel_visible("dyn")

    def test_a_panel_floated_in_edit_mode_shows_again_at_the_first_toggle(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        dock_of(mgr, "viewer").setFloating(True)
        _process()

        mgr.toggle_panel("viewer")
        _process()
        assert "viewer" in mgr.dormant_panels()

        mgr.toggle_panel("viewer")
        _process()
        assert mgr.is_panel_visible("viewer")


class TestToggleDormant:
    def test_toggle_restores_dormant_as_floating(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.toggle_panel("dyn")
        _process()
        assert "dyn" in mgr.dormant_panels()

        mgr.toggle_panel("dyn")
        _process()

        assert mgr.is_panel_visible("dyn")
        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None

    def test_toggle_dormant_uses_last_floating_position(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.toggle_panel("dyn")
        _process()

        entry = "dyn"
        saved_fs = last_floating_of(mgr, entry)
        assert saved_fs is not None

        mgr.toggle_panel("dyn")
        _process()

        assert "dyn" in saved_tree(mgr).floating
        fs = saved_tree(mgr).floating["dyn"]
        assert fs.x == saved_fs.x
        assert fs.y == saved_fs.y

    def test_toggle_unknown_panel_is_noop(self, layout_env):
        mgr, win, panels = layout_env
        mgr.toggle_panel("nonexistent")

    def test_cascade_positioning_offsets_windows(self, layout_env):
        mgr, win, panels = layout_env
        _process()

        mgr.register("dyn_a", lambda: _make_panel("dyn_a"))
        mgr.register("dyn_b", lambda: _make_panel("dyn_b"))

        mgr.toggle_panel("dyn_a")
        _process()
        mgr.toggle_panel("dyn_b")
        _process()

        fs_a = saved_tree(mgr).floating["dyn_a"]
        fs_b = saved_tree(mgr).floating["dyn_b"]
        assert fs_a.x != fs_b.x or fs_a.y != fs_b.y


class TestDormantPanels:
    def test_dock_close_makes_dormant(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        entry = "viewer"
        assert dock_of(mgr, entry) is not None
        dock_of(mgr, entry).close()
        _process()

        assert "viewer" in mgr.dormant_panels()
        assert "viewer" not in set(saved_tree(mgr).docked_names())
        assert "viewer" not in saved_tree(mgr).floating

    def test_dock_close_preserves_last_floating(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        entry = "viewer"
        dock_of(mgr, entry).close()
        _process()

        assert last_floating_of(mgr, entry) is not None

    def test_floating_close_makes_dormant(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        entry = "dyn"
        floating_window_of(mgr, entry).close()
        _process()

        assert "dyn" in mgr.dormant_panels()
        assert last_floating_of(mgr, entry) is not None

    def test_dormant_panel_stays_registered(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        dock_of(mgr, "viewer").close()
        _process()

        assert "viewer" in mgr.panel_names()
        assert "viewer" in mgr.dormant_panels()

    def test_toggle_restores_closed_panel(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        dock_of(mgr, "viewer").close()
        _process()
        assert "viewer" in mgr.dormant_panels()

        mgr.toggle_panel("viewer")
        _process()

        assert mgr.is_panel_visible("viewer")
        assert "viewer" not in mgr.dormant_panels()


class TestSizeStability:
    def test_splitter_sizes_preserved_after_roundtrip(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        initial_sizes = _get_splitter_sizes(win)
        assert initial_sizes is not None
        assert len(initial_sizes) > 0

        mgr.set_mode(MODE_EDIT)
        _process(10)
        mgr.set_mode(MODE_LOCKED)
        _process(10)

        after_sizes = _get_splitter_sizes(win)
        assert after_sizes is not None
        assert len(after_sizes) == len(initial_sizes)
        for a, b in zip(initial_sizes, after_sizes):
            assert abs(a - b) <= max(a * 0.15, 20), f"Size drift: {a} -> {b}"

    def test_sizes_stable_across_many_switches(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        initial_sizes = _get_splitter_sizes(win)
        assert initial_sizes is not None

        for _ in range(4):
            mgr.set_mode(MODE_EDIT)
            _process(10)
            mgr.set_mode(MODE_LOCKED)
            _process(10)

        final_sizes = _get_splitter_sizes(win)
        assert final_sizes is not None
        for a, b in zip(initial_sizes, final_sizes):
            assert abs(a - b) <= max(a * 0.15, 20), f"Size drift over cycles: {a} -> {b}"


class TestSaveRestore:
    def test_restore_preserves_panels(self, layout_env):
        mgr, win, panels = layout_env
        _process()

        state = mgr.save_state()

        mgr.toggle_panel("viewer")
        _process()

        mgr.restore_state(state)
        _process()

        assert mgr.mode == MODE_LOCKED
        assert "viewer" in set(saved_tree(mgr).docked_names())

    def test_restore_in_edit_mode(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        state = mgr.save_state()
        assert state["mode"] == MODE_EDIT

        mgr.set_mode(MODE_LOCKED)
        _process()

        mgr.restore_state(state)
        _process()

        assert mgr.mode == MODE_EDIT
        for name in panels:
            assert mgr.is_panel_visible(name)

    def test_save_restore_collapsed(self, layout_env):
        mgr, win, panels = layout_env
        _process(10)

        mgr.toggle_panel("viewer")
        _process()
        assert mgr.is_panel_collapsed("viewer")

        state = mgr.save_state()
        mgr.toggle_panel("viewer")
        _process()
        assert not mgr.is_panel_collapsed("viewer")

        mgr.restore_state(state)
        _process()

        assert mgr.is_panel_collapsed("viewer")

    def test_save_restore_dormant_stays_dormant(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()
        dock_of(mgr, "viewer").close()
        _process()

        state = mgr.save_state()
        assert "viewer" in state.get("dormant", {})

        mgr.restore_state(state)
        _process()

        assert "viewer" in mgr.dormant_panels()
        assert "viewer" not in saved_tree(mgr).floating

    def test_save_add_close_restore_new_panel_stays_dormant(self, layout_env):
        mgr, win, panels = layout_env
        state = mgr.save_state()

        w = _make_panel("new_panel")
        _register_floating(mgr, "new_panel", w)
        _process()
        floating_window_of(mgr, "new_panel").close()
        _process()
        assert "new_panel" in mgr.dormant_panels()

        mgr.restore_state(state)
        _process()

        assert "new_panel" in mgr.dormant_panels()
        assert "new_panel" not in saved_tree(mgr).floating
        entry = "new_panel"
        assert dock_of(mgr, entry) is None
        assert floating_window_of(mgr, entry) is None

    def test_restore_registered_floating_panel(self, qtbot):
        win = QtWidgets.QMainWindow()
        win.resize(800, 600)
        qtbot.addWidget(win)
        mgr = LayoutManager(win)
        mgr.register("a", lambda: _make_panel("a"))
        mgr.register("b", lambda: _make_panel("b"))
        mgr.restore_state(
            {
                "mode": MODE_LOCKED,
                "tree": {
                    "root": {"type": "leaf", "panel": "a"},
                    "floating": {"b": {"x": 100, "y": 100, "width": 300, "height": 200}},
                },
            }
        )
        win.show()
        qtbot.waitExposed(win)

        assert mgr.is_panel_visible("a")
        assert "b" in saved_tree(mgr).floating
        win.close()

    def test_restore_alternates_between_docked_and_dormant(self, layout_env):
        mgr, win, panels = layout_env
        without_grid = {
            "mode": MODE_LOCKED,
            "tree": {
                "root": {
                    "type": "split",
                    "orientation": "vertical",
                    "children": [
                        {"type": "leaf", "panel": "folder"},
                        {"type": "leaf", "panel": "viewer"},
                    ],
                    "sizes": [400, 400],
                },
                "floating": {},
            },
            "dormant": {"grid": None},
        }

        for _ in range(3):
            mgr.restore_state(_DEFAULT_STATE)
            _process()
            assert mgr.is_panel_visible("grid")
            mgr.restore_state(without_grid)
            _process()
            assert "grid" in mgr.dormant_panels()


class TestEditModeDockBehavior:
    def test_edit_mode_creates_dock_widgets(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        for name in panels:
            entry = name
            assert dock_of(mgr, entry) is not None

    def test_locked_mode_clears_dock_widgets(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        for name in panels:
            entry = name
            assert dock_of(mgr, entry) is None

    def test_edit_mode_dd_float_creates_floating_dock(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        entry = "viewer"
        dock_of(mgr, entry).setFloating(True)
        _process()

        assert dock_of(mgr, entry) is not None
        assert dock_of(mgr, entry).isFloating()
        assert floating_window_of(mgr, entry) is None
        assert "viewer" in saved_tree(mgr).floating


class TestDockPositionSync:
    def test_tree_reinferred_on_every_edit_sync(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process(10)

        names_before = saved_tree(mgr).docked_names()
        assert set(names_before) == {"folder", "grid", "viewer"}

        names_after = saved_tree(mgr).docked_names()
        assert set(names_after) == {"folder", "grid", "viewer"}
        assert saved_tree(mgr).root is not None

    def test_rearranged_docks_reflected_in_tree(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process(10)

        folder_dock = dock_of(mgr, "folder")
        viewer_dock = dock_of(mgr, "viewer")
        assert folder_dock is not None
        assert viewer_dock is not None

        win.splitDockWidget(viewer_dock, folder_dock, QtCore.Qt.Horizontal)
        _process(10)

        names = saved_tree(mgr).docked_names()
        assert set(names) == {"folder", "grid", "viewer"}
        assert saved_tree(mgr).root is not None

    def test_rearranged_docks_reflected_in_splitter(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process(10)

        folder_dock = dock_of(mgr, "folder")
        viewer_dock = dock_of(mgr, "viewer")
        win.splitDockWidget(viewer_dock, folder_dock, QtCore.Qt.Horizontal)
        _process(10)

        mgr.set_mode(MODE_LOCKED)
        _process(10)

        assert root_splitter(win) is not None
        docked = saved_tree(mgr).docked_names()
        assert set(docked) == {"folder", "grid", "viewer"}

    def test_tree_structure_updated_after_split(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process(10)

        grid_dock = dock_of(mgr, "grid")
        viewer_dock = dock_of(mgr, "viewer")
        win.splitDockWidget(grid_dock, viewer_dock, QtCore.Qt.Vertical)
        _process(10)

        root = saved_tree(mgr).root
        assert root is not None
        assert isinstance(root, SplitNode)


class TestFloatingWindowZOrder:
    def test_floating_window_has_parent(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None
        assert floating_window_of(mgr, entry).parent() is win

    def test_floating_window_stays_on_top_after_mode_switch(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        mgr.set_mode(MODE_EDIT)
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()

        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None
        assert floating_window_of(mgr, entry).parent() is win


class TestRestoreGhostEntries:
    def test_restore_filters_unregistered_docked(self, layout_env):
        mgr, win, panels = layout_env

        state_dict = {
            "mode": MODE_LOCKED,
            "tree": {
                "root": {
                    "type": "split",
                    "orientation": "horizontal",
                    "children": [
                        {"type": "leaf", "panel": "folder"},
                        {"type": "leaf", "panel": "grid"},
                        {"type": "leaf", "panel": "viewer"},
                        {"type": "leaf", "panel": "ghost_panel"},
                    ],
                    "sizes": [100, 200, 300, 400],
                },
                "floating": {},
            },
        }

        mgr.restore_state(state_dict)
        _process()

        assert "ghost_panel" not in set(saved_tree(mgr).docked_names())

    def test_restore_filters_unregistered_floating(self, layout_env):
        mgr, win, panels = layout_env

        state_dict = {
            "mode": MODE_LOCKED,
            "tree": {
                "root": {
                    "type": "split",
                    "orientation": "horizontal",
                    "children": [
                        {"type": "leaf", "panel": "folder"},
                        {"type": "leaf", "panel": "grid"},
                        {"type": "leaf", "panel": "viewer"},
                    ],
                    "sizes": [100, 200, 300],
                },
                "floating": {
                    "ghost_float": {"x": 0, "y": 0, "width": 100, "height": 100},
                },
            },
        }

        mgr.restore_state(state_dict)
        _process()

        assert "ghost_float" not in saved_tree(mgr).floating

    def test_restore_filters_unregistered_collapsed(self, layout_env):
        mgr, win, panels = layout_env

        state_dict = {
            "mode": MODE_LOCKED,
            "tree": {
                "root": {
                    "type": "split",
                    "orientation": "horizontal",
                    "children": [
                        {"type": "leaf", "panel": "folder"},
                        {"type": "leaf", "panel": "grid"},
                        {"type": "leaf", "panel": "viewer"},
                    ],
                    "sizes": [100, 200, 300],
                },
                "floating": {},
                "collapsed": ["ghost_panel", "viewer"],
            },
        }

        mgr.restore_state(state_dict)
        _process()

        assert "ghost_panel" not in saved_tree(mgr).collapsed
        assert "viewer" in saved_tree(mgr).collapsed


class TestEditModeRebuild:
    def test_register_docked_in_edit_mode(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()

        w = _make_panel("dyn")
        _register_docked(mgr, "dyn", w)
        _process()

        entry = "dyn"
        assert dock_of(mgr, entry) is not None
        assert "dyn" in set(saved_tree(mgr).docked_names())


class TestRestoreDormantPanels:
    def test_extra_docked_panel_becomes_dormant_on_restore(self, layout_env):
        mgr, win, panels = layout_env
        state = mgr.save_state()
        _process()

        w = _make_panel("extra")
        _register_docked(mgr, "extra", w)
        _process()

        mgr.restore_state(state)
        _process()

        assert "extra" in mgr.dormant_panels()
        assert "extra" not in saved_tree(mgr).floating

    def test_extra_visible_floating_panel_stays_floating_on_restore(self, layout_env):
        mgr, win, panels = layout_env
        state = mgr.save_state()
        _process()

        w = _make_panel("extra")
        _register_floating(mgr, "extra", w)
        _process()

        mgr.restore_state(state)
        _process()

        assert "extra" in saved_tree(mgr).floating
        assert "extra" not in mgr.dormant_panels()

    def test_extra_collapsed_panel_becomes_dormant_on_restore(self, layout_env):
        mgr, win, panels = layout_env

        w = _make_panel("extra")
        _register_docked(mgr, "extra", w)
        _process()
        mgr.toggle_panel("extra")
        _process()
        assert mgr.is_panel_collapsed("extra")

        state_without_extra = {
            "mode": MODE_LOCKED,
            "tree": {
                "root": {
                    "type": "split",
                    "orientation": "horizontal",
                    "children": [
                        {"type": "leaf", "panel": "folder"},
                        {"type": "leaf", "panel": "grid"},
                        {"type": "leaf", "panel": "viewer"},
                    ],
                    "sizes": [100, 200, 300],
                },
                "floating": {},
                "collapsed": [],
            },
        }

        mgr.restore_state(state_without_extra)
        _process()

        assert "extra" in mgr.dormant_panels()
        assert "extra" not in saved_tree(mgr).floating
        assert not mgr.is_panel_collapsed("extra")

    def test_extra_dormant_panel_stays_dormant_on_restore(self, layout_env):
        mgr, win, panels = layout_env
        _process()

        w = _make_panel("extra")
        _register_floating(mgr, "extra", w)
        _process()

        mgr.toggle_panel("extra")
        _process()
        assert "extra" in mgr.dormant_panels()

        state_without_extra = {
            "mode": MODE_LOCKED,
            "tree": {
                "root": {
                    "type": "split",
                    "orientation": "horizontal",
                    "children": [
                        {"type": "leaf", "panel": "folder"},
                        {"type": "leaf", "panel": "grid"},
                        {"type": "leaf", "panel": "viewer"},
                    ],
                    "sizes": [100, 200, 300],
                },
                "floating": {},
                "collapsed": [],
            },
        }

        mgr.restore_state(state_without_extra)
        _process()

        assert "extra" in mgr.dormant_panels()
        assert "extra" not in saved_tree(mgr).floating

    def test_extra_visible_docked_panel_becomes_floating_in_edit_mode_restore(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()
        state = mgr.save_state()

        w = _make_panel("extra")
        _register_docked(mgr, "extra", w)
        _process()

        mgr.restore_state(state)
        _process()

        assert "extra" in saved_tree(mgr).floating
        assert "extra" not in mgr.dormant_panels()

    def test_extra_unshown_panel_stays_dormant_on_restore(self, layout_env):
        mgr, win, panels = layout_env
        state = mgr.save_state()
        _process()

        mgr.register("extra", lambda: _make_panel("extra"))

        mgr.restore_state(state)
        _process()

        assert "extra" in mgr.dormant_panels()
        assert "extra" not in saved_tree(mgr).floating

    def test_mode_changed_emitted_on_restore(self, layout_env, qtbot):
        mgr, win, panels = layout_env
        assert mgr.mode == MODE_LOCKED

        state = {
            "mode": MODE_EDIT,
            "tree": mgr.save_state()["tree"],
        }

        with qtbot.waitSignal(mgr.mode_changed, timeout=1000) as blocker:
            mgr.restore_state(state)
            _process()

        assert blocker.args == [MODE_EDIT]
        assert mgr.mode == MODE_EDIT

    def test_mode_changed_not_emitted_same_mode(self, layout_env, qtbot):
        mgr, win, panels = layout_env
        assert mgr.mode == MODE_LOCKED

        state = mgr.save_state()
        _process()

        signal_fired = []
        mgr.mode_changed.connect(lambda m: signal_fired.append(m))

        mgr.restore_state(state)
        _process()

        assert signal_fired == []


class TestClosableOption:
    def test_non_closable_toggle_from_visible_collapses(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("toolbar")
        mgr.register("toolbar", lambda: w, closable=False)
        _dock_panel(mgr, "toolbar")
        _process()

        assert mgr.is_panel_visible("toolbar")
        mgr.toggle_panel("toolbar")
        _process()
        assert mgr.is_panel_collapsed("toolbar")

        mgr.toggle_panel("toolbar")
        _process()
        assert mgr.is_panel_visible("toolbar")

    def test_non_closable_toggle_from_dormant_shows_panel(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("toolbar")
        mgr.register("toolbar", lambda: w, closable=False)
        _process()

        assert "toolbar" in mgr.dormant_panels()
        mgr.toggle_panel("toolbar")
        _process()
        assert "toolbar" in saved_tree(mgr).floating

    def test_non_closable_dock_close_event_blocked(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("toolbar")
        mgr.register("toolbar", lambda: w, closable=False)
        _dock_panel(mgr, "toolbar")
        _process()

        mgr.set_mode(MODE_EDIT)
        _process()

        entry = "toolbar"
        assert dock_of(mgr, entry) is not None
        features = dock_of(mgr, entry).features()
        assert not (features & QtWidgets.QDockWidget.DockWidgetClosable)

    def test_non_closable_floating_close_blocked(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("toolbar")
        mgr.register("toolbar", lambda: w, closable=False)
        mgr.toggle_panel("toolbar")
        _process()

        assert "toolbar" in saved_tree(mgr).floating
        mgr.toggle_panel("toolbar")
        _process()
        assert "toolbar" in saved_tree(mgr).floating


class TestDynamicToggleCommands:
    def test_toggle_command_id_slugifies_spaces(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("File Viewer")
        mgr.register("File Viewer", lambda: w)
        from wafer.qt.commands.command.core import CommandRegistry

        reg = CommandRegistry.instance()
        assert reg.has_command("panel.toggle_file_viewer")

    def test_a_given_command_id_toggles_the_panel_and_shows_its_name(self, layout_env):
        from wafer.qt.commands.command.context import CommandContext
        from wafer.qt.commands.command.core import CommandRegistry

        mgr, win, panels = layout_env
        w = _make_panel("Named")
        mgr.register("Named", lambda: w, command_id="panel.toggle_stable")
        reg = CommandRegistry.instance()
        reg.execute("panel.toggle_stable", ctx=CommandContext.build(source="test"))
        _process()

        assert mgr.is_panel_visible("Named")
        assert reg.get_command("panel.toggle_stable").meta.display == "Named"
        assert not reg.has_command("panel.toggle_named")

    def test_executing_toggle_command_collapses_panel(self, layout_env):
        from wafer.qt.commands.command.context import CommandContext
        from wafer.qt.commands.command.core import CommandRegistry

        mgr, win, panels = layout_env
        _process(10)

        CommandRegistry.instance().execute("panel.toggle_folder", ctx=CommandContext.build(source="test"))
        _process()

        assert mgr.is_panel_collapsed("folder")
        assert not mgr.is_panel_visible("folder")


class TestToggleCommandCheckable:
    def test_register_creates_checkable_command(self, layout_env):
        from wafer.qt.commands.command.core import CommandRegistry

        mgr, win, panels = layout_env
        cmd_id = "panel.toggle_folder"
        registry = CommandRegistry.instance()
        cmd_cls = registry.get_command(cmd_id)
        assert cmd_cls is not None
        assert cmd_cls.meta.checkable is True

    def test_resolver_returns_true_for_docked_panel(self, layout_env):
        from wafer.qt.commands.command.core import CommandRegistry

        mgr, win, panels = layout_env
        cmd_id = "panel.toggle_folder"
        cmd_cls = CommandRegistry.instance().get_command(cmd_id)
        assert cmd_cls.meta.checked is not None
        assert cmd_cls.meta.checked() is True

    def test_resolver_returns_true_for_collapsed_panel(self, layout_env):
        from wafer.qt.commands.command.core import CommandRegistry

        mgr, win, panels = layout_env
        _process(10)
        mgr.toggle_panel("viewer")
        _process()
        assert mgr.is_panel_collapsed("viewer")

        cmd_id = "panel.toggle_viewer"
        cmd_cls = CommandRegistry.instance().get_command(cmd_id)
        assert cmd_cls.meta.checked() is True

    def test_resolver_tracks_state_changes_dynamically(self, layout_env):
        from wafer.qt.commands.command.core import CommandRegistry

        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        cmd_id = "panel.toggle_dyn"
        cmd_cls = CommandRegistry.instance().get_command(cmd_id)
        assert cmd_cls.meta.checked() is True

        mgr.toggle_panel("dyn")
        _process()
        assert cmd_cls.meta.checked() is False

        mgr.toggle_panel("dyn")
        _process()
        assert cmd_cls.meta.checked() is True


class TestResetToDefault:
    def test_reset_relocates_default_external_floating(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        entry = "dyn"
        assert floating_window_of(mgr, entry) is not None
        floating_window_of(mgr, entry).setGeometry(5000, 5000, 400, 300)
        _process()

        mgr.reset_to_default(_DEFAULT_STATE)
        _process()

        assert floating_window_of(mgr, entry) is not None
        assert "dyn" in saved_tree(mgr).floating

        geo = win.geometry()
        fs = saved_tree(mgr).floating["dyn"]
        assert fs.x == geo.x() + geo.width() // 2 - 200
        assert fs.y == geo.y() + geo.height() // 2 - 150

    def test_reset_returns_floated_default_panel_to_dock(self, layout_env):
        mgr, win, panels = layout_env
        mgr.set_mode(MODE_EDIT)
        _process()
        dock_of(mgr, "viewer").close()
        _process()
        mgr.set_mode(MODE_LOCKED)
        _process()
        mgr.toggle_panel("viewer")
        _process()
        assert floating_window_of(mgr, "viewer") is not None
        assert "viewer" in saved_tree(mgr).floating

        mgr.reset_to_default(_DEFAULT_STATE)
        _process()

        assert floating_window_of(mgr, "viewer") is None
        assert "viewer" not in saved_tree(mgr).floating
        assert "viewer" in set(saved_tree(mgr).docked_names())
        assert mgr.is_panel_visible("viewer")

    def test_reset_clears_last_floating(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()
        floating_window_of(mgr, "dyn").setGeometry(5000, 5000, 400, 300)
        _process()

        mgr.toggle_panel("dyn")
        _process()
        assert last_floating_of(mgr, "dyn").x == 5000

        mgr.reset_to_default(_DEFAULT_STATE)
        _process()

        assert last_floating_of(mgr, "dyn") is None

    def test_reset_cascades_multiple_external_floating(self, layout_env):
        mgr, win, panels = layout_env
        wa = _make_panel("dyn_a")
        wb = _make_panel("dyn_b")
        _register_floating(mgr, "dyn_a", wa)
        _register_floating(mgr, "dyn_b", wb)
        _process()

        mgr.reset_to_default(_DEFAULT_STATE)
        _process()

        assert "dyn_a" in saved_tree(mgr).floating
        assert "dyn_b" in saved_tree(mgr).floating
        fa = saved_tree(mgr).floating["dyn_a"]
        fb = saved_tree(mgr).floating["dyn_b"]
        assert (fa.x, fa.y) != (fb.x, fb.y)

    def test_reset_keeps_main_window_geometry(self, layout_env):
        mgr, win, panels = layout_env
        w = _make_panel("dyn")
        _register_floating(mgr, "dyn", w)
        _process()

        before = win.geometry()
        mgr.reset_to_default(_DEFAULT_STATE)
        _process()
        after = win.geometry()

        assert before == after


class TestResetFloatingPositions:
    def _cascade_origin(self, win, step=0):
        geo = win.geometry()
        cx = geo.x() + geo.width() // 2 - 200 + step * 30
        cy = geo.y() + geo.height() // 2 - 150 + step * 30
        return cx, cy

    def test_reposition_keeps_size(self, layout_env):
        mgr, win, panels = layout_env
        _register_floating(mgr, "dyn", _make_panel("dyn"))
        _process()

        entry = "dyn"
        floating_window_of(mgr, entry).setGeometry(5000, 5000, 640, 480)
        _process()
        before = floating_window_of(mgr, entry).geometry()

        count = mgr.reset_floating_positions()
        _process()

        assert count == 1
        fs = saved_tree(mgr).floating["dyn"]
        assert (fs.x, fs.y) == self._cascade_origin(win)
        assert (fs.width, fs.height) == (before.width(), before.height())

    def test_cascade_multiple_distinct_positions(self, layout_env):
        mgr, win, panels = layout_env
        _register_floating(mgr, "dyn_a", _make_panel("dyn_a"))
        _register_floating(mgr, "dyn_b", _make_panel("dyn_b"))
        _process()

        mgr.reset_floating_positions()
        _process()

        fa = saved_tree(mgr).floating["dyn_a"]
        fb = saved_tree(mgr).floating["dyn_b"]
        assert (fa.x, fa.y) != (fb.x, fb.y)

    def test_dormant_position_reset_keeps_size(self, layout_env):
        mgr, win, panels = layout_env
        _register_floating(mgr, "dyn", _make_panel("dyn"))
        _process()
        floating_window_of(mgr, "dyn").setGeometry(5000, 5000, 640, 480)
        _process()

        mgr.toggle_panel("dyn")
        _process()
        lf_before = last_floating_of(mgr, "dyn")
        assert lf_before is not None

        count = mgr.reset_floating_positions()
        _process()

        assert count == 1
        lf = last_floating_of(mgr, "dyn")
        assert (lf.x, lf.y) == self._cascade_origin(win)
        assert (lf.width, lf.height) == (lf_before.width, lf_before.height)

    def test_no_floating_returns_zero(self, layout_env):
        mgr, win, panels = layout_env
        _process()

        assert mgr.reset_floating_positions() == 0

    def test_docked_tree_unchanged(self, layout_env):
        mgr, win, panels = layout_env
        _register_floating(mgr, "dyn", _make_panel("dyn"))
        _process()

        before_docked = set(saved_tree(mgr).docked_names())
        before_sizes = _get_splitter_sizes(win)

        mgr.reset_floating_positions()
        _process()

        assert set(saved_tree(mgr).docked_names()) == before_docked
        assert _get_splitter_sizes(win) == before_sizes


class TestSingleDockedPanel:
    def test_only_docked_panel_regains_width_after_collapse(self, qtbot):
        win = QtWidgets.QMainWindow()
        win.resize(800, 600)
        qtbot.addWidget(win)
        win.show()
        qtbot.waitExposed(win)
        mgr = LayoutManager(win)
        mgr.register("grid", lambda: _make_panel("grid"))
        mgr.restore_state({"mode": MODE_LOCKED, "tree": {"root": {"type": "leaf", "panel": "grid"}, "floating": {}}})
        _process(10)

        mgr.toggle_panel("grid")
        _process()
        assert _get_splitter_sizes(win) == [0]

        mgr.toggle_panel("grid")
        _process()
        assert _get_splitter_sizes(win)[0] > 0
        assert mgr.is_panel_visible("grid")


class TestNonClosableFloatingWindow:
    def test_close_button_keeps_the_window_open(self, layout_env):
        mgr, win, panels = layout_env
        mgr.register("toolbar", lambda: _make_panel("toolbar"), closable=False)
        mgr.toggle_panel("toolbar")
        _process()
        floating = floating_window_of(mgr, "toolbar")

        floating.close()
        _process()

        assert floating.isVisible()
        assert floating_window_of(mgr, "toolbar") is floating
        assert "toolbar" in saved_tree(mgr).floating

    def test_closable_floating_window_closes_to_dormant(self, layout_env):
        mgr, win, panels = layout_env
        mgr.register("extra", lambda: _make_panel("extra"))
        mgr.toggle_panel("extra")
        _process()

        floating_window_of(mgr, "extra").close()
        _process()

        assert floating_window_of(mgr, "extra") is None
        assert "extra" in mgr.dormant_panels()

    def test_shutdown_closes_non_closable_window(self, layout_env):
        mgr, win, panels = layout_env
        mgr.register("toolbar", lambda: _make_panel("toolbar"), closable=False)
        mgr.toggle_panel("toolbar")
        _process()
        floating = floating_window_of(mgr, "toolbar")

        mgr.close_floating_windows()
        _process()

        assert not floating.isVisible()


class TestEditModeFloatingButtons:
    def test_restored_floating_dock_can_be_minimized_and_maximized(self, qtbot, layout_env):
        mgr, win, panels = layout_env
        state = {"mode": MODE_EDIT, "tree": saved_tree(mgr).to_dict()}
        state["tree"]["floating"]["extra"] = {"x": win.x() + 50, "y": win.y() + 50, "width": 300, "height": 200}
        mgr.register("extra", lambda: _make_panel("extra"))

        mgr.restore_state(state)

        dock = dock_of(mgr, "extra")
        flags = QtCore.Qt.WindowMinimizeButtonHint | QtCore.Qt.WindowMaximizeButtonHint
        qtbot.waitUntil(lambda: dock.windowFlags() & flags == flags)
        assert dock.isFloating() and dock.isVisible()
        assert dock.geometry() == QtCore.QRect(win.x() + 50, win.y() + 50, 300, 200)


class TestMaximizedFloating:
    def _maximize(self, qtbot, mgr, win, name, mode):
        mgr.set_mode(mode)
        _register_floating(mgr, name, _make_panel(name))
        window = mgr.panel_widget(name).window()
        normal = QtCore.QRect(win.x() + 40, win.y() + 60, 320, 240)
        window.setGeometry(normal)
        window.showMaximized()
        qtbot.waitUntil(window.isMaximized)
        return normal

    def _assert_maximized(self, qtbot, mgr, name, normal):
        window = mgr.panel_widget(name).window()
        qtbot.waitUntil(lambda: window.isMaximized() and window.isVisible())
        assert window.normalGeometry() == normal

    @pytest.mark.parametrize("mode", [MODE_LOCKED, MODE_EDIT])
    def test_save_keeps_the_normal_geometry_and_maximized(self, qtbot, layout_env, mode):
        mgr, win, panels = layout_env
        normal = self._maximize(qtbot, mgr, win, "extra", mode)

        state = mgr.save_state()

        assert state["tree"]["floating"]["extra"] == {"x": normal.x(), "y": normal.y(), "width": 320, "height": 240, "maximized": True}

    @pytest.mark.parametrize("mode", [MODE_LOCKED, MODE_EDIT])
    def test_restore_shows_the_panel_maximized(self, qtbot, layout_env, mode):
        mgr, win, panels = layout_env
        normal = self._maximize(qtbot, mgr, win, "extra", mode)
        state = mgr.save_state()

        mgr.restore_state(state)

        self._assert_maximized(qtbot, mgr, "extra", normal)

    @pytest.mark.parametrize(("start", "target"), [(MODE_EDIT, MODE_LOCKED), (MODE_LOCKED, MODE_EDIT)])
    def test_mode_switch_keeps_the_panel_maximized(self, qtbot, layout_env, start, target):
        mgr, win, panels = layout_env
        normal = self._maximize(qtbot, mgr, win, "extra", start)

        mgr.set_mode(target)

        self._assert_maximized(qtbot, mgr, "extra", normal)

    @pytest.mark.parametrize("mode", [MODE_LOCKED, MODE_EDIT])
    def test_reopened_panel_comes_back_maximized(self, qtbot, layout_env, mode):
        mgr, win, panels = layout_env
        normal = self._maximize(qtbot, mgr, win, "extra", mode)
        mgr.toggle_panel("extra")
        state = mgr.save_state()
        assert state["dormant"]["extra"]["maximized"] is True
        mgr.restore_state(state)

        mgr.toggle_panel("extra")

        self._assert_maximized(qtbot, mgr, "extra", normal)

    def test_docking_while_maximized_then_floating_saves_the_normal_size(self, qtbot, layout_env):
        mgr, win, panels = layout_env
        normal = self._maximize(qtbot, mgr, win, "extra", MODE_EDIT)
        dock = dock_of(mgr, "extra")
        qtbot.waitUntil(lambda: dock.width() > normal.width())

        dock.setFloating(False)
        qtbot.waitUntil(lambda: not dock.isFloating())
        dock.setFloating(True)
        qtbot.waitUntil(dock.isFloating)

        state = mgr.save_state()
        assert state["tree"]["floating"]["extra"] == {"x": normal.x(), "y": normal.y(), "width": 320, "height": 240, "maximized": False}

    def test_reset_positions_restores_the_window_to_normal(self, qtbot, layout_env):
        mgr, win, panels = layout_env
        self._maximize(qtbot, mgr, win, "extra", MODE_LOCKED)

        mgr.reset_floating_positions()

        window = mgr.panel_widget("extra").window()
        qtbot.waitUntil(lambda: not window.isMaximized())
        fs = saved_tree(mgr).floating["extra"]
        assert (fs.width, fs.height, fs.maximized) == (320, 240, False)
        assert window.geometry() == QtCore.QRect(fs.x, fs.y, fs.width, fs.height)


class TestRegister:
    def test_second_register_with_the_same_name_keeps_the_first(self, layout_env):
        mgr, win, panels = layout_env
        mgr.register("grid", lambda: _make_panel("other"))

        assert mgr.panel_widget("grid") is panels["grid"]
        assert panels["grid"].isVisible()

    def test_panel_registered_after_restore_starts_dormant(self, layout_env):
        mgr, win, panels = layout_env
        created = []
        mgr.register("late", lambda: created.append("late") or _make_panel("late"))

        assert "late" in mgr.dormant_panels()
        assert created == []

    def test_first_shown_floating_panel_is_centered_at_the_default_size(self, layout_env):
        from wafer.qt.layout.dock import floating_size

        mgr, win, panels = layout_env
        _register_floating(mgr, "late", _make_panel("late"))
        _process()

        fs = saved_tree(mgr).floating["late"]
        center = win.geometry().center()
        assert (fs.width, fs.height) == floating_size()
        assert abs(fs.x + fs.width // 2 - center.x()) <= 1
        assert abs(fs.y + fs.height // 2 - center.y()) <= 1


class TestShowsNotices:
    def test_panels_accept_notices_unless_registered_otherwise(self, layout_env):
        mgr, win, panels = layout_env
        bar = _make_panel("bar")
        mgr.register("bar", lambda: bar, shows_notices=False)
        _dock_panel(mgr, "bar")
        _process()

        assert bar.property("layout_panel_name") == "bar"
        assert bar.property("shows_notices") is False
        assert panels["grid"].property("shows_notices") is True
