import os
import subprocess
import sys
from pathlib import Path

import pytest

from wafer.core.platform import window_lock, workspace_lock
from wafer.core.platform.window_lock import WindowOwner
from wafer.core.platform.workspace_lock import WorkspaceLock


@pytest.fixture(autouse=True)
def lock_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace_lock, "resolve_temp_path", lambda name: str(tmp_path / name))
    return tmp_path / "workspaces"


def test_second_acquire_fails_while_held():
    first = WorkspaceLock.acquire("s1")
    assert first is not None
    assert WorkspaceLock.acquire("s1") is None
    first.release()
    again = WorkspaceLock.acquire("s1")
    assert again is not None
    again.release()


def test_acquire_exposes_slot_id():
    lock = WorkspaceLock.acquire("s1")
    assert lock.slot_id == "s1"
    lock.release()


def test_different_slots_are_independent():
    first = WorkspaceLock.acquire("a")
    second = WorkspaceLock.acquire("b")
    assert first is not None
    assert second is not None
    first.release()
    second.release()


def test_open_slot_ids_reports_only_held():
    held = WorkspaceLock.acquire("a")
    assert WorkspaceLock.open_slot_ids(["a", "b"]) == ["a"]
    held.release()
    assert WorkspaceLock.open_slot_ids(["a", "b"]) == []


def test_open_slot_ids_does_not_keep_probed_locks():
    WorkspaceLock.acquire("a").release()
    WorkspaceLock.open_slot_ids(["a"])
    lock = WorkspaceLock.acquire("a")
    assert lock is not None
    lock.release()


def test_open_slot_ids_keeps_the_given_order():
    locks = [WorkspaceLock.acquire(slot_id) for slot_id in ("a", "b", "c")]
    try:
        assert WorkspaceLock.open_slot_ids(["c", "x", "a", "b"]) == ["c", "a", "b"]
    finally:
        for lock in locks:
            lock.release()


def test_open_slot_ids_creates_no_lock_files(lock_dir):
    assert WorkspaceLock.open_slot_ids(["a", "b"]) == []
    assert not lock_dir.exists() or list(lock_dir.iterdir()) == []


def test_first_window_when_no_other_workspace_is_open():
    lock = WorkspaceLock.acquire("a", ["a", "b"])
    try:
        assert lock.first_window is True
    finally:
        lock.release()


def test_not_first_window_while_another_workspace_is_open():
    other = WorkspaceLock.acquire("b")
    lock = WorkspaceLock.acquire("a", ["a", "b"])
    try:
        assert lock.first_window is False
    finally:
        lock.release()
        other.release()


def test_first_window_again_after_every_window_closed():
    WorkspaceLock.acquire("b").release()
    lock = WorkspaceLock.acquire("a", ["b"])
    try:
        assert lock.first_window is True
    finally:
        lock.release()


