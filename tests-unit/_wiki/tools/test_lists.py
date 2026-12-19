import json
import re
from pathlib import Path

import pytest
from wikitools import lists
from wikitools.lists import AppLists, Binding, command_groups, command_page, default_inputs, load, load_panels, missing, save
from wikitools.parts import WikiError
from wikitools.site import build, load_nav

REPO = Path(__file__).resolve().parents[3]
GROUP, GROUP_JA, GROUP_EN = lists.COMMAND_GROUPS[0]
EXTENSION = lists.EXTENSIONS[0]
KIND = lists.KINDS[0]
NAV = """
[[group]]
ja = "使い方"
en = "Guide"
items = [{ page = "intro", ja = "はじめに", en = "Getting started" }]

[[group]]
ja = "一覧"
en = "Reference"
items = [
  { ja = "プラグインの種類", en = "Plugin types", from = "lists:kinds" },
  { ja = "拡張機能", en = "Extensions", from = "lists:extensions" },
  { ja = "パネル", en = "Panels", from = "lists:panels" },
  { ja = "コマンド", en = "Commands", from = "lists:commands" },
]
"""
PANELS = """
[[folder]]
ja = "表示"
en = "Browse"
panels = [{ page = "pad", name = "PadView", app = "Pad View", alias = "パッド" }]
"""


def command(command_id: str, display: str = "Do", visibility: str = "normal") -> dict:
    return {"id": command_id, "display": display, "visibility": visibility}


def app_lists(**changes) -> AppLists:
    fields = {
        "commands": [command(f"{GROUP}.open", "Open"), command(f"{GROUP}.hidden", "Hidden", "hidden"), command(f"{GROUP}.secret", "Secret", "private")],
        "panels": [{"id": "Pad View", "title": "Pad View"}],
        "plugins": [{"kind": KIND, "name": "plain", "extension": "", "enabled": True}],
        "extensions": [EXTENSION],
    }
    return AppLists(**{**fields, **changes})


def write_bindings(repo: Path, keys: list[dict], mouse: list[dict]) -> None:
    for kind, items in (("key", keys), ("mouse", mouse)):
        folder = repo / "_resources" / f"{kind}_bindings"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "standard.json").write_text(json.dumps({"items": items}), encoding="utf-8")


@pytest.fixture
def wiki(tmp_path):
    root = tmp_path / "_wiki"
    (root / "theme").mkdir(parents=True)
    (root / "nav.toml").write_text(NAV, encoding="utf-8")
    (root / "theme" / "template.html").write_text((REPO / "_wiki" / "theme" / "template.html").read_text("utf-8"), encoding="utf-8")
    (root / "lists").mkdir()
    (root / "lists" / "panels.toml").write_text(PANELS, encoding="utf-8")
    save(root, app_lists())
    write_bindings(tmp_path, [{"key": {"modifier": "Control", "key": "O"}, "scopes": {"*": {"id": f"{GROUP}.open", "args": {}}}}], [])
    return root


def test_mouse_binding_reads_like_the_wiki(tmp_path):
    wheel = {"button": "LEFT", "click": "WHEEL_UP", "modifiers": ["Control"]}
    held = {"button": "MIDDLE", "click": "SINGLE", "held": ["RIGHT"], "modifiers": []}
    write_bindings(tmp_path, [], [{"key": wheel, "scopes": {"*": {"id": "a.zoom", "args": {}}}}, {"key": held, "scopes": {"GridView": {"id": "a.cycle", "args": {}}, "ImageView": {"id": "a.cycle", "args": {}}}}])
    inputs = default_inputs(tmp_path)
    assert inputs["a.zoom"] == [Binding("Ctrl + ホイール上", "Ctrl + Wheel up")]
    assert [(b.ja, b.en) for b in inputs["a.cycle"]] == [("右ボタン + ホイールクリック", "Right button + Middle click")]


def test_key_binding_reads_like_the_wiki(tmp_path):
    keys = [{"modifier": "Control", "key": "A"}, {"key": "Del"}, {"key": "Down"}, {"modifier": "SHIFT", "key": "Up"}]
    write_bindings(tmp_path, [{"key": key, "scopes": {"*": {"id": "a.all", "args": {}}}} for key in keys], [])
    labels = [(b.ja, b.en) for b in default_inputs(tmp_path)["a.all"]]
    assert labels == [("Ctrl + A キー", "Ctrl + A"), ("Del キー", "Del"), ("↓ キー", "Down"), ("Shift + ↑ キー", "Shift + Up")]


