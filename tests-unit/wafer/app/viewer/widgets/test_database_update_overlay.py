from PySide6 import QtGui

from wafer.app.viewer.widgets.database_update_overlay import DatabaseUpdateOverlay
from wafer.qt.theme import ThemeManager


def _ink_columns(overlay):
    image = overlay.grab().toImage()
    background = QtGui.QColor(ThemeManager.instance().palette.bg_elevated)
    rows = range(overlay.margin, overlay.height() - overlay.margin)

    def inked(x):
        return any(sum(abs(a - b) for a, b in zip(image.pixelColor(x, y).getRgb()[:3], background.getRgb()[:3])) > 90 for y in rows)

    return [x for x in range(overlay.width()) if inked(x)]


def _runs(columns):
    runs = [[columns[0], columns[0]]]
    for x in columns[1:]:
        if x == runs[-1][1] + 1:
            runs[-1][1] = x
        else:
            runs.append([x, x])
    return runs


def test_the_spinner_has_the_same_space_on_its_left_and_right(qtbot):
    overlay = DatabaseUpdateOverlay()
    qtbot.addWidget(overlay)

    columns = _ink_columns(overlay)
    (spinner_left, spinner_right), (text_left, _) = _runs(columns)[:2]

    assert spinner_left == text_left - spinner_right - 1
    assert abs((overlay.width() - 1 - columns[-1]) - spinner_left) <= 2


def test_the_overlay_draws_its_text_in_the_theme_text_color(qtbot):
    overlay = DatabaseUpdateOverlay()
    qtbot.addWidget(overlay)
    text = QtGui.QColor(ThemeManager.instance().palette.text_primary)
    image = overlay.grab().toImage()

    text_area = [image.pixelColor(x, y) for x in range(overlay.height(), overlay.width()) for y in range(overlay.height())]

    assert any(abs(c.red() - text.red()) <= 40 and abs(c.green() - text.green()) <= 40 and abs(c.blue() - text.blue()) <= 40 for c in text_area)


def test_start_shows_and_stop_hides_the_overlay(qtbot):
    overlay = DatabaseUpdateOverlay()
    qtbot.addWidget(overlay)

    overlay.start()
    assert not overlay.isHidden()
    overlay.stop()
    assert overlay.isHidden()
