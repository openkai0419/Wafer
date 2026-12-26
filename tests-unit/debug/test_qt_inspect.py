import sys
import types
import warnings

import pytest
from PySide6 import QtCore, QtGui, QtWidgets

from debug import qt_inspect
from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.binding.mouse.manager import MouseStateManager
from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.command.core import CommandMeta, CommandParam, CommandRegistry, RegisteredCommand
from wafer.qt.commands.command.require import require

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def make_rename_dialog() -> QtWidgets.QDialog:
    dialog = QtWidgets.QDialog()
    dialog.setWindowTitle("Rename")
    layout = QtWidgets.QFormLayout(dialog)
    layout.addRow(QtWidgets.QLabel("Pick a new name"))
    edit = QtWidgets.QLineEdit()
    edit.setObjectName("name")
    edit.setPlaceholderText("New name")
    layout.addRow("Name", edit)
    buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addRow(buttons)
    return dialog


@pytest.fixture
def window(qtbot):
    win = QtWidgets.QWidget()
    win.setObjectName("panel")
    win.setWindowTitle("Debug Panel")
    layout = QtWidgets.QVBoxLayout(win)
    edit = QtWidgets.QLineEdit()
    edit.setObjectName("query")
    edit.setPlaceholderText("Search")
    button = QtWidgets.QPushButton("&Go")
    layout.addWidget(edit)
    layout.addWidget(button)
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    yield win
    win.close()


def test_modal_input_and_click_during_exec(qtbot):
    dialog = make_rename_dialog()
    QtCore.QTimer.singleShot(0, lambda: (qt_inspect.modal_input("name", "typed"), qt_inspect.modal_click("OK")))
    assert dialog.exec() == 1 and dialog.findChild(QtWidgets.QLineEdit).text() == "typed"


def test_modal_input_finds_the_field_by_its_form_label(qtbot):
    dialog = make_rename_dialog()
    dialog.findChild(QtWidgets.QLineEdit).setText("old")
    QtCore.QTimer.singleShot(0, lambda: (qt_inspect.modal_input("Name", "new"), qt_inspect.modal_click("OK")))
    assert dialog.exec() == 1
    assert dialog.findChild(QtWidgets.QLineEdit).text() == "new"


def test_modal_state_describes_the_open_dialog(qtbot):
    dialog = make_rename_dialog()
    seen = []
    QtCore.QTimer.singleShot(0, lambda: (seen.append(qt_inspect.modal_state()), qt_inspect.modal_click("Cancel")))
    assert dialog.exec() == 0
    state = seen[0]
    assert state["title"] == "Rename"
    assert state["class"] == "QDialog"
    assert "Pick a new name" in state["labels"]
    assert {"object_name": "name", "class": "QLineEdit", "text": "", "placeholder": "New name"} in state["fields"]
    assert {"text": "OK", "enabled": True, "checked": None} in state["buttons"]


def test_modal_state_tells_two_modals_with_the_same_title_apart(qtbot):
    first, second = make_rename_dialog(), make_rename_dialog()
    states = []
    try:
        for dialog in (first, second):
            qtbot.addWidget(dialog)
            dialog.setWindowModality(QtCore.Qt.ApplicationModal)
            dialog.show()
            qtbot.waitUntil(lambda d=dialog: QtWidgets.QApplication.activeModalWidget() is d)
            states.append(qt_inspect.modal_state())
            assert qt_inspect.modal_state()["id"] == states[-1]["id"]
    finally:
        second.close()
        first.close()
    assert [s["title"] for s in states] == ["Rename", "Rename"]
    assert states[0]["id"] != states[1]["id"]


def test_modal_state_is_none_without_a_modal(qtbot):
    assert qt_inspect.modal_state() is None


def test_modal_click_reports_an_unknown_button(qtbot):
    dialog = make_rename_dialog()
    errors = []

    def attempt():
        try:
            qt_inspect.modal_click("Apply")
        except LookupError as e:
            errors.append(str(e))
        qt_inspect.modal_click("Cancel")

    QtCore.QTimer.singleShot(0, attempt)
    assert dialog.exec() == 0
    assert errors and "Apply" in errors[0]


def test_modal_click_without_a_modal_raises(qtbot):
    with pytest.raises(LookupError):
        qt_inspect.modal_click("OK")


def activate(window: QtWidgets.QWidget) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        QtWidgets.QApplication.setActiveWindow(window)


@pytest.fixture
def menu_over_dialog(qtbot):
    dialog = make_rename_dialog()
    qtbot.addWidget(dialog)
    dialog.setWindowModality(QtCore.Qt.ApplicationModal)
    dialog.show()
    activate(dialog)
    dialog.findChild(QtWidgets.QLineEdit).setFocus()
    menu = QtWidgets.QMenu(dialog)
    menu.triggered_texts = []
    for text in ("First", "Second"):
        menu.addAction(text, lambda t=text: menu.triggered_texts.append(t))
    menu.popup(dialog.mapToGlobal(QtCore.QPoint(10, 10)))
    qtbot.waitUntil(lambda: QtWidgets.QApplication.activePopupWidget() is menu)
    yield dialog, menu
    menu.close()
    dialog.close()


def test_modal_state_describes_a_menu_opened_over_a_dialog(qtbot, menu_over_dialog):
    _, menu = menu_over_dialog
    state = qt_inspect.modal_state()
    assert state["class"] == "QMenu"
    assert [b["text"] for b in state["buttons"]] == ["First", "Second"]


def test_modal_state_names_an_open_menu_by_its_title(qtbot):
    """A menu has no window title; a submenu is told apart by the title of the item that opens it."""
    menu = QtWidgets.QMenu("&Process")
    qtbot.addWidget(menu)
    menu.addAction("Quit")
    menu.popup(QtCore.QPoint(10, 10))
    qtbot.waitUntil(lambda: QtWidgets.QApplication.activePopupWidget() is menu)
    assert qt_inspect.modal_state()["title"] == "Process"
    menu.close()


