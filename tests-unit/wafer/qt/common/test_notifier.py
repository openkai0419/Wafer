import threading

import pytest
from PySide6 import QtCore, QtWidgets

from wafer.core.logs import AppLogger
from wafer.qt.common import notifier
from wafer.qt.common.notifier import Notifier, install_notifier, notification_target
from wafer.qt.widgets.toast import MAX_TOASTS, Toast


@pytest.fixture(autouse=True)
def quiet_signals():
    saved = {signal: list(signal._callbacks) for signal in (Notifier.on_info, Notifier.on_warning, Notifier.on_error)}
    for signal in saved:
        signal._callbacks.clear()
    yield
    for signal, callbacks in saved.items():
        signal._callbacks = callbacks


@pytest.fixture(scope="module")
def installed(qapp):
    install_notifier(qapp)
    yield
    qapp.focusChanged.disconnect(notifier.remember_focus)


@pytest.fixture
def focus_memory(installed, monkeypatch):
    monkeypatch.setattr(notifier, "last_focused", None)
    monkeypatch.setattr(notifier, "recent_panels", [])


@pytest.fixture
def logs():
    logged = {name: [] for name in ("info", "warning", "error")}
    for name, lines in logged.items():
        getattr(AppLogger, f"on_{name}").connect(lines.append)
    yield logged
    for name, lines in logged.items():
        getattr(AppLogger, f"on_{name}").disconnect(lines.append)


@pytest.fixture
def shown(monkeypatch):
    calls = []
    show_toast = notifier.show_toast

    def record(target, text, level):
        calls.append((target, text, level))
        return show_toast(target, text, level)

    monkeypatch.setattr(notifier, "show_toast", record)
    return calls


def make_window(qtbot, *panel_names):
    window = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(window)
    panels = []
    for name in panel_names:
        panel = QtWidgets.QWidget()
        panel.setProperty("layout_panel_name", name)
        QtWidgets.QVBoxLayout(panel).addWidget(QtWidgets.QLineEdit())
        layout.addWidget(panel)
        panels.append(panel)
    window.resize(400, 200)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window, panels


def make_sized_window(qtbot, *specs, owner=None):
    window = QtWidgets.QWidget() if owner is None else QtWidgets.QWidget(owner, QtCore.Qt.Tool)
    layout = QtWidgets.QHBoxLayout(window)
    panels = []
    for name, accepts, width, focusable in specs:
        panel = QtWidgets.QWidget()
        panel.setProperty("layout_panel_name", name)
        panel.setProperty("shows_notices", accepts)
        panel.setFixedSize(width, 80)
        editor = QtWidgets.QLineEdit()
        editor.setFocusPolicy(QtCore.Qt.StrongFocus if focusable else QtCore.Qt.NoFocus)
        QtWidgets.QVBoxLayout(panel).addWidget(editor)
        layout.addWidget(panel)
        panels.append(panel)
    if owner is None:
        qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window, panels


def make_dialog(window):
    dialog = QtWidgets.QDialog(window)
    field = QtWidgets.QLineEdit(dialog)
    QtWidgets.QVBoxLayout(dialog).addWidget(field)
    return dialog, field


def run_dialog(dialog, field, on_focused):
    def once_focused():
        if QtWidgets.QApplication.focusWidget() is field:
            on_focused()
        else:
            field.setFocus()
            QtCore.QTimer.singleShot(20, once_focused)

    QtCore.QTimer.singleShot(0, once_focused)
    dialog.exec()


def editor_of(panel):
    return panel.findChild(QtWidgets.QLineEdit)


def focus(qtbot, widget):
    def landed():
        if QtWidgets.QApplication.focusWidget() is widget:
            return True
        widget.window().raise_()
        widget.window().activateWindow()
        widget.setFocus()
        return False

    qtbot.waitUntil(landed, timeout=3000)


def toasts_on(target):
    return [toast for toast in target.window().findChildren(Toast) if toast.target is target and toast.isVisible()]


def toast_count():
    return sum(isinstance(widget, Toast) for widget in QtWidgets.QApplication.allWidgets())


def wait_for_toasts(qtbot, target, texts):
    qtbot.waitUntil(lambda: [toast.text for toast in toasts_on(target)] == texts, timeout=3000)


def wait_for_log(qtbot, logs, level, text):
    qtbot.waitUntil(lambda: notifier.pending == [] and logs[level] == [text], timeout=3000)
    assert logs == {name: [text] if name == level else [] for name in logs}


def test_signals_still_carry_the_text(focus_memory):
    infos, warnings, errors = [], [], []
    Notifier.on_info.connect(infos.append)
    Notifier.on_warning.connect(warnings.append)
    Notifier.on_error.connect(errors.append)

    Notifier.info("i")
    Notifier.warning("w")
    Notifier.error("e")

    assert (infos, warnings, errors) == (["i"], ["w"], ["e"])


