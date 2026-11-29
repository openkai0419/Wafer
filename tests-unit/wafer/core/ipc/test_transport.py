import threading
import time
from types import SimpleNamespace

import pytest
import zmq

from wafer.core.ipc import transport
from wafer.core.ipc.transport import WAKER_FALLBACK_POLL_MS, Waker
from wafer.core.logs import AppLogger


@pytest.fixture
def warnings(monkeypatch):
    logged = SimpleNamespace(warnings=[])
    monkeypatch.setattr(AppLogger, "warning", lambda text, exc=None: logged.warnings.append(text))
    return logged.warnings


@pytest.fixture
def waker():
    instance = Waker()
    yield instance
    instance.close()


def poll_ready(waker: Waker, timeout_ms: int) -> bool:
    poller = zmq.Poller()
    waker.register_in(poller)
    return bool(poller.poll(timeout_ms))


def test_waker_wakes_a_poller_from_another_thread(waker):
    poller = zmq.Poller()
    waker.register_in(poller)
    started = time.monotonic()
    threading.Thread(target=waker.wake, daemon=True).start()
    assert poller.poll(5000)
    assert time.monotonic() - started < 1.0


def test_waker_coalesces_repeated_wakes(waker):
    for _ in range(5):
        waker.wake()
    assert waker._pair[0].recv(64) == b"\x00"


def test_clear_drains_and_rearms_the_waker(waker):
    waker.wake()
    waker.wake()
    assert poll_ready(waker, 1000)
    assert waker.clear() is False
    assert not poll_ready(waker, 0)
    waker.wake()
    assert poll_ready(waker, 1000)


def test_a_broken_pair_is_recreated_once_and_reported(waker, warnings):
    waker._pair[1].close()
    assert poll_ready(waker, 1000)

    assert waker.clear() is True
    assert waker.usable
    assert not poll_ready(waker, 0)
    waker.wake()
    assert poll_ready(waker, 1000)
    assert waker.clear() is False
    assert len(warnings) == 1
    assert "recreated" in warnings[0]

    waker._pair[1].close()
    assert waker.clear() is True
    assert len(warnings) == 1


def test_a_failed_wake_recreates_the_pair_on_the_next_clear(waker, warnings):
    waker._pair[1].close()
    waker.wake()
    assert waker.clear() is True
    waker.wake()
    assert poll_ready(waker, 1000)


def test_when_the_pair_cannot_be_recreated_the_loop_falls_back_to_short_polls(waker, warnings, monkeypatch):
    def refuse():
        raise OSError("no sockets")

    monkeypatch.setattr(transport.socket, "socketpair", refuse)
    waker._pair[1].close()

    assert waker.clear() is True
    assert not waker.usable
    assert waker.poll_timeout(1000) == WAKER_FALLBACK_POLL_MS
    poller = zmq.Poller()
    waker.register_in(poller)
    assert not poller.sockets
    waker.wake()
    assert waker.clear() is False
    assert len(warnings) == 1
    assert f"{WAKER_FALLBACK_POLL_MS} ms" in warnings[0]


def test_close_releases_both_sockets_and_later_calls_are_harmless():
    waker = Waker()
    reader, writer = waker._pair
    waker.close()
    assert reader.fileno() == -1
    assert writer.fileno() == -1
    waker.wake()
    assert waker.clear() is False
    waker.close()
