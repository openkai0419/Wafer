import threading

from watchdog.observers.api import BaseObserver
from watchdog.observers.read_directory_changes import WindowsApiEmitter
from watchdog.observers.winapi import close_directory_handle


class SingleCloseEmitter(WindowsApiEmitter):
    """watchdog stops an emitter twice when its folder vanishes: by itself, then with its observer.

    Windows reuses handle numbers, so closing the folder's handle again closes one that belongs to something else.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._close_lock = threading.Lock()

    def on_thread_stop(self):
        with self._close_lock:
            handle, self._whandle = self._whandle, None
        if handle:
            close_directory_handle(handle)


class Observer(BaseObserver):
    def __init__(self):
        super().__init__(SingleCloseEmitter)