def test_target_is_the_panel_that_holds_focus(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))

    assert notification_target(None) is right

    Notifier.info("saved")
    wait_for_toasts(qtbot, right, ["saved"])
    assert toasts_on(left) == []
    window.close()


def test_source_wins_over_focus(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))

    Notifier.warning("from the left", source=editor_of(left))

    assert notification_target(editor_of(left)) is left
    wait_for_toasts(qtbot, left, ["from the left"])
    assert toasts_on(right) == []
    window.close()


def test_last_focused_panel_is_used_when_app_is_inactive(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(left))
    editor_of(left).clearFocus()
    qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is None, timeout=3000)

    assert notification_target(None) is left
    window.close()


def test_popup_menu_focus_falls_back_to_the_previous_panel(qtbot, focus_memory):
    window, (left, _right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(left))
    popup = QtWidgets.QWidget(window, QtCore.Qt.Popup)
    popup_editor = QtWidgets.QLineEdit(popup)
    popup.show()
    focus(qtbot, popup_editor)

    assert notification_target(None) is left
    assert notification_target(popup_editor) is left
    popup.close()
    window.close()


def test_widget_outside_panels_targets_its_window(qtbot, focus_memory):
    window = QtWidgets.QWidget()
    editor = QtWidgets.QLineEdit(window)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    focus(qtbot, editor)

    assert notification_target(None) is window
    assert notification_target(editor) is window
    window.close()


def test_bar_sends_the_notice_to_the_last_panel_that_accepts_notices(qtbot, focus_memory):
    window, (grid, search, meta) = make_sized_window(qtbot, ("Grid", True, 300, False), ("Search", False, 100, True), ("Meta", True, 150, True))
    focus(qtbot, editor_of(meta))
    focus(qtbot, editor_of(search))

    assert notification_target(None) is meta
    assert notification_target(editor_of(search)) is meta

    Notifier.info("searched", source=editor_of(search))
    wait_for_toasts(qtbot, meta, ["searched"])
    assert toasts_on(search) == []
    assert toasts_on(grid) == []
    window.close()


def test_bar_uses_the_largest_panel_when_none_was_touched(qtbot, focus_memory):
    window, (small, search, grid) = make_sized_window(qtbot, ("Small", True, 120, False), ("Search", False, 100, True), ("Grid", True, 300, False))
    focus(qtbot, editor_of(search))

    assert notification_target(None) is grid
    window.close()


def test_panels_touched_in_another_window_are_not_used(qtbot, focus_memory):
    other, (other_meta,) = make_sized_window(qtbot, ("Meta", True, 150, True))
    window, (small, search, grid) = make_sized_window(qtbot, ("Small", True, 120, False), ("Search", False, 100, True), ("Grid", True, 300, False))
    focus(qtbot, editor_of(other_meta))
    focus(qtbot, editor_of(search))

    assert notifier.recent_panels == [other_meta]
    assert notification_target(None) is grid
    other.close()
    window.close()


def test_a_closed_remembered_panel_falls_back_to_the_largest(qtbot, focus_memory):
    window, (small, search, grid) = make_sized_window(qtbot, ("Small", True, 120, True), ("Search", False, 100, True), ("Grid", True, 300, False))
    focus(qtbot, editor_of(small))
    focus(qtbot, editor_of(search))
    destroyed = []
    small.destroyed.connect(lambda: destroyed.append(True))
    small.deleteLater()
    qtbot.waitUntil(lambda: bool(destroyed), timeout=3000)

    assert notification_target(None) is grid
    window.close()


def test_window_with_only_bars_gets_the_notice(qtbot, focus_memory):
    window, (toolbar, search) = make_sized_window(qtbot, ("Toolbar", False, 200, True), ("Search", False, 100, True))
    focus(qtbot, editor_of(toolbar))

    assert notification_target(None) is window
    window.close()


def test_floating_bar_sends_the_notice_to_its_owner_window(qtbot, focus_memory, monkeypatch):
    window, (grid, meta) = make_sized_window(qtbot, ("Grid", True, 300, False), ("Meta", True, 150, True))
    floating, (search,) = make_sized_window(qtbot, ("Search", False, 100, True), owner=window)
    focus(qtbot, editor_of(meta))
    focus(qtbot, editor_of(search))

    assert notification_target(None) is meta
    Notifier.info("searched")
    wait_for_toasts(qtbot, meta, ["searched"])
    assert toasts_on(search) == []

    monkeypatch.setattr(notifier, "recent_panels", [])
    assert notification_target(None) is grid
    floating.close()
    window.close()