def test_widget_tree_lists_the_items_of_a_menu_with_their_boxes(qtbot, menu_over_dialog):
    _, menu = menu_over_dialog
    menu.addSeparator()
    [node] = [n for n in qt_inspect.widget_tree(None, 1) if n["class"] == "QMenu"]
    items = [child for child in node["children"] if child["class"] == "QAction"]
    assert [item["text"] for item in items] == ["First", "Second"]
    first = menu.actionGeometry(menu.actions()[0])
    assert items[0]["geometry"] == [first.x(), first.y(), first.width(), first.height()]
    assert all(item["visible"] and item["children"] == [] for item in items)


def test_modal_click_picks_an_item_of_a_menu_opened_over_a_dialog(qtbot, menu_over_dialog):
    dialog, menu = menu_over_dialog
    qt_inspect.modal_click("Second")
    qtbot.waitUntil(lambda: menu.triggered_texts == ["Second"])
    assert dialog.isVisible()


def test_screenshot_shows_a_menu_opened_over_a_dialog(qtbot, menu_over_dialog):
    _, menu = menu_over_dialog
    image = QtGui.QImage.fromData(qt_inspect.screenshot(None))
    assert image.size() == menu.grab().size()


def test_escape_closes_a_menu_opened_over_a_dialog_and_keeps_the_dialog(qtbot, menu_over_dialog):
    dialog, menu = menu_over_dialog
    assert QtWidgets.QApplication.focusWidget() is dialog.findChild(QtWidgets.QLineEdit)
    qt_inspect.key(None, "Escape")
    qtbot.waitUntil(lambda: not menu.isVisible())
    assert dialog.isVisible() and QtWidgets.QApplication.activeModalWidget() is dialog


def test_keys_reach_an_open_combo_box_popup_in_a_dialog(qtbot):
    dialog = make_rename_dialog()
    qtbot.addWidget(dialog)
    combo = QtWidgets.QComboBox()
    combo.addItems(["one", "two", "three"])
    dialog.layout().insertRow(0, "Pick", combo)
    dialog.setWindowModality(QtCore.Qt.ApplicationModal)
    dialog.show()
    activate(dialog)
    combo.setFocus()
    assert QtWidgets.QApplication.focusWidget() is combo
    combo.showPopup()
    qtbot.waitUntil(lambda: QtWidgets.QApplication.activePopupWidget() is not None)
    try:
        qt_inspect.key(None, "Down")
        qt_inspect.key(None, "Return")
        qtbot.waitUntil(lambda: QtWidgets.QApplication.activePopupWidget() is None)
        assert combo.currentText() == "two" and dialog.isVisible()
    finally:
        dialog.close()


def test_screenshot_returns_png(qtbot, window):
    assert qt_inspect.screenshot(None)[:8] == PNG_SIGNATURE


def test_screenshot_of_a_named_widget(qtbot, window):
    assert qt_inspect.screenshot("query")[:8] == PNG_SIGNATURE
    assert qt_inspect.screenshot("Debug Panel")[:8] == PNG_SIGNATURE


def test_unknown_target_raises(qtbot, window):
    with pytest.raises(LookupError, match="no-such-widget"):
        qt_inspect.screenshot("no-such-widget")


def test_screenshot_downscales_to_max_side(qtbot, window):
    window.resize(400, 300)
    qtbot.waitUntil(lambda: window.width() == 400)
    image = QtGui.QImage.fromData(qt_inspect.screenshot(None, max_side=100))
    assert (image.width(), image.height()) == (100, 75)


def test_screenshot_does_not_upscale_a_small_widget(qtbot, window):
    edit = window.findChild(QtWidgets.QLineEdit)
    image = QtGui.QImage.fromData(qt_inspect.screenshot("query"))
    assert image.width() == edit.grab().width()


def test_screenshot_rejects_a_non_positive_max_side(qtbot, window):
    with pytest.raises(ValueError):
        qt_inspect.screenshot(None, max_side=0)


def test_click_by_button_text(qtbot, window):
    clicked = []
    window.findChild(QtWidgets.QPushButton).clicked.connect(lambda: clicked.append(True))
    result = qt_inspect.click("Go")
    assert result["class"] == "QPushButton" and result["deferred"] is True
    assert clicked == []
    qtbot.waitUntil(lambda: clicked == [True])


def test_inputs_behind_a_modal_are_blocked(qtbot, window):
    clicked = []
    window.findChild(QtWidgets.QPushButton).clicked.connect(lambda: clicked.append(True))
    dialog = make_rename_dialog()
    errors = []

    def attempt():
        for action in (lambda: qt_inspect.click("Go"), lambda: qt_inspect.type_text("Search", "x"), lambda: qt_inspect.key("query", "A")):
            try:
                action()
            except LookupError as e:
                errors.append(str(e))
        qt_inspect.modal_click("Cancel")

    QtCore.QTimer.singleShot(0, attempt)
    assert dialog.exec() == 0
    assert len(errors) == 3 and all("blocked by modal 'Rename'" in error for error in errors)
    assert clicked == []
    assert window.findChild(QtWidgets.QLineEdit).text() == ""


def test_click_inside_the_modal_is_allowed(qtbot, window):
    dialog = make_rename_dialog()
    results = []
    QtCore.QTimer.singleShot(0, lambda: results.append(qt_inspect.click("OK")))
    assert dialog.exec() == 1
    assert results[0]["deferred"] is True


def test_modal_input_toggles_a_checkbox_after_replying(qtbot):
    dialog = make_rename_dialog()
    checkbox = QtWidgets.QCheckBox("Enabled")
    dialog.layout().insertRow(0, checkbox)
    seen = []

    def drive():
        seen.append(qt_inspect.modal_input("Enabled", "true"))
        seen.append(checkbox.isChecked())
        qt_inspect.modal_click("OK")

    QtCore.QTimer.singleShot(0, drive)
    assert dialog.exec() == 1
    assert seen[0]["deferred"] is True and seen[1] is False
    assert checkbox.isChecked()


@pytest.fixture
def twins(qtbot, window):
    layout = window.layout()
    for widget in (QtWidgets.QLabel("Same"), QtWidgets.QPushButton("Same"), QtWidgets.QPushButton("Twin"), QtWidgets.QPushButton("Twin")):
        layout.addWidget(widget)
    qtbot.waitUntil(lambda: all(w.isVisible() for w in window.findChildren(QtWidgets.QPushButton)))
    return window


