import json
import subprocess
from pathlib import Path

import pytest
from wikitools import release
from wikitools.check import Finding
from wikitools.lists import AppLists, save
from wikitools.parts import Body, render_body
from wikitools.release import check_lists_current, check_plugin_tables, check_release
from wikitools.site import Site

PLUGINS = [
    {"kind": "viewer", "name": "zip", "extension": "zip", "enabled": True},
    {"kind": "viewer", "name": "wd14", "extension": "wd14", "enabled": False},
    {"kind": "viewer", "name": "image", "extension": "", "enabled": True},
]
ROWS = {"zip": "| zip | [zip](extension-zip.md) | オン | ZIP |", "wd14": "| wd14 | [wd14](extension-wd14.md) | オフ | タグ |", "image": "| image | 組み込み | いつもオン | 表示 |"}


def command(command_id: str) -> dict:
    return {"id": command_id, "display": command_id, "visibility": "normal", "params": [], "widgets": [], "requires": [], "file": "wafer/a.py"}


def kind_page(*rows: str, kind: str = "viewer") -> Site:
    table = "\n".join(["| 名前 | 拡張機能 | 初期設定 | 概要 |", "|---|---|---|---|", *rows])
    text = f"title: Plugin\n\n## この種類のプラグイン {{#plugins}}\n\n本文です。\n\n{table}\n"
    page = f"kind-{kind}"
    return Site({page: render_body(page, text, {}, {page, "extension-zip", "extension-wd14"})}, [])


def rules(found: list[Finding]) -> list[tuple[str, str]]:
    return [(f.rule, f.text) for f in found]


def test_lists_that_differ_from_the_running_app_fail_and_name_what_differs():
    saved = AppLists([command("a.b")], [], PLUGINS, ["zip"])
    assert check_lists_current(saved, AppLists([command("a.b")], [], PLUGINS, ["zip"])) == []
    live = AppLists([command("a.b"), command("a.new")], [], PLUGINS[:2], ["zip"])
    found = check_lists_current(saved, live)
    assert [f.text.split(":")[0] for f in found] == ["commands", "plugins"]
    assert all(f.rule == release.RULE_LISTS_OLD and f.fails for f in found)
    assert "a.new" in found[0].text and "image" in found[1].text


def test_a_table_that_lists_every_plugin_as_the_app_has_it_passes():
    assert check_plugin_tables(kind_page(*ROWS.values()), AppLists([], [], PLUGINS, [])) == []


def test_a_plugin_missing_from_the_table_of_its_type_page_fails():
    found = check_plugin_tables(kind_page(ROWS["zip"], ROWS["image"]), AppLists([], [], PLUGINS, []))
    assert rules(found) == [(release.RULE_TABLE_MISSING, "wd14")]


def test_a_plugin_listed_twice_fails_even_when_its_last_row_is_right():
    wrong = "| zip | [zip](extension-zip.md) | オフ | ZIP |"
    found = check_plugin_tables(kind_page(wrong, *ROWS.values()), AppLists([], [], PLUGINS, []))
    assert rules(found) == [(release.RULE_TABLE_TWICE, "zip")]


def test_a_table_row_of_a_plugin_the_app_does_not_have_fails():
    found = check_plugin_tables(kind_page(*ROWS.values(), "| gone | [zip](extension-zip.md) | オン | 古い |"), AppLists([], [], PLUGINS, []))
    assert rules(found) == [(release.RULE_TABLE_EXTRA, "gone")]


@pytest.mark.parametrize(("row", "shown"), [("| zip | 組み込み | オン | ZIP |", "組み込み / オン → zip / オン"), ("| zip | [zip](extension-zip.md) | オフ | ZIP |", "zip / オフ → zip / オン")])
def test_a_table_row_with_another_extension_or_default_fails(row, shown):
    found = check_plugin_tables(kind_page(row, ROWS["wd14"], ROWS["image"]), AppLists([], [], PLUGINS, []))
    assert rules(found) == [(release.RULE_TABLE_WRONG, f"zip: {shown}")]


def plugin(kind: str, name: str, extension: str = "") -> dict:
    return {"kind": kind, "name": name, "extension": extension, "enabled": True}


