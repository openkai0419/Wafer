from PySide6 import QtCore, QtWidgets

from ....qt.common.dpi import dpix


class OverlayStack(QtWidgets.QWidget):
    def __init__(self, parent: QtWidgets.QWidget):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint)
        self._parent = parent
        self._persistent: list[tuple[str, QtWidgets.QWidget]] = []
        self._margin = dpix(8)
        self._spacing = dpix(4)
        self._pos_anim_group: list[QtCore.QPropertyAnimation] = []
        parent.installEventFilter(self)
        self.resize(parent.size())
        self.show()
        self.raise_()

    def eventFilter(self, watched, event):
        if not isinstance(event, QtCore.QEvent):
            return False
        if watched == self._parent and event.type() == QtCore.QEvent.Resize:
            self.resize(self._parent.size())
        return super().eventFilter(watched, event)

    def push_persistent(self, widget: QtWidgets.QWidget, key: str) -> QtWidgets.QWidget:
        for k, w in self._persistent:
            if k == key:
                return w
        widget.setParent(self)
        self._persistent.append((key, widget))
        self._relayout(animated=False)
        return widget

    def remove_persistent(self, key: str):
        for i, (k, w) in enumerate(self._persistent):
            if k == key:
                self._persistent.pop(i)
                w.hide()
                self._relayout(animated=True)
                return

    def show_persistent(self, key: str):
        for k, w in self._persistent:
            if k == key:
                w.show()
                self._relayout(animated=True)
                return

    def hide_persistent(self, key: str):
        for k, w in self._persistent:
            if k == key:
                w.hide()
                self._relayout(animated=True)
                return

    def _relayout(self, animated: bool = False):
        for anim in self._pos_anim_group:
            anim.stop()
        self._pos_anim_group.clear()
        y = self._margin
        x = self._margin
        for _key, w in self._persistent:
            if not w.isVisible():
                continue
            target = QtCore.QPoint(x, y)
            if animated and w.pos() != target and w.pos() != QtCore.QPoint(0, 0):
                self._animate_move(w, target)
            else:
                w.move(target)
            y += w.height() + self._spacing

    def _animate_move(self, widget: QtWidgets.QWidget, target: QtCore.QPoint):
        anim = QtCore.QPropertyAnimation(widget, b"pos", self)
        anim.setDuration(200)
        anim.setStartValue(widget.pos())
        anim.setEndValue(target)
        anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self._pos_anim_group.append(anim)
        anim.start()
