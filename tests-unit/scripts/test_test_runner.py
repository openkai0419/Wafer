import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts import test as runner
from scripts import worktree


def test_layer_removes_links_under_the_pytest_temp_even_when_it_times_out(tmp_path, monkeypatch):
    temp = tmp_path / "pytest"
    temp.mkdir()
    ancestor = tmp_path / "ancestor"
    ancestor.mkdir()
    (ancestor / "keep.txt").write_text("keep", encoding="utf-8")
    monkeypatch.setattr(runner, "PYTEST_TEMP", temp)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path / "logs")

    def killed(cmd, **kwargs):
        worktree._winapi.CreateJunction(str(ancestor), str(temp / "loop"))
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(runner, "run_until_silent", killed)
    result = runner.run_layer("unit", {"paths": ["x"], "label": "x", "maxfail": 1, "idle_timeout": 1})
    assert result.crashed and worktree.links_inside(temp) == [] and (ancestor / "keep.txt").exists()


def test_layer_removes_links_when_pytest_fails(tmp_path, monkeypatch):
    temp = tmp_path / "pytest"
    temp.mkdir()
    ancestor = tmp_path / "ancestor"
    ancestor.mkdir()
    monkeypatch.setattr(runner, "PYTEST_TEMP", temp)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path / "logs")

    def failed(cmd, **kwargs):
        worktree._winapi.CreateJunction(str(ancestor), str(temp / "loop"))
        return subprocess.CompletedProcess(cmd, 1, "", "")

    monkeypatch.setattr(runner, "run_until_silent", failed)
    runner.run_layer("unit", {"paths": ["x"], "label": "x", "maxfail": 1, "idle_timeout": 1})
    assert worktree.links_inside(temp) == []


def test_layer_results_and_the_cleanup_failure_are_both_reported_when_removing_links_fails(tmp_path, monkeypatch):
    temp = tmp_path / "pytest"
    temp.mkdir()
    monkeypatch.setattr(runner, "PYTEST_TEMP", temp)
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(runner, "SUMMARY_PATH", tmp_path / "test_summary.txt")

    def finished(cmd, env, **kwargs):
        Path(env["WAFER_TEST_SUMMARY_PATH"]).write_text("passed: 3\nfailed: 0\nskipped: 1\nerror: 0\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(runner, "run_until_silent", finished)
    monkeypatch.setattr(runner, "remove_links", lambda path: (_ for _ in ()).throw(PermissionError(13, "Access is denied")))
    result = runner.run_layer("unit", {"paths": ["x"], "label": "x", "maxfail": 1, "idle_timeout": 1})
    assert result.counts == {"passed": 3, "failed": 0, "skipped": 1, "error": 0} and not result.crashed
    runner.write_combined_summary([result], 1.0)
    summary = (tmp_path / "test_summary.txt").read_text(encoding="utf-8")
    assert "passed: 3" in summary and "exitstatus: 1" in summary and "Access is denied" in summary and str(temp) in summary


def _python(script: str) -> list[str]:
    return [sys.executable, "-c", script]


def test_a_layer_that_keeps_printing_runs_longer_than_the_silence_limit(tmp_path):
    progress = "import sys, time\nfor _ in range(10):\n    sys.stdout.write('.')\n    time.sleep(0.3)\n"
    result = runner.run_until_silent(_python(progress), cwd=tmp_path, env=dict(os.environ), idle_timeout=1.5)
    assert result.returncode == 0 and result.stdout == "." * 10


def test_a_layer_that_goes_silent_is_killed_after_the_silence_limit(tmp_path):
    stuck = "import sys, time\nsys.stdout.write('started')\nsys.stderr.write('waiting')\ntime.sleep(60)\n"
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired) as stalled:
        runner.run_until_silent(_python(stuck), cwd=tmp_path, env=dict(os.environ), idle_timeout=1.0)
    assert time.monotonic() - started < 20
    assert stalled.value.output == "started" and stalled.value.stderr == "waiting"
