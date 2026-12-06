from PySide6 import QtCore, QtGui

from ....core.lang.manager import t
from ....qt.common.dpi import dpix
from ....qt.theme import ThemeManager
from .loading_overlay import OverlayLoadingIndicator


class DatabaseUpdateOverlay(OverlayLoadingIndicator):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = t("Updating database…")
        self.margin = dpix(10)
        self.pen_width = dpix(3.0)
        height = dpix(36)
        gap = self.margin - self.pen_width / 2
        ink = QtGui.QFontMetricsF(self.font()).tightBoundingRect(self.text)
        self.text_left = round(height - ink.left())
        self.setFixedSize(round(height + ink.width() + gap), height)

    def spinner_rect(self) -> QtCore.QRectF:
        size = self.height() - 2 * self.margin
        return QtCore.QRectF(self.margin, self.margin, size, size)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        self.paint_background(painter)
        self.paint_arc(painter, self.spinner_rect(), self.pen_width)
        painter.setPen(QtGui.QColor(ThemeManager.instance().palette.text_primary))
        painter.drawText(self.rect().adjusted(self.text_left, 0, 0, 0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, self.text)
        painter.end()