def test_a_binding_names_the_panels_it_works_in_and_the_panels_that_override_it(tmp_path):
    click = {"button": "LEFT", "click": "SINGLE", "held": [], "modifiers": ["SHIFT"]}
    scopes = {"GridView": {"id": "a.range", "args": {}}, "*": {"id": "a.open", "args": {}}}
    wheel = {"button": "NONE", "click": "WHEEL_UP", "held": [], "modifiers": []}
    viewers = {"ImageView": {"id": "a.next", "args": {}}, "VideoView": {"id": "a.next", "args": {}}, "MappingView": {"id": "a.zoom", "args": {}}}
    write_bindings(tmp_path, [], [{"key": click, "scopes": scopes}, {"key": wheel, "scopes": viewers}])
    inputs = default_inputs(tmp_path)
    assert inputs["a.open"] == [Binding("Shift + クリック", "Shift + Left click", outside=("GridViewer",))]
    assert inputs["a.range"] == [Binding("Shift + クリック", "Shift + Left click", only=("GridViewer",))]
    assert inputs["a.next"] == [Binding("ホイール上", "Wheel up", only=("FileViewer",))]


def test_a_binding_scope_without_a_panel_stops_the_lists(tmp_path):
    write_bindings(tmp_path, [{"key": {"key": "F"}, "scopes": {"NewView": {"id": "a.f", "args": {}}}}], [])
    with pytest.raises(WikiError, match="NewView"):
        default_inputs(tmp_path)


def test_the_panels_of_a_binding_follow_it_unless_the_page_is_that_panels():
    inputs = {f"{GROUP}.open": [Binding("Shift + クリック", "Shift + click", outside=("Mapping",)), Binding("F キー", "F", only=("FileViewer",))]}
    row = command_page(app_lists(), f"commands-{GROUP}", inputs).split(f'<tr id="{GROUP}.open">')[1]
    assert '<span lang="ja">Shift + クリック</span><span lang="en">Shift + click</span><small><span lang="ja">（Mappingパネル以外）</span>' in row
    assert '<span lang="ja">F キー</span><span lang="en">F</span><small><span lang="ja">（FileViewerパネル）</span>' in row
    own = {f"{GROUP}.open": [Binding("クリック", "click", only=(GROUP_JA.removesuffix("パネル"),))]}
    assert '<kbd><span lang="ja">クリック</span><span lang="en">click</span></kbd>' in command_page(app_lists(), f"commands-{GROUP}", own)


def test_the_lead_lists_the_ways_to_run_with_a_dot():
    assert "メニュー・キーボード・マウスで実行できる操作" in command_page(app_lists(), f"commands-{GROUP}", {})


def test_private_commands_are_left_out():
    groups = command_groups(app_lists())
    ids = [command_id for *_, own in groups.values() for command_id in own]
    assert f"{GROUP}.open" in ids and f"{GROUP}.secret" not in ids


def test_hidden_command_is_marked_binding_only():
    page = command_page(app_lists(), f"commands-{GROUP}", {f"{GROUP}.open": [Binding("Ctrl + O キー", "Ctrl + O")]})
    rows = page.split("<tr ")
    hidden = next(row for row in rows if row.startswith(f'id="{GROUP}.hidden"'))
    shown = next(row for row in rows if row.startswith(f'id="{GROUP}.open"'))
    assert "（割り当て専用）" in hidden and "（割り当て専用）" not in shown
    assert '<kbd><span lang="ja">Ctrl + O キー</span><span lang="en">Ctrl + O</span></kbd>' in shown
    assert GROUP_JA in page and "（2 件）" in page


def test_every_command_lands_in_one_group():
    known = [prefix for prefix, *_ in lists.COMMAND_GROUPS]
    commands = [command(f"{prefix}.a{i}") for i, prefix in enumerate(known)] + [command("allmenu"), command("showfilemenu")]
    groups = command_groups(app_lists(commands=commands))
    placed = [command_id for *_, own in groups.values() for command_id in own]
    assert sorted(placed) == sorted(c["id"] for c in commands)


