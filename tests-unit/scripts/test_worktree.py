import os
import shutil
import stat
import subprocess

import pytest

from scripts import worktree


def run_git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True, encoding="utf-8")


@pytest.fixture()
def root(tmp_path):
    root = tmp_path / "main"
    root.mkdir()
    run_git(root, "init", "-b", worktree.BASE_BRANCH)
    run_git(root, "config", "user.name", "test")
    run_git(root, "config", "user.email", "test@example.com")
    (root / ".gitignore").write_text(".worktrees/\n.venv/\n.work/\n.claude/\n", encoding="utf-8")
    (root / "_resources").mkdir()
    (root / "_resources" / "translations.json").write_text("{}", encoding="utf-8")
    (root / "app.py").write_text("print(1)\n", encoding="utf-8")
    run_git(root, "add", ".gitignore", "_resources/translations.json", "app.py")
    run_git(root, "commit", "-m", "init")
    (root / ".venv" / "Scripts").mkdir(parents=True)
    (root / ".venv" / "Scripts" / "python.exe").write_text("venv", encoding="utf-8")
    (root / ".work").mkdir()
    (root / ".work" / "design.md").write_text("design", encoding="utf-8")
    (root / ".claude" / "skills" / "check").mkdir(parents=True)
    (root / ".claude" / "skills" / "check" / "SKILL.md").write_text("skill", encoding="utf-8")
    (root / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    return root


def shared_files_are_intact(root):
    return (root / ".venv" / "Scripts" / "python.exe").read_text(encoding="utf-8") == "venv" and (root / ".work" / "design.md").exists() and (root / ".claude" / "skills" / "check" / "SKILL.md").exists() and (root / ".claude" / "settings.json").exists()


def test_new_links_shared_folders_and_copies_settings_read_only(root):
    tree = worktree.new(root, "task")
    assert worktree.is_junction(tree / ".venv") and worktree.is_junction(tree / ".work") and worktree.is_junction(tree / ".claude" / "skills")
    settings = tree / ".claude" / "settings.json"
    assert settings.read_text(encoding="utf-8") == "{}" and not settings.stat().st_mode & stat.S_IWRITE
    assert not (tree / ".claude" / "rules").exists() and not (tree / ".claude" / "structure.md").exists()
    assert worktree.missing_links(root, tree) == []


def test_new_finishes_when_the_base_commit_message_is_not_ascii(root):
    run_git(root, "commit", "--allow-empty", "-m", "Widgets \u203a Video \u2014 \u65e5\u672c\u8a9e")
    tree = worktree.new(root, "task")
    assert worktree.missing_links(root, tree) == []


def test_a_shared_folder_missing_from_main_is_skipped(root):
    shutil.rmtree(root / ".claude" / "skills")
    tree = worktree.new(root, "task")
    assert not (tree / ".claude" / "skills").exists() and worktree.missing_links(root, tree) == []


def test_remove_deletes_the_worktree_and_branch_but_not_the_shared_folders(root):
    tree = worktree.new(root, "task")
    worktree.remove(root, "task")
    assert not tree.exists() and shared_files_are_intact(root)
    assert "wt/task" not in subprocess.run(["git", "branch"], cwd=root, capture_output=True, text=True).stdout
    assert worktree.leftovers(root) == []


def test_remove_touches_nothing_while_a_file_inside_is_open(root):
    tree = worktree.new(root, "task")
    with open(tree / "app.py", encoding="utf-8"):
        with pytest.raises(SystemExit, match="in use"):
            worktree.remove(root, "task")
    assert worktree.missing_links(root, tree) == [] and not worktree.removing_marker(root, "task").exists()
    worktree.remove(root, "task")
    assert not tree.exists() and shared_files_are_intact(root)


def test_failed_move_aside_puts_the_links_back_and_a_retry_still_checks_for_uncommitted_changes(root, monkeypatch):
    tree = worktree.new(root, "task")
    real_rename = worktree.Path.rename

    def failing_rename(self, target):
        if str(target).endswith(worktree.DISCARD_SUFFIX):
            raise PermissionError("denied")
        return real_rename(self, target)

    monkeypatch.setattr(worktree.Path, "rename", failing_rename)
    with pytest.raises(SystemExit, match="links were put back"):
        worktree.remove(root, "task")
    monkeypatch.setattr(worktree.Path, "rename", real_rename)
    assert worktree.missing_links(root, tree) == [] and shared_files_are_intact(root)
    assert worktree.leftovers(root) == [] and not worktree.removing_marker(root, "task").exists()
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="uncommitted changes"):
        worktree.remove(root, "task")
    assert tree.exists() and worktree.missing_links(root, tree) == [] and (tree / "app.py").read_text(encoding="utf-8") == "print(2)\n"
    run_git(tree, "checkout", "--", "app.py")
    worktree.remove(root, "task")
    assert not tree.exists() and worktree.leftovers(root) == [] and shared_files_are_intact(root)


