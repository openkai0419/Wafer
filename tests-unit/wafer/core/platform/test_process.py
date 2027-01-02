import os
import sys
import subprocess
import pytest
import psutil
from wafer.core.platform.process import ProcessMatcher, AppProcess


def test_process_matcher_empty_cmd_raises():
    with pytest.raises(ValueError):
        ProcessMatcher([])


def test_same_executable_self():
    assert ProcessMatcher._same_executable(
        sys.executable,
        ProcessMatcher._normalize_path(sys.executable),
    )


def test_same_executable_nonexistent():
    assert not ProcessMatcher._same_executable(
        "/nonexistent/path",
        ProcessMatcher._normalize_path(sys.executable),
    )


def test_same_executable_cross_interpreter_rejected():
    # After the venv-redirector fix every process runs under the same real
    # interpreter, so matching is strict: distinct interpreters do NOT match.
    venv_pythonw = r"F:\proj\.venv\Scripts\pythonw.exe"
    base_pythonw = r"C:\Python311\pythonw.exe"
    assert not ProcessMatcher._same_executable(venv_pythonw, ProcessMatcher._normalize_path(base_pythonw))


def test_same_executable_portable_identical_exe():
    portable = r"C:\App\python\wafer-pythonw.exe"
    assert ProcessMatcher._same_executable(portable, ProcessMatcher._normalize_path(portable))


def test_find_by_args_subset_self():
    matcher = ProcessMatcher([AppProcess.base_command()[0]])
    procs = matcher.find_by_args_subset()
    pids = [p.pid for p in procs]
    assert os.getpid() in pids


def test_find_by_args_subset_with_impossible_args():
    matcher = ProcessMatcher([sys.executable, "--impossible-flag-xyz"])
    assert matcher.find_by_args_subset() == []


class _FakeProc:
    def __init__(self, pid, cmdline):
        self.pid = pid
        self.info = {"pid": pid, "name": os.path.basename(cmdline[0]), "cmdline": cmdline}

    def cmdline(self):
        return self.info["cmdline"]


def test_find_by_args_subset_matches_relative_script(monkeypatch):
    # The user-launched root process has a relative "main.py" in its cmdline
    # (dev: `python main.py`), while base_command() uses the absolute path.
    # ProcessMatcher must normalize the script path so both still match,
    # otherwise force_close_all()/list_viewers() silently miss the root viewer.
    abs_script = os.path.abspath("main.py")
    fake = _FakeProc(4321, [sys.executable, "main.py", "--viewer"])
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [fake])
    matcher = ProcessMatcher([sys.executable, abs_script])
    procs = matcher.find_by_args_subset()
    assert [p.pid for p in procs] == [4321]


def test_find_by_args_subset_rejects_different_script(monkeypatch):
    abs_script = os.path.abspath("main.py")
    fake = _FakeProc(9999, [sys.executable, "other_entry.py", "--viewer"])
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [fake])
    matcher = ProcessMatcher([sys.executable, abs_script])
    assert matcher.find_by_args_subset() == []


def test_find_by_args_subset_matches_portable_absolute_script(monkeypatch):
    # Portable (exe) launch: the Wafer.exe launcher runs
    # `wafer-pythonw.exe <appRoot>\main.py ...`, so cmdline[1] is already an
    # absolute path. Matching must still succeed (and stays robust with the
    # script-path normalization).
    exe = r"C:\App\python\wafer-pythonw.exe"
    script = r"C:\App\main.py"
    fake = _FakeProc(4321, [exe, script, "--viewer"])
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [fake])
    matcher = ProcessMatcher([exe, script])
    assert [p.pid for p in matcher.find_by_args_subset()] == [4321]


@pytest.mark.skipif(os.name != "nt", reason="Windows path normalization")
def test_find_by_args_subset_matches_windows_case_and_separator(monkeypatch):
    # Portable installs under paths like "C:\Program Files\Wafer" can surface
    # in psutil cmdline with different casing or forward slashes than
    # base_command()'s abspath. Normalization must absorb both.
    exe = r"C:\App\python\wafer-pythonw.exe"
    fake = _FakeProc(4321, [exe.lower(), "c:/app/MAIN.py", "--viewer"])
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [fake])
    matcher = ProcessMatcher([exe, r"C:\App\main.py"])
    assert [p.pid for p in matcher.find_by_args_subset()] == [4321]