def test_built_in_command_plugins_are_not_asked_for_but_those_of_extensions_are():
    app = AppLists([], [], [plugin("command", "File"), plugin("command", "Selection"), plugin("command", "Selection", "mapping"), plugin("command", "Zip", "zip")], [])
    found = check_plugin_tables(kind_page("| Selection | mapping | オン | 選択 |", kind="command"), app)
    assert rules(found) == [(release.RULE_TABLE_MISSING, "Zip")]


def test_two_plugins_of_one_name_are_each_asked_for():
    app = AppLists([], [], [plugin("viewer", "image"), plugin("viewer", "image", "zip")], [])
    found = check_plugin_tables(kind_page(ROWS["image"]), app)
    assert rules(found) == [(release.RULE_TABLE_MISSING, "image (zip)")]


def test_the_filters_left_out_of_the_table_are_not_asked_for_but_a_new_built_in_filter_is():
    left_out = [plugin("filter", name) for name in ("directory", "Contained Files", "source_children")]
    app = AppLists([], [], [*left_out, plugin("filter", "Text"), plugin("filter", "New")], [])
    found = check_plugin_tables(kind_page("| Text | 組み込み | いつもオン | 文字 |", kind="filter"), app)
    assert rules(found) == [(release.RULE_TABLE_MISSING, "New")]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=.git/hooks", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    for path in ("wafer/y.py", "extensions/color/__init__.py"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(path, encoding="utf-8")
    (tmp_path / "_wiki" / "checked").mkdir(parents=True)
    (tmp_path / "_wiki" / "checked" / "start.json").write_text(json.dumps({"extensions/color/__init__.py": ""}), encoding="utf-8")
    git(tmp_path, "init", "-q", "-b", "main_develop")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    return tmp_path


WRITTEN = {"extension-color": Body("色", "", "", "<p>色です。</p>", []), "view": Body("表示", "", "", "<p>表示です。</p>", [])}


def release_of(repo: Path, site: Site, app: AppLists) -> list[Finding]:
    save(repo / "_wiki", app)
    return check_release(repo, repo / "_wiki", site, app)


def test_stale_pages_stale_files_and_untied_pages_fail(repo):
    found = release_of(repo, Site(WRITTEN, []), AppLists([], [], [], ["color"]))
    failing = {(f.page, f.rule) for f in found if f.fails}
    assert failing == {
        ("extension-color", release.RULE_STALE_PAGE),
        ("wafer/y.py", release.RULE_STALE_FILE),
        ("extensions/color/__init__.py", release.RULE_STALE_FILE),
        ("view", release.RULE_UNTIED),
    }


def test_unwritten_pages_and_empty_descriptions_are_only_counted_until_the_pages_are_done(repo, monkeypatch):
    monkeypatch.setattr(release, "STOP_UNWRITTEN", False)
    site = Site({**WRITTEN, "later": Body("あとで", "", "", "", [])}, [])
    app = AppLists(
        [{**command("file.open"), "params": [{"name": "path"}]}],
        [],
        [],
        ["color"],
        [{"menu": "", "kind": "submenu", "name": "File"}, {"menu": "File", "kind": "command", "id": "file.open", "checked": None, "radio": False}],
    )
    counted = [f for f in release_of(repo, site, app) if not f.fails]
    assert rules(counted) == [(release.RULE_UNWRITTEN_COUNT, "1"), (release.RULE_UNDESCRIBED_COUNT, "2")]


def test_they_fail_once_stop_unwritten_is_set(repo, monkeypatch):
    monkeypatch.setattr(release, "STOP_UNWRITTEN", True)
    site = Site({**WRITTEN, "later": Body("あとで", "", "", "", [])}, [])
    app = AppLists(
        [{**command("file.open"), "params": [{"name": "path"}]}],
        [],
        [],
        ["color"],
        [{"menu": "", "kind": "submenu", "name": "File"}, {"menu": "File", "kind": "command", "id": "file.open", "checked": None, "radio": False}],
    )
    found = [f for f in release_of(repo, site, app) if f.rule in (release.RULE_UNWRITTEN, release.RULE_UNDESCRIBED)]
    assert all(f.fails for f in found)
    assert [(f.rule, f.text) for f in found] == [(release.RULE_UNWRITTEN, "later"), (release.RULE_UNDESCRIBED, "commands-file file.open"), (release.RULE_UNDESCRIBED, "commands-file file.open path")]