def test_text_matching_several_widgets_is_ambiguous(qtbot, twins):
    with pytest.raises(qt_inspect.AmbiguousTargetError, match="QLabel.*QPushButton"):
        qt_inspect.get_property("Same", "text")
    with pytest.raises(qt_inspect.AmbiguousTargetError, match="Twin"):
        qt_inspect.click("Twin")


def test_click_prefers_a_button_over_a_label_with_the_same_text(qtbot, twins):
    assert qt_inspect.click("Same")["class"] == "QPushButton"


def test_type_text_and_key(qtbot, window):
    edit = window.findChild(QtWidgets.QLineEdit)
    qt_inspect.type_text("Search", "abc")
    assert edit.text() == "abc"
    qt_inspect.key("query", "Backspace")
    qtbot.waitUntil(lambda: edit.text() == "ab")


@pytest.mark.parametrize("text", ["テスト", "猫 cat 犬", "café", "😀", "ｱ　全角"])
def test_type_text_types_text_qtest_cannot_map_to_keys(qtbot, window, text):
    edit = window.findChild(QtWidgets.QLineEdit)
    edited = []
    edit.textEdited.connect(edited.append)
    qt_inspect.type_text("Search", text)
    assert edit.text() == text
    assert edited[-1] == text


@pytest.mark.parametrize("field", [QtWidgets.QPlainTextEdit, QtWidgets.QTextEdit])
def test_type_text_reaches_multiline_fields(qtbot, window, field):
    edit = field()
    edit.setPlaceholderText("Notes")
    window.layout().addWidget(edit)
    edit.show()
    qtbot.waitExposed(edit)
    qt_inspect.type_text("Notes", "メモ abc")
    assert edit.toPlainText() == "メモ abc"


@pytest.mark.parametrize("text", ["a\nb", "\x00", "tab\there", "\x7f"])
def test_type_text_refuses_control_characters_before_typing(qtbot, window, text):
    edit = window.findChild(QtWidgets.QLineEdit)
    with pytest.raises(ValueError, match="key"):
        qt_inspect.type_text("Search", text)
    assert edit.text() == ""


def test_modal_input_types_japanese(qtbot):
    dialog = make_rename_dialog()
    dialog.findChild(QtWidgets.QLineEdit).setText("old")
    QtCore.QTimer.singleShot(0, lambda: (qt_inspect.modal_input("name", "新しい名前"), qt_inspect.modal_click("OK")))
    assert dialog.exec() == 1
    assert dialog.findChild(QtWidgets.QLineEdit).text() == "新しい名前"


class Pad(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("pad")
        self.setFixedSize(120, 80)
        self.events = []

    def mousePressEvent(self, event):
        self.events.append(("press", event.button(), event.position().toPoint(), event.modifiers()))

    def mouseReleaseEvent(self, event):
        self.events.append(("release", event.button(), event.position().toPoint(), event.modifiers()))

    def mouseDoubleClickEvent(self, event):
        self.events.append(("double", event.button(), event.position().toPoint(), event.modifiers()))

    def mouseMoveEvent(self, event):
        self.events.append(("move", event.buttons(), event.position().toPoint(), event.modifiers()))

    def wheelEvent(self, event):
        self.events.append(("wheel", event.angleDelta(), event.position().toPoint(), event.modifiers()))


@pytest.fixture
def pad(qtbot, window):
    widget = Pad()
    widget.setMouseTracking(True)
    window.layout().addWidget(widget)
    qtbot.waitUntil(widget.isVisible)
    return widget


@pytest.fixture
def long_list(qtbot, window):
    widget = QtWidgets.QListWidget()
    widget.setObjectName("list")
    widget.setFixedHeight(60)
    widget.addItems([f"item {i}" for i in range(200)])
    widget.contextMenuRequested = []
    widget.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    widget.customContextMenuRequested.connect(widget.contextMenuRequested.append)
    window.layout().addWidget(widget)
    qtbot.waitUntil(widget.isVisible)
    return widget


def test_mouse_click_defaults_to_the_left_button_at_the_center(qtbot, pad):
    center = pad.rect().center()
    result = qt_inspect.mouse("pad")
    assert result["deferred"] is True and result["position"] == [center.x(), center.y()]
    assert pad.events == []
    qtbot.waitUntil(lambda: [e[0] for e in pad.events] == ["press", "release"])
    assert all(e[1] == QtCore.Qt.LeftButton and e[2] == center for e in pad.events)


def test_mouse_sends_each_kind_with_button_position_and_modifiers(qtbot, pad):
    qt_inspect.mouse("pad", kind="press", button="right", x=5, y=6, modifiers="Ctrl+Shift")
    qt_inspect.mouse("pad", kind="move", x=30, y=20)
    qt_inspect.mouse("pad", kind="release", button="right", x=30, y=20)
    qt_inspect.mouse("pad", kind="double", button="middle", x=10, y=10)
    qtbot.waitUntil(lambda: "double" in [e[0] for e in pad.events])
    press = next(e for e in pad.events if e[0] == "press")
    assert press[1] == QtCore.Qt.RightButton and press[2] == QtCore.QPoint(5, 6)
    assert press[3] == QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier
    assert any(e[0] == "move" and e[2] == QtCore.QPoint(30, 20) for e in pad.events)
    assert any(e[0] == "release" and e[1] == QtCore.Qt.RightButton and e[2] == QtCore.QPoint(30, 20) for e in pad.events)
    assert any(e[0] == "double" and e[1] == QtCore.Qt.MiddleButton for e in pad.events)


def test_mouse_click_opens_a_menu_at_the_cursor_where_it_clicked(qtbot, window):
    real = vars(QtGui.QCursor)["pos"]
    button = QtWidgets.QPushButton("Menu")
    button.setObjectName("menu_button")
    menu = QtWidgets.QMenu(button)
    menu.addAction("Quit")
    seen = {}

    def while_open():
        seen["cursor"] = QtGui.QCursor.pos()
        menu.close()

    def open_menu():
        seen["opened_at"] = QtGui.QCursor.pos()
        QtCore.QTimer.singleShot(0, while_open)
        menu.exec(seen["opened_at"])
        seen["closed"] = True

    button.clicked.connect(open_menu)
    window.layout().addWidget(button)
    qtbot.waitUntil(button.isVisible)
    qt_inspect.mouse("menu_button", x=3, y=4)
    qtbot.waitUntil(lambda: "closed" in seen)
    spot = button.mapToGlobal(QtCore.QPoint(3, 4))
    assert seen["opened_at"] == spot and seen["cursor"] == spot
    assert vars(QtGui.QCursor)["pos"] is real


def test_mouse_input_reaches_its_widget_under_a_window_that_covers_it(monkeypatch, window, pad):
    """The mouse bindings find the widget under a click by QApplication.widgetAt, which sees the windows on the screen: while
    the input is handled, its point answers the widget it went to, as a real mouse could only click a widget it can see."""
    monkeypatch.setattr(QtWidgets.QApplication, "widgetAt", staticmethod(lambda *at: window))
    monkeypatch.setattr(BindingManager, "find_registered_ancestor", lambda manager, widget: widget)
    manager = BindingManager.instance()
    spot = pad.mapToGlobal(QtCore.QPoint(10, 10))
    seen = []
    qt_inspect._as_if_mouse_at(spot, pad, lambda: seen.extend([manager.find_binding_widget_at(spot), manager.find_binding_widget_at(spot + QtCore.QPoint(1, 0))]))
    assert seen == [pad, window]
    assert manager.find_binding_widget_at(spot) is window


@pytest.mark.parametrize("button, qt_button", [("x1", QtCore.Qt.XButton1), ("x2", QtCore.Qt.XButton2)])
def test_mouse_sends_the_side_buttons(qtbot, pad, button, qt_button):
    qt_inspect.mouse("pad", button=button)
    qtbot.waitUntil(lambda: [e[0] for e in pad.events] == ["press", "release"])
    assert all(e[1] == qt_button for e in pad.events)


def test_mouse_right_click_opens_the_context_menu(qtbot, long_list):
    qt_inspect.mouse("list", button="right", x=20, y=10)
    qtbot.waitUntil(lambda: len(long_list.contextMenuRequested) == 1)
    assert long_list.contextMenuRequested[0] == long_list.viewport().mapFrom(long_list, QtCore.QPoint(20, 10))


def test_mouse_says_where_in_its_window_it_clicked(qtbot, window, long_list):
    result = qt_inspect.mouse("list", button="right", x=20, y=10)
    point = long_list.mapTo(window, QtCore.QPoint(20, 10))
    assert result["position"] == [20, 10] and result["window_position"] == [point.x(), point.y()]
    assert point != QtCore.QPoint(20, 10)


def test_mouse_on_a_window_reaches_the_child_under_the_point(qtbot, window, long_list):
    inside_list = QtCore.QPoint(20, 10)
    point = long_list.mapTo(window, inside_list)
    result = qt_inspect.mouse("panel", button="right", x=point.x(), y=point.y())
    assert result["position"] == [point.x(), point.y()]
    qtbot.waitUntil(lambda: len(long_list.contextMenuRequested) == 1)
    assert long_list.contextMenuRequested[0] == long_list.viewport().mapFrom(long_list, inside_list)


def test_mouse_double_click_on_a_list_item(qtbot, long_list):
    activated = []
    long_list.itemDoubleClicked.connect(lambda item: activated.append(item.text()))
    rect = long_list.visualItemRect(long_list.item(1))
    point = long_list.viewport().mapTo(long_list, rect.center())
    qt_inspect.mouse("list", kind="double", x=point.x(), y=point.y())
    qtbot.waitUntil(lambda: activated == ["item 1"])


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"kind": "drag"}, "kind"),
        ({"button": "fourth"}, "button"),
        ({"modifiers": "Hyper"}, "modifier"),
        ({"x": 500, "y": 5}, "outside"),
        ({"x": 5}, "both"),
    ],
)
def test_mouse_rejects_bad_arguments(qtbot, pad, kwargs, message):
    with pytest.raises(ValueError, match=message):
        qt_inspect.mouse("pad", **kwargs)