def test_missing_names_new_panel_command_and_extension(wiki):
    lists_now = app_lists(
        commands=[command(f"{GROUP}.open"), command("brandnew.go")],
        panels=[{"id": "Pad View", "title": "Pad View"}, {"id": "Brand New", "title": "Brand New"}],
        plugins=[{"kind": KIND, "name": "plain", "extension": "", "enabled": True}, {"kind": "newkind", "name": "odd", "extension": "newext", "enabled": False}],
        extensions=[EXTENSION, "newext"],
    )
    save(wiki, lists_now)
    found = missing(load(wiki), load_nav(wiki), load_panels(wiki))
    assert found == ["panel Brand New", "command brandnew.go", "extension newext", "kind newkind"]


def test_nothing_is_missing_when_every_list_is_in_the_contents(wiki):
    assert missing(load(wiki), load_nav(wiki), load_panels(wiki)) == []


def test_a_list_left_out_of_the_contents_is_missing(wiki):
    (wiki / "nav.toml").write_text(NAV.replace('  { ja = "コマンド", en = "Commands", from = "lists:commands" },\n', ""), encoding="utf-8")
    assert missing(load(wiki), load_nav(wiki), load_panels(wiki)) == [f"command {GROUP}.open", f"command {GROUP}.hidden"]


def test_lists_round_trip(tmp_path):
    original = app_lists()
    save(tmp_path, original)
    assert load(tmp_path) == original


def test_no_lists_file_means_empty_lists(tmp_path):
    assert load(tmp_path) == AppLists([], [], [], [])


def test_dump_reads_the_app_and_the_extension_folders(tmp_path):
    class FakeApp:
        def op(self, name, **args):
            return {
                "list_commands": [{**command("a.b"), "params": []}, command(lists.PRIVATE_ONLY_IN_DEBUG[0], "Check", "private")],
                "list_panels": [{"id": "Pad", "title": "Pad"}],
                "list_plugins": [{"kind": "panel", "name": "pad", "extension": "padext", "enabled": False}],
                "list_menus": [{"menu": "Pad", "kind": "command", "id": "a.b", "checked": None, "radio": False}],
            }[name]

    for name, package in (("padext", True), ("loose", False)):
        (tmp_path / "extensions" / name).mkdir(parents=True)
        if package:
            (tmp_path / "extensions" / name / "__init__.py").write_text("", encoding="utf-8")
    dumped = lists.dump(FakeApp(), tmp_path)
    released = command(lists.PRIVATE_ONLY_IN_DEBUG[0], "Check", "normal")
    menus = [{"menu": "Pad", "kind": "command", "id": "a.b", "checked": None, "radio": False}]
    assert dumped == AppLists([command("a.b"), released], [{"id": "Pad", "title": "Pad"}], [{"kind": "panel", "name": "pad", "extension": "padext", "enabled": False}], ["padext"], menus)


def test_build_fills_the_list_folders_and_makes_command_pages(wiki, tmp_path):
    out = tmp_path / "site"
    site = build(wiki, out, version="1.0")
    for page in (f"kind-{KIND}", f"extension-{EXTENSION}", "panel-pad", f"commands-{GROUP}"):
        assert (out / f"{page}.html").is_file(), page
    html = (out / f"commands-{GROUP}.html").read_text("utf-8")
    assert '<table class="cmds">' in html and f'<tr id="{GROUP}.open">' in html
    assert "このページは準備中です。" in (out / "panel-pad.html").read_text("utf-8")
    nav = (out / "intro.html").read_text("utf-8")
    assert '<a href="panel-pad.html"><span lang="ja">PadViewパネル</span><span lang="en">PadView panel</span></a>' in nav
    row = next(r for r in site.index if r["u"] == f"commands-{GROUP}.html#{GROUP}.open")
    assert row["p"] == [f"コマンド / {GROUP_JA}", f"Commands / {GROUP_EN}"]


def test_panel_alias_is_searchable_on_a_written_panel_page(wiki, tmp_path):
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / "panel-pad.md").write_text("title: PadViewパネル\n\n## 開く {#open}\n\n開きます。\n", encoding="utf-8")
    site = build(wiki, tmp_path / "site", version="1.0")
    row = next(r for r in site.index if r["u"] == "panel-pad.html")
    assert "Pad View" in row["a"] and "パッド" in row["a"]


