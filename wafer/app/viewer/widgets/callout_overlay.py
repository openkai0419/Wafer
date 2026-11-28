from PySide6 import QtCore, QtGui, QtWidgets

from ....qt.common.dpi import dpix
from ....qt.theme import ThemeManager
from ....qt.widgets.anchored_popup import AnchoredPopup


class CalloutOverlay(AnchoredPopup):
    def __init__(self, target: QtWidgets.QWidget, text: str):
        super().__init__(target)
        self._text = text

        self._font = self.font()
        self._font.setPointSizeF(self._font.pointSizeF() * 1.05)
        self._font.setBold(True)

        self._arrow_margin = dpix(16)
        self._outline_w = max(2.0, dpix(2.5))
        self._update_size()

    def _update_size(self):
        fm = QtGui.QFontMetrics(self._font)
        text_rect = fm.boundingRect(0, 0, 9999, 9999, QtCore.Qt.AlignLeft, self._text)
        tw = text_rect.width() + dpix(8)
        th = text_rect.height() + dpix(4)
        self.setFixedSize(self._arrow_margin + tw, self._arrow_margin + th)

    def anchor_position(self) -> QtCore.QPoint:
        anchor = self.target.mapToGlobal(QtCore.QPoint(self.target.width(), self.target.height()))
        return QtCore.QPoint(anchor.x() - dpix(6), anchor.y() + dpix(2))

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)

        palette = ThemeManager.instance().palette
        fg = QtGui.QColor(palette.text_primary)
        outline = QtGui.QColor(palette.bg_primary)
        outline.setAlpha(200)

        self._draw_curved_arrow(p, fg, outline)
        self._draw_outlined_text(p, fg, outline)
        p.end()

    def _draw_curved_arrow(self, p: QtGui.QPainter, fg: QtGui.QColor, outline: QtGui.QColor):
        h = self.height()
        am = self._arrow_margin

        start = QtCore.QPointF(am * 0.4, h * 0.55)
        ctrl1 = QtCore.QPointF(am * 0.15, h * 0.25)
        ctrl2 = QtCore.QPointF(am * 0.05, am * 0.15)
        end = QtCore.QPointF(dpix(3), dpix(3))

        shaft = QtGui.QPainterPath()
        shaft.moveTo(start)
        shaft.cubicTo(ctrl1, ctrl2, end)

        arrow_len = dpix(7)
        head = QtGui.QPainterPath()
        head.moveTo(end)
        head.lineTo(end + QtCore.QPointF(arrow_len, arrow_len * 0.3))
        head.moveTo(end)
        head.lineTo(end + QtCore.QPointF(arrow_len * 0.3, arrow_len))

        stroke_w = max(1.5, dpix(1.8))
        outline_pen = QtGui.QPen(outline, stroke_w + self._outline_w * 2)
        outline_pen.setCapStyle(QtCore.Qt.RoundCap)
        outline_pen.setJoinStyle(QtCore.Qt.RoundJoin)
        p.setPen(outline_pen)
        p.drawPath(shaft)
        p.drawPath(head)

        fg_pen = QtGui.QPen(fg, stroke_w)
        fg_pen.setCapStyle(QtCore.Qt.RoundCap)
        fg_pen.setJoinStyle(QtCore.Qt.RoundJoin)
        p.setPen(fg_pen)
        p.drawPath(shaft)
        p.drawPath(head)

    def _draw_outlined_text(self, p: QtGui.QPainter, fg: QtGui.QColor, outline: QtGui.QColor):
        am = self._arrow_margin
        text_x = am
        text_y = am + dpix(2)

        p.setFont(self._font)
        text_path = QtGui.QPainterPath()
        text_path.addText(QtCore.QPointF(text_x, text_y + QtGui.QFontMetrics(self._font).ascent()), self._font, self._text)

        outline_pen = QtGui.QPen(outline, self._outline_w * 2)
        outline_pen.setJoinStyle(QtCore.Qt.RoundJoin)
        outline_pen.setCapStyle(QtCore.Qt.RoundCap)
        p.setPen(outline_pen)
        p.setBrush(QtCore.Qt.NoBrush)
        p.drawPath(text_path)

        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(fg)
        p.drawPath(text_path)
