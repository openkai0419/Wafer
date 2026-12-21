from __future__ import annotations

import _winapi
import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

BASE_BRANCH = "main_develop"
BRANCH_PREFIX = "wt/"
WORKTREES_DIR = ".claude/worktrees"
SHARED_DIRS = [".venv", ".claude/skills", ".work", ".sample", "extensions/.packages"]
SHARED_GLOBS = ["extensions/*/lib"]
READ_ONLY_COPIES = [".claude/settings.json"]
RUNTIME_WRITTEN = ["_resources/translations.json"]
REMOVING_SUFFIX = ".removing"
DISCARD_SUFFIX = ".removing-dir"
PROBE_SUFFIX = ".probe"
DELETE_ATTEMPTS = 10
DEBUG_PROFILE_SUFFIX = re.compile(r"[A-Za-z0-9_-]+")
RESERVED_DEBUG_NAMES = {"main", "template-build", "tools"}


class GitError(Exception):
    pass


def git(*args: str, cwd: Path) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed:\n{(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def main_root() -> Path:
    common_dir = git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=Path(__file__).parent)
    return Path(common_dir).parent


def shared_dirs(base: Path) -> list[Path]:
    dirs = [base / d for d in SHARED_DIRS]
    for pattern in SHARED_GLOBS:
        dirs.extend(base.glob(pattern))
    return [d for d in dirs if d.is_dir()]


def is_junction(path: Path) -> bool:
    try:
        return bool(os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except FileNotFoundError:
        return False


def long_path(path: Path) -> Path:
    return Path("\\\\?\\" + os.path.abspath(path))


def links_inside(tree: Path) -> list[Path]:
    base = long_path(tree)
    found, pending = [], [base]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                path = Path(entry.path)
                if is_junction(path):
                    found.append(tree / path.relative_to(base))
                elif entry.is_dir(follow_symlinks=False):
                    pending.append(path)
    return sorted(found)


def remove_links(tree: Path):
    for link in links_inside(tree):
        try:
            os.rmdir(link)
        except OSError:
            os.unlink(link)


def delete_tree(path: Path):
    def make_writable_and_retry(function, target, _):
        for attempt in range(DELETE_ATTEMPTS):
            try:
                os.chmod(target, stat.S_IWRITE)
                return function(target)
            except PermissionError:
                if attempt == DELETE_ATTEMPTS - 1:
                    raise
                time.sleep(0.3)

    shutil.rmtree(long_path(path), onerror=make_writable_and_retry)


def discard_path(root: Path, name: str) -> Path:
    return root / WORKTREES_DIR / (name + DISCARD_SUFFIX)


def delete_discard(folder: Path) -> str | None:
    if links := links_inside(folder):
        listed = "\n    ".join(str(link) for link in links)
        return f"{folder.name}: not deleted, it still holds links that could reach other folders. Delete each link itself (cmd /c rmdir), then run again.\n    {listed}"
    delete_tree(folder)
    return None


def delete_discards(root: Path) -> list[str]:
    problems = []
    for folder in sorted((root / WORKTREES_DIR).glob("*" + DISCARD_SUFFIX)):
        try:
            problem = delete_discard(folder)
        except OSError as error:
            name = folder.name.removesuffix(DISCARD_SUFFIX)
            problem = f"{folder.name}: could not delete it ({error}). If no other task is removing it, close what uses it, then run `worktree.py remove {name}`." if folder.exists() else None
        if problem:
            problems.append(problem)
    return problems


def refuse_foreign_links(root: Path, tree: Path):
    shared = {tree / source.relative_to(root) for source in shared_dirs(root)}
    if foreign := [link for link in links_inside(tree) if link not in shared]:
        listed = "\n    ".join(str(link) for link in foreign)
        sys.exit(f"refusing to remove {tree}: removing it could follow these links. Delete each link itself (cmd /c rmdir), then run again. Nothing was removed.\n    {listed}")


def files_under(path: Path) -> list[Path]:
    return [p for p in path.rglob("*") if p.is_file()] if path.is_dir() else [path]


def copy_read_only(source: Path, target: Path):
    if source.is_dir():
        shutil.copytree(source, target)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for file in files_under(target):
        file.chmod(stat.S_IREAD)


def delete_copy(path: Path):
    if not path.exists():
        return
    for file in files_under(path):
        file.chmod(stat.S_IWRITE)
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def link_shared(root: Path, tree: Path):
    for source in shared_dirs(root):
        link = tree / source.relative_to(root)
        if not is_junction(link):
            link.parent.mkdir(parents=True, exist_ok=True)
            _winapi.CreateJunction(str(source), str(link))
    for relative in READ_ONLY_COPIES:
        if (root / relative).exists() and not (tree / relative).exists():
            copy_read_only(root / relative, tree / relative)


def unlink_shared(tree: Path):
    for relative in READ_ONLY_COPIES:
        delete_copy(tree / relative)
    for link in shared_dirs(tree):
        if is_junction(link):
            os.rmdir(link)


def missing_links(root: Path, tree: Path) -> list[str]:
    links = [source.relative_to(root) for source in shared_dirs(root) if not is_junction(tree / source.relative_to(root))]
    copies = [Path(relative) for relative in READ_ONLY_COPIES if (root / relative).exists() and not (tree / relative).exists()]
    return [path.as_posix() for path in links + copies]


def probe_path(tree: Path) -> Path:
    return tree.with_name(tree.name + PROBE_SUFFIX)


def rename_retrying(source: Path, target: Path):
    for attempt in range(DELETE_ATTEMPTS):
        try:
            return source.rename(target)
        except PermissionError:
            if attempt == DELETE_ATTEMPTS - 1:
                raise
            time.sleep(0.3)


def ensure_unused(tree: Path):
    probe = probe_path(tree)
    try:
        tree.rename(probe)
    except OSError as error:
        sys.exit(f"{tree} is in use ({error.strerror}). Close the apps, terminals and editors that use it, then run again. Nothing was removed.")
    try:
        rename_retrying(probe, tree)
    except OSError as error:
        sys.exit(f'Could not rename {probe} back to {tree.name} ({error.strerror}). Nothing was removed. Close what uses it, rename it back (Rename-Item "{probe}" {tree.name}), then run again.')


def ensure_clean(tree: Path):
    git("checkout", "--", *RUNTIME_WRITTEN, cwd=tree)
    if git("status", "--porcelain", cwd=tree):
        sys.exit(f"{tree} has uncommitted changes.")


def has_debug_profile(name: str) -> bool:
    return bool(DEBUG_PROFILE_SUFFIX.fullmatch(name)) and name.casefold() not in RESERVED_DEBUG_NAMES


def forget_debug_profile(root: Path, name: str):
    if not (root / "debug" / "profile_setup.py").exists() or not has_debug_profile(name):
        return
    command = [sys.executable, "-m", "debug.profile_setup", "--profile", "debug-tools", "forget", f"debug-{name}"]
    if subprocess.run(command, cwd=root).returncode != 0:
        sys.exit(f"Could not stop and delete the debug profile debug-{name} (see the output above). Nothing was removed.")


def worktree_entries(root: Path) -> list[dict[str, str]]:
    entries = (dict(line.partition(" ")[::2] for line in entry.splitlines()) for entry in git("worktree", "list", "--porcelain", cwd=root).split("\n\n"))
    return [fields for fields in entries if "worktree" in fields]


def worktrees(root: Path) -> list[tuple[Path, str]]:
    return [(Path(fields["worktree"]), fields.get("branch", "").removeprefix("refs/heads/")) for fields in worktree_entries(root)]


def task_worktrees(root: Path) -> dict[str, Path]:
    return {branch.removeprefix(BRANCH_PREFIX): tree for tree, branch in worktrees(root) if branch.startswith(BRANCH_PREFIX)}


def existing_worktree(root: Path, name: str) -> Path:
    tree = task_worktrees(root).get(name)
    if tree is None:
        sys.exit(f"No worktree is on {BRANCH_PREFIX}{name}.")
    return tree


def refuse_locked(root: Path, name: str, tree: Path):
    fields = next((fields for fields in worktree_entries(root) if Path(fields["worktree"]) == tree), {})
    if "locked" in fields:
        reason = fields["locked"] or "no reason given"
        sys.exit(f'{tree} is locked ({reason}). Nothing was removed. If no other task is using it, run `git worktree unlock "{tree}"` first, or `worktree.py remove {name} --force`.')


def removing_marker(root: Path, name: str) -> Path:
    return root / WORKTREES_DIR / (name + REMOVING_SUFFIX)


def leftovers(root: Path) -> list[str]:
    base = root / WORKTREES_DIR
    unfinished = {marker.name.removesuffix(REMOVING_SUFFIX) for marker in base.glob("*" + REMOVING_SUFFIX)}
    problems = [f"{name}: removal did not finish. Close what uses it, then run `worktree.py remove {name}`." for name in sorted(unfinished)]
    creating = {Path(fields["worktree"]) for fields in worktree_entries(root) if fields.get("locked") == "initializing"}
    for name, tree in sorted(task_worktrees(root).items()):
        if name in unfinished:
            continue
        if tree in creating:
            problems.append(f"{name}: creation stopped partway. Make sure no other task is still creating it, then run `worktree.py remove {name} --force`.")
        elif probe_path(tree).exists():
            problems.append(f"{name}: the folder was left at {probe_path(tree)}. Close what uses it, then rename it back to {tree.name}.")
        elif not tree.exists():
            problems.append(f"{name}: the folder is gone. Run `worktree.py remove {name}`.")
        elif missing := missing_links(root, tree):
            problems.append(f"{name}: missing {', '.join(missing)}. Run `worktree.py repair {name}`.")
    registered = {path.resolve() for tree, _ in worktrees(root) for path in (tree, probe_path(tree))}
    if base.is_dir():
        for folder in sorted(path for path in base.iterdir() if path.is_dir() and not path.name.endswith(DISCARD_SUFFIX) and path.name not in unfinished and path.resolve() not in registered):
            problems.append(f"{folder.name}: the folder is no longer a git worktree. It may still hold links into the main checkout: remove each link with `cmd /c rmdir` first, then delete the folder.")
    return problems


def new(root: Path, name: str) -> Path:
    for problem in delete_discards(root) + leftovers(root):
        print(f"WARNING: {problem}")
    tree = root / WORKTREES_DIR / name
    git("worktree", "add", "-b", BRANCH_PREFIX + name, str(tree), BASE_BRANCH, cwd=root)
    link_shared(root, tree)
    print(tree)
    return tree


def repair(root: Path, name: str):
    tree = existing_worktree(root, name)
    link_shared(root, tree)
    print(f"Repaired {tree}")


def unlock(root: Path, tree: Path, force: bool):
    if force:
        try:
            git("worktree", "unlock", str(tree), cwd=root)
        except GitError:
            pass


def remove(root: Path, name: str, force: bool = False):
    tree, branch, marker, discard = task_worktrees(root).get(name), BRANCH_PREFIX + name, removing_marker(root, name), discard_path(root, name)
    if tree is not None and not force:
        refuse_locked(root, name, tree)
    if tree is not None and tree.exists():
        refuse_foreign_links(root, tree)
        forget_debug_profile(root, name)
        ensure_unused(tree)
        if not force:
            ensure_clean(tree)
        unlink_shared(tree)
        try:
            if links_inside(tree):
                raise OSError("links remain inside")
            unlock(root, tree, force)
            discard.parent.mkdir(parents=True, exist_ok=True)
            rename_retrying(tree, discard)
        except OSError as error:
            link_shared(root, tree)
            sys.exit(f"Could not move {tree} aside ({error}). The links were put back. Close what uses it, then run `worktree.py remove {name}` again (--force if it reports changes).")
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(f"worktree.py remove {name}\n", encoding="utf-8")
    elif tree is not None:
        unlock(root, tree, force)
    elif not marker.exists() and not discard.exists() and not git("branch", "--list", branch, cwd=root):
        sys.exit(f"No worktree is on {branch}.")
    git("worktree", "prune", cwd=root)
    if discard.exists() and (problem := delete_discard(discard)):
        sys.exit(problem)
    if git("branch", "--list", branch, cwd=root):
        git("branch", "-D" if force else "-d", branch, cwd=root)
    marker.unlink(missing_ok=True)
    print(f"Removed {tree or name}")


def finish(root: Path, name: str):
    tree = existing_worktree(root, name)
    refuse_locked(root, name, tree)
    refuse_foreign_links(root, tree)
    forget_debug_profile(root, name)
    ensure_unused(tree)
    ensure_clean(tree)
    current = git("symbolic-ref", "--short", "HEAD", cwd=root)
    if current != BASE_BRANCH:
        sys.exit(f"{root} is on {current}, not {BASE_BRANCH}.")
    git("merge", "--ff-only", BRANCH_PREFIX + name, cwd=root)
    print(f"Merged {BRANCH_PREFIX + name} into {BASE_BRANCH}")
    remove(root, name)


def main():
    parser = argparse.ArgumentParser(description=f"Task worktrees under {WORKTREES_DIR}/ on {BRANCH_PREFIX}<name> branches.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("new", help=f"Create a worktree from {BASE_BRANCH}").add_argument("name")
    commands.add_parser("finish", help=f"Fast-forward {BASE_BRANCH} to the branch, then remove the worktree").add_argument("name")
    remove_parser = commands.add_parser("remove", help="Remove the worktree and its branch without merging")
    remove_parser.add_argument("name")
    remove_parser.add_argument("--force", action="store_true", help="Discard uncommitted changes and unmerged commits")
    commands.add_parser("repair", help="Put back the links and read-only copies of a worktree").add_argument("name")
    args = parser.parse_args()
    try:
        root = main_root()
        if args.command == "new":
            new(root, args.name)
        elif args.command == "finish":
            finish(root, args.name)
        elif args.command == "repair":
            repair(root, args.name)
        else:
            remove(root, args.name, args.force)
    except GitError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