def test_a_written_command_page_stops_the_build(wiki, tmp_path):
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / f"commands-{GROUP}.md").write_text("title: x\n", encoding="utf-8")
    with pytest.raises(WikiError, match=f"commands-{GROUP}"):
        build(wiki, tmp_path / "site", version="1.0")


PANEL_GROUP, PANEL_GROUP_JA, PANEL_GROUP_EN = next(g for g in lists.COMMAND_GROUPS if g[1].endswith("パネル"))
PANEL_NAME = PANEL_GROUP_JA.removesuffix("パネル")
LEAD_THEN_CARD = re.compile(r'<p class="lead"[^>]*>.*?</p>\s*<div class="cards"[^>]*><ul><li><a href="([\w-]+)\.html">')


def with_command_panel(wiki: Path) -> None:
    folder = f'\n[[folder]]\nja = "操作"\nen = "Act"\npanels = [{{ page = "own", name = "{PANEL_NAME}", app = "Own" }}]\n'
    (wiki / "lists" / "panels.toml").write_text(PANELS + folder, encoding="utf-8")
    lists_ = app_lists(commands=[command(f"{PANEL_GROUP}.open", "Open")], panels=[{"id": "Pad View", "title": "Pad View"}, {"id": "Own", "title": "Own"}])
    save(wiki, lists_)


def card_target(html: str) -> str | None:
    match = LEAD_THEN_CARD.search(html)
    return match and match.group(1)


def test_a_panel_page_and_its_command_page_link_to_each_other_right_after_the_lead(wiki, tmp_path):
    with_command_panel(wiki)
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / "panel-own.md").write_text(f"title: {PANEL_GROUP_JA}\nlead: 並べます。\n\n## 開く {{#open}}\n\n開きます。\n", encoding="utf-8")
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    assert card_target((out / "panel-own.html").read_text("utf-8")) == f"commands-{PANEL_GROUP}"
    assert card_target((out / f"commands-{PANEL_GROUP}.html").read_text("utf-8")) == "panel-own"


def test_a_command_page_links_to_its_panel_page_while_that_is_not_written(wiki, tmp_path):
    with_command_panel(wiki)
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    assert card_target((out / f"commands-{PANEL_GROUP}.html").read_text("utf-8")) == "panel-own"
    assert (out / "panel-own.html").is_file()


def test_a_panel_without_commands_gets_no_card(wiki, tmp_path):
    with_command_panel(wiki)
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    assert 'class="cards"' not in (out / "panel-pad.html").read_text("utf-8")


def write_notes(wiki: Path, text: str, group: str = GROUP) -> None:
    folder = wiki / "lists" / "commands"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{group}.toml").write_text(text, encoding="utf-8")


def test_a_described_command_gets_a_column_of_descriptions(wiki, tmp_path):
    write_notes(wiki, f'"{GROUP}.open" = {{ ja = "開きます" }}\n')
    build(wiki, tmp_path / "site", version="1.0")
    html = (tmp_path / "site" / f"commands-{GROUP}.html").read_text("utf-8")
    assert "説明" in html
    shown = html.split(f'<tr id="{GROUP}.open">')[1].split("</tr>")[0]
    blank = html.split(f'<tr id="{GROUP}.hidden">')[1].split("</tr>")[0]
    assert shown.count("<td>") == 2 and "<td>開きます</td>" in shown
    assert blank.count("<td>") == 2


def test_a_page_without_descriptions_has_no_column():
    page = command_page(app_lists(), f"commands-{GROUP}", {})
    assert "説明" not in page and page.count("<td>") == 2


def test_notes_of_a_group_without_a_page_stop_the_build(wiki, tmp_path):
    write_notes(wiki, '"zz.open" = { ja = "開きます" }\n', group="zz")
    with pytest.raises(WikiError, match="zz.toml"):
        build(wiki, tmp_path / "site", version="1.0")


def test_a_note_without_ja_stops_the_build(wiki, tmp_path):
    write_notes(wiki, f'"{GROUP}.open" = {{ en = "Opens" }}\n')
    with pytest.raises(WikiError, match=f"{GROUP}.open has no ja"):
        build(wiki, tmp_path / "site", version="1.0")