def test_floating_bar_without_accepting_panels_anywhere_keeps_its_window(qtbot, focus_memory):
    window, (toolbar,) = make_sized_window(qtbot, ("Toolbar", False, 200, False))
    floating, (search,) = make_sized_window(qtbot, ("Search", False, 100, True), owner=window)
    focus(qtbot, editor_of(search))

    assert notification_target(None) is floating
    floating.close()
    window.close()


def test_hidden_recent_panels_are_skipped(qtbot, focus_memory):
    window, (grid, small, meta, search) = make_sized_window(
        qtbot, ("Grid", True, 300, False), ("Small", True, 120, True), ("Meta", True, 150, True), ("Search", False, 100, True)
    )
    focus(qtbot, editor_of(small))
    focus(qtbot, editor_of(meta))
    focus(qtbot, editor_of(search))

    meta.hide()
    assert notification_target(None) is small

    small.hide()
    assert notification_target(None) is grid
    window.close()


def test_source_in_a_bar_follows_its_own_window_not_the_focus(qtbot, focus_memory):
    window, (grid, meta, search) = make_sized_window(qtbot, ("Grid", True, 300, False), ("Meta", True, 150, True), ("Search", False, 100, True))
    other, (other_panel,) = make_sized_window(qtbot, ("Other", True, 200, True))
    focus(qtbot, editor_of(meta))
    focus(qtbot, editor_of(other_panel))

    assert notifier.recent_panels == [other_panel, meta]
    assert notification_target(editor_of(search)) is meta
    other.close()
    window.close()


def test_dialog_on_a_panel_gets_its_own_notice(qtbot, focus_memory):
    window, (left, _right) = make_window(qtbot, "Left", "Right")
    dialog = QtWidgets.QDialog(left)
    field = QtWidgets.QLineEdit(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    focus(qtbot, field)

    assert notification_target(None) is dialog

    Notifier.info("saved from the dialog")
    wait_for_toasts(qtbot, dialog, ["saved from the dialog"])
    assert toasts_on(left) == []
    dialog.close()
    window.close()


def test_accepted_dialog_returns_the_notice_to_the_panel(qtbot, focus_memory, monkeypatch):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))
    dialog, field = make_dialog(window)
    run_dialog(dialog, field, dialog.accept)
    monkeypatch.setattr(QtWidgets.QApplication, "focusWidget", staticmethod(lambda: None))
    monkeypatch.setattr(notifier, "last_focused", field)

    assert notification_target(field) is right
    assert notification_target(None) is right

    Notifier.info("Renamed")
    wait_for_toasts(qtbot, right, ["Renamed"])
    assert toasts_on(left) == []
    window.close()


def test_notice_from_an_ok_handler_shows_on_the_panel_after_the_dialog_closes(qtbot, focus_memory):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))
    dialog, field = make_dialog(window)

    def ok():
        Notifier.info("UI preset overwritten")
        dialog.accept()

    run_dialog(dialog, field, ok)

    wait_for_toasts(qtbot, right, ["UI preset overwritten"])
    assert toasts_on(dialog) == []
    assert toasts_on(left) == []
    window.close()


@pytest.mark.parametrize("level", ["info", "warning", "error"])
def test_no_target_logs_instead(qtbot, focus_memory, logs, level):
    window, (left,) = make_window(qtbot, "Left")
    focus(qtbot, editor_of(left))
    remembered = editor_of(left)
    destroyed = []
    remembered.destroyed.connect(lambda: destroyed.append(True))
    window.close()
    window.deleteLater()
    qtbot.waitUntil(lambda: bool(destroyed), timeout=3000)
    qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is None, timeout=3000)
    assert notifier.last_focused is remembered
    before = toast_count()

    getattr(Notifier, level)("nobody to show this")

    assert notification_target(None) is None
    wait_for_log(qtbot, logs, level, "nobody to show this")
    assert toast_count() == before


@pytest.mark.parametrize("level", ["info", "warning", "error"])
def test_closed_source_logs_instead_of_showing_elsewhere(qtbot, focus_memory, logs, level):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))
    origin = QtWidgets.QWidget()
    origin.setProperty("layout_panel_name", "Closed")
    destroyed = []
    origin.destroyed.connect(lambda: destroyed.append(True))
    origin.deleteLater()
    qtbot.waitUntil(lambda: bool(destroyed), timeout=3000)

    assert notification_target(origin) is None

    getattr(Notifier, level)("origin is gone", source=origin)
    wait_for_log(qtbot, logs, level, "origin is gone")
    assert toasts_on(right) == []
    assert toasts_on(left) == []
    window.close()


def test_hidden_panel_logs_instead(qtbot, focus_memory, logs):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    focus(qtbot, editor_of(right))
    left.hide()

    Notifier.warning("left is hidden", source=editor_of(left))

    wait_for_log(qtbot, logs, "warning", "left is hidden")
    assert not any(toast.target is left for toast in window.findChildren(Toast))
    window.close()


