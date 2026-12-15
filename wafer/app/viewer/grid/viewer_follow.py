from contextlib import contextmanager, nullcontext

from PySide6 import QtCore


def following_paused(follower):
    return nullcontext() if follower is None else follower.paused()


class ViewerFollower(QtCore.QObject):
    def __init__(self, view, model, file_viewer, parent=None):
        super().__init__(parent)
        self.view = view
        self.model = model
        self.file_viewer = file_viewer
        self.enabled = False
        self.smooth = True
        self.behind = False
        self.pause_depth = 0
        self.paused_path = None
        model.pathChanged.connect(self.on_path_changed)
        file_viewer.slide_shown.connect(self.on_slide_shown)
        file_viewer.slideshow_stopped.connect(view.stop_flow)
        view.layout_ready.connect(self.on_grid_ready)
        view.activated.connect(self.on_grid_ready)

    def set_enabled(self, enabled: bool) -> None:
        if enabled == self.enabled:
            return
        self.enabled = enabled
        if enabled:
            self.move_once()
            return
        self.behind = False
        self.view.stop_flow()

    def set_smooth(self, smooth: bool) -> None:
        if smooth == self.smooth:
            return
        self.smooth = smooth
        if not smooth:
            self.view.stop_flow()

    @contextmanager
    def paused(self):
        self.pause_depth += 1
        try:
            yield
        finally:
            self.pause_depth -= 1

    def target_index(self) -> int | None:
        path = self.model.path()
        if not self.enabled or path is None:
            return None
        if not self.view.can_scroll_to_items():
            self.behind = True
            return None
        if self.view.is_scrolling():
            return None
        index = self.view.items.index_of_path(path)
        if index is None or index >= len(self.view.rects):
            return None
        return index

    def move_once(self) -> None:
        index = self.target_index()
        if index is None:
            return
        self.behind = False
        self.view.scroll_to_index(index, animated=True)

    def on_path_changed(self, path) -> None:
        self.paused_path = path if self.pause_depth else None
        if self.pause_depth or (self.smooth and self.file_viewer.autoplay_active):
            return
        self.move_once()

    def on_slide_shown(self, duration_ms: int, count: int) -> None:
        if not self.smooth:
            return
        if duration_ms == 0 and self.model.path() == self.paused_path:
            self.view.stop_flow()
            return
        index = self.target_index()
        if index is None:
            return
        view = self.view
        if duration_ms == 0 or view.flow_distance(index) > view.scroll_viewport_length():
            self.move_once()
            return
        self.behind = False
        view.flow_to_index(min(index + count, len(view.rects) - 1), duration_ms)

    def on_grid_ready(self) -> None:
        if self.behind:
            QtCore.QTimer.singleShot(0, self, self.catch_up)

    def catch_up(self) -> None:
        if self.behind:
            self.behind = False
            self.move_once()