def test_wheel_scrolls_a_list(qtbot, long_list):
    bar = long_list.verticalScrollBar()
    assert bar.value() == 0
    result = qt_inspect.wheel("list", dy=-3)
    assert result["deferred"] is True
    qtbot.waitUntil(lambda: bar.value() > 0)


def test_wheel_over_a_child_that_ignores_it_scrolls_the_area_around_it(qtbot, window):
    area = QtWidgets.QScrollArea()
    area.setObjectName("area")
    area.setFixedHeight(80)
    content = QtWidgets.QWidget()
    QtWidgets.QVBoxLayout(content)
    for i in range(60):
        content.layout().addWidget(QtWidgets.QLabel(f"row {i}"))
    area.setWidget(content)
    window.layout().addWidget(area)
    qtbot.waitUntil(area.isVisible)
    bar = area.verticalScrollBar()
    label = content.layout().itemAt(1).widget()
    point = label.mapTo(area, label.rect().center())
    assert area.childAt(point) is label

    qt_inspect.wheel("area", dy=-3, x=point.x(), y=point.y())

    qtbot.waitUntil(lambda: bar.value() > 0)


def test_wheel_stops_at_the_child_that_takes_it(qtbot, window):
    holder = QtWidgets.QWidget()
    holder.setObjectName("holder")
    holder.wheels = []
    holder.wheelEvent = lambda event: holder.wheels.append(event.angleDelta())
    QtWidgets.QVBoxLayout(holder)
    inner = Pad()
    holder.layout().addWidget(inner)
    window.layout().addWidget(holder)
    qtbot.waitUntil(inner.isVisible)
    point = inner.mapTo(holder, inner.rect().center())

    qt_inspect.wheel("holder", dy=1, x=point.x(), y=point.y())

    qtbot.waitUntil(lambda: len(inner.events) == 1)
    assert holder.wheels == []


@pytest.fixture
def two_pads(qtbot, window):
    row = QtWidgets.QWidget()
    row.setObjectName("row")
    QtWidgets.QHBoxLayout(row)
    left, right = Pad(), Pad()
    left.setObjectName("left")
    right.setObjectName("right")
    for pad in (left, right):
        pad.setMouseTracking(True)
        row.layout().addWidget(pad)
    window.layout().addWidget(row)
    qtbot.waitUntil(right.isVisible)
    return row, left, right


