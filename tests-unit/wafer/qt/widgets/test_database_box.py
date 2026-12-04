import shiboken6
from PySide6 import QtGui

from wafer.qt.widgets import database_box
from wafer.qt.widgets.database_box import DatabaseBox


def items(box):
    return [(box.itemText(i), box.model().item(i).isEnabled()) for i in range(box.count())]


def test_reload_lists_databases_and_keeps_the_current_one(qtbot, monkeypatch):
    monkeypatch.setattr(database_box, "list_data_db_names", lambda: ["b", "a"])
    box = DatabaseBox()
    qtbot.addWidget(box)
    box.show_quietly("gone")
    box.reload()
    assert [name for name, _ in items(box)] == ["a", "b", "gone"]
    assert box.currentText() == "gone"


def test_can_open_disables_items(qtbot, monkeypatch):
    monkeypatch.setattr(database_box, "list_data_db_names", lambda: ["a", "b"])
    box = DatabaseBox(can_open=lambda name: name == "a")
    qtbot.addWidget(box)
    box.reload()
    assert items(box) == [("a", True), ("b", False)]


def test_without_can_open_every_item_is_enabled(qtbot, monkeypatch):
    monkeypatch.setattr(database_box, "list_data_db_names", lambda: ["a", "b"])
    box = DatabaseBox()
    qtbot.addWidget(box)
    box.reload()
    assert items(box) == [("a", True), ("b", True)]


def test_reload_leaves_no_live_wrapper_of_a_removed_row(qtbot, monkeypatch):
    monkeypatch.setattr(database_box, "list_data_db_names", lambda: ["a", "b"])
    box = DatabaseBox(can_open=lambda name: name == "a")
    qtbot.addWidget(box)
    box.reload()
    wrappers = [box.model().item(i) for i in range(box.count())]
    box.reload()
    assert not any(shiboken6.isValid(item) for item in wrappers)
    assert items(box) == [("a", True), ("b", False)]


def test_add_name_makes_the_same_row_as_add_item(qtbot):
    plain = DatabaseBox()
    qtbot.addWidget(plain)
    plain.addItem("x")
    plain.model().appendRow(QtGui.QStandardItem("y"))
    plain.add_name("x")
    plain.add_name("y")
    assert [plain.itemText(i) for i in range(4)] == ["x", "y", "x", "y"]
    assert plain.itemData(0) == plain.itemData(2)
    assert plain.itemData(1) == plain.itemData(3)
    assert plain.model().item(0).flags() == plain.model().item(2).flags()
    assert plain.model().item(1).flags() == plain.model().item(3).flags()
    assert plain.currentIndex() == 0
