from __future__ import annotations

import contextlib
import contextvars
import glob
import logging
import logging.handlers
import os
import re
import sys
import threading
from collections import deque
from datetime import datetime
from typing import NamedTuple

import psutil

import traceback

from ..constants import DEV_MODE
from .common.paths import resolve_data_path
from .common.profile import current_profile
from .common.signal import Signal

_LOG_PATH = resolve_data_path(".log")
_CRASH_LOG_PATH = resolve_data_path(".crashlog")
_logger = None
_initialized = False
_role = ""
_scoped_db: contextvars.ContextVar[str] = contextvars.ContextVar("scoped_db", default="")

LOG_SINK_ROLES = ("viewer", "webui")


def _is_pid_active(pid):
    return psutil.pid_exists(pid)


def _cleanup_old_logs(log_dir=_LOG_PATH, keep_latest=10):
    try:
        mtimes = {}
        for f in glob.glob(os.path.join(log_dir, "*.log*")):
            try:
                mtimes[f] = os.path.getmtime(f)
            except FileNotFoundError:
                continue
        log_files = sorted(mtimes, key=mtimes.get, reverse=True)
        deleted = 0
        primary_files = [f for f in log_files if re.match(r".*\.log$", f)]
        for f in log_files:
            base = re.sub(r"\.log(?:\.\d+)?$", ".log", f)
            if base not in primary_files[:keep_latest]:
                match = re.search(r"(?:^|_)(\d+)\.log$", os.path.basename(base))
                if match:
                    pid = int(match.group(1))
                    if _is_pid_active(pid):
                        continue
                try:
                    os.remove(f)
                    deleted += 1
                except FileNotFoundError:
                    continue
                except Exception as e:
                    AppLogger.warning(f"Failed to delete {f}: {e}")
        return deleted
    except Exception as e:
        AppLogger.warning(f"_cleanup_old_logs failed: {e}")
        return 0


def _cleanup_crash_logs(crash_dir=_CRASH_LOG_PATH, keep_latest=20):
    try:
        log_files = sorted(
            glob.glob(os.path.join(crash_dir, "crash_*.log")),
            key=os.path.getmtime,
            reverse=True,
        )
        deleted = 0
        for f in log_files:
            try:
                size = os.path.getsize(f)
            except OSError:
                continue
            if size == 0:
                match = re.search(r"crash_(\d+)\.log$", os.path.basename(f))
                if match and _is_pid_active(int(match.group(1))):
                    continue
                try:
                    os.remove(f)
                    deleted += 1
                except Exception as e:
                    AppLogger.warning(f"Failed to delete {f}: {e}")
                continue
        non_empty = [f for f in log_files if os.path.exists(f) and os.path.getsize(f) > 0]
        for f in non_empty[keep_latest:]:
            match = re.search(r"crash_(\d+)\.log$", os.path.basename(f))
            if match and _is_pid_active(int(match.group(1))):
                continue
            try:
                os.remove(f)
                deleted += 1
            except Exception as e:
                AppLogger.warning(f"Failed to delete {f}: {e}")
        return deleted
    except Exception as e:
        AppLogger.warning(f"_cleanup_crash_logs failed: {e}")
        return 0


def _handler_level() -> int:
    return logging.DEBUG if AppLogger.debug_enabled else logging.INFO


def _make_log_id(role: str = "", db: str = "") -> str:
    pid = os.getpid()
    name = f"{role}-{db}" if role and db else role
    return f"{name}_{pid}" if name else str(pid)


