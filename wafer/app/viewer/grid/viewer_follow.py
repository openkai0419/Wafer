from contextlib import contextmanager, nullcontext

from PySide6 import QtCore


def following_paused(follower):
    return nullcontext() if follower is None else follower.paused()


class ViewerFollower(QtCore.QObject):
    def __init__(self, view, model, parent=None):
        super().__init__(parent)
        self.view = view
        self.model = model
        self.enabled = False
        self.behind = False
        self.pause_depth = 0
        model.pathChanged.connect(self.on_path_changed)
        view.layout_ready.connect(self.on_grid_ready)
        view.activated.connect(self.on_grid_ready)

    def set_enabled(self, enabled: bool) -> None:
        if enabled == self.enabled:
            return
        self.enabled = enabled
        self.behind = False
        if enabled:
            self.move_to_current()

    @contextmanager
    def paused(self):
        self.pause_depth += 1
        try:
            yield
        finally:
            self.pause_depth -= 1

    def move_to_current(self) -> None:
        path = self.model.path()
        if not self.enabled or path is None:
            return
        self.behind = not self.view.can_scroll_to_items()
        if self.behind or self.view.is_scrolling():
            return
        index = self.view.items.index_of_path(path)
        if index is not None and index < len(self.view.rects):
            self.view.scroll_to_index(index, animated=True)

    def on_path_changed(self, path) -> None:
        if not self.pause_depth:
            self.move_to_current()

    def on_grid_ready(self) -> None:
        if self.behind:
            QtCore.QTimer.singleShot(0, self, self.catch_up)

    def catch_up(self) -> None:
        if self.behind:
            self.move_to_current()