def test_unrelated_processes_skip_the_file_system_checks(monkeypatch):
    exe = r"C:\App\python\wafer-pythonw.exe"
    script = r"C:\App\main.py"
    matcher = ProcessMatcher([exe, script])
    others = [_FakeProc(pid, [rf"C:\Windows\proc{pid}.exe", "--flag"]) for pid in range(100)]
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [*others, _FakeProc(4321, [exe, script, "--viewer"])])
    checked = []
    real_same_executable = ProcessMatcher._same_executable
    monkeypatch.setattr(ProcessMatcher, "_same_executable", staticmethod(lambda path, expected: checked.append(path) or real_same_executable(path, expected)))
    assert [p.pid for p in matcher.find_by_args_subset()] == [4321]
    assert checked == [exe, script]


def test_only_processes_with_the_exe_name_have_their_cmdline_read(monkeypatch):
    exe = r"C:\App\python\wafer-pythonw.exe"
    script = r"C:\App\main.py"

    class _Unreadable(_FakeProc):
        def cmdline(self):
            raise AssertionError("cmdline of an unrelated process was read")

    others = [_Unreadable(pid, [rf"C:\Windows\proc{pid}.exe"]) for pid in range(50)]
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [*others, _FakeProc(4321, [exe, script, "--viewer"])])
    assert [p.pid for p in ProcessMatcher([exe, script]).find_by_args_subset()] == [4321]


def test_each_path_is_resolved_once_per_search(monkeypatch):
    exe = r"C:\App\python\wafer-pythonw.exe"
    script = r"C:\App\main.py"
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: [_FakeProc(pid, [exe, script, "--viewer"]) for pid in range(20)])
    checked = []
    real_same_executable = ProcessMatcher._same_executable
    monkeypatch.setattr(ProcessMatcher, "_same_executable", staticmethod(lambda path, expected: checked.append(path) or real_same_executable(path, expected)))
    assert len(ProcessMatcher([exe, script]).find_by_args_subset()) == 20
    assert checked == [exe, script]


def test_list_viewers_captures_relative_root_and_excludes_workers(monkeypatch):
    # End-to-end guard for the reported bug: a dev root viewer launched with a
    # relative "main.py" must be enumerated by list_viewers(), while tray and
    # worker processes are excluded by WORKER_FLAGS.
    exe = sys.executable
    abs_script = os.path.abspath("main.py")
    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: [exe, abs_script]))
    root_viewer = _FakeProc(101, [exe, "main.py"])
    child_viewer = _FakeProc(102, [exe, abs_script, "--viewer", "--slot", "s1"])
    tray = _FakeProc(201, [exe, abs_script, "--tray"])
    indexer = _FakeProc(202, [exe, abs_script, "--indexer", "lib"])
    collector = _FakeProc(203, [exe, abs_script, "--collector", "lib"])
    parser = _FakeProc(204, [exe, abs_script, "--parser", "lib"])
    monkeypatch.setattr(
        psutil,
        "process_iter",
        lambda attrs=None: [root_viewer, child_viewer, tray, indexer, collector, parser],
    )
    pids = sorted(p.pid for p in AppProcess.list_viewers(exclude_self=False))
    assert pids == [101, 102]


def test_list_app_captures_relative_root_viewer(monkeypatch):
    exe = sys.executable
    abs_script = os.path.abspath("main.py")
    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: [exe, abs_script]))
    root_viewer = _FakeProc(101, [exe, "main.py"])
    tray = _FakeProc(201, [exe, abs_script, "--tray"])
    monkeypatch.setattr(
        psutil,
        "process_iter",
        lambda attrs=None: [root_viewer, tray],
    )
    pids = sorted(p.pid for p in AppProcess.list_app(exclude_self=False))
    assert pids == [101, 201]


def test_app_process_base_command():
    cmd = AppProcess.base_command()
    assert len(cmd) == 2
    assert os.path.isfile(cmd[0])
    assert os.path.basename(cmd[1]) == "main.py"
    assert os.path.isfile(cmd[1])


