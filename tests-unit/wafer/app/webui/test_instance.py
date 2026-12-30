import pytest

from wafer.app.webui import instance, state
from wafer.app.webui.instance import WebUILock, activate_webui_window, claim_webui, replace_webui, restore_webui
from wafer.core.platform import window_lock
from wafer.core.store.workspace import WorkspaceStore


@pytest.fixture(autouse=True)
def lock_file(tmp_path, monkeypatch):
    for module in (instance, state):
        monkeypatch.setattr(module, "resolve_temp_path", lambda name: str(tmp_path / name))
    monkeypatch.setattr(window_lock, "sleep", lambda seconds: None)


@pytest.fixture
def activated(monkeypatch):
    calls = []
    monkeypatch.setattr(instance, "activate_window", calls.append)
    return calls


@pytest.fixture
def store(tmp_path, monkeypatch):
    store = WorkspaceStore(path=str(tmp_path / "workspace.json"))
    monkeypatch.setattr(WorkspaceStore, "_instance", store)
    return store


@pytest.fixture
def spawned(monkeypatch):
    calls = []
    monkeypatch.setattr(instance.AppProcess, "new_main", lambda *args, **kwargs: calls.append((args, kwargs)))
    return calls


def test_is_open_follows_the_lock():
    assert WebUILock.is_open() is False
    lock = WebUILock.acquire()
    try:
        assert WebUILock.is_open() is True
        assert WebUILock.acquire() is None
    finally:
        lock.release()
    assert WebUILock.is_open() is False


def test_claim_webui_takes_a_free_lock(activated):
    lock = claim_webui()
    try:
        assert lock is not None
        assert WebUILock.is_open() is True
        assert activated == []
    finally:
        lock.release()


def test_claim_webui_forgets_the_url_of_the_last_run(activated):
    state.write_state("http://127.0.0.1:8787")
    lock = claim_webui()
    try:
        assert state.read_url() == ""
    finally:
        lock.release()


def test_claim_webui_keeps_the_url_of_the_running_webui(activated):
    held = WebUILock.acquire()
    state.write_state("http://127.0.0.1:8787")
    try:
        assert claim_webui() is None
        assert state.read_url() == "http://127.0.0.1:8787"
    finally:
        held.release()


def test_claim_webui_brings_the_running_window_forward(activated):
    held = WebUILock.acquire()
    held.set_window(77)
    try:
        assert claim_webui() is None
        assert activated == [77]
    finally:
        held.release()


def test_claim_webui_gives_up_when_the_owner_has_no_window(activated):
    held = WebUILock.acquire()
    try:
        assert claim_webui() is None
        assert activated == []
    finally:
        held.release()


def test_claim_webui_stops_at_once_when_a_headless_webui_holds_the_lock(activated, monkeypatch):
    held = WebUILock.acquire()
    held.mark_headless()
    attempts = []
    monkeypatch.setattr(WebUILock, "acquire", classmethod(lambda cls: attempts.append(1)))
    try:
        assert claim_webui() is None
        assert activated == []
        assert len(attempts) == 1
    finally:
        held.release()


def test_runs_headless_follows_the_owner(activated):
    held = WebUILock.acquire()
    try:
        assert WebUILock.runs_headless() is False
        held.set_window(77)
        assert WebUILock.runs_headless() is False
        held.mark_headless()
        assert WebUILock.runs_headless() is True
    finally:
        held.release()
    assert WebUILock.runs_headless() is False


def test_activate_webui_window_needs_an_owner(activated):
    assert activate_webui_window() is False
    assert activated == []


def test_restore_webui_spawns_without_clearing_the_record(store, spawned):
    store.record_windows(webui=True)
    restore_webui()
    assert spawned == [(("--webui",), {})]
    assert store.get_restore_webui() is True


def test_restore_webui_does_nothing_when_not_recorded(store, spawned):
    restore_webui()
    assert spawned == []


def test_restore_webui_does_not_spawn_a_second_one(store, spawned):
    store.record_windows(webui=True)
    held = WebUILock.acquire()
    try:
        restore_webui()
        assert spawned == []
    finally:
        held.release()


def test_replace_webui_asks_the_new_process_to_take_over(spawned):
    replace_webui()
    assert spawned == [(("--webui",), {"extra_env": {"WAFER_REPLACE_WEBUI": "1"}})]
