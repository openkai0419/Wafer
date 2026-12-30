import ctypes
import time
from ctypes import wintypes

from watchdog.events import FileSystemEventHandler

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.GetHandleInformation.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def _is_open(handle):
    return bool(kernel32.GetHandleInformation(handle, ctypes.byref(wintypes.DWORD())))


def test_stopping_after_a_watched_folder_vanished_leaves_the_handles_of_others_open(tmp_path):
    from wafer.app.indexer.watch.observer import Observer

    root = tmp_path / "watched"
    root.mkdir()
    observer = Observer()
    observer.schedule(FileSystemEventHandler(), str(root), recursive=True)
    observer.start()
    handles = []
    try:
        (emitter,) = observer.emitters
        root.rmdir()
        deadline = time.monotonic() + 10.0
        while emitter.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not emitter.is_alive()
        handles = [kernel32.CreateEventW(None, True, False, None) for _ in range(500)]
    finally:
        observer.stop()
        observer.join(10.0)

    closed = [handle for handle in handles if not _is_open(handle)]
    for handle in handles:
        if handle not in closed:
            kernel32.CloseHandle(handle)
    assert closed == []
    assert not observer.is_alive()