def test_base_command_prefers_base_executable_in_venv(monkeypatch):
    monkeypatch.setattr(sys, "executable", r"X:\proj\.venv\Scripts\pythonw.exe", raising=False)
    monkeypatch.setattr(sys, "_base_executable", r"X:\Python311\pythonw.exe", raising=False)
    monkeypatch.setattr(sys, "prefix", r"X:\proj\.venv", raising=False)
    monkeypatch.setattr(sys, "base_prefix", r"X:\Python311", raising=False)
    cmd = AppProcess.base_command()
    assert cmd[0] == r"X:\Python311\pythonw.exe"


def test_base_command_uses_sys_executable_when_not_in_venv(monkeypatch):
    portable = r"X:\app\python\wafer-pythonw.exe"
    monkeypatch.setattr(sys, "executable", portable, raising=False)
    monkeypatch.setattr(sys, "_base_executable", portable, raising=False)
    monkeypatch.setattr(sys, "prefix", r"X:\app\python", raising=False)
    monkeypatch.setattr(sys, "base_prefix", r"X:\app\python", raising=False)
    cmd = AppProcess.base_command()
    assert cmd[0] == portable


def test_new_main_sets_pyvenv_launcher_in_venv(monkeypatch):
    captured = {}
    monkeypatch.setattr(sys, "prefix", r"X:\proj\.venv", raising=False)
    monkeypatch.setattr(sys, "base_prefix", r"X:\Python311", raising=False)
    monkeypatch.setattr(sys, "executable", r"X:\proj\.venv\Scripts\pythonw.exe", raising=False)
    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: ["exe", "main.py"]))

    class _P:
        pid = 123

    def fake_popen(cmd, env=None, **kw):
        captured["env"] = env
        return _P()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    AppProcess.new_main("--tray")
    assert captured["env"]["__PYVENV_LAUNCHER__"] == r"X:\proj\.venv\Scripts\pythonw.exe"


def test_new_main_no_pyvenv_launcher_when_not_in_venv(monkeypatch):
    captured = {}
    monkeypatch.setattr(sys, "prefix", r"X:\app\python", raising=False)
    monkeypatch.setattr(sys, "base_prefix", r"X:\app\python", raising=False)
    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: ["exe", "main.py"]))

    class _P:
        pid = 123

    def fake_popen(cmd, env=None, **kw):
        captured["env"] = env
        return _P()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    AppProcess.new_main("--tray")
    assert "__PYVENV_LAUNCHER__" not in captured["env"]


def test_new_main_merges_extra_env(monkeypatch):
    captured = {}
    monkeypatch.setattr(sys, "prefix", r"X:\app\python", raising=False)
    monkeypatch.setattr(sys, "base_prefix", r"X:\app\python", raising=False)
    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: ["exe", "main.py"]))

    class _P:
        pid = 123

    def fake_popen(cmd, env=None, **kw):
        captured["env"] = env
        return _P()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    AppProcess.new_main(extra_env={"WAFER_REPLACE_TRAY": "1"})
    assert captured["env"]["WAFER_REPLACE_TRAY"] == "1"


def test_app_process_terminate_and_wait_kills_process():
    import subprocess
    import time

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        ps = psutil.Process(proc.pid)
        AppProcess.terminate_and_wait([ps], timeout=3, kill_timeout=2)
        proc.wait(timeout=3)
        assert proc.returncode is not None
    finally:
        try:
            proc.kill()
        except OSError:
            pass


