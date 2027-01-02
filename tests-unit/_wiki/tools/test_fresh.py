import json
import subprocess
from pathlib import Path

import pytest
from wikitools import fresh
from wikitools.fresh import confirm, stale_files, stale_pages
from wikitools.lists import AppLists
from wikitools.parts import WikiError

APP = AppLists([], [], [], ["color"])
WRITTEN = ["extension-color", "view", "contact"]
FILES = {"wafer/y.py": "y = 1\n", "wafer/x/a.py": "a = 1\n", "extensions/color/__init__.py": "c = 1\n", "main.py": ""}


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=.git/hooks", *args], cwd=repo, capture_output=True, text=True)
    assert done.returncode == 0, f"git {' '.join(args)}: exit {done.returncode}: {done.stderr}"
    return done.stdout


def put(repo: Path, path: str, text: str) -> None:
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8", newline="\n")


def hand(repo: Path, page: str, code) -> None:
    put(repo, f"_wiki/checked/pages/{page}.json", json.dumps({"code": code}))


def commit(repo: Path, message: str = "c") -> None:
    git(repo, "add", ".")
    git(repo, "commit", "-qm", message)


@pytest.fixture
def repo(tmp_path):
    for path, text in FILES.items():
        put(tmp_path, path, text)
    git(tmp_path, "init", "-q", "-b", "main_develop")
    commit(tmp_path, "base")
    start = {path: git(tmp_path, "rev-parse", f"HEAD:{path}").strip() for path in FILES}
    put(tmp_path, "_wiki/checked/start.json", json.dumps(start))
    hand(tmp_path, "view", ["wafer/y.py"])
    hand(tmp_path, "contact", "none")
    commit(tmp_path, "records")
    return tmp_path


def stale_names(repo: Path) -> list[str]:
    return [s.name for s in stale_pages(repo, WRITTEN, APP, [])]


def test_a_page_never_confirmed_is_stale(repo):
    assert {s.name: s.why for s in stale_pages(repo, WRITTEN, APP, [])} == {"extension-color": "確かめた記録が無い", "view": "確かめた記録が無い"}


def test_a_confirmed_page_is_stale_only_after_its_code_changes(repo):
    confirm(repo, "extension-color", "読んだ", WRITTEN, APP, [])
    assert "extension-color" not in stale_names(repo)
    put(repo, "extensions/color/__init__.py", "c = 2\n")
    (found,) = [s for s in stale_pages(repo, WRITTEN, APP, []) if s.name == "extension-color"]
    ((path, before, now),) = found.changes
    assert (path, git(repo, "cat-file", "-p", before), git(repo, "cat-file", "-p", now)) == ("extensions/color/__init__.py", "c = 1\n", "c = 2\n")


def test_a_new_file_in_a_tied_folder_makes_the_page_stale(repo):
    confirm(repo, "extension-color", "読んだ", WRITTEN, APP, [])
    put(repo, "extensions/color/new.py", "n = 1\n")
    (found,) = [s for s in stale_pages(repo, WRITTEN, APP, []) if s.name == "extension-color"]
    assert [(path, before) for path, before, _ in found.changes] == [("extensions/color/new.py", "")]


@pytest.mark.parametrize("move", ["delete", "rename"])
def test_a_deleted_or_renamed_tied_file_keeps_the_page_stale_and_confirm_refuses(repo, move):
    confirm(repo, "view", "読んだ", WRITTEN, APP, [])
    if move == "delete":
        (repo / "wafer" / "y.py").unlink()
    else:
        git(repo, "mv", "wafer/y.py", "wafer/z.py")
    record = (repo / "_wiki/checked/pages/view.json").read_text("utf-8")
    assert {s.name: s.why for s in stale_pages(repo, WRITTEN, APP, [])}["view"] == "結び付けたファイルが無い: wafer/y.py"
    with pytest.raises(WikiError, match="wafer/y.py"):
        confirm(repo, "view", "読んだ", WRITTEN, APP, [])
    assert (repo / "_wiki/checked/pages/view.json").read_text("utf-8") == record


def test_hand_written_code_is_added_to_the_automatic_code_and_survives_confirm(repo):
    hand(repo, "extension-color", ["wafer/x/"])
    record = json.loads(confirm(repo, "extension-color", "読んだ", WRITTEN, APP, []).read_text("utf-8"))
    assert record["code"] == ["wafer/x/"] and set(record["files"]) == {"extensions/color/__init__.py", "wafer/x/a.py"}
    put(repo, "wafer/x/a.py", "a = 2\n")
    assert "extension-color" in stale_names(repo)


def test_a_page_with_code_none_is_never_stale_nor_untied(repo):
    hand(repo, "view", [])
    assert "contact" not in stale_names(repo)


