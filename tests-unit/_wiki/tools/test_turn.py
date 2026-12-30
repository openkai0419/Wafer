import subprocess
import sys
import threading
from pathlib import Path

import psutil
import pytest
from wafer.core.platform.window_lock import WindowLock
from wikitools.shoot import turn as shoot_turn
from wikitools.shoot.turn import owner_of, turn

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / "_wiki" / "tools"
HOLDER = """
import os, sys, time
sys.path[:0] = [sys.argv[3], sys.argv[4]]
from pathlib import Path
from wikitools.shoot.turn import turn
with turn(Path(sys.argv[2]), Path(sys.argv[1])):
    print(os.getpid(), flush=True)
    time.sleep(120)
"""


@pytest.fixture
def holder(tmp_path):
    """Another shoot (a process) that holds the turn at tmp_path/turn.lock from the checkout tmp_path/other. The python.exe of
    a venv runs the script in a child process, which ends a little after a killed parent: this is the one with the lock."""
    proc = subprocess.Popen([sys.executable, "-c", HOLDER, str(tmp_path / "turn.lock"), str(tmp_path / "other"), str(REPO), str(TOOLS)], stdout=subprocess.PIPE, text=True)
    try:
        yield psutil.Process(int(proc.stdout.readline()))
    finally:
        proc.kill()
        proc.wait(10)


class Waits(list):
    """The lines a waiting shoot has logged. `said` is set by the first one."""

    def __init__(self):
        super().__init__()
        self.said = threading.Event()

    def info(self, message: str, *args, **kwargs) -> None:
        self.append(message)
        self.said.set()


@pytest.fixture
def waits(monkeypatch):
    lines = Waits()
    monkeypatch.setattr(shoot_turn, "POLL", 0.05)
    monkeypatch.setattr(shoot_turn.AppLogger, "info", lines.info)
    return lines


def take_in_thread(lock: Path, checkout: Path) -> tuple[threading.Thread, threading.Event]:
    taken = threading.Event()

    def run():
        with turn(checkout, lock):
            taken.set()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, taken


def test_a_second_shoot_waits_until_the_first_ends(holder, waits, tmp_path):
    lock = tmp_path / "turn.lock"
    thread, taken = take_in_thread(lock, tmp_path / "mine")
    assert waits.said.wait(60)
    assert not taken.wait(1.0)
    assert owner_of(lock)["checkout"] == str(tmp_path / "other")
    assert len(waits) == 1 and str(tmp_path / "other") in waits[0] and owner_of(lock)["started"] in waits[0]
    holder.kill()
    holder.wait(10)
    assert taken.wait(10)
    thread.join(10)


def test_a_turn_left_by_a_shoot_that_died_is_taken_at_once(holder, waits, tmp_path):
    lock = tmp_path / "turn.lock"
    holder.kill()
    holder.wait(10)
    assert owner_of(lock)["checkout"] == str(tmp_path / "other")
    with turn(tmp_path / "mine", lock):
        assert owner_of(lock)["checkout"] == str(tmp_path / "mine")
    assert waits == []


def test_the_turn_is_given_back_when_the_shoot_fails(tmp_path):
    lock = tmp_path / "turn.lock"
    with pytest.raises(RuntimeError, match="capture failed"), turn(tmp_path, lock):
        assert WindowLock.is_held_at(str(lock))
        raise RuntimeError("capture failed")
    assert not WindowLock.is_held_at(str(lock))
    assert owner_of(lock) is None