def test_app_process_terminate_tree_kills_descendants():
    import subprocess
    import time

    code = "import subprocess, sys, time; child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print(child.pid, flush=True); time.sleep(60)"
    proc = subprocess.Popen(
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    child_pid = int(proc.stdout.readline().strip())
    try:
        ps = psutil.Process(proc.pid)
        assert psutil.pid_exists(child_pid)
        AppProcess.terminate_tree([ps], timeout=3, kill_timeout=2)
        deadline = time.monotonic() + 5.0
        while psutil.pid_exists(child_pid) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not psutil.pid_exists(child_pid)
    finally:
        for pid in (child_pid, proc.pid):
            if psutil.pid_exists(pid):
                try:
                    psutil.Process(pid).kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass


def test_stop_background_children_leaves_the_windows_and_what_they_started():
    script = "import subprocess, sys, time; c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print(c.pid, flush=True); time.sleep(60)"
    started = {flag: subprocess.Popen([sys.executable, "-c", script, flag], stdout=subprocess.PIPE, text=True) for flag in ("--viewer", "--webui", "--indexer")}
    grandchildren = {flag: int(proc.stdout.readline().strip()) for flag, proc in started.items()}
    try:
        AppProcess.stop_background_children(timeout=3, kill_timeout=2)
        assert {flag for flag, proc in started.items() if proc.poll() is None} == {"--viewer", "--webui"}
        assert {flag for flag, pid in grandchildren.items() if psutil.pid_exists(pid)} == {"--viewer", "--webui"}
    finally:
        AppProcess.terminate_tree([psutil.Process(proc.pid) for proc in started.values() if proc.poll() is None], timeout=3, kill_timeout=2)


def test_list_app_excludes_self():
    procs = AppProcess.list_app(exclude_self=True)
    assert os.getpid() not in [p.pid for p in procs]


def test_wait_procs_then_kill_force_kills_unresponsive():
    import subprocess

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        ps = psutil.Process(proc.pid)
        AppProcess.wait_procs_then_kill([ps], wait=0.2, kill_timeout=2)
        proc.wait(timeout=3)
        assert proc.returncode is not None
    finally:
        try:
            proc.kill()
        except OSError:
            pass


def test_force_close_all_no_app_processes(monkeypatch):
    calls = {}
    monkeypatch.setattr(AppProcess, "list_app", classmethod(lambda cls, exclude_self=True: []))
    monkeypatch.setattr(
        AppProcess,
        "terminate_and_wait",
        staticmethod(lambda procs, timeout=5, kill_timeout=3: calls.setdefault("terminated", procs)),
    )
    count = AppProcess.force_close_all(timeout=1, kill_timeout=1)
    assert count == 0
    assert calls["terminated"] == []


class TestEnsureTray:
    @pytest.fixture
    def tray(self, monkeypatch):
        from wafer.core.platform import process as process_mod

        state = {"held": False, "found": [], "scanned": 0, "spawned": []}

        def scan(cls, *args):
            state["scanned"] += 1
            return state["found"]

        monkeypatch.setattr(process_mod.SafeProcessLock, "is_held", classmethod(lambda cls, name: state["held"]))
        monkeypatch.setattr(AppProcess, "get_by_args_subset", classmethod(scan))
        monkeypatch.setattr(AppProcess, "new_main", staticmethod(lambda *args: state["spawned"].append(args)))
        return state

    def test_a_held_tray_lock_skips_the_process_scan(self, tray):
        tray["held"] = True
        assert AppProcess.ensure_tray() is False
        assert tray["scanned"] == 0
        assert tray["spawned"] == []

    def test_without_the_lock_a_running_tray_is_found_by_scanning(self, tray):
        tray["found"] = ["tray-process"]
        assert AppProcess.ensure_tray() is False
        assert tray["scanned"] == 1
        assert tray["spawned"] == []

    def test_starts_the_tray_when_neither_finds_it(self, tray):
        assert AppProcess.ensure_tray() is True
        assert tray["spawned"] == [("--tray",)]

    def test_checks_the_lock_the_tray_takes(self, monkeypatch):
        from wafer.constants import APP_DATA_DIR_NAME, TRAY_LOCK_NAME
        from wafer.core.platform import process as process_mod

        names = []
        monkeypatch.setattr(process_mod.SafeProcessLock, "is_held", classmethod(lambda cls, name: names.append(name) or True))
        AppProcess.ensure_tray()
        assert names == [TRAY_LOCK_NAME]
        assert TRAY_LOCK_NAME == f"{APP_DATA_DIR_NAME}_tray"


class TestStartIndexer:
    @pytest.fixture
    def spawned(self, monkeypatch):
        calls = []
        monkeypatch.setattr(AppProcess, "new_main", staticmethod(lambda *args: calls.append(args) or "proc"))
        return calls

    def test_the_tray_that_holds_the_lock_becomes_the_parent(self, spawned):
        from wafer.constants import TRAY_LOCK_NAME
        from wafer.core.platform.process_lock import SafeProcessLock

        with SafeProcessLock(TRAY_LOCK_NAME):
            assert AppProcess.tray_pid() == os.getpid()
            assert AppProcess.start_indexer("lib") == "proc"
        assert spawned == [("--indexer", "lib", "--parent-pid", str(os.getpid()))]

    def test_without_a_tray_nothing_is_spawned(self, spawned):
        assert AppProcess.tray_pid() is None
        assert AppProcess.start_indexer("lib") is None
        assert spawned == []


class TestKillWithParent:
    @staticmethod
    def _is_in_job(pid):
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        handle = kernel32.OpenProcess(0x1000, False, pid)
        assert handle
        try:
            result = wintypes.BOOL()
            assert kernel32.IsProcessInJob(handle, None, ctypes.byref(result))
            return bool(result.value)
        finally:
            kernel32.CloseHandle(handle)

    @pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows only")
    def test_assigns_child_to_kill_on_close_job(self):
        from wafer.core.platform.process import kill_with_parent

        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            assert kill_with_parent(child.pid) is True
            assert self._is_in_job(child.pid) is True
        finally:
            child.kill()
            child.wait(timeout=5)

    @pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows only")
    def test_returns_false_for_unknown_pid(self):
        from wafer.core.platform.process import kill_with_parent

        assert kill_with_parent(0x7FFFFFF0) is False


class TestRunExternal:
    def test_returns_captured_output(self):
        from wafer.core.platform.process import run_external

        result = run_external([sys.executable, "-c", "print('hello')"], timeout=30, capture_output=True, text=True)

        assert result.returncode == 0
        assert result.stdout.strip() == "hello"

    def test_timeout_kills_the_whole_tree(self):
        from wafer.core.platform.process import run_external

        script = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); time.sleep(60)"
        with pytest.raises(subprocess.TimeoutExpired):
            run_external([sys.executable, "-c", script], timeout=1, capture_output=True)

    def test_check_raises_on_failure(self):
        from wafer.core.platform.process import run_external

        with pytest.raises(subprocess.CalledProcessError):
            run_external([sys.executable, "-c", "raise SystemExit(3)"], timeout=30, capture_output=True, check=True)

    @pytest.mark.skipif(sys.platform != "win32", reason="job objects are Windows only")
    def test_child_is_tied_to_this_process(self, monkeypatch):
        from wafer.core.platform import process as process_module

        tied = []
        monkeypatch.setattr(process_module, "kill_with_parent", lambda pid: tied.append(pid) or True)

        process_module.run_external([sys.executable, "-c", "pass"], timeout=30, capture_output=True)

        assert len(tied) == 1


