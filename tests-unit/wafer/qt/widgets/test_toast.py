import pytest
from PySide6 import QtGui, QtWidgets

from wafer.qt.palette import DARK, LIGHT
from wafer.qt.theme import ThemeManager
from wafer.qt.widgets import toast as toast_module
from wafer.qt.widgets.toast import MAX_TOASTS, Toast, show_toast, toast_colors


@pytest.fixture(params=[DARK, LIGHT], ids=["dark", "light"])
def palette(request, monkeypatch):
    monkeypatch.setattr(ThemeManager.instance(), "_palette", request.param)
    return request.param


def make_target(qtbot, width=300):
    window = QtWidgets.QWidget()
    window.resize(width + 40, 400)
    target = QtWidgets.QWidget(window)
    target.setGeometry(20, 20, width, 300)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    return window, target


def visible_toasts(window):
    return [toast for toast in window.findChildren(Toast) if toast.isVisible()]


def test_toasts_use_the_theme_colors(palette):
    bg, text = toast_colors("info")
    assert bg.rgb() == QtGui.QColor(palette.bg_elevated).rgb()
    assert text == QtGui.QColor(palette.text_primary)

    bg, _text = toast_colors("error")
    assert bg.rgb() == QtGui.QColor(palette.error).rgb()


def contrast(a: QtGui.QColor, b: QtGui.QColor) -> float:
    def luminance(color):
        channels = [c / 255 for c in (color.red(), color.green(), color.blue())]
        r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("level", ["info", "warning", "error"])
def test_every_level_has_readable_text(palette, level):
    bg, text = toast_colors(level)
    assert contrast(bg, text) >= 3


def test_levels_are_told_apart_by_color(palette):
    backgrounds = {toast_colors(level)[0].rgb() for level in ("info", "warning", "error")}
    assert len(backgrounds) == 3


def test_toasts_stack_downward_on_the_same_target(qtbot):
    window, target = make_target(qtbot)

    first = show_toast(target, "first", "info")
    second = show_toast(target, "second", "warning")
    third = show_toast(target, "third", "info")

    assert first.parent() is window
    assert first.x() == second.x() == third.x()
    assert first.y() + first.height() <= second.y()
    assert second.y() + second.height() <= third.y()
    assert target.mapToGlobal(target.rect().topLeft()).y() <= first.y()
    window.close()


def target_center(target):
    return target.mapToGlobal(target.rect().center())


def test_error_shows_at_the_center_of_the_target_apart_from_other_toasts(qtbot):
    window, target = make_target(qtbot)

    info = show_toast(target, "info", "info")
    error = show_toast(target, "disk full", "error")
    later = show_toast(target, "later", "info")

    center = target_center(target)
    assert abs(error.geometry().center().x() - center.x()) <= 1
    assert abs(error.geometry().center().y() - center.y()) <= 1
    assert later.y() == info.y() + info.height() + info.spacing
    window.close()


def test_errors_stack_around_the_center(qtbot):
    window, target = make_target(qtbot)
    errors = [show_toast(target, f"error {i}", "error") for i in range(3)]

    qtbot.waitUntil(lambda: all(error.pos() == error.anchor_position() for error in errors), timeout=2000)
    for upper, lower in zip(errors, errors[1:]):
        assert upper.y() + upper.height() <= lower.y()
    middle = (errors[0].geometry().top() + errors[-1].geometry().bottom()) // 2
    assert abs(middle - target_center(target).y()) <= 1
    window.close()


def test_error_stays_longer_than_other_toasts(qtbot, monkeypatch):
    monkeypatch.setattr(toast_module, "DURATION_MS", 50)
    monkeypatch.setattr(toast_module, "ERROR_DURATION_MS", 60_000)
    window, target = make_target(qtbot)
    info = show_toast(target, "info", "info")
    error = show_toast(target, "error", "error")
    destroyed = []
    info.destroyed.connect(lambda: destroyed.append(True))

    qtbot.waitUntil(lambda: bool(destroyed), timeout=3000)

    assert error.isVisible()
    window.close()


def test_toasts_on_another_target_start_their_own_stack(qtbot):
    window, target = make_target(qtbot)
    other = QtWidgets.QWidget(window)
    other.setGeometry(20, 20, 300, 300)
    other.show()

    first = show_toast(target, "first", "info")
    elsewhere = show_toast(other, "elsewhere", "info")

    assert elsewhere.pos() == first.pos()
    window.close()


def test_stack_keeps_at_most_max_toasts(qtbot):
    window, target = make_target(qtbot)

    toasts = [show_toast(target, "notice 0", "info")]
    top = toasts[0].pos()
    toasts += [show_toast(target, f"notice {i}", "info") for i in range(1, MAX_TOASTS + 2)]

    assert set(visible_toasts(window)) == set(toasts[2:])
    qtbot.waitUntil(lambda: toasts[2].pos() == top, timeout=2000)
    window.close()


def test_the_next_toast_takes_the_place_of_a_closed_one(qtbot):
    window, target = make_target(qtbot)
    first = show_toast(target, "first", "info")
    top = first.pos()
    first.close()

    second = show_toast(target, "second", "info")

    assert second.pos() == top
    window.close()


def test_toast_fades_after_duration(qtbot):
    window, target = make_target(qtbot)
    toast = Toast(target, "short lived", "info", duration_ms=50)
    destroyed = []
    toast.destroyed.connect(lambda: destroyed.append(True))

    toast.show()
    assert toast.isVisible()

    qtbot.waitUntil(lambda: bool(destroyed), timeout=3000)
    window.close()


def test_error_toast_says_it_is_an_error(qtbot):
    window, target = make_target(qtbot)

    toast = show_toast(target, "disk full", "error")

    assert toast.text == "Error:\ndisk full"
    window.close()


def test_wider_text_than_target_stays_on_screen(qtbot):
    window, target = make_target(qtbot, width=150)
    window.move(window.screen().availableGeometry().topRight() - window.rect().topRight())
    long_text = " ".join(["a-rather-long-word"] * 200)
    unbroken = "x" * 2000

    toasts = [show_toast(target, long_text, "warning"), show_toast(target, unbroken, "warning")]

    available = target.screen().availableGeometry()
    for toast in toasts:
        assert toast.width() > target.width()
        assert available.contains(toast.frameGeometry().topLeft())
        assert toast.frameGeometry().right() <= available.right()
    window.close()