def test_a_page_tied_to_no_code_is_listed_with_where_to_tie_it(repo):
    hand(repo, "view", [])
    assert {s.name: s.why for s in stale_pages(repo, WRITTEN, APP, [])}["view"] == 'どのコードとも結び付いていない（_wiki/checked/pages/view.json の code に書くか "none" にする）'


def test_code_written_as_another_word_than_none_is_named_as_the_fault(repo):
    hand(repo, "view", "無し")
    assert {s.name: s.why for s in stale_pages(repo, WRITTEN, APP, [])}["view"] == 'code はファイルの一覧か "none": 無し'
    with pytest.raises(WikiError, match="code はファイルの一覧か"):
        confirm(repo, "view", "読んだ", WRITTEN, APP, [])


@pytest.mark.parametrize("name", ["wafer\\x\\a.py", ".\\wafer\\x\\a.py", "./wafer/x/a.py"])
def test_confirm_takes_a_file_written_with_backslashes_or_a_leading_dot(repo, name):
    put(repo, "wafer/x/a.py", "a = 2\n")
    confirm(repo, name, "読んだ", WRITTEN, APP, [])
    assert "wafer/x/a.py" not in [s.name for s in stale_files(repo)]


def test_a_file_is_stale_when_it_differs_from_the_start_and_not_after_confirm(repo):
    assert stale_files(repo) == []
    put(repo, "wafer/y.py", "y = 2\n")
    assert [s.name for s in stale_files(repo)] == ["wafer/y.py"]
    confirm(repo, "wafer/y.py", "ページに影響なし", WRITTEN, APP, [])
    assert stale_files(repo) == []


def test_a_file_new_since_the_start_and_one_deleted_since_are_stale(repo):
    put(repo, "wafer/new.py", "n = 1\n")
    (repo / "main.py").unlink()
    found = {s.name: s.changes for s in stale_files(repo)}
    assert set(found) == {"wafer/new.py", "main.py"}
    assert found["main.py"][0][2] == "" and found["wafer/new.py"][0][1] == ""
    confirm(repo, "main.py", "消えた", WRITTEN, APP, [])
    assert [s.name for s in stale_files(repo)] == ["wafer/new.py"]


def test_confirming_a_page_does_not_confirm_its_files(repo):
    put(repo, "wafer/y.py", "y = 2\n")
    confirm(repo, "view", "直した", WRITTEN, APP, [])
    assert "view" not in stale_names(repo)
    assert [s.name for s in stale_files(repo)] == ["wafer/y.py"]


def test_records_stay_current_through_a_rebase(repo):
    git(repo, "checkout", "-qb", "work")
    put(repo, "extensions/color/__init__.py", "c = 2\n")
    confirm(repo, "extension-color", "直した", WRITTEN, APP, [])
    confirm(repo, "extensions/color/__init__.py", "直した", WRITTEN, APP, [])
    commit(repo, "work")
    git(repo, "checkout", "-q", "main_develop")
    put(repo, "README.md", "elsewhere")
    commit(repo, "elsewhere")
    git(repo, "checkout", "-q", "work")
    git(repo, "rebase", "-q", "main_develop")
    assert "extension-color" not in stale_names(repo)
    assert stale_files(repo) == []


def test_two_pages_confirmed_on_two_branches_merge_without_conflict(repo):
    for branch, page in (("a", "view"), ("b", "extension-color")):
        git(repo, "checkout", "-q", "-b", branch, "main_develop")
        confirm(repo, page, "読んだ", WRITTEN, APP, [])
        commit(repo, page)
    git(repo, "checkout", "-q", "a")
    git(repo, "merge", "-q", "--no-edit", "b")
    assert stale_names(repo) == []


@pytest.mark.parametrize(("name", "reason"), [("view", ""), ("view", "  "), ("nothing", "ok"), ("stub", "ok"), ("wafer/nothing.py", "ok"), ("view", "2\n行")])
def test_confirm_refuses_and_writes_nothing(repo, name, reason):
    before = sorted(p.relative_to(repo) for p in (repo / "_wiki" / "checked").rglob("*"))
    with pytest.raises(WikiError):
        confirm(repo, name, reason, WRITTEN, APP, [])
    assert sorted(p.relative_to(repo) for p in (repo / "_wiki" / "checked").rglob("*")) == before
    assert git(repo, "status", "--porcelain") == ""


def test_a_file_record_names_the_pages_tied_to_it(repo):
    codes = fresh.page_codes(repo, WRITTEN, APP, [])
    assert fresh.pages_of("wafer/y.py", codes) == ["view"]
    assert fresh.pages_of("extensions/color/__init__.py", codes) == ["extension-color"]
