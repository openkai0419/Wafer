from PySide6 import QtCore, QtGui

from ....core.lang.manager import t
from ....qt.common.dpi import dpix
from ....qt.theme import ThemeManager
from .loading_overlay import OverlayLoadingIndicator


class DatabaseUpdateOverlay(OverlayLoadingIndicator):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = t("Updating database…")
        height = dpix(36)
        padding = dpix(12)
        text_width = QtGui.QFontMetrics(self.font()).horizontalAdvance(self.text)
        self.setFixedSize(height + text_width + padding, height)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        self.paint_background(painter)
        height = self.height()
        margin = dpix(10)
        self.paint_arc(painter, QtCore.QRectF(margin, margin, height - 2 * margin, height - 2 * margin), dpix(3.0))
        painter.setPen(QtGui.QColor(ThemeManager.instance().palette.text_primary))
        text_rect = self.rect().adjusted(height - dpix(2), 0, 0, 0)
        painter.drawText(text_rect, QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, self.text)
        painter.end()
