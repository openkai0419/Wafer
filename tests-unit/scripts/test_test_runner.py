import subprocess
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

    monkeypatch.setattr(runner.subprocess, "run", killed)
    result = runner.run_layer("unit", {"paths": ["x"], "label": "x", "maxfail": 1})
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

    monkeypatch.setattr(runner.subprocess, "run", failed)
    runner.run_layer("unit", {"paths": ["x"], "label": "x", "maxfail": 1})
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

    monkeypatch.setattr(runner.subprocess, "run", finished)
    monkeypatch.setattr(runner, "remove_links", lambda path: (_ for _ in ()).throw(PermissionError(13, "Access is denied")))
    result = runner.run_layer("unit", {"paths": ["x"], "label": "x", "maxfail": 1})
    assert result.counts == {"passed": 3, "failed": 0, "skipped": 1, "error": 0} and not result.crashed
    runner.write_combined_summary([result], 1.0)
    summary = (tmp_path / "test_summary.txt").read_text(encoding="utf-8")
    assert "passed: 3" in summary and "exitstatus: 1" in summary and "Access is denied" in summary and str(temp) in summary
