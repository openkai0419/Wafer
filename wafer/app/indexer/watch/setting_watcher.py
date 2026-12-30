import os
from watchdog.events import FileSystemEventHandler
from ....core.logs import AppLogger
from ....core.common.signal import Signal
from .observer import Observer


class SettingWatcher(FileSystemEventHandler):
    def __init__(self, setting_db):
        self.source_folders_changed = Signal()
        self.ignore_changed = Signal()
        self._db = setting_db
        self._db_path = os.path.abspath(setting_db.db_name)
        self._last_mtime = os.path.getmtime(self._db_path) if os.path.exists(self._db_path) else None
        source_folders, ignores, ignore_patterns = self._db.get_all_folder_settings()
        self._source_cache = set(source_folders)
        self._ignore_cache = set(ignores)
        self._ignore_patterns_cache = set(ignore_patterns)
        self._observer = Observer()

    def on_modified(self, event):
        if os.path.abspath(event.src_path) != self._db_path:
            return
        try:
            if not os.path.exists(self._db_path):
                return
            mtime = os.stat(self._db_path).st_mtime
            if self._last_mtime is not None and mtime == self._last_mtime:
                return
            self._last_mtime = mtime
            self._check_changes()
        except Exception as e:
            AppLogger.warning(f"SettingWatcher error: {e}", exc=e)

    def _check_changes(self):
        source_folders, ignores_raw, ignore_patterns_raw = self._db.get_all_folder_settings()
        source_folders = set(source_folders)
        if source_folders != self._source_cache:
            AppLogger.debug(f"setting changed: source folders ({len(source_folders)})")
            self._source_cache = source_folders
            self.source_folders_changed.emit(list(source_folders))
        ignores = set(ignores_raw)
        ignore_patterns = set(ignore_patterns_raw)
        if ignores != self._ignore_cache or ignore_patterns != self._ignore_patterns_cache:
            if ignores != self._ignore_cache:
                AppLogger.debug(f"setting changed: ignore folders ({len(ignores)})")
                self._ignore_cache = ignores
            if ignore_patterns != self._ignore_patterns_cache:
                AppLogger.debug(f"setting changed: ignore patterns ({len(ignore_patterns)})")
                self._ignore_patterns_cache = ignore_patterns
            self.ignore_changed.emit(list(ignores), list(ignore_patterns))

    def start(self):
        dir_path = os.path.dirname(self._db_path) or "."
        self._observer.schedule(self, dir_path, recursive=False)
        self._observer.start()

    def stop(self):
        try:
            self._observer.stop()
            self._observer.join(timeout=5.0)
        except Exception as e:
            AppLogger.warning("[SettingWatcher] Observer stop failed", exc=e)