class TestTerminatePidTree:
    def test_kills_child_and_grandchild(self):
        from wafer.core.platform.process import terminate_pid_tree

        script = "import subprocess, sys, time; c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print(c.pid, flush=True); time.sleep(60)"
        parent = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
        try:
            grandchild_pid = int(parent.stdout.readline().strip())
            terminate_pid_tree(parent.pid)
            assert not psutil.pid_exists(grandchild_pid)
            assert parent.poll() is not None
        finally:
            if parent.poll() is None:
                parent.kill()

    def test_unknown_pid_is_a_no_op(self):
        from wafer.core.platform.process import terminate_pid_tree

        terminate_pid_tree(0x7FFFFFF0)


EXE = sys.executable
MAIN = os.path.abspath("main.py")


@pytest.fixture
def fake_procs(monkeypatch):
    def install(cmdlines):
        procs = [_FakeProc(i + 1, cmd) for i, cmd in enumerate(cmdlines)]
        monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: procs)

    return install


def _pids(procs):
    return [p.pid for p in procs]


def test_plain_matcher_ignores_profiled_processes(fake_procs):
    fake_procs([[EXE, MAIN, "--tray"], [EXE, MAIN, "--tray", "--profile", "debug-a"]])
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray"]).find_by_args_subset()) == [1]


def test_profiled_matcher_sees_only_its_profile(fake_procs):
    fake_procs([[EXE, MAIN, "--tray"], [EXE, MAIN, "--tray", "--profile", "debug-a"], [EXE, MAIN, "--profile", "debug-b"]])
    assert _pids(ProcessMatcher([EXE, MAIN, "--profile", "debug-a"]).find_by_args_subset()) == [2]