def test_call_from_worker_thread_shows_on_main_thread(qtbot, focus_memory):
    window, (left,) = make_window(qtbot, "Left")
    focus(qtbot, editor_of(left))
    errors = []

    def work():
        try:
            Notifier.warning("finished in the background")
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=work)
    worker.start()
    worker.join()

    wait_for_toasts(qtbot, left, ["finished in the background"])
    assert errors == []
    window.close()


@pytest.mark.parametrize("level", ["info", "warning", "error"])
def test_a_shown_notice_is_also_logged_once(qtbot, focus_memory, logs, shown, level):
    window, (left,) = make_window(qtbot, "Left")
    focus(qtbot, editor_of(left))

    getattr(Notifier, level)("saved", source=editor_of(left))

    qtbot.waitUntil(lambda: shown == [(left, "saved", level)], timeout=3000)
    assert logs == {name: ["saved"] if name == level else [] for name in logs}
    window.close()


def test_detail_goes_only_to_the_log(qtbot, focus_memory, logs):
    window, (left,) = make_window(qtbot, "Left")

    Notifier.warning("Delete failed: a.png", source=editor_of(left), detail="C:/x/a.png (Access denied)")

    wait_for_toasts(qtbot, left, ["Delete failed: a.png"])
    assert logs["warning"] == ["Delete failed: a.png — C:/x/a.png (Access denied)"]
    window.close()


@pytest.mark.parametrize("level", ["warning", "error"])
def test_exc_is_logged_with_its_traceback(qtbot, focus_memory, logs, shown, level):
    window, (left,) = make_window(qtbot, "Left")
    try:
        raise ValueError("boom")
    except ValueError as e:
        getattr(Notifier, level)("Preview failed", source=editor_of(left), exc=e)

    qtbot.waitUntil(lambda: shown == [(left, "Preview failed", level)], timeout=3000)
    [line] = logs[level]
    assert line.startswith("Preview failed\n") and "ValueError: boom" in line
    window.close()


def test_without_a_qt_application_the_notice_is_logged(monkeypatch, logs):
    monkeypatch.setattr(QtWidgets.QApplication, "instance", staticmethod(lambda: None))

    Notifier.info("from the indexer")

    assert logs["info"] == ["from the indexer"]
    assert notifier.pending == []


def test_a_burst_logs_every_notice_and_shows_only_the_last_toasts_per_panel(qtbot, focus_memory, logs, shown):
    window, (left, right) = make_window(qtbot, "Left", "Right")
    levels = ("info", "warning", "error")
    notices = [(right if i % 50 == 0 else left, f"notice {i}", levels[i % 3]) for i in range(200)]

    for target, text, level in notices:
        getattr(Notifier, level)(text, source=editor_of(target))

    on_left = [(left, text, level) for target, text, level in notices if target is left]
    on_right = [(right, text, level) for target, text, level in notices if target is right]
    qtbot.waitUntil(lambda: len(shown) >= MAX_TOASTS + len(on_right), timeout=3000)
    qtbot.wait(50)
    assert [call for call in shown if call[0] is left] == on_left[-MAX_TOASTS:]
    assert [call for call in shown if call[0] is right] == on_right
    assert logs == {name: [text for _target, text, level in notices if level == name] for name in levels}
    assert [toast.level for toast in toasts_on(left)] == [level for _target, _text, level in on_left[-MAX_TOASTS:]]
    window.close()


@pytest.mark.parametrize("level", ["info", "warning", "error"])
def test_minimized_window_logs_instead(qtbot, focus_memory, logs, shown, level):
    window, (left,) = make_window(qtbot, "Left")
    window.showMinimized()
    qtbot.waitUntil(window.isMinimized, timeout=3000)

    getattr(Notifier, level)("finished while minimized", source=editor_of(left))

    wait_for_log(qtbot, logs, level, "finished while minimized")
    assert shown == []
    window.close()


def test_notice_queued_before_minimizing_logs_instead(qtbot, focus_memory, logs, shown):
    window, (left,) = make_window(qtbot, "Left")

    Notifier.info("queued", source=editor_of(left))
    window.showMinimized()

    wait_for_log(qtbot, logs, "info", "queued")
    assert shown == []
    window.close()


def test_window_owned_by_a_minimized_window_logs_instead(qtbot, focus_memory, logs, shown):
    window, (grid,) = make_sized_window(qtbot, ("Grid", True, 300, False))
    floating, (folders,) = make_sized_window(qtbot, ("Folders", True, 200, True), owner=window)
    window.showMinimized()
    qtbot.waitUntil(window.isMinimized, timeout=3000)

    Notifier.warning("Folder Manager finished", source=editor_of(folders))

    wait_for_log(qtbot, logs, "warning", "Folder Manager finished")
    assert shown == []
    floating.close()
    window.close()
