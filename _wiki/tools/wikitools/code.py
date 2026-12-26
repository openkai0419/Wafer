"""The app's code the wiki describes: the files it watches with their git blob ids, and the code each page is tied to.

A blob id names a file's content, not a commit, so a record of it stays true through a rebase; git hashes a file the way
it would store it, so a checkout with other line endings or a touched file keeps its id."""

from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from wikitools import lists
from wikitools.changed import git
from wikitools.parts import WikiError

WATCHED_FOLDERS = ("wafer/", "extensions/", "_resources/")
WATCHED_FILES = ("main.py",)
LEFT_OUT = ("_resources/translations.json",)  # the app adds the keys it has no translation for each time it closes
TEST_FOLDERS = ("tests", "tests-unit")
QUERY_CODE = ("wafer/plugin/query/",)
# Plugin type -> the code all its plugins share: what its page describes.
KIND_CODE = {
    **{kind: (f"wafer/plugin/{kind}/",) for kind in lists.KINDS},
    "filter": QUERY_CODE,
    "sort": QUERY_CODE,
    "rename_source": ("wafer/plugin/rename/",),
    "command": ("wafer/qt/commands/command/menu.py",),
}
KINDS_CODE = ("wafer/plugin/kinds.py",)


def is_watched(path: str) -> bool:
    """A file of the app (not its tests, readmes or the translations it writes itself), as git names it."""
    parts = PurePosixPath(path).parts
    name = parts[-1]
    if path in LEFT_OUT or PurePosixPath(name).stem.upper() == "README" or name.startswith("test_") or name == "conftest.py":
        return False
    if any(part in TEST_FOLDERS for part in parts[:-1]):
        return False
    return path.startswith(WATCHED_FOLDERS) or path in WATCHED_FILES or (len(parts) == 1 and name.endswith(".bat"))


def _names(raw: bytes) -> list[str]:
    return [name for name in raw.decode().split("\0") if name]


def watched_files(repo: Path) -> dict[str, str]:
    """Path -> blob id of each watched file in the working tree: new files git does not track yet included, files deleted
    but not committed left out. Only the files git sees as changed are read and stored (git hash-object -w), so their
    changes can be read with git diff."""
    files = {}
    for line in _names(git(repo, "ls-files", "-s", "-z")):
        head, path = line.split("\t", 1)
        if is_watched(path):
            files[path] = head.split()[1]
    deleted = set(_names(git(repo, "ls-files", "-d", "-z")))
    for path in deleted:
        files.pop(path, None)
    changed = [p for p in _names(git(repo, "ls-files", "-m", "-z")) if p not in deleted]
    changed += _names(git(repo, "ls-files", "-o", "--exclude-standard", "-z"))
    changed = [path for path in changed if is_watched(path)]
    if changed:
        blobs = git(repo, "hash-object", "-w", "--stdin-paths", input="\n".join(changed) + "\n").decode().split()
        files.update(zip(changed, blobs, strict=True))
    return dict(sorted(files.items()))


def files_at(repo: Path, commit: str) -> dict[str, str]:
    """Path -> blob id of each watched file at `commit`."""
    files = {}
    for line in _names(git(repo, "ls-tree", "-r", "-z", commit)):
        head, path = line.split("\t", 1)
        if is_watched(path):
            files[path] = head.split()[2]
    return files


def panel_code(file: str) -> tuple[str, ...]:
    """What a panel page describes: the folder of its plugin's file, or the file alone when the plugin has no folder of its
    own (a file right in wafer/builtins); an extension's panel, the extension."""
    if not file:
        return ()
    parts = PurePosixPath(file).parts
    if parts[0] == "extensions":
        return (f"extensions/{parts[1]}/",)
    parent = PurePosixPath(file).parent.as_posix()
    return (file,) if parent == "wafer/builtins" else (f"{parent}/",)


def auto_code(app: lists.AppLists, panels: list[dict]) -> dict[str, tuple[str, ...]]:
    """Page id -> the code the page describes, as the app tells it: a command page, the files that add its commands; an
    extension page, its folder; a panel page, its plugin's folder (nothing for the window's own panels); a plugin type
    page, the code of the type."""
    files = {command["id"]: command.get("file", "") for command in app.commands}
    code = {page: tuple(dict.fromkeys(files[i] for i in entry.ids if files.get(i))) for page, entry in lists.command_pages(app).items()}
    code |= {lists.EXTENSION_PAGE.format(extension): (f"extensions/{extension}/",) for extension in app.extensions}
    by_name = {panel["id"]: panel.get("file", "") for panel in app.panels}
    code |= {lists.PANEL_PAGE.format(p["page"]): panel_code(by_name.get(p["app"], "")) for p in panels}
    code |= {lists.KIND_PAGE.format(kind): KIND_CODE[kind] for kind in lists.KINDS}
    code[lists.KINDS_PAGE[0]] = KINDS_CODE
    return code


def tied(entries: Iterable[str], files: dict[str, str]) -> dict[str, str]:
    """The files of `files` the entries name (a file, or a folder ending in "/") with their blob ids."""
    found: dict[str, str] = {}
    for entry in entries:
        hits = {path: blob for path, blob in files.items() if path.startswith(entry)} if entry.endswith("/") else ({entry: files[entry]} if entry in files else {})
        if not hits:
            raise WikiError(f"結び付けたファイルが無い: {entry}")
        found |= hits
    return dict(sorted(found.items()))