def test_remove_resumes_after_the_folder_was_moved_aside_but_not_deleted(root, monkeypatch):
    tree = worktree.new(root, "task")
    real_delete = worktree.delete_tree
    monkeypatch.setattr(worktree, "delete_tree", lambda path: (_ for _ in ()).throw(OSError("busy")))
    with pytest.raises(OSError):
        worktree.remove(root, "task")
    monkeypatch.setattr(worktree, "delete_tree", real_delete)
    discard = worktree.discard_path(root, "task")
    assert discard.exists() and not tree.exists() and "task" not in worktree.task_worktrees(root) and worktree.links_inside(discard) == []
    assert shared_files_are_intact(root) and worktree.leftovers(root) == ["task: removal did not finish. Close what uses it, then run `worktree.py remove task`."]
    worktree.remove(root, "task")
    assert not discard.exists() and worktree.leftovers(root) == [] and not branch_exists(root, "wt/task") and shared_files_are_intact(root)


def test_new_finishes_deleting_a_discarded_folder(root, monkeypatch):
    worktree.new(root, "task")
    monkeypatch.setattr(worktree, "delete_tree", lambda path: (_ for _ in ()).throw(OSError("busy")))
    with pytest.raises(OSError):
        worktree.remove(root, "task")
    monkeypatch.undo()
    worktree.new(root, "other")
    assert not worktree.discard_path(root, "task").exists()


def test_a_discarded_folder_with_a_link_is_kept_and_reported(root, tmp_path, capsys):
    discard = worktree.discard_path(root, "task")
    discard.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    worktree._winapi.CreateJunction(str(outside), str(discard / "stray"))
    try:
        worktree.new(root, "other")
        assert "still holds links" in capsys.readouterr().out and worktree.is_junction(discard / "stray")
        assert (outside / "keep.txt").exists()
    finally:
        os.rmdir(discard / "stray")
    worktree.remove(root, "other")


def test_remove_deletes_a_worktree_holding_a_path_longer_than_260_characters(root):
    tree = worktree.new(root, "task")
    deep = tree / ".claude" / ("a" * 120) / ("b" * 120) / ("c" * 120)
    worktree.long_path(deep).mkdir(parents=True)
    (worktree.long_path(deep) / ("f" * 200)).write_text("x", encoding="utf-8")
    assert len(str(deep / ("f" * 200))) > 260
    worktree.remove(root, "task")
    assert not tree.exists() and not worktree.discard_path(root, "task").exists() and shared_files_are_intact(root)


def test_missing_links_are_reported_and_repaired(root, capsys):
    tree = worktree.new(root, "task")
    os.rmdir(tree / ".venv")
    assert worktree.leftovers(root) == ["task: missing .venv. Run `worktree.py repair task`."]
    worktree.new(root, "other")
    assert "WARNING: task: missing .venv" in capsys.readouterr().out
    worktree.repair(root, "task")
    assert worktree.leftovers(root) == []


