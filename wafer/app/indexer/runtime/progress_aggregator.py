import threading

from ....core.profiling import profiler
from ....core.logs import AppLogger

FILES_CHANGED_ROLES = ("viewer", "tray")


class ProgressAggregator:
    def __init__(self, db_name, node):
        self.db_name = db_name
        self._node = node
        self.current = 0
        self.maximum = 0
        self._lock = threading.Lock()

    def reset(self):
        with self._lock:
            self._reset_unlocked()

    def _reset_unlocked(self):
        self.current = self.maximum
        self._send_progress()
        self.current = 0
        self.maximum = 0

    @profiler.profile
    def increment(self, current_inc=0, total_inc=0):
        with self._lock:
            changed = False
            if total_inc:
                self.maximum += total_inc
                changed = True
            if current_inc:
                self.current += current_inc
                changed = True
            if not changed:
                return
            if self.current >= self.maximum:
                self._reset_unlocked()
            else:
                self._send_progress()

    def send_event(self, topic, value=""):
        try:
            self._node.send_coalesced(topic, value, dst="ALL", db=self.db_name)
        except Exception as e:
            AppLogger.warning(f"[notify {topic} failed] {e}")

    def send_files_changed(self, modified=(), removed=(), created=()):
        changes = {"modified": list(modified), "removed": list(removed), "created": list(created)}
        if not any(changes.values()):
            return
        try:
            for role in FILES_CHANGED_ROLES:
                self._node.send("files.changed", changes, dst=role, db=self.db_name)
        except Exception as e:
            AppLogger.warning(f"[notify files.changed failed] {e}")

    def send_folders_changed(self, paths):
        paths = list(paths)
        if not paths:
            return
        try:
            self._node.send("folderchanged", {"paths": paths}, dst="ALL", db=self.db_name)
        except Exception as e:
            AppLogger.warning(f"[notify folderchanged failed] {e}")

    def _send_progress(self):
        try:
            self._node.send_coalesced("maximum", self.maximum, dst="ALL", db=self.db_name)
            self._node.send_coalesced("progress", self.current, dst="ALL", db=self.db_name)
        except Exception as e:
            AppLogger.warning(f"[progress notify failed] {e}")
