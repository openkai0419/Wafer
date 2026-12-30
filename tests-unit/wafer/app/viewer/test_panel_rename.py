import copy
import os

import pytest
from PySide6 import QtWidgets

from wafer.app.viewer import workspace_launch
from wafer.app.viewer.panel_rename import rename_saved_panels
from wafer.core.platform import workspace_lock
from wafer.core.store.workspace import UIPreset, WindowSlot, WorkspaceStore
from wafer.qt.layout.manager import LayoutManager

FLOATING = {"x": 40, "y": 50, "width": 300, "height": 200, "maximized": False}


def layout(grid, viewer, meta):
    return {
        "mode": "locked",
        "tree": {
            "root": {
                "type": "split",
                "orientation": "horizontal",
                "children": [
                    {
                        "type": "split",
                        "orientation": "vertical",
                        "children": [{"type": "leaf", "panel": "Search"}, {"type": "leaf", "panel": viewer}],
                        "sizes": [100, 500],
                    },
                    {"type": "leaf", "panel": grid},
                ],
                "sizes": [700, 300],
            },
            "floating": {meta: FLOATING},
            "collapsed": [],
        },
        "dormant": {"Log": None},
    }


OLD = layout("Grid View", "Content Viewer", "Meta Viewer")
NEW = layout("GridViewer", "FileViewer", "MetaViewer")


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = WorkspaceStore(path=str(tmp_path / "workspace.json"))
    monkeypatch.setattr(WorkspaceStore, "_instance", store)
    monkeypatch.setattr(workspace_lock, "resolve_temp_path", lambda name: str(tmp_path / name))
    return store


def ui_with(state):
    return {"window_state": {"geometry": "x"}, "component_states": {"layout": copy.deepcopy(state), "grid": {"zoom_ratio": 2}}}


def test_layouts_of_windows_and_presets_get_the_new_names(store):
    store.save_slot(WindowSlot(slot_id="s1", name="Grid View", ui=ui_with(OLD), path={"selected": ["Grid View"]}))
    store.save_preset(UIPreset(preset_id="p1", name="Meta Viewer", **ui_with(OLD)))
    rename_saved_panels(store)
    slot, preset = store.get_slot("s1"), store.get_preset(UIPreset, "p1")
    assert (slot.name, slot.ui, slot.path) == ("Grid View", ui_with(NEW), {"selected": ["Grid View"]})
    assert (preset.name, preset.window_state, preset.component_states) == ("Meta Viewer", *ui_with(NEW).values())


def test_collapsed_and_closed_panels_get_the_new_names(store):
    state = {"mode": "locked", "tree": {"root": None, "floating": {}, "collapsed": ["Grid View"]}, "dormant": {"Meta Viewer": FLOATING, "Content Viewer": None}}
    store.save_slot(WindowSlot(slot_id="s1", ui=ui_with(state)))
    rename_saved_panels(store)
    saved = store.get_slot("s1").ui["component_states"]["layout"]
    assert saved["tree"]["collapsed"] == ["GridViewer"]
    assert saved["dormant"] == {"MetaViewer": FLOATING, "FileViewer": None}


def test_a_store_with_the_new_names_is_not_written(store):
    store.save_slot(WindowSlot(slot_id="s1", ui=ui_with(NEW)))
    store.save_slot(WindowSlot(slot_id="empty"))
    store.save_preset(UIPreset(preset_id="p1"))
    os.utime(store.path, (1, 1))
    rename_saved_panels(store)
    assert os.path.getmtime(store.path) == 1


def test_no_store_file_is_created(store):
    rename_saved_panels(store)
    assert not os.path.exists(store.path)


def test_a_window_saved_under_the_old_names_opens_with_its_panels_in_place(store, qtbot):
    store.save_slot(WindowSlot(slot_id="s1", ui=ui_with(OLD)))
    workspace_launch.claim_workspace("s1").release()

    window = QtWidgets.QMainWindow()
    window.resize(1000, 600)
    qtbot.addWidget(window)
    manager = LayoutManager(window)
    for name in ("Search", "GridViewer", "FileViewer", "MetaViewer", "Log"):
        manager.register(name, QtWidgets.QWidget)
    window.show()
    manager.restore_state(store.get_slot("s1").ui["component_states"]["layout"])

    def panels(node):
        return node["panel"] if node["type"] == "leaf" else (node["orientation"], [panels(child) for child in node["children"]])

    tree = manager.save_state()["tree"]
    assert panels(tree["root"]) == panels(NEW["tree"]["root"])
    left, right = tree["root"]["sizes"]
    assert left / right == pytest.approx(7 / 3, rel=0.05)
    assert list(tree["floating"]) == ["MetaViewer"]
    assert manager.dormant_panels() == ["Log"]
    manager.close_floating_windows()