def test_a_folder_that_is_no_longer_a_worktree_is_reported(root):
    (root / worktree.WORKTREES_DIR / "stale").mkdir(parents=True)
    assert worktree.leftovers(root) == ["stale: the folder is no longer a git worktree. It may still hold links into the main checkout: remove each link with `cmd /c rmdir` first, then delete the folder."]


def test_a_worktree_in_another_folder_is_found_by_its_branch(root):
    tree = root / ".worktrees" / "old"
    run_git(root, "worktree", "add", "-b", "wt/old", str(tree), worktree.BASE_BRANCH)
    assert worktree.leftovers(root) == ["old: missing .venv, .claude/skills, .work, .claude/settings.json. Run `worktree.py repair old`."]
    worktree.repair(root, "old")
    assert worktree.leftovers(root) == []
    worktree.remove(root, "old")
    assert not tree.exists() and shared_files_are_intact(root)


def test_a_deleted_folder_is_reported_and_remove_cleans_it_up(root):
    tree = worktree.new(root, "task")
    worktree.unlink_shared(tree)
    worktree.delete_copy(tree)
    assert worktree.leftovers(root) == ["task: the folder is gone. Run `worktree.py remove task`."]
    worktree.remove(root, "task")
    assert worktree.leftovers(root) == [] and "task" not in worktree.task_worktrees(root)


UNFINISHED_CREATION = "task: creation stopped partway. Make sure no other task is still creating it, then run `worktree.py remove task --force`."


def unfinished_creation(root):
    tree = root / worktree.WORKTREES_DIR / "task"
    run_git(root, "worktree", "add", "--no-checkout", "-b", "wt/task", str(tree), worktree.BASE_BRANCH)
    run_git(root, "worktree", "lock", "--reason", "initializing", str(tree))
    (root / ".git" / "worktrees" / "task" / "index.lock").touch()
    return tree


def head_of(root):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()


def branch_exists(root, branch):
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=root, capture_output=True).returncode == 0


def test_an_unfinished_creation_is_reported_and_remove_force_cleans_it_up(root):
    tree = unfinished_creation(root)
    assert worktree.leftovers(root) == [UNFINISHED_CREATION]
    worktree.remove(root, "task", force=True)
    assert not tree.exists() and worktree.leftovers(root) == [] and "task" not in worktree.task_worktrees(root)
    assert not branch_exists(root, "wt/task") and shared_files_are_intact(root)


def test_an_unfinished_creation_whose_folder_is_gone_is_cleaned_up_by_remove_force(root):
    tree = unfinished_creation(root)
    worktree.delete_copy(tree)
    assert worktree.leftovers(root) == [UNFINISHED_CREATION]
    worktree.remove(root, "task", force=True)
    assert worktree.leftovers(root) == [] and "task" not in worktree.task_worktrees(root)
    assert not branch_exists(root, "wt/task") and shared_files_are_intact(root)


def test_finish_fast_forwards_and_removes(root):
    tree = worktree.new(root, "task")
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    run_git(tree, "commit", "-am", "change")
    worktree.finish(root, "task")
    assert (root / "app.py").read_text(encoding="utf-8") == "print(2)\n"
    assert not tree.exists() and shared_files_are_intact(root)