class _LoggerFactory:
    _instance = None
    _file_handler = None
    _log_id = None

    @classmethod
    def _make_file_handler(cls, log_id: str):
        os.makedirs(_LOG_PATH, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(
            os.path.join(_LOG_PATH, f"{log_id}.log"),
            maxBytes=100000,
            backupCount=5,
            encoding="utf-8",
            delay=True,
        )
        fh.setLevel(_handler_level())
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        return fh

    @classmethod
    def _set_file_handler(cls, log_id: str):
        if cls._file_handler is not None:
            old_path = cls._file_handler.baseFilename
            cls._instance.removeHandler(cls._file_handler)
            cls._file_handler.close()
            new_path = os.path.join(_LOG_PATH, f"{log_id}.log")
            if os.path.exists(old_path) and os.path.normpath(old_path) != os.path.normpath(new_path):
                try:
                    os.rename(old_path, new_path)
                except OSError:
                    pass
        fh = cls._make_file_handler(log_id)
        cls._instance.addHandler(fh)
        cls._file_handler = fh
        cls._log_id = log_id

    @classmethod
    def get(cls, role: str = "", db: str = ""):
        log_id = _make_log_id(role, db)
        if cls._instance is not None:
            if log_id != cls._log_id:
                cls._set_file_handler(log_id)
            return cls._instance
        logger = logging.getLogger(f"AppLog-{log_id}")
        logger.setLevel(logging.DEBUG)
        if not logger.handlers and sys.stderr is not None:
            stream_handler = logging.StreamHandler()
            stream_handler.setLevel(_handler_level())
            stream_handler.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
            logger.addHandler(stream_handler)
        cls._instance = logger
        cls._set_file_handler(log_id)
        return logger


class Problem(NamedTuple):
    time: datetime
    level: str
    text: str


class AppLogger:
    on_critical = Signal()
    on_uncaught_exception = Signal()
    on_error = Signal()
    on_warning = Signal()
    on_info = Signal()
    on_debug = Signal()
    debug_enabled = DEV_MODE or current_profile() is not None
    problems: deque[Problem] = deque(maxlen=200)
    _node = None
    _role = ""
    _db = ""

    @staticmethod
    def set_role(role: str, db: str = ""):
        global _logger, _role
        _role = role
        AppLogger._role = role
        AppLogger._db = db
        _logger = _LoggerFactory.get(role, db)

    @staticmethod
    def set_node(node, role: str = "", db: str = ""):
        AppLogger._node = node
        if role:
            AppLogger.set_role(role, db)

    @staticmethod
    def current_db() -> str:
        return _scoped_db.get() or AppLogger._db

    @staticmethod
    @contextlib.contextmanager
    def db_scope(db: str):
        token = _scoped_db.set(db)
        try:
            yield
        finally:
            _scoped_db.reset(token)

    @staticmethod
    def _tagged(text: str) -> str:
        db = AppLogger.current_db()
        return f"[{db}] {text}" if db else text

    @staticmethod
    def _forward(level: str, text: str):
        node = AppLogger._node
        if node is None or not node.is_registered:
            return
        payload = {"level": level, "text": text, "db": AppLogger.current_db()}
        for dst in LOG_SINK_ROLES:
            if dst == AppLogger._role:
                continue
            try:
                node.send("dev.log", payload, dst=dst, lazy=True)
            except Exception:
                pass  # IPC forward is best-effort; logging here risks recursion

    @staticmethod
    def _format_with_exc(text: str, exc: BaseException | None) -> str:
        if exc is None:
            return text
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        return f"{text}\n{tb.rstrip()}"

    @staticmethod
    def error(text: str, *, exc: BaseException | None = None) -> None:
        if _logger is not None:
            _logger.error(AppLogger._tagged(text), exc_info=exc)
        full = AppLogger._format_with_exc(text, exc)
        AppLogger.problems.append(Problem(datetime.now(), "error", full))
        AppLogger.on_error.emit(full)
        AppLogger._forward("error", full)

    @staticmethod
    def warning(text: str, *, exc: BaseException | None = None) -> None:
        if _logger is not None:
            _logger.warning(AppLogger._tagged(text), exc_info=exc)
        full = AppLogger._format_with_exc(text, exc)
        AppLogger.problems.append(Problem(datetime.now(), "warning", full))
        AppLogger.on_warning.emit(full)
        AppLogger._forward("warning", full)

    @staticmethod
    def info(text: str) -> None:
        if _logger is not None:
            _logger.info(AppLogger._tagged(text))
        AppLogger.on_info.emit(text)
        AppLogger._forward("info", text)

    @staticmethod
    def debug(text: str) -> None:
        if not AppLogger.debug_enabled:
            return
        if _logger is not None:
            _logger.debug(AppLogger._tagged(text))
        AppLogger.on_debug.emit(text)
        AppLogger._forward("debug", text)


def debug_non_recursive(text: str) -> None:
    if not AppLogger.debug_enabled:
        return
    try:
        logger = _logger if _logger is not None else _LoggerFactory.get(_role)
        logger.debug(AppLogger._tagged(text))
    except Exception:
        pass


def _report_uncaught(text, exc_info):
    if _logger is not None:
        _logger.critical(text, exc_info=exc_info)
    full = AppLogger._format_with_exc(text, exc_info[1])
    AppLogger.problems.append(Problem(datetime.now(), "critical", full))
    AppLogger.on_critical.emit(full)
    AppLogger._forward("critical", full)


def _create_exception_hook():
    def exception_hook(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        exc_info = (exc_type, exc_value, exc_traceback)
        thread = threading.current_thread()
        if thread is not threading.main_thread():
            # Qt's pool threads report here, not to threading.excepthook; a dialog off the main thread crashes Qt
            _report_uncaught(f"Uncaught exception in thread {thread.name}", exc_info)
            return
        _report_uncaught("Uncaught exception", exc_info)
        try:
            AppLogger.on_uncaught_exception.emit()
        except Exception as e:
            print(f"Failed to show error dialog: {e}", file=sys.stderr)
        sys.exit(1)

    return exception_hook


def _create_threading_exception_hook():
    def hook(args):
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else "<unknown>"
        _report_uncaught(f"Uncaught exception in thread {name}", (args.exc_type, args.exc_value, args.exc_traceback))

    return hook


def _initialize():
    global _logger, _initialized
    if _initialized:
        return
    _logger = _LoggerFactory.get()
    sys.excepthook = _create_exception_hook()
    threading.excepthook = _create_threading_exception_hook()
    _cleanup_old_logs(keep_latest=5)
    _cleanup_crash_logs(keep_latest=20)
    _initialized = True


_initialize()
