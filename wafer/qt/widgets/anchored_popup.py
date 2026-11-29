from PySide6 import QtCore, QtWidgets
from shiboken6 import isValid

TRACK_INTERVAL_MS = 100


class AnchoredPopup(QtWidgets.QWidget):
    dismissed = QtCore.Signal()

    def __init__(self, target: QtWidgets.QWidget, fade_ms: int = 500):
        super().__init__(target.window())
        self.target = target
        self.dismissing = False
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowTransparentForInput)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)

        self.track_timer = QtCore.QTimer(self)
        self.track_timer.setInterval(TRACK_INTERVAL_MS)
        self.track_timer.timeout.connect(self.reposition)

        self.fade = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(fade_ms)
        self.fade.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self.fade.finished.connect(self.on_fade_finished)

    def anchor_position(self) -> QtCore.QPoint:
        raise NotImplementedError

    def show(self) -> None:
        if self.dismissing:
            return
        if not self.target_shown():
            self.withdraw()
            return
        self.move(self.anchor_position())
        self.setWindowOpacity(0.0)
        super().show()
        self.track_timer.start()
        self.fade_to(1.0)

    def hide(self) -> None:
        self.track_timer.stop()
        super().hide()

    def dismiss(self) -> None:
        self.track_timer.stop()
        self.dismissing = True
        self.fade_to(0.0)

    def target_shown(self) -> bool:
        return isValid(self.target) and self.target.isVisible()

    def withdraw(self) -> None:
        if isValid(self.target):
            self.hide()
        else:
            self.close()

    def reposition(self) -> None:
        if not self.target_shown():
            self.withdraw()
            return
        position = self.anchor_position()
        if position != self.pos():
            self.move(position)

    def fade_to(self, opacity: float) -> None:
        self.fade.stop()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(opacity)
        self.fade.start()

    def on_fade_finished(self) -> None:
        if self.dismissing:
            self.dismissed.emit()
            self.close()