def test_remove_forgets_debug_profile_first(root, monkeypatch):
    tree = worktree.new(root, "task")
    (root / "debug").mkdir()
    (root / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    calls = []
    real_run = subprocess.run

    def fake_run(cmd, **kwargs):
        if cmd[0] == "git":
            return real_run(cmd, **kwargs)
        calls.append((cmd, kwargs.get("cwd"), tree.exists()))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(worktree.subprocess, "run", fake_run)
    worktree.remove(root, "task")
    assert calls == [([worktree.sys.executable, "-m", "debug.profile_setup", "--profile", "debug-tools", "forget", "debug-task"], root, True)]
    assert not tree.exists()


def test_remove_stops_when_forgetting_the_debug_profile_fails(root, monkeypatch):
    tree = worktree.new(root, "task")
    (root / "debug").mkdir()
    (root / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    real_run = subprocess.run
    monkeypatch.setattr(worktree.subprocess, "run", lambda cmd, **kwargs: real_run(cmd, **kwargs) if cmd[0] == "git" else subprocess.CompletedProcess(cmd, 1))
    with pytest.raises(SystemExit, match="debug profile"):
        worktree.remove(root, "task")
    assert tree.exists() and worktree.missing_links(root, tree) == []


@pytest.mark.parametrize("name", ["fix-v1.2", "tools", "Main", "template-build"])
def test_remove_skips_forget_for_names_that_never_have_a_debug_profile(root, monkeypatch, name):
    tree = worktree.new(root, name)
    (root / "debug").mkdir()
    (root / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    real_run = subprocess.run
    monkeypatch.setattr(worktree.subprocess, "run", lambda cmd, **kwargs: real_run(cmd, **kwargs) if cmd[0] == "git" else pytest.fail(f"unexpected subprocess {cmd}"))
    worktree.remove(root, name)
    assert not tree.exists()


def test_debug_profile_names_match_the_profile_rules():
    from debug.profile_setup import RESERVED_WORKTREE_NAMES
    from wafer.core.common.profile import PROFILE_PREFIX, same_profile, validate_profile_name

    assert worktree.RESERVED_DEBUG_NAMES == set(RESERVED_WORKTREE_NAMES)
    for name in ["task", "fix-v1.2", "a b", "x_y-Z9", "tools", "Tools", "MAIN", "Template-Build", ""]:
        try:
            profile = validate_profile_name(f"{PROFILE_PREFIX}{name}")
            reserved = any(same_profile(profile, f"{PROFILE_PREFIX}{r}") for r in RESERVED_WORKTREE_NAMES)
        except ValueError:
            profile, reserved = None, False
        assert worktree.has_debug_profile(name) == (profile is not None and not reserved), name


def test_finish_skips_forget_for_a_name_that_is_not_a_profile_suffix(root, monkeypatch):
    tree = worktree.new(root, "fix-v1.2")
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    run_git(tree, "commit", "-am", "change")
    (root / "debug").mkdir()
    (root / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    real_run = subprocess.run
    monkeypatch.setattr(worktree.subprocess, "run", lambda cmd, **kwargs: real_run(cmd, **kwargs) if cmd[0] == "git" else pytest.fail(f"unexpected subprocess {cmd}"))
    worktree.finish(root, "fix-v1.2")
    assert (root / "app.py").read_text(encoding="utf-8") == "print(2)\n"
    assert not tree.exists()


def test_remove_skips_forget_without_debug_tooling(root, monkeypatch):
    worktree.new(root, "task")
    real_run = subprocess.run
    monkeypatch.setattr(worktree.subprocess, "run", lambda cmd, **kwargs: real_run(cmd, **kwargs) if cmd[0] == "git" else pytest.fail("unexpected subprocess"))
    worktree.remove(root, "task")


def test_links_inside_finds_junctions_without_following_them(tmp_path):
    target = tmp_path / "target"
    (target / "deep").mkdir(parents=True)
    tree = tmp_path / "tree"
    (tree / "sub").mkdir(parents=True)
    worktree._winapi.CreateJunction(str(target), str(tree / "sub" / "link"))
    try:
        assert worktree.links_inside(tree) == [tree / "sub" / "link"]
    finally:
        os.rmdir(tree / "sub" / "link")
    assert worktree.links_inside(tree) == []


def test_a_missing_settings_file_in_main_is_skipped(root):
    (root / ".claude" / "settings.json").unlink()
    tree = worktree.new(root, "task")
    assert not (tree / ".claude" / "settings.json").exists() and worktree.missing_links(root, tree) == []


@pytest.mark.parametrize("force", [False, True])
def test_remove_refuses_while_a_foreign_link_is_inside_and_removes_nothing(root, tmp_path, force):
    tree = worktree.new(root, "task")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep", encoding="utf-8")
    worktree._winapi.CreateJunction(str(outside), str(tree / "stray"))
    try:
        with pytest.raises(SystemExit, match="refusing to remove") as refusal:
            worktree.remove(root, "task", force=force)
        assert str(tree / "stray") in str(refusal.value)
        assert tree.exists() and worktree.missing_links(root, tree) == [] and not worktree.removing_marker(root, "task").exists()
        assert (outside / "keep.txt").read_text(encoding="utf-8") == "keep" and shared_files_are_intact(root)
    finally:
        os.rmdir(tree / "stray")
    worktree.remove(root, "task", force=force)
    assert not tree.exists() and (outside / "keep.txt").exists() and shared_files_are_intact(root)


def test_finish_refuses_while_a_foreign_link_is_inside(root, tmp_path):
    tree = worktree.new(root, "task")
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    run_git(tree, "commit", "-am", "change")
    before = head_of(root)
    outside = tmp_path / "outside"
    outside.mkdir()
    worktree._winapi.CreateJunction(str(outside), str(tree / "stray"))
    try:
        with pytest.raises(SystemExit, match="refusing to remove"):
            worktree.finish(root, "task")
        assert tree.exists() and worktree.is_junction(tree / "stray") and head_of(root) == before
    finally:
        os.rmdir(tree / "stray")
    worktree.remove(root, "task", force=True)


def test_finish_refuses_while_the_folder_is_in_use_and_does_not_merge(root):
    tree = worktree.new(root, "task")
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    run_git(tree, "commit", "-am", "change")
    before = head_of(root)
    with open(tree / "app.py", encoding="utf-8"):
        with pytest.raises(SystemExit, match="in use"):
            worktree.finish(root, "task")
    assert head_of(root) == before and tree.exists()
    worktree.remove(root, "task", force=True)


def test_remove_links_deletes_directory_links_and_file_symlinks_but_not_targets(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    tree = tmp_path / "tree"
    tree.mkdir()
    worktree._winapi.CreateJunction(str(target), str(tree / "dir_link"))
    try:
        (tree / "file_link.txt").symlink_to(target / "keep.txt")
    except OSError:
        pass
    worktree.remove_links(tree)
    assert worktree.links_inside(tree) == [] and (target / "keep.txt").read_text(encoding="utf-8") == "keep"


def debug_tooling(root, monkeypatch):
    (root / "debug").mkdir()
    (root / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    calls = []
    real_run = subprocess.run

    def fake_run(cmd, **kwargs):
        if cmd[0] == "git":
            return real_run(cmd, **kwargs)
        calls.append(cmd[-1])
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(worktree.subprocess, "run", fake_run)
    return calls


@pytest.mark.parametrize("action", ["remove", "finish"])
def test_the_debug_build_is_stopped_before_the_in_use_check(root, monkeypatch, action):
    tree = worktree.new(root, "task")
    calls = debug_tooling(root, monkeypatch)
    with open(tree / "app.py", encoding="utf-8"):
        with pytest.raises(SystemExit, match="in use"):
            getattr(worktree, action)(root, "task")
    assert calls == ["debug-task"] and tree.exists()
    getattr(worktree, "remove")(root, "task", force=True)


def test_new_ignores_a_discarded_folder_that_another_remove_deletes_during_the_scan(root, monkeypatch, capsys):
    discard = worktree.discard_path(root, "gone")
    (discard / "sub").mkdir(parents=True)
    real_scandir = os.scandir
    deleted = []

    def scandir_racing_another_remove(path):
        if not deleted and str(path).endswith(worktree.DISCARD_SUFFIX):
            deleted.append(path)
            shutil.rmtree(discard)
        return real_scandir(path)

    monkeypatch.setattr(worktree.os, "scandir", scandir_racing_another_remove)
    tree = worktree.new(root, "task")
    monkeypatch.undo()
    assert deleted and tree.exists() and not discard.exists() and "WARNING" not in capsys.readouterr().out


def test_new_warns_and_goes_on_when_a_discarded_folder_cannot_be_deleted(root, monkeypatch, capsys):
    discard = worktree.discard_path(root, "busy")
    discard.mkdir(parents=True)
    monkeypatch.setattr(worktree, "delete_tree", lambda path: (_ for _ in ()).throw(PermissionError(13, "Access is denied")))
    tree = worktree.new(root, "task")
    out = capsys.readouterr().out
    assert tree.exists() and discard.exists()
    assert "WARNING: busy.removing-dir:" in out and "Access is denied" in out and "worktree.py remove busy" in out


def test_a_probe_that_cannot_be_renamed_back_says_where_it_is_and_how_to_put_it_back(root, monkeypatch):
    tree = worktree.new(root, "task")
    probe = tree.with_name("task.probe")
    real_rename = worktree.Path.rename

    def stuck_rename(self, target):
        if self == probe:
            raise PermissionError(13, "Access is denied")
        return real_rename(self, target)

    monkeypatch.setattr(worktree.Path, "rename", stuck_rename)
    monkeypatch.setattr(worktree.time, "sleep", lambda seconds: None)
    with pytest.raises(SystemExit) as stop:
        worktree.remove(root, "task")
    monkeypatch.undo()
    assert str(probe) in str(stop.value) and "rename it back" in str(stop.value) and "Nothing was removed" in str(stop.value)
    assert probe.exists() and not tree.exists() and worktree.is_junction(probe / ".venv") and shared_files_are_intact(root)
    reported = worktree.leftovers(root)
    assert len(reported) == 1 and reported[0].startswith("task: ") and str(probe) in reported[0] and "rename it back" in reported[0]
    probe.rename(tree)
    worktree.remove(root, "task")
    assert not tree.exists() and worktree.leftovers(root) == [] and shared_files_are_intact(root)


def lose_registration(root, tree):
    worktree.unlink_shared(tree)
    worktree.delete_copy(tree)
    run_git(root, "worktree", "prune")
    assert "task" not in worktree.task_worktrees(root)


def test_remove_deletes_the_merged_branch_of_a_task_whose_registration_was_pruned(root):
    lose_registration(root, worktree.new(root, "task"))
    worktree.remove(root, "task")
    assert not branch_exists(root, "wt/task") and worktree.leftovers(root) == []


def test_remove_keeps_an_unmerged_branch_of_a_pruned_task_unless_forced(root):
    tree = worktree.new(root, "task")
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    run_git(tree, "commit", "-am", "change")
    lose_registration(root, tree)
    with pytest.raises(worktree.GitError, match="not fully merged"):
        worktree.remove(root, "task")
    assert branch_exists(root, "wt/task")
    worktree.remove(root, "task", force=True)
    assert not branch_exists(root, "wt/task")


def test_remove_without_a_worktree_or_branch_says_so(root):
    with pytest.raises(SystemExit, match="No worktree is on wt/task"):
        worktree.remove(root, "task")


@pytest.mark.parametrize("reason", [None, "initializing"])
@pytest.mark.parametrize("action", ["remove", "finish"])
def test_a_locked_worktree_is_refused_without_force(root, action, reason):
    tree = worktree.new(root, "task")
    (tree / "app.py").write_text("print(2)\n", encoding="utf-8")
    run_git(tree, "commit", "-am", "change")
    before = head_of(root)
    run_git(root, "worktree", "lock", *(["--reason", reason] if reason else []), str(tree))
    with pytest.raises(SystemExit, match="is locked") as refusal:
        getattr(worktree, action)(root, "task")
    assert "--force" in str(refusal.value) and (reason is None or reason in str(refusal.value))
    assert tree.exists() and worktree.missing_links(root, tree) == [] and branch_exists(root, "wt/task") and head_of(root) == before
    worktree.remove(root, "task", force=True)
    assert not tree.exists() and not branch_exists(root, "wt/task") and shared_files_are_intact(root)
