from PySide6 import QtGui

from wafer.app.viewer.widgets.database_update_overlay import DatabaseUpdateOverlay
from wafer.qt.theme import ThemeManager


def test_the_overlay_is_wide_enough_for_its_text_beside_the_spinner(qtbot):
    overlay = DatabaseUpdateOverlay()
    qtbot.addWidget(overlay)

    text_width = QtGui.QFontMetrics(overlay.font()).horizontalAdvance(overlay.text)

    assert overlay.text
    assert overlay.width() >= overlay.height() + text_width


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