def test_exactly_one_of_many_windows_started_together_is_first(tmp_path):
    code = (
        "import os, sys\n"
        "from wafer.core.platform import workspace_lock\n"
        "workspace_lock.resolve_temp_path = lambda name: os.path.join(sys.argv[1], name)\n"
        "slots = ['s0', 's1', 's2', 's3', 's4']\n"
        "sys.stdin.readline()\n"
        "lock = workspace_lock.WorkspaceLock.acquire(sys.argv[2], slots)\n"
        "print(lock.first_window, flush=True)\n"
        "sys.stdin.readline()\n"
    )
    children = [
        subprocess.Popen(
            [sys.executable, "-c", code, str(tmp_path), f"s{i}"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            cwd=Path(__file__).parents[4],
        )
        for i in range(5)
    ]
    try:
        for child in children:
            child.stdin.write("\n")
            child.stdin.flush()
        answers = [child.stdout.readline().strip() for child in children]
    finally:
        for child in children:
            child.communicate("\n", timeout=30)
    assert sorted(answers) == ["False"] * 4 + ["True"]


def test_read_owner_returns_window_after_set_window():
    lock = WorkspaceLock.acquire("s1")
    lock.set_window(4242)
    assert WorkspaceLock.read_owner("s1") == WindowOwner(pid=os.getpid(), hwnd=4242)
    lock.release()


def test_read_owner_is_none_without_window():
    assert WorkspaceLock.read_owner("missing") is None


def test_read_owner_is_none_before_set_window():
    lock = WorkspaceLock.acquire("s1")
    assert WorkspaceLock.read_owner("s1") is None
    lock.release()


def test_read_owner_is_none_after_release():
    lock = WorkspaceLock.acquire("s1")
    lock.set_window(7)
    lock.release()
    assert WorkspaceLock.read_owner("s1") is None


def test_acquire_clears_stale_owner_from_crashed_process(lock_dir):
    lock_dir.mkdir()
    (lock_dir / "s1.lock").write_text('{"pid": 99999, "hwnd": 1234}')
    assert WorkspaceLock.read_owner("s1") == WindowOwner(pid=99999, hwnd=1234)
    lock = WorkspaceLock.acquire("s1")
    assert lock is not None
    assert WorkspaceLock.read_owner("s1") is None
    lock.release()


def test_failed_acquire_keeps_owner_of_holder():
    lock = WorkspaceLock.acquire("s1")
    lock.set_window(321)
    assert WorkspaceLock.acquire("s1") is None
    assert WorkspaceLock.read_owner("s1") == WindowOwner(pid=os.getpid(), hwnd=321)
    lock.release()


def test_read_owner_ignores_corrupt_file(lock_dir):
    lock_dir.mkdir()
    (lock_dir / "bad.lock").write_text("not json")
    assert WorkspaceLock.read_owner("bad") is None


def test_set_window_twice_keeps_latest():
    lock = WorkspaceLock.acquire("s1")
    lock.set_window(1234567)
    lock.set_window(9)
    assert WorkspaceLock.read_owner("s1") == WindowOwner(pid=os.getpid(), hwnd=9)
    lock.release()


def test_release_twice_is_safe():
    lock = WorkspaceLock.acquire("s1")
    lock.release()
    lock.release()


def test_other_process_holds_lock_and_owner_is_readable(tmp_path):
    code = (
        "import os, sys\n"
        "from wafer.core.platform import workspace_lock\n"
        "workspace_lock.resolve_temp_path = lambda name: os.path.join(sys.argv[1], name)\n"
        "lock = workspace_lock.WorkspaceLock.acquire('s1')\n"
        "lock.set_window(555)\n"
        "print(os.getpid(), flush=True)\n"
        "sys.stdin.readline()\n"
    )
    child = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        cwd=Path(__file__).parents[4],
    )
    try:
        child_pid = int(child.stdout.readline())
        assert WorkspaceLock.acquire("s1") is None
        assert WorkspaceLock.open_slot_ids(["s1"]) == ["s1"]
        assert WorkspaceLock.read_owner("s1") == WindowOwner(pid=child_pid, hwnd=555)
    finally:
        child.communicate("\n", timeout=10)
    lock = WorkspaceLock.acquire("s1")
    assert lock is not None
    lock.release()


def test_delete_file_if_unused_removes_a_free_lock_file(lock_dir):
    WorkspaceLock.acquire("s1").release()
    assert (lock_dir / "s1.lock").exists()
    assert WorkspaceLock.delete_file_if_unused("s1") is True
    assert not (lock_dir / "s1.lock").exists()


def test_delete_file_if_unused_keeps_a_held_lock_file(lock_dir):
    lock = WorkspaceLock.acquire("s1")
    try:
        assert WorkspaceLock.delete_file_if_unused("s1") is False
        assert (lock_dir / "s1.lock").exists()
        assert WorkspaceLock.acquire("s1") is None
    finally:
        lock.release()


def test_delete_file_if_unused_without_a_file_creates_nothing(lock_dir):
    assert WorkspaceLock.delete_file_if_unused("s1") is False
    assert not lock_dir.exists()


def test_probing_a_slot_this_process_holds_keeps_its_lock_and_owner(monkeypatch):
    monkeypatch.setattr(window_lock, "lock_byte", lambda fd: None)
    monkeypatch.setattr(window_lock, "unlock_byte", lambda fd: None)
    held = WorkspaceLock.acquire("s1")
    held.set_window(77)
    try:
        assert WorkspaceLock.open_slot_ids(["s1"]) == ["s1"]
        assert WorkspaceLock.delete_file_if_unused("s1") is False
        assert WorkspaceLock.acquire("s1") is None
        assert WorkspaceLock.read_owner("s1") == WindowOwner(pid=os.getpid(), hwnd=77)
    finally:
        held.release()
    assert WorkspaceLock.open_slot_ids(["s1"]) == []
