# ruff: noqa: RUF001
# The refusals are Japanese, so full-width parentheses are the point.

"""What each page and each file of the app was checked against, and what has changed since.

A page's record keeps the blob ids of the code it is tied to when it was last checked; a file's record keeps the blob id it
was last looked at with. One record is one file, so sessions checking other pages at the same time never touch the same
file; blob ids, not commits, so a rebase changes nothing."""

import json
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from wikitools import lists
from wikitools.code import auto_code, tied, watched_files
from wikitools.parts import WikiError

CHECKED = Path("_wiki") / "checked"
NO_CODE = "none"  # a page tied to no code, like the contacts


@dataclass(frozen=True)
class Stale:
    """A page or file to look at again: why, and each changed file as (path, blob checked, blob now), "" for the side
    that has none; `untied` for a page no one has tied to its code yet."""

    name: str
    why: str
    changes: tuple[tuple[str, str, str], ...] = ()
    untied: bool = False


def page_record_path(repo: Path, page: str) -> Path:
    return repo / CHECKED / "pages" / f"{page}.json"


def file_record_path(repo: Path, path: str) -> Path:
    return repo / CHECKED / "files" / f"{path}.json"


def start_path(repo: Path) -> Path:
    return repo / CHECKED / "start.json"


def read(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text("utf-8"))
    except ValueError as exc:
        raise WikiError(f"{path.name}: {exc}") from exc


def write(path: Path, record: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return path


def start_files(repo: Path) -> dict[str, str]:
    """The watched files when the wiki began to be written: a file differing from them was never looked at."""
    return read(start_path(repo)) or {}


def hand_code(record: dict | None) -> list[str] | str:
    code = (record or {}).get("code", [])
    if isinstance(code, str) and code != NO_CODE:
        raise WikiError(f'code はファイルの一覧か "{NO_CODE}": {code}')
    return code


def untied_why(repo: Path, page: str) -> str:
    return f'どのコードとも結び付いていない（{page_record_path(repo, page).relative_to(repo).as_posix()} の code に書くか "{NO_CODE}" にする）'


def code_of(page: str, record: dict | None, auto: dict[str, tuple[str, ...]]) -> tuple[str, ...] | None:
    """The code a page is tied to: the app's and the hand-written. None for a page said to have no code (NO_CODE), which is
    fine; () for one no one has tied yet, which is stale."""
    hand = hand_code(record)
    if hand == NO_CODE:
        return None
    return tuple(dict.fromkeys([*auto.get(page, ()), *hand]))


def changes(before: dict[str, str], now: dict[str, str]) -> tuple[tuple[str, str, str], ...]:
    return tuple((path, before.get(path, ""), now.get(path, "")) for path in sorted(before.keys() | now.keys()) if before.get(path, "") != now.get(path, ""))


def stale_pages(repo: Path, written: Iterable[str], app: lists.AppLists, panels: list[dict], files: dict[str, str] | None = None) -> list[Stale]:
    """The written pages never checked, tied to no code, or whose code changed since: a file tied to it changed, came
    or went."""
    files = watched_files(repo) if files is None else files
    auto = auto_code(app, panels)
    found = []
    for page in written:
        record = read(page_record_path(repo, page))
        try:
            code = code_of(page, record, auto)
            if code == ():
                found.append(Stale(page, untied_why(repo, page), untied=True))
            if not code:
                continue
            now = tied(code, files)
        except WikiError as exc:
            found.append(Stale(page, str(exc)))
            continue
        if record is None or "files" not in record:
            found.append(Stale(page, "確かめた記録が無い"))
        elif moved := changes(record.get("files", {}), now):
            found.append(Stale(page, "結び付いたコードが変わった", moved))
    return found


def stale_files(repo: Path, files: dict[str, str] | None = None) -> list[Stale]:
    """The watched files that differ from what they were last looked at with (when the wiki began, if never), new and
    deleted ones included."""
    files = watched_files(repo) if files is None else files
    start = start_files(repo)
    found = []
    for path in sorted(start.keys() | files.keys() | set(recorded_files(repo))):
        record = read(file_record_path(repo, path))
        before = record["blob"] if record else start.get(path, "")
        if before != files.get(path, ""):
            found.append(Stale(path, "前に見たときから変わった", ((path, before, files.get(path, "")),)))
    return found


def recorded_files(repo: Path) -> list[str]:
    folder = repo / CHECKED / "files"
    return sorted(path.relative_to(folder).as_posix().removesuffix(".json") for path in folder.rglob("*.json")) if folder.is_dir() else []


def pages_of(path: str, codes: dict[str, tuple[str, ...] | None]) -> list[str]:
    """The pages a file is tied to now, of the page codes `codes` (page_codes)."""
    return [page for page, code in codes.items() if any(path.startswith(entry) if entry.endswith("/") else path == entry for entry in code or ())]


def page_codes(repo: Path, written: Iterable[str], app: lists.AppLists, panels: list[dict]) -> dict[str, tuple[str, ...] | None]:
    """Each written page's code (code_of), but the pages whose record names it wrong: stale_pages says so of them."""
    auto = auto_code(app, panels)
    codes = {}
    for page in written:
        record = read(page_record_path(repo, page))
        with suppress(WikiError):
            codes[page] = code_of(page, record, auto)
    return codes


def is_file_name(name: str) -> bool:
    return "/" in name or "." in name


def confirm(repo: Path, name: str, reason: str, written: Iterable[str], app: lists.AppLists, panels: list[dict]) -> Path:
    """Records that the page or file `name` was checked against the code of now, with the reason in one line. Refuses,
    writing nothing, an empty reason, a name it does not know, a page not written yet, and a page whose tied code is gone."""
    reason = reason.strip()
    if not reason:
        raise WikiError("理由が空")
    if "\n" in reason:
        raise WikiError("理由は 1 行")
    files = watched_files(repo)
    name = name.replace("\\", "/").removeprefix("./")
    if is_file_name(name):
        if name not in files and name not in start_files(repo) and not file_record_path(repo, name).is_file():
            raise WikiError(f"見るファイルではない: {name}")
        return write(file_record_path(repo, name), {"reason": reason, "blob": files.get(name, "")})
    if name not in set(written):
        raise WikiError(f"書いてあるページではない: {name}（準備中のページは確かめられない）")
    path = page_record_path(repo, name)
    record = read(path)
    code = code_of(name, record, auto_code(app, panels))
    if code == ():
        raise WikiError(f"{name}: {untied_why(repo, name)}")
    hand = hand_code(record)
    entry = {"code": hand} if hand else {}
    return write(path, {**entry, "reason": reason, "files": tied(code, files) if code else {}})
