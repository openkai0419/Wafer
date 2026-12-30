import json
import os

import psutil


def test_acquire_removes_stale_lock_when_pid_reused(tmp_path, monkeypatch):
    from wafer.core.platform import process_lock as process_lock_mod

    lock_path = tmp_path / "app.lock"
    lock_path.write_text(json.dumps({"pid": 123, "create_time": 1.0}), encoding="utf-8")

    class _NoSuchProcess(Exception):
        pass

    class _AccessDenied(Exception):
        pass

    class _Error(Exception):
        pass

    class _Proc:
        def __init__(self, pid):
            self._pid = pid

        def create_time(self):
            if self._pid == 123:
                return 2.0
            return 10.0

    class _Psutil:
        Error = _Error
        NoSuchProcess = _NoSuchProcess
        AccessDenied = _AccessDenied

        @staticmethod
        def Process(pid):
            return _Proc(pid)

    monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(lock_path))
    monkeypatch.setattr(process_lock_mod, "psutil", _Psutil)

    lock = process_lock_mod.SafeProcessLock("app")
    assert lock.acquire() is True
    assert json.loads(lock_path.read_text(encoding="utf-8"))["pid"] == lock.pid


def test_acquire_keeps_lock_when_same_process_identity(tmp_path, monkeypatch):
    from wafer.core.platform import process_lock as process_lock_mod

    lock_path = tmp_path / "app.lock"

    class _NoSuchProcess(Exception):
        pass

    class _AccessDenied(Exception):
        pass

    class _Error(Exception):
        pass

    class _Proc:
        def __init__(self, pid, ct):
            self._pid = pid
            self._ct = ct

        def create_time(self):
            return self._ct

    class _Psutil:
        Error = _Error
        NoSuchProcess = _NoSuchProcess
        AccessDenied = _AccessDenied

        _map = {}

        @classmethod
        def Process(cls, pid):
            ct = cls._map.get(pid)
            if ct is None:
                ct = 10.0
                cls._map[pid] = ct
            return _Proc(pid, ct)

    monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(lock_path))
    monkeypatch.setattr(process_lock_mod, "psutil", _Psutil)

    probe = process_lock_mod.SafeProcessLock("app")
    _Psutil._map[probe.pid] = probe.create_time
    lock_path.write_text(json.dumps({"pid": probe.pid, "create_time": probe.create_time}), encoding="utf-8")

    lock = process_lock_mod.SafeProcessLock("app")
    assert lock.acquire() is False


def test_acquire_removes_lock_when_process_disappears(tmp_path, monkeypatch):
    from wafer.core.platform import process_lock as process_lock_mod

    lock_path = tmp_path / "app.lock"
    lock_path.write_text(json.dumps({"pid": 321, "create_time": 1.0}), encoding="utf-8")

    class _NoSuchProcess(Exception):
        pass

    class _AccessDenied(Exception):
        pass

    class _Error(Exception):
        pass

    class _Proc:
        def __init__(self, pid):
            self._pid = pid
            self._called = False

        def create_time(self):
            if self._pid == 321 and not self._called:
                self._called = True
                raise _NoSuchProcess()
            return 10.0

    class _Psutil:
        Error = _Error
        NoSuchProcess = _NoSuchProcess
        AccessDenied = _AccessDenied

        @staticmethod
        def Process(pid):
            return _Proc(pid)

    monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(lock_path))
    monkeypatch.setattr(process_lock_mod, "psutil", _Psutil)

    lock = process_lock_mod.SafeProcessLock("app")
    assert lock.acquire() is True


class TestFileLock:
    def test_lock_creates_lock_file(self, tmp_path):
        from wafer.core.platform.process_lock import file_lock

        lock_path = str(tmp_path / "test.lock")
        with file_lock(lock_path):
            import os

            assert os.path.exists(lock_path)

    def test_lock_allows_sequential_acquisition(self, tmp_path):
        from wafer.core.platform.process_lock import file_lock

        lock_path = str(tmp_path / "test.lock")
        with file_lock(lock_path):
            pass
        with file_lock(lock_path):
            pass


