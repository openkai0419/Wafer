import threading
import time

import zmq

from wafer.core.ipc.transport import Waker


def poll_ready(waker: Waker, timeout_ms: int) -> bool:
    poller = zmq.Poller()
    poller.register(waker, zmq.POLLIN)
    return bool(poller.poll(timeout_ms))


def test_waker_wakes_a_poller_from_another_thread():
    waker = Waker()
    try:
        poller = zmq.Poller()
        poller.register(waker, zmq.POLLIN)
        started = time.monotonic()
        threading.Thread(target=waker.wake, daemon=True).start()
        assert poller.poll(5000)
        assert time.monotonic() - started < 1.0
    finally:
        waker.close()


def test_waker_coalesces_repeated_wakes():
    waker = Waker()
    try:
        for _ in range(5):
            waker.wake()
        assert waker._reader.recv(64) == b"\x00"
    finally:
        waker.close()


def test_clear_drains_and_rearms_the_waker():
    waker = Waker()
    try:
        waker.wake()
        waker.wake()
        assert poll_ready(waker, 1000)
        waker.clear()
        assert not poll_ready(waker, 0)
        waker.wake()
        assert poll_ready(waker, 1000)
    finally:
        waker.close()


def test_close_releases_both_sockets_and_later_calls_are_harmless():
    waker = Waker()
    waker.close()
    assert waker._reader.fileno() == -1
    assert waker._writer.fileno() == -1
    waker.wake()
    waker.clear()
    waker.close()
