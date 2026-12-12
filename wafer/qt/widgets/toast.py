import itertools

from PySide6 import QtCore, QtGui, QtWidgets

from ..common.dpi import dpix
from ..theme import ThemeManager
from .anchored_popup import AnchoredPopup

MAX_TOASTS = 10
FADE_MS = 300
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
    def __init__(self, target: QtWidgets.QWidget, text: str, level: str, duration_ms: int = 3000):
        super().__init__(target, fade_ms=FADE_MS)
        self.serial = next(serials)
        self.level = level
        self.text = f"Error:\n{text}" if level == "error" else text
        self.padding = dpix(6)
        self.margin = dpix(8)
        self.spacing = dpix(4)
        font = self.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        self.setFont(font)
        self.text_flags = self.fit_text()
        QtCore.QTimer.singleShot(duration_ms, self, self.dismiss)

    def fit_text(self) -> QtCore.Qt.AlignmentFlag:
        metrics = QtGui.QFontMetrics(self.font())
        max_width = self.target.screen().availableGeometry().width() - self.margin * 2 - self.padding * 4
        bounds = QtCore.QRect(0, 0, max_width, 1 << 20)
        for wrap in (QtCore.Qt.TextWordWrap, QtCore.Qt.TextWrapAnywhere):
            text_rect = metrics.boundingRect(bounds, QtCore.Qt.AlignLeft | wrap, self.text)
            if text_rect.width() <= max_width:
                break
        self.setFixedSize(text_rect.width() + self.padding * 4, text_rect.height() + self.padding * 2)
        return QtCore.Qt.AlignCenter | wrap

    def anchor_position(self) -> QtCore.QPoint:
        origin = self.target.mapToGlobal(QtCore.QPoint(self.margin, self.margin))
        above = [toast for toast in stacked_on(self.target) if toast.serial < self.serial]
        y = origin.y() + sum(toast.height() + self.spacing for toast in above)
        available = self.target.screen().availableGeometry()
        x = max(available.left(), min(origin.x(), available.right() + 1 - self.width()))
        y = max(available.top(), min(y, available.bottom() + 1 - self.height()))
        return QtCore.QPoint(x, y)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        bg, text_color = toast_colors(self.level)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(self.rect(), dpix(4), dpix(4))
        painter.setPen(text_color)
        text_area = self.rect().adjusted(self.padding * 2, self.padding, -self.padding * 2, -self.padding)
        painter.drawText(text_area, self.text_flags, self.text)
        painter.end()


def show_toast(target: QtWidgets.QWidget, text: str, level: str) -> Toast:
    stack = stacked_on(target)
    for oldest in stack[: max(0, len(stack) - MAX_TOASTS + 1)]:
        oldest.close()
    toast = Toast(target, text, level)
    toast.show()
    return toast