def test_a_drag_across_calls_stays_with_the_pressed_child(qtbot, two_pads):
    row, left, right = two_pads
    start = left.mapTo(row, QtCore.QPoint(10, 10))
    end = right.mapTo(row, QtCore.QPoint(20, 30))

    qt_inspect.mouse("row", kind="press", x=start.x(), y=start.y())
    qt_inspect.mouse("row", kind="move", x=end.x(), y=end.y())
    qt_inspect.mouse("row", kind="release", x=end.x(), y=end.y())

    qtbot.waitUntil(lambda: "release" in [e[0] for e in left.events])
    outside = left.mapFrom(row, end)
    assert [(e[0], e[2]) for e in left.events] == [("press", QtCore.QPoint(10, 10)), ("move", outside), ("release", outside)]
    assert right.events == []


def test_wheel_sends_notches_position_and_modifiers(qtbot, pad):
    qt_inspect.wheel("pad", dy=2, dx=-1, x=7, y=8, modifiers="Ctrl")
    qtbot.waitUntil(lambda: len(pad.events) == 1)
    kind, delta, position, modifiers = pad.events[0]
    assert kind == "wheel" and delta == QtCore.QPoint(-120, 240) and position == QtCore.QPoint(7, 8)
    assert modifiers == QtCore.Qt.ControlModifier


def test_each_wheel_reaches_the_bindings(qtbot, pad):
    """The mouse bindings drop an event whose time they have seen; every notch sent must count as a new one."""
    seen = MouseStateManager.instance()
    taken = []
    pad.wheelEvent = lambda event: taken.append(not seen.is_event_processed(event))
    for _ in range(3):
        qt_inspect.wheel("pad", dy=1)
    qtbot.waitUntil(lambda: len(taken) == 3)
    assert taken == [True, True, True]


def test_wheel_needs_a_delta(qtbot, pad):
    with pytest.raises(ValueError, match="dy or dx"):
        qt_inspect.wheel("pad")


def test_mouse_and_wheel_on_a_disabled_widget_raise(qtbot, pad):
    pad.setEnabled(False)
    with pytest.raises(ValueError, match="disabled"):
        qt_inspect.mouse("pad")
    with pytest.raises(ValueError, match="disabled"):
        qt_inspect.wheel("pad", dy=1)


def test_mouse_and_wheel_behind_a_modal_are_blocked(qtbot, pad):
    dialog = make_rename_dialog()
    errors = []

    def attempt():
        try:
            for action in (lambda: qt_inspect.mouse("pad"), lambda: qt_inspect.wheel("pad", dy=1)):
                try:
                    action()
                except LookupError as e:
                    errors.append(str(e))
        finally:
            dialog.reject()

    QtCore.QTimer.singleShot(0, attempt)
    assert dialog.exec() == 0
    assert len(errors) == 2 and all("blocked by modal 'Rename'" in error for error in errors)
    assert pad.events == []


def test_get_property_reads_qt_properties_and_getters(qtbot, window):
    window.findChild(QtWidgets.QLineEdit).setText("hello")
    assert qt_inspect.get_property("query", "text") == "hello"
    assert qt_inspect.get_property("query", "placeholderText") == "Search"
    assert qt_inspect.get_property("query", "isEnabled") is True
    assert qt_inspect.get_property("panel", "size") == [window.width(), window.height()]


def test_widget_tree_lists_children_to_the_given_depth(qtbot, window):
    tree = qt_inspect.widget_tree("panel", 1)
    assert len(tree) == 1 and tree[0]["object_name"] == "panel"
    children = tree[0]["children"]
    assert {"query", ""} <= {child["object_name"] for child in children}
    assert all(child["children"] == [] for child in children)
    assert any(node["object_name"] == "panel" for node in qt_inspect.widget_tree(None, 0))


def test_list_commands_filters_by_id(qtbot):
    command_id = sorted(CommandRegistry.instance().get_all_commands())[0]
    listed = qt_inspect.list_commands(command_id)
    assert command_id in [entry["id"] for entry in listed]
    assert all(command_id.lower() in entry["id"].lower() or command_id.lower() in entry["display"].lower() for entry in listed)


def test_list_commands_gives_each_option_as_the_options_dialog_shows_it(monkeypatch):
    params = [CommandParam(name="size", value=8, description="Badge size"), CommandParam(name="mode", value=lambda: [("a", "Ask"), ("c", "Copy")], default="c")]
    meta = CommandMeta(path="debugtest.options", display="Options", func=lambda ctx, size, mode: None, params=params)
    meta.id = "debugtest.options"
    monkeypatch.setitem(CommandRegistry.instance()._commands, meta.id, RegisteredCommand.from_meta(meta))
    (entry,) = qt_inspect.list_commands("debugtest.options")
    assert [(p["shown"], p["default"]) for p in entry["params"]] == [("Badge size", 8), ("mode", "Copy")]


def test_list_commands_gives_the_widgets_and_instances_a_command_needs(monkeypatch):
    @require(view="ImageView")
    def start(ctx, view):
        return None

    @require(fv="FileViewerController")
    def end(ctx, fv):
        return None

    meta = CommandMeta(path="debugtest.pan", display="Pan", category="drag", drag_callbacks={"start": start, "move": start, "end": end}, target_widgets=["ImageView"])
    meta.id = "debugtest.pan"
    monkeypatch.setitem(CommandRegistry.instance()._commands, meta.id, RegisteredCommand.from_meta(meta))
    (entry,) = qt_inspect.list_commands("debugtest.pan")
    assert (entry["widgets"], entry["requires"]) == (["ImageView"], ["ImageView", "FileViewerController"])


@pytest.fixture
def echo_command(monkeypatch):
    calls = []

    def echo(ctx, value):
        calls.append(value)

    meta = CommandMeta(path="debugtest.echo", display="Echo", func=echo, params=[CommandParam(name="value", value="", required=True)])
    meta.id = "debugtest.echo"
    monkeypatch.setitem(CommandRegistry.instance()._commands, meta.id, RegisteredCommand.from_meta(meta))
    return calls


def test_run_command_starts_the_command_after_returning(qtbot, echo_command):
    assert qt_inspect.run_command("debugtest.echo", {"value": "hi"}) == {"started": True}
    assert echo_command == []
    qtbot.waitUntil(lambda: echo_command == ["hi"])


