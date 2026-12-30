import subprocess
from pathlib import Path

import pytest
from PIL import Image
from wikitools.changed import changed_files, changed_pages
from wikitools.site import build

pytestmark = pytest.mark.timeout(120)  # each test runs git about 12 times in a temporary repo: 37-74 s on a busy F: drive

REPO = Path(__file__).resolve().parents[3]
NAV = """
[[group]]
ja = "使い方"
en = "Guide"
items = [
  { page = "intro", ja = "はじめに", en = "Getting started" },
  { page = "view", ja = "表示", en = "Browse" },
  { page = "other", ja = "ほか", en = "Other" },
]
"""


def page(title: str, text: str) -> str:
    return f"title: {title}\nlead: 説明です。\n\n## 見出し {{#top-{title}}}\n\n{text}\n"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def picture(path: Path, color: str) -> None:
    Image.new("RGB", (324, 174), color).save(path)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo" / "_wiki"
    (root / "pages" / "ja").mkdir(parents=True)
    (root / "theme").mkdir()
    (root / "media").mkdir()
    (root / "nav.toml").write_text(NAV, encoding="utf-8")
    (root / "pages" / "ja" / "intro.md").write_text(page("はじめに", "本文です。[表示](view.md)"), encoding="utf-8")
    (root / "pages" / "ja" / "view.md").write_text(page("表示", "本文です。\n\n![図](shot)"), encoding="utf-8")
    (root / "pages" / "ja" / "other.md").write_text(page("ほか", "本文です。"), encoding="utf-8")
    (root / "theme" / "template.html").write_text((REPO / "_wiki" / "theme" / "template.html").read_text("utf-8"), encoding="utf-8")
    (root / "theme" / "wiki.css").write_text("body{}", encoding="utf-8")
    picture(root / "media" / "shot.webp", "black")
    repo = root.parent
    for kind in ("key", "mouse"):
        (repo / "_resources" / f"{kind}_bindings").mkdir(parents=True)
        (repo / "_resources" / f"{kind}_bindings" / "standard.json").write_text('{"items": []}', encoding="utf-8")
    git(repo, "init", "-q", "-b", "main_develop")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    return repo


def changed(repo: Path) -> set[str] | None:
    out = repo.parent / "out"
    build(repo / "_wiki", out)
    return changed_pages(repo, out, repo.parent / "work")


def commit(repo: Path, message: str) -> None:
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", message)


def test_nothing_changed_opens_no_page(repo):
    assert changed(repo) == set()


def test_a_changed_page_and_the_pages_linking_to_it(repo):
    (repo / "_wiki" / "pages" / "ja" / "view.md").write_text(page("表示", "直した本文です。\n\n![図](shot)"), encoding="utf-8")
    assert changed(repo) == {"view", "intro"}


def test_a_committed_change_on_the_branch_counts_but_one_on_main_develop_does_not(repo):
    git(repo, "checkout", "-qb", "work")
    (repo / "_wiki" / "pages" / "ja" / "other.md").write_text(page("ほか", "直した本文です。"), encoding="utf-8")
    commit(repo, "other")
    git(repo, "checkout", "-q", "main_develop")
    (repo / "_wiki" / "pages" / "ja" / "view.md").write_text(page("表示", "先に入った本文です。\n\n![図](shot)"), encoding="utf-8")
    commit(repo, "view")
    git(repo, "checkout", "-q", "work")
    assert changed(repo) == {"other"}


def test_a_picture_redrawn_at_the_same_size_opens_the_pages_showing_it(repo):
    picture(repo / "_wiki" / "media" / "shot.webp", "white")
    assert changed(repo) == {"view", "intro"}


def test_a_new_variant_of_a_picture_not_yet_in_git_opens_the_pages_showing_it(repo):
    picture(repo / "_wiki" / "media" / "shot-light.webp", "white")
    assert changed(repo) == {"view", "intro"}


def test_a_new_page_is_opened(repo):
    (repo / "_wiki" / "nav.toml").write_text(NAV.replace('Other" },', 'Other" },\n  { page = "new", ja = "新しい", en = "New" },'), encoding="utf-8")
    (repo / "_wiki" / "pages" / "ja" / "new.md").write_text(page("新しい", "本文です。"), encoding="utf-8")
    assert "new" in changed(repo)


@pytest.mark.parametrize("path", ["_wiki/theme/wiki.css", "_wiki/tools/wikitools/check.py", "scripts/wiki.py", "wafer/plugin/kinds.py"])
def test_the_theme_or_the_tools_open_every_page(repo, path):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text("changed", encoding="utf-8")
    assert changed(repo) is None


def test_the_shooting_scripts_open_only_the_changed_pages(repo):
    script = repo / "_wiki" / "tools" / "wikitools" / "shoot" / "pages" / "view.py"
    script.parent.mkdir(parents=True)
    script.write_text("changed", encoding="utf-8")
    assert changed(repo) == set()
    (repo / "_wiki" / "pages" / "ja" / "other.md").write_text(page("ほか", "書き直しました。"), encoding="utf-8")
    assert changed(repo) == {"other"}


def test_a_change_of_records_alone_opens_no_page(repo):
    record = repo / "_wiki" / "checked" / "pages" / "view.json"
    record.parent.mkdir(parents=True)
    record.write_text('{"reason": "読んだ", "files": {}}', encoding="utf-8")
    assert changed_files(repo)[1] == []
