"""Hold every Qt signal-slot lock, so a call that waits for one with the GIL held hangs at once.

Qt guards connections with a pool of mutexes picked by object address. When the last Python
reference to a QObject goes, shiboken releases the GIL and runs ~QObject, which calls the
sender's disconnectNotify while it holds the object's mutex; `_Blocker` waits there. One such
object per mutex of the pool holds them all, the way the main thread holds one while it
destroys a QObject and waits for the GIL. A call that then needs a lock either waits with the
GIL released (the process goes on) or with the GIL held (the process hangs: check it in a
child process, `run_child`).
"""

import contextlib
import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import shiboken6
from PySide6 import QtCore

ROOT = Path(__file__).resolve().parents[1]
MUTEX_POOL_SIZE = 131  # signalSlotLock() in Qt's qobject.cpp
_ENTER_TIMEOUT_S = 5
_WORKER_GRACE_S = 2
CHILD_TIMEOUT_S = 25


class _Blocker(QtCore.QObject):
    signal = QtCore.Signal()

    def __init__(self, entered: threading.Semaphore, release: threading.Event):
        super().__init__()
        self._entered = entered
        self._release = release

    def disconnectNotify(self, signal):
        self._entered.release()
        self._release.wait()


def _one_object_per_mutex() -> list[QtCore.QObject]:
    by_mutex: dict[int, QtCore.QObject] = {}
    spare = []  # kept until the pool is full, so no address comes back
    while len(by_mutex) < MUTEX_POOL_SIZE:
        obj = QtCore.QObject()
        mutex = shiboken6.getCppPointer(obj)[0] % MUTEX_POOL_SIZE
        if mutex in by_mutex:
            spare.append(obj)
        else:
            by_mutex[mutex] = obj
    return list(by_mutex.values())


@contextlib.contextmanager
def signal_slot_locks_held():
    entered = threading.Semaphore(0)
    release = threading.Event()
    blocker = _Blocker(entered, release)
    boxes = [[obj] for obj in _one_object_per_mutex()]
    for box in boxes:
        blocker.signal.connect(box[0].deleteLater)
    # box.pop drops the last reference on the helper thread
    helpers = [threading.Thread(target=box.pop, daemon=True) for box in boxes]
    for helper in helpers:
        helper.start()
    try:
        for _ in helpers:
            if not entered.acquire(timeout=_ENTER_TIMEOUT_S):
                raise RuntimeError("could not hold every Qt signal-slot lock")
        yield
    finally:
        release.set()
        for helper in helpers:
            helper.join()


def call_with_signal_slot_locks_held(call):
    """Run call on a worker thread while every lock is held and return its result.

    Hangs the process when call waits for a lock with the GIL held.
    """
    outcome = {}

    def run():
        try:
            outcome["value"] = call()
        except BaseException as exc:
            outcome["error"] = exc

    worker = threading.Thread(target=run)
    with signal_slot_locks_held():
        worker.start()
        worker.join(_WORKER_GRACE_S)  # returns only if the worker lets go of the GIL
    worker.join()
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


def run_child(code: str, tmp_path: Path) -> str:
    """Run code with a QApplication, made as main._create_app does, in a fresh Python that has its own
    AppData; return its stdout."""
    prelude = (
        "from PySide6 import QtWidgets\n"
        "from wafer.qt.common.image import load_image_plugins\n"
        "app = QtWidgets.QApplication([])\n"
        "load_image_plugins()\n"
    )
    env = {**os.environ, "WIN_PD_OVERRIDE_LOCAL_APPDATA": str(tmp_path / "appdata")}
    try:
        result = subprocess.run(
            [sys.executable, "-c", prelude + textwrap.dedent(code)],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=CHILD_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise AssertionError(f"the child hung for {CHILD_TIMEOUT_S} s: a call waited for a Qt signal-slot lock with the GIL held") from exc
    assert result.returncode == 0, result.stderr
    return result.stdout