def test_run_command_without_a_required_arg_opens_the_options_dialog(qtbot, echo_command):
    seen = []

    def cancel_when_open():
        state = qt_inspect.modal_state()
        if state is None:
            QtCore.QTimer.singleShot(10, cancel_when_open)
            return
        seen.append(state)
        qt_inspect.modal_click("Cancel")

    QtCore.QTimer.singleShot(0, cancel_when_open)
    qt_inspect.run_command("debugtest.echo", {})
    qtbot.waitUntil(lambda: bool(seen) and qt_inspect.modal_state() is None)
    assert "Cancel" in [button["text"] for button in seen[0]["buttons"]]
    assert echo_command == []


def test_run_command_unknown_id_raises(qtbot):
    with pytest.raises(LookupError, match="no.such"):
        qt_inspect.run_command("no.such", {})


def test_get_state_is_empty_outside_a_viewer(qtbot):
    assert qt_inspect.get_state() == {}


def test_get_state_reads_the_main_window(qtbot, monkeypatch):
    class MainWindow(QtWidgets.QMainWindow):
        pass

    class Grid:
        def selected_paths(self):
            return ["C:/a.png"]

        def count(self):
            return 3

    monkeypatch.setitem(sys.modules, "wafer.app.viewer.mainwindow", types.SimpleNamespace(MainWindow=MainWindow))
    main = MainWindow()
    main.database_name = "sample"
    main.folder_view = types.SimpleNamespace(get_selected_paths=lambda: ["C:/"])
    main.query_coord = types.SimpleNamespace(capture=lambda: {"bars": [], "sort_by": "none"})
    main.grid_items = Grid()
    qtbot.addWidget(main)
    main.show()
    try:
        assert qt_inspect.get_state() == {"database": "sample", "paths": ["C:/"], "query": {"bars": [], "sort_by": "none"}, "selected": ["C:/a.png"], "count": 3}
    finally:
        main.close()


class FolderList(QtWidgets.QListWidget):
    pass


def add_folder_list(qtbot, parent_layout) -> FolderList:
    widget = FolderList()
    widget.setFixedHeight(60)
    widget.addItems([f"folder {i}" for i in range(200)])
    widget.contextMenuRequested = []
    widget.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    widget.customContextMenuRequested.connect(widget.contextMenuRequested.append)
    parent_layout.addWidget(widget)
    return widget


@pytest.fixture
def folder_panel(qtbot, window):
    panel = QtWidgets.QWidget()
    panel.setProperty(qt_inspect.PANEL_NAME_PROPERTY, "Folder Tree")
    folders = add_folder_list(qtbot, QtWidgets.QVBoxLayout(panel))
    window.layout().addWidget(panel)
    qtbot.waitUntil(folders.isVisible)
    return panel, folders


def test_mouse_on_a_panel_name_reaches_the_child_under_the_point(qtbot, folder_panel):
    panel, folders = folder_panel
    inside_list = QtCore.QPoint(20, 10)
    point = folders.mapTo(panel, inside_list)
    qt_inspect.mouse("Folder Tree", button="right", x=point.x(), y=point.y())
    qtbot.waitUntil(lambda: len(folders.contextMenuRequested) == 1)
    assert folders.contextMenuRequested[0] == folders.viewport().mapFrom(folders, inside_list)
    assert qt_inspect.screenshot("Folder Tree")[:8] == PNG_SIGNATURE


def test_a_panel_name_wins_over_a_button_with_the_same_text(qtbot, window, folder_panel):
    button = QtWidgets.QPushButton("Folder Tree")
    window.layout().addWidget(button)
    qtbot.waitUntil(button.isVisible)
    assert qt_inspect.find_widget("Folder Tree") is folder_panel[0]


def test_mouse_and_wheel_reach_a_widget_by_its_class_name(qtbot, folder_panel):
    folders = folder_panel[1]
    qt_inspect.mouse("FolderList", button="right", x=20, y=10)
    qtbot.waitUntil(lambda: len(folders.contextMenuRequested) == 1)
    qt_inspect.wheel("FolderList", dy=-3)
    qtbot.waitUntil(lambda: folders.verticalScrollBar().value() > 0)


def test_a_subclass_does_not_match_its_base_class_name(qtbot, folder_panel):
    with pytest.raises(LookupError, match="no visible widget"):
        qt_inspect.find_widget("QListWidget")


def test_two_widgets_of_one_class_are_ambiguous(qtbot, window, folder_panel):
    twin = add_folder_list(qtbot, window.layout())
    qtbot.waitUntil(twin.isVisible)
    with pytest.raises(qt_inspect.AmbiguousTargetError, match="FolderList.*FolderList"):
        qt_inspect.mouse("FolderList")


def test_panel_and_class_targets_behind_a_modal_are_blocked(qtbot, folder_panel):
    dialog = make_rename_dialog()
    errors = []

    def attempt():
        try:
            for action in (lambda: qt_inspect.mouse("Folder Tree"), lambda: qt_inspect.wheel("FolderList", dy=1)):
                try:
                    action()
                except LookupError as e:
                    errors.append(str(e))
        finally:
            dialog.reject()

    QtCore.QTimer.singleShot(0, attempt)
    assert dialog.exec() == 0
    assert len(errors) == 2 and all("blocked by modal 'Rename'" in error for error in errors)
    assert folder_panel[1].contextMenuRequested == []


def test_list_panels_names_every_panel_of_the_viewer(qtbot, monkeypatch):
    from wafer.qt.layout.manager import LayoutManager

    class MainWindow(QtWidgets.QMainWindow):
        def __init__(self):
            super().__init__()
            self._layout_manager = LayoutManager(self)

        @property
        def layout_manager(self):
            return self._layout_manager

    registry = CommandRegistry.instance()
    monkeypatch.setattr(registry, "_commands", dict(registry._commands))
    monkeypatch.setitem(sys.modules, "wafer.app.viewer.mainwindow", types.SimpleNamespace(MainWindow=MainWindow))
    main = MainWindow()
    qtbot.addWidget(main)
    from wafer.plugin.kinds import PLUGIN_KIND_PANEL
    from wafer.plugin.registry import PluginBase, PluginRegistry

    panels = PluginRegistry(PLUGIN_KIND_PANEL)
    panels.register_builtin(type("BetaPanel", (PluginBase,), {"NAME": "beta_panel", "DISPLAY_NAME": "Beta", "TITLE": "Tools"}))
    monkeypatch.setattr(qt_inspect, "plugin_registries", lambda: {PLUGIN_KIND_PANEL: panels})
    for name in ("Alpha Panel", "Beta"):
        main.layout_manager.register(name, QtWidgets.QWidget)
    assert qt_inspect.list_panels() == [{"id": "Alpha Panel", "title": "Alpha Panel", "plugin": ""}, {"id": "Beta", "title": "Beta", "plugin": "Beta (Tools)"}]