def test_profiled_matcher_subset_ignores_profile_position(fake_procs):
    fake_procs([[EXE, MAIN, "--profile", "debug-a", "--tray"], [EXE, MAIN, "--tray", "--profile", "debug-a"]])
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray", "--profile", "debug-a"]).find_by_args_subset()) == [1, 2]


def test_invalid_profile_in_process_is_not_matched(fake_procs):
    fake_procs([[EXE, MAIN, "--tray", "--profile", "bad name"], [EXE, MAIN, "--tray", "--profile"], [EXE, MAIN, "--tray"]])
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray"]).find_by_args_subset()) == [3]


def test_matchers_read_the_equals_form_as_the_profile(fake_procs):
    fake_procs([[EXE, MAIN, "--tray", "--profile=debug-a"], [EXE, MAIN, "--tray"]])
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray"]).find_by_args_subset()) == [2]
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray", "--profile", "debug-a"]).find_by_args_subset()) == [1]
    assert _pids(AppProcess.list_profile_processes("debug-a")) == [1]


def test_repeated_profile_in_process_is_never_matched(fake_procs):
    fake_procs([
        [EXE, MAIN, "--tray", "--profile", "debug-a", "--profile", "debug-a"],
        [EXE, MAIN, "--tray", "--profile", "debug-a", "--profile=debug-b"],
        [EXE, MAIN, "--tray"],
        [EXE, MAIN, "--tray", "--profile", "debug-a"],
    ])
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray"]).find_by_args_subset()) == [3]
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray", "--profile", "debug-a"]).find_by_args_subset()) == [4]
    assert _pids(AppProcess.list_profile_processes("debug-a")) == [4]
    packages = os.path.join(os.path.dirname(MAIN), "extensions", ".packages")
    assert _pids(AppProcess.list_debug_processes_sharing(packages)) == [4]


def test_profile_names_differing_only_in_case_are_one_profile(fake_procs):
    fake_procs([
        [EXE, MAIN, "--tray", "--profile", "debug-foo"],
        [EXE, MAIN, "--profile", "debug-Foo"],
        [EXE, MAIN, "--tray", "--profile", "debug-bar"],
        [EXE, MAIN, "--tray"],
    ])
    assert _pids(ProcessMatcher([EXE, MAIN, "--tray", "--profile", "debug-Foo"]).find_by_args_subset()) == [1]
    assert _pids(ProcessMatcher([EXE, MAIN, "--profile", "debug-FOO"]).find_by_args_subset()) == [1, 2]
    assert _pids(AppProcess.list_profile_processes("debug-Foo")) == [1, 2]
    assert _pids(AppProcess.list_profile_processes("debug-foo")) == [1, 2]


def test_list_viewers_stays_inside_profile(fake_procs, monkeypatch):
    fake_procs([[EXE, MAIN], [EXE, MAIN, "--profile", "debug-a"], [EXE, MAIN, "--tray", "--profile", "debug-a"]])
    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: [EXE, MAIN, "--profile", "debug-a"]))
    assert _pids(AppProcess.list_viewers(exclude_self=False)) == [2]


def test_list_profile_processes_crosses_checkouts(fake_procs):
    other = os.path.join("X:\\", "other", "main.py")
    fake_procs([
        [EXE, MAIN, "--profile", "debug-a"],
        [r"C:\Other\python.exe", other, "--tray", "--profile", "debug-a"],
        [EXE, MAIN, "--profile", "debug-b"],
        [EXE, MAIN],
        [EXE, "-m", "pytest", "--profile", "debug-a"],
        [EXE, MAIN, "--profile", "bad name"],
    ])
    assert _pids(AppProcess.list_profile_processes("debug-a")) == [1, 2]


