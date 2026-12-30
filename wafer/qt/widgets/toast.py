import itertools

from PySide6 import QtCore, QtGui, QtWidgets

from ..common.dpi import dpix
from ..common.icon_engine import icon_draw
from ..theme import ThemeManager
from .anchored_popup import AnchoredPopup

MAX_TOASTS = 10
FADE_MS = 300
DURATION_MS = 3000
ERROR_DURATION_MS = 5000
serials = itertools.count()


def toast_colors(level: str) -> tuple[QtGui.QColor, QtGui.QColor]:
    palette = ThemeManager.instance().palette
    bg_color, text_color, alpha = {
        "error": (palette.error, palette.accent_text, 230),
        "warning": (palette.warning, palette.bg_primary, 230),
    }.get(level, (palette.bg_elevated, palette.text_primary, 210))
    bg = QtGui.QColor(bg_color)
    bg.setAlpha(alpha)
    return bg, QtGui.QColor(text_color)


def stacked_on(target: QtWidgets.QWidget) -> list["Toast"]:
    toasts = target.window().findChildren(Toast, "", QtCore.Qt.FindDirectChildrenOnly)
    return sorted((toast for toast in toasts if toast.target is target and toast.isVisible()), key=lambda toast: toast.serial)


class Toast(AnchoredPopup):
    def __init__(self, target: QtWidgets.QWidget, text: str, level: str, duration_ms: int | None = None):
        super().__init__(target, fade_ms=FADE_MS)
        self.serial = next(serials)
        self.level = level
        self.is_error = level == "error"
        self.text = f"Error:\n{text}" if self.is_error else text
        self.padding = dpix(6)
        self.margin = dpix(8)
        self.spacing = dpix(4)
        self.border = dpix(2) if self.is_error else 0
        font = self.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        self.setFont(font)
        self.icon_size = QtGui.QFontMetrics(font).height() if self.is_error else 0
        self.icon_gap = self.padding * 2 if self.is_error else 0
        self.text_flags = self.fit_text()
        if duration_ms is None:
            duration_ms = ERROR_DURATION_MS if self.is_error else DURATION_MS
        QtCore.QTimer.singleShot(duration_ms, self, self.dismiss)

    def fit_text(self) -> QtCore.Qt.AlignmentFlag:
        metrics = QtGui.QFontMetrics(self.font())
        chrome = self.padding * 4 + self.icon_size + self.icon_gap
        max_width = self.target.screen().availableGeometry().width() - self.margin * 2 - chrome
        bounds = QtCore.QRect(0, 0, max_width, 1 << 20)
        for wrap in (QtCore.Qt.TextWordWrap, QtCore.Qt.TextWrapAnywhere):
            text_rect = metrics.boundingRect(bounds, QtCore.Qt.AlignLeft | wrap, self.text)
            if text_rect.width() <= max_width:
                break
        self.setFixedSize(text_rect.width() + chrome, max(text_rect.height(), self.icon_size) + self.padding * 2)
        return QtCore.Qt.AlignCenter | wrap

    def anchor_position(self) -> QtCore.QPoint:
        column = sorted([toast for toast in stacked_on(self.target) if toast is not self and toast.is_error == self.is_error] + [self], key=lambda toast: toast.serial)
        above = sum(toast.height() + self.spacing for toast in column[: column.index(self)])
        if self.is_error:
            center = self.target.mapToGlobal(self.target.rect().center())
            column_height = sum(toast.height() for toast in column) + self.spacing * (len(column) - 1)
            x = center.x() - self.width() // 2
            y = center.y() - column_height // 2 + above
        else:
            origin = self.target.mapToGlobal(QtCore.QPoint(self.margin, self.margin))
            x = origin.x()
            y = origin.y() + above
        available = self.target.screen().availableGeometry()
        x = max(available.left(), min(x, available.right() + 1 - self.width()))
        y = max(available.top(), min(y, available.bottom() + 1 - self.height()))
        return QtCore.QPoint(x, y)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        bg, text_color = toast_colors(self.level)
        if self.border:
            border_color = QtGui.QColor(bg).darker(170)
            border_color.setAlpha(255)
            painter.setPen(QtGui.QPen(border_color, self.border))
        else:
            painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(bg)
        inset = self.border / 2
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(inset, inset, -inset, -inset), dpix(4), dpix(4))
        content = self.rect().adjusted(self.padding * 2, self.padding, -self.padding * 2, -self.padding)
        if self.icon_size:
            icon_rect = QtCore.QRectF(content.left(), content.center().y() - self.icon_size / 2, self.icon_size, self.icon_size)
            icon_draw("warning_triangle", painter, icon_rect, text_color)
            content.setLeft(content.left() + self.icon_size + self.icon_gap)
        painter.setPen(text_color)
        painter.drawText(content, self.text_flags, self.text)
        painter.end()


def show_toast(target: QtWidgets.QWidget, text: str, level: str) -> Toast:
    stack = stacked_on(target)
    for oldest in stack[: max(0, len(stack) - MAX_TOASTS + 1)]:
        oldest.close()
    toast = Toast(target, text, level)
    toast.show()
    return toast