class TestReadOwnerPid:
    def _patch_path(self, monkeypatch, lock_path):
        from wafer.core.platform import process_lock as process_lock_mod

        monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(lock_path))
        return process_lock_mod.SafeProcessLock

    def test_reads_pid_from_json(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "waiter.lock"
        lock_path.write_text(json.dumps({"pid": 4321, "create_time": 1.0}), encoding="utf-8")
        lock_cls = self._patch_path(monkeypatch, lock_path)
        assert lock_cls.read_owner_pid("waiter") == 4321

    def test_a_bare_pid_is_not_an_owner(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "waiter.lock"
        lock_path.write_text("777", encoding="utf-8")
        lock_cls = self._patch_path(monkeypatch, lock_path)
        assert lock_cls.read_owner_pid("waiter") is None
        assert lock_cls.is_held("waiter") is False

    def test_an_empty_lock_file_has_no_owner(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "waiter.lock"
        lock_path.write_text("", encoding="utf-8")
        lock_cls = self._patch_path(monkeypatch, lock_path)
        assert lock_cls.read_owner_pid("waiter") is None

    def test_returns_none_when_missing(self, tmp_path, monkeypatch):
        lock_cls = self._patch_path(monkeypatch, tmp_path / "absent.lock")
        assert lock_cls.read_owner_pid("absent") is None

    def test_returns_none_on_corrupt_content(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "waiter.lock"
        lock_path.write_text("not json {", encoding="utf-8")
        lock_cls = self._patch_path(monkeypatch, lock_path)
        assert lock_cls.read_owner_pid("waiter") is None


class TestIsHeld:
    def lock_class(self, monkeypatch, lock_path):
        from wafer.core.platform import process_lock as process_lock_mod

        monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(lock_path))
        return process_lock_mod.SafeProcessLock

    def write_owner(self, lock_path, create_time_offset=0.0):
        create_time = psutil.Process(os.getpid()).create_time() + create_time_offset
        lock_path.write_text(json.dumps({"pid": os.getpid(), "create_time": create_time}), encoding="utf-8")

    def test_a_live_owner_holds_the_lock(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "tray.lock"
        self.write_owner(lock_path)
        assert self.lock_class(monkeypatch, lock_path).is_held("tray") is True

    def test_a_reused_pid_does_not_hold_the_lock(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "tray.lock"
        self.write_owner(lock_path, create_time_offset=-100.0)
        assert self.lock_class(monkeypatch, lock_path).is_held("tray") is False

    def test_a_missing_lock_file_is_not_held(self, tmp_path, monkeypatch):
        assert self.lock_class(monkeypatch, tmp_path / "absent.lock").is_held("absent") is False

    def test_a_corrupt_lock_file_is_not_held(self, tmp_path, monkeypatch):
        lock_path = tmp_path / "tray.lock"
        lock_path.write_text("not json {", encoding="utf-8")
        assert self.lock_class(monkeypatch, lock_path).is_held("tray") is False


def test_a_held_lock_blocks_the_next_until_released(tmp_path, monkeypatch):
    from wafer.core.platform import process_lock as process_lock_mod

    monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(tmp_path / "app.lock"))
    first = process_lock_mod.SafeProcessLock("app")
    assert first.acquire() is True
    assert process_lock_mod.SafeProcessLock("app").acquire() is False

    first.release()
    second = process_lock_mod.SafeProcessLock("app")
    assert second.acquire() is True
    second.release()


def test_acquire_replaces_a_corrupt_lock_file(tmp_path, monkeypatch):
    from wafer.core.platform import process_lock as process_lock_mod

    lock_path = tmp_path / "app.lock"
    lock_path.write_text("corrupt data that is not json and not a pid")
    monkeypatch.setattr(process_lock_mod, "resolve_data_path", lambda _: str(lock_path))
    lock = process_lock_mod.SafeProcessLock("app")
    assert lock.acquire() is True
    lock.release()