def test_list_debug_processes_sharing_matches_packages_realpath(fake_procs, tmp_path):
    checkout_a = tmp_path / "a"
    checkout_b = tmp_path / "b"
    for checkout in (checkout_a, checkout_b):
        (checkout / "extensions" / ".packages").mkdir(parents=True)
    packages = checkout_a / "extensions" / ".packages"
    fake_procs([
        [EXE, str(checkout_a / "main.py"), "--profile", "debug-a"],
        [EXE, str(checkout_a / "main.py"), "--tray"],
        [EXE, str(checkout_b / "main.py"), "--profile", "debug-b"],
        [EXE, str(checkout_a / "main.py"), "--tray", "--profile", "debug-a"],
    ])
    assert _pids(AppProcess.list_debug_processes_sharing(str(packages))) == [1, 4]


def test_list_debug_processes_sharing_resolves_relative_script_against_process_cwd(fake_procs, tmp_path, monkeypatch):
    checkout = tmp_path / "a"
    (checkout / "extensions" / ".packages").mkdir(parents=True)
    other = tmp_path / "elsewhere"
    other.mkdir()
    monkeypatch.chdir(other)
    fake_procs([[EXE, "main.py", "--profile", "debug-a"], [EXE, "main.py", "--profile", "debug-b"], [EXE, "main.py", "--profile", "debug-c"]])
    procs = psutil.process_iter()
    procs[0].cwd = lambda: str(checkout)
    procs[1].cwd = lambda: str(other)

    def denied():
        raise psutil.AccessDenied(3)

    procs[2].cwd = denied
    assert _pids(AppProcess.list_debug_processes_sharing(str(checkout / "extensions" / ".packages"))) == [1]


def test_list_debug_processes_sharing_skips_process_gone_while_reading_cwd(fake_procs, tmp_path):
    (tmp_path / "extensions" / ".packages").mkdir(parents=True)
    fake_procs([[EXE, "main.py", "--profile", "debug-a"]])
    proc = psutil.process_iter()[0]

    def gone():
        raise psutil.NoSuchProcess(1)

    proc.cwd = gone
    assert AppProcess.list_debug_processes_sharing(str(tmp_path / "extensions" / ".packages")) == []


def test_main_script_name_is_case_insensitive_on_windows(fake_procs):
    fake_procs([[EXE, MAIN.replace("main.py", "Main.py"), "--profile", "debug-a"], [EXE, MAIN.replace("main.py", "MAIN.PY"), "--profile", "debug-a"]])
    expected = [1, 2] if os.name == "nt" else []
    assert _pids(AppProcess.list_profile_processes("debug-a")) == expected


def test_list_profile_processes_rejects_invalid_profile(fake_procs):
    fake_procs([[EXE, MAIN, "--tray"]])
    with pytest.raises(ValueError):
        AppProcess.list_profile_processes(None)
    with pytest.raises(ValueError):
        AppProcess.list_profile_processes("bad name")


def test_base_command_carries_current_profile(monkeypatch):
    from wafer.core.common.profile import current_profile

    monkeypatch.setattr(sys, "argv", ["main.py", "--profile", "debug-a"])
    current_profile.cache_clear()
    try:
        assert AppProcess.base_command()[2:] == ["--profile", "debug-a"]
    finally:
        current_profile.cache_clear()


def test_new_main_goes_through_spawn_with_profile(monkeypatch):
    captured = {}

    class _P:
        pid = 9

    def fake_spawn(cmd, *, extra_env=None, **kw):
        captured["cmd"] = cmd
        return _P()

    monkeypatch.setattr(AppProcess, "base_command", staticmethod(lambda: ["exe", "main.py", "--profile", "debug-a"]))
    monkeypatch.setattr(AppProcess, "spawn", staticmethod(fake_spawn))
    AppProcess.new_main("--tray")
    assert captured["cmd"] == ["exe", "main.py", "--profile", "debug-a", "--tray"]


def test_spawn_merges_extra_env_and_detaches(monkeypatch):
    captured = {}

    class _P:
        pid = 9

    def fake_popen(cmd, env=None, **kw):
        captured.update(cmd=cmd, env=env, kw=kw)
        return _P()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    AppProcess.spawn(["exe", "main.py"], extra_env={"K": "V"})
    assert captured["cmd"] == ["exe", "main.py"]
    assert captured["env"]["K"] == "V"
    assert captured["kw"]["stdin"] is subprocess.DEVNULL
    if sys.platform == "win32":
        assert captured["kw"]["creationflags"] & subprocess.DETACHED_PROCESS
