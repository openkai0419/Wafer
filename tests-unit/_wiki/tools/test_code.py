import subprocess
from pathlib import Path

import pytest
from wikitools import code, lists
from wikitools.code import auto_code, tied, watched_files
from wikitools.lists import AppLists
from wikitools.parts import WikiError

REPO = Path(__file__).resolve().parents[3]
FILES = {
    "wafer/a.py": "a = 1\nb = 2\n",
    "wafer/tests/test_a.py": "",
    "wafer/README.md": "",
    "wafer/readme_summary.py": "",
    "wafer/b/test_b.py": "",
    "_resources/translations.json": "{}",
    "_resources/key.json": "{}",
    "main.py": "",
    "run.bat": "",
    "tools/run.bat": "",
    "docs/a.md": "",
    "extensions/color/__init__.py": "",
    "extensions/color/tests/test_color.py": "",
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=.git/hooks", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(text.encode())
    git(tmp_path, "init", "-q", "-b", "main_develop")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def committed(repo: Path, path: str) -> str:
    return git(repo, "rev-parse", f"HEAD:{path}").strip()


def test_watched_files_leave_out_tests_readmes_and_translations(repo):
    assert set(watched_files(repo)) == {"wafer/a.py", "wafer/readme_summary.py", "_resources/key.json", "main.py", "run.bat", "extensions/color/__init__.py"}


def test_a_git_failure_names_only_what_git_said(tmp_path):
    (tmp_path / ".git").write_text("gitdir: missing", encoding="utf-8")
    with pytest.raises(WikiError) as caught:
        watched_files(tmp_path)
    assert "--all" not in str(caught.value)


def test_watched_files_include_a_new_file_git_does_not_track_yet(repo):
    (repo / "wafer" / "new.py").write_text("new", encoding="utf-8")
    assert "wafer/new.py" in watched_files(repo)


def test_watched_files_leave_out_a_file_deleted_but_not_committed(repo):
    (repo / "wafer" / "a.py").unlink()
    assert "wafer/a.py" not in watched_files(repo)


def test_a_touched_file_or_one_with_other_line_endings_keeps_its_blob(repo):
    git(repo, "config", "core.autocrlf", "true")
    (repo / "wafer" / "a.py").write_bytes(FILES["wafer/a.py"].replace("\n", "\r\n").encode())
    (repo / "main.py").write_bytes(b"")
    assert watched_files(repo)["wafer/a.py"] == committed(repo, "wafer/a.py")
    assert watched_files(repo)["main.py"] == committed(repo, "main.py")


def test_a_changed_file_not_yet_committed_has_its_new_blob_in_git(repo):
    (repo / "wafer" / "a.py").write_text("a = 3\n", encoding="utf-8")
    blob = watched_files(repo)["wafer/a.py"]
    assert blob != committed(repo, "wafer/a.py")
    assert git(repo, "cat-file", "-p", blob) == "a = 3\n"


def test_files_at_a_commit_are_its_watched_files():
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, check=True, capture_output=True, text=True).stdout.strip()
    files = code.files_at(REPO, head)
    assert "main.py" in files and not any("/tests/" in path or path.endswith("translations.json") for path in files)


def command(command_id: str, file: str) -> dict:
    return {"id": command_id, "display": command_id, "visibility": "normal", "params": [], "widgets": [], "requires": [], "file": file}


def row(menu: str, command_id: str) -> dict:
    return {"menu": menu, "kind": "command", "id": command_id, "checked": None, "radio": False}


def test_a_command_page_is_tied_to_the_files_of_its_commands():
    commands = [command("file.open", "wafer/builtins/commands/file.py"), command("file.copy", "wafer/builtins/commands/file.py"), command("file.zip", "extensions/zip/commands.py")]
    app = AppLists(commands, [], [], [], [{"menu": "", "kind": "submenu", "name": "File"}, *(row("File", c["id"]) for c in commands)])
    assert auto_code(app, [])["commands-file"] == ("wafer/builtins/commands/file.py", "extensions/zip/commands.py")


def test_an_extension_page_is_tied_to_its_folder():
    assert auto_code(AppLists([], [], [], ["color"]), [])["extension-color"] == ("extensions/color/",)


def test_a_panel_in_its_own_folder_is_tied_to_the_folder_and_the_log_panel_to_its_file():
    found = [
        {"id": "Batch Renamer", "file": "wafer/builtins/batch_renamer/plugin.py"},
        {"id": "Log", "file": "wafer/builtins/log_panel.py"},
        {"id": "Mapping", "file": "extensions/mapping/panel/plugin.py"},
    ]
    panels = [{"page": "batch-renamer", "app": "Batch Renamer"}, {"page": "log", "app": "Log"}, {"page": "mapping", "app": "Mapping"}]
    code_of = auto_code(AppLists([], found, [], []), panels)
    assert (code_of["panel-batch-renamer"], code_of["panel-log"], code_of["panel-mapping"]) == (("wafer/builtins/batch_renamer/",), ("wafer/builtins/log_panel.py",), ("extensions/mapping/",))


def test_the_windows_own_panels_have_no_automatic_code():
    app = AppLists([], [{"id": "GridViewer", "file": ""}], [], [])
    assert auto_code(app, [{"page": "grid", "app": "GridViewer"}])["panel-grid"] == ()


def test_every_plugin_kind_has_code_that_exists():
    files = watched_files(REPO)
    code_of = auto_code(AppLists([], [], [], []), [])
    for kind in lists.KINDS:
        assert tied(code_of[lists.KIND_PAGE.format(kind)], files), kind
    assert tied(code_of[lists.KINDS_PAGE[0]], files)


def test_tied_names_the_entry_that_matches_no_file():
    files = {"wafer/a.py": "1", "wafer/b/c.py": "2"}
    assert tied(["wafer/b/", "wafer/a.py"], files) == files
    with pytest.raises(WikiError, match="wafer/gone/"):
        tied(["wafer/a.py", "wafer/gone/"], files)
