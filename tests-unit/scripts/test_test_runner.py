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