def test_list_panels_outside_a_viewer_raises(qtbot):
    with pytest.raises(LookupError, match="Viewer"):
        qt_inspect.list_panels()


def test_list_plugins_names_every_plugin_enabled_or_not(qtbot, monkeypatch, tmp_path, request):
    from wafer.plugin.kinds import PLUGIN_KIND_COMMAND, PLUGIN_KIND_FILTER, PLUGIN_KIND_SORT
    from wafer.plugin.registry import CommandGroupRegistry, PluginBase, PluginRegistry
    from wafer.qt.commands.command.menu import MenuGroup

    extension = tmp_path / "wikitest_sorts"
    extension.mkdir()
    (extension / "__init__.py").write_text("", encoding="utf-8")
    (extension / "sorts.py").write_text(
        "from wafer.plugin.query.base import BaseSortPlugin\n\n\n"
        "class OnSort(BaseSortPlugin):\n    NAME = 'wikitest_on'\n    DEFAULT_ENABLED = True\n\n\n"
        "class OffSort(BaseSortPlugin):\n    NAME = 'wikitest_off'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(qt_inspect, "get_plugin_dir", lambda: str(tmp_path))
    request.addfinalizer(lambda: [sys.modules.pop(m) for m in list(sys.modules) if m.startswith("_plugins_wikitest_sorts")])
    found = dict((cls.NAME, (kind, cls)) for kind, cls in qt_inspect.PluginLoader.discover_extension(str(extension)))

    builtin = type("BuiltinFilter", (PluginBase,), {"NAME": "plain"})
    group = type("HelloCommands", (MenuGroup,), {"NAME": "Widgets/hello", "__module__": "_plugins_hello.commands"})
    twin = type("HelloMoreCommands", (MenuGroup,), {"NAME": "Widgets/hello", "__module__": "_plugins_hello.commands"})
    titled = type("HelloViewerCommands", (MenuGroup,), {"NAME": "Widgets/hello", "TITLE": "Viewer", "__module__": "_plugins_hello.commands"})
    filters, sorts, commands = PluginRegistry(PLUGIN_KIND_FILTER), PluginRegistry(PLUGIN_KIND_SORT), CommandGroupRegistry()
    filters.register_builtin(builtin)
    sorts.register(found["wikitest_on"][1])
    commands.register(group)
    commands.register(twin)
    commands.register(titled)
    monkeypatch.setattr(qt_inspect, "plugin_registries", lambda: {PLUGIN_KIND_FILTER: filters, PLUGIN_KIND_SORT: sorts, PLUGIN_KIND_COMMAND: CommandGroupRegistry()})
    monkeypatch.setattr(qt_inspect, "get_command_registry", lambda: commands)
    assert qt_inspect.list_plugins() == [
        {"kind": "filter", "name": "plain", "extension": "", "enabled": True},
        {"kind": "sort", "name": "wikitest_on", "extension": "wikitest_sorts", "enabled": True},
        {"kind": "command", "name": "Widgets › hello", "extension": "hello", "enabled": True},
        {"kind": "command", "name": "Widgets › hello (Viewer)", "extension": "hello", "enabled": True},
        {"kind": "sort", "name": "wikitest_off", "extension": "wikitest_sorts", "enabled": False},
    ]


def test_tray_menu_opens_the_menu_of_the_tray_icon(qtbot):
    icon = QtWidgets.QSystemTrayIcon()
    menu = QtWidgets.QMenu()
    for text in ("Show", "Quit"):
        menu.addAction(text)
    icon.setContextMenu(menu)
    InstanceRegistry.instance().register(qt_inspect.TRAY_INSTANCE, icon)

    result = qt_inspect.tray_menu(40, 40)
    qtbot.waitUntil(lambda: QtWidgets.QApplication.activePopupWidget() is menu)

    assert [item["text"] for item in result["items"]] == ["Show", "Quit"]
    assert [b["text"] for b in qt_inspect.modal_state()["buttons"]] == ["Show", "Quit"]
    menu.close()
    del icon


def test_tray_menu_without_a_tray_icon_raises(qtbot):
    with pytest.raises(LookupError, match="no tray icon"):
        qt_inspect.tray_menu(40, 40)


def test_widget_tree_lists_the_rows_of_a_list_in_sight_with_their_boxes(qtbot):
    rows = QtWidgets.QListWidget()
    rows.setObjectName("rows")
    qtbot.addWidget(rows)
    rows.addItems([f"C:/Photos/{n}" for n in range(40)])
    rows.resize(200, 120)
    rows.show()
    qtbot.waitExposed(rows)
    [node] = qt_inspect.widget_tree("rows", 1)
    items = [child for child in node["children"] if child["class"] == "QListWidgetItem"]
    assert items and items[0]["text"] == "C:/Photos/0"
    assert len(items) < 40
    first = rows.visualItemRect(rows.item(0)).translated(rows.viewport().pos())
    assert items[0]["geometry"] == [first.x(), first.y(), first.width(), first.height()]


def test_show_not_installed_shows_the_card_the_plugin_manager_builds_before_an_install(qtbot, tmp_path):
    from wafer.builtins.plugin_manager.extensions_tab import CardStatus, _ExtensionCard
    from wafer.qt.common.dispatcher import Dispatcher
    from wafer.qt.common.thread import SimpleThreadPool

    pool = SimpleThreadPool("test")
    dispatcher = Dispatcher(pool)
    cards = {}
    for name in ("image", "zip"):
        card = _ExtensionCard(name, str(tmp_path / name), dispatcher, md_files=[])
        qtbot.addWidget(card)
        card.set_status(CardStatus.INSTALLED)
        card._plugin_area.addWidget(QtWidgets.QLabel("a plugin row"))
        cards[name] = card
    expected = _ExtensionCard("built_before_install", str(tmp_path / "other"), dispatcher, md_files=[])
    qtbot.addWidget(expected)
    expected.set_status(CardStatus.NOT_INSTALLED)

    assert qt_inspect.show_not_installed(["image"]) == ["image"]
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)

    shown, other = cards["image"], cards["zip"]
    button = shown._status_btn
    assert (button.text(), button.isEnabled(), button.property("status")) == (expected._status_btn.text(), True, expected._status_btn.property("status"))
    assert button.text() == "Install"
    assert shown._plugin_area.count() == 0
    assert (other._status_btn.text(), other._plugin_area.count()) == ("Installed", 1)
    pool.pool.waitForDone(5000)


def test_rescan_extensions_builds_the_cards_again_from_the_disk(qtbot, tmp_path, monkeypatch):
    from wafer.builtins.plugin_manager import extensions_tab
    from wafer.plugin.installer import InstallState
    from wafer.plugin.registry import BasePlugin
    from wafer.qt.common.dispatcher import Dispatcher

    class FakePlugin(BasePlugin):
        NAME = "fake"
        EXTENSIONS = (".fake",)
        PRIORITY = 1

    (tmp_path / "image").mkdir()
    monkeypatch.setattr(extensions_tab, "get_plugin_dir", lambda: str(tmp_path))
    monkeypatch.setattr(extensions_tab, "resolve_install_state", lambda folder: InstallState.INSTALLED)
    monkeypatch.setattr(extensions_tab.PluginLoader, "discover_extension", staticmethod(lambda folder: [("grid", FakePlugin)]))
    tab = extensions_tab.ExtensionsTab({}, Dispatcher())
    qtbot.addWidget(tab)

    def shown():
        return [(card._status_btn.text(), [name for name, _, _ in card.iter_plugin_states()]) for card in tab.findChildren(extensions_tab._ExtensionCard)]

    real = [("Installed", ["grid:FakePlugin"])]
    qtbot.waitUntil(lambda: shown() == real)
    qt_inspect.show_not_installed(["image"])
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert shown() == [("Install", [])]

    assert qt_inspect.rescan_extensions() == 1
    qtbot.waitUntil(lambda: shown() == real)


def test_answer_folder_dialog_answers_the_next_folder_dialog_only(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr(QtWidgets.QFileDialog, "getExistingDirectory", staticmethod(lambda *args, **kwargs: opened.append(args) or ""))
    widget = QtWidgets.QWidget()
    qtbot.addWidget(widget)

    qt_inspect.answer_folder_dialog("D:/Camera")
    assert QtWidgets.QFileDialog.getExistingDirectory(widget, "Select folder", "") == "D:/Camera"
    assert QtWidgets.QFileDialog.getExistingDirectory(widget, "Again") == ""

    assert opened == [(widget, "Again")]
    assert qt_inspect.folder_dialog_asked() == ["Select folder"]
    assert qt_inspect.folder_dialog_asked() == []


@pytest.fixture
def fresh_menus():
    from wafer.qt.commands.command.menu import MenuHub
    from wafer.qt.commands.command.menu_builder import CommandMenuBuilder

    registry = CommandRegistry.instance()
    commands, hub = dict(registry._commands), MenuHub._instance
    MenuHub._instance = None
    CommandMenuBuilder.clear_menu_cache()
    yield
    CommandMenuBuilder.clear_menu_cache()
    MenuHub._instance = hub
    registry._commands = commands


def test_list_menus_in_the_tray_leaves_out_the_menus_its_icon_hides(qtbot, fresh_menus):
    from wafer.qt.commands.command.menu import MenuGroup

    for name in ("T9Keep", "T9Hide"):
        command = CommandMeta(path=f"t9.{name.lower()}", display=name, func=lambda ctx: None)
        type(f"_T9_{name}", (MenuGroup,), {"NAME": name, "commands": classmethod(lambda cls, c=command: [c])}).register()

    def menus() -> set[str]:
        return {row["menu"] for row in qt_inspect.list_menus() if row["kind"] == "command"}

    assert {"T9Keep", "T9Hide"} <= menus()
    icon = type("Tray", (QtWidgets.QSystemTrayIcon,), {"HIDDEN_MENUS": ("T9Hide",)})()
    InstanceRegistry.instance().register(qt_inspect.TRAY_INSTANCE, icon)
    assert "T9Keep" in menus() and "T9Hide" not in menus()
    del icon


class _FileGroup:
    NAME = "File"

    @classmethod
    def commands(cls):
        return [":File", CommandMeta(path="file.open", display="Open", func=qt_inspect.list_panels), CommandMeta(path="Sub/file.sub", display="Sub", func=require(pad="Pad")(qt_inspect.list_panels))]


class _DragGroup:
    NAME = ""

    @classmethod
    def commands(cls):
        return [CommandMeta(path="drag.out", display="Drag out", func=None)]


def _registered(func):
    return types.SimpleNamespace(meta=types.SimpleNamespace(func=func))


def test_command_files_name_the_file_of_the_class_that_adds_each_command():
    registered = {"file.open": _registered(qt_inspect.list_panels), "file.sub": _registered(qt_inspect.list_panels), "drag.out": _registered(None)}
    files = qt_inspect.command_files([_FileGroup, _DragGroup], registered)
    assert files == dict.fromkeys(registered, "tests-unit/debug/test_qt_inspect.py")


def test_a_command_no_class_adds_names_the_file_of_its_function_through_its_decorators():
    registered = {"panel.toggle": _registered(require(pad="Pad")(qt_inspect.list_panels))}
    assert qt_inspect.command_files([_FileGroup], registered) == {"panel.toggle": "debug/qt_inspect.py"}


def test_a_panel_names_the_file_of_its_plugin_and_nothing_for_the_windows_own():
    class Pad:
        TITLE = ""

        @classmethod
        def display_name(cls):
            return "Pad"

    assert qt_inspect.panel_entry("Pad", Pad) == {"id": "Pad", "title": "Pad", "plugin": "Pad", "file": "tests-unit/debug/test_qt_inspect.py"}
    assert qt_inspect.panel_entry("GridViewer", None) == {"id": "GridViewer", "title": "GridViewer", "plugin": "", "file": ""}
