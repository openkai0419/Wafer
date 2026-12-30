import json
import re
from pathlib import Path

import pytest
from wikitools import lists
from wikitools.lists import AppLists, Binding, binding_html, command_pages, default_inputs, load, load_panels, missing, save
from wikitools.parts import WikiError
from wikitools.site import build, load_nav

REPO = Path(__file__).resolve().parents[3]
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
PANELS = 'panels = [{ page = "pad", app = "Pad View", alias = "パッド" }]\n'
MENUS = [
    {"menu": "", "kind": "submenu", "name": "File"},
    {"menu": "File", "kind": "command", "id": "file.open", "checked": None, "radio": False},
    {"menu": "", "kind": "submenu", "name": "Panel"},
    {"menu": "Panel", "kind": "label", "text": "Core"},
    {"menu": "Panel", "kind": "command", "id": "panel.pad", "checked": True, "radio": False},
]


def command(command_id: str, display: str = "Do", visibility: str = "normal") -> dict:
    return {"id": command_id, "display": display, "visibility": visibility, "params": [], "widgets": [], "requires": [], "file": f"wafer/{command_id}.py"}


def app_lists(**changes) -> AppLists:
    fields = {
        "commands": [command("file.open", "Open"), command("file.hidden", "Hidden", "hidden"), command("file.secret", "Secret", "private"), command("panel.pad", "Pad View")],
        "panels": [{"id": "Pad View", "title": "Pad View"}],
        "plugins": [{"kind": KIND, "name": "plain", "extension": "", "enabled": True}],
        "extensions": [EXTENSION],
        "menus": MENUS,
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
    write_bindings(tmp_path, [{"key": {"modifier": "Control", "key": "O"}, "scopes": {"*": {"id": "file.open", "args": {}}}}], [])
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
    outside = binding_html(Binding("Shift + クリック", "Shift + click", outside=("Mapping",)))
    assert '<span lang="ja">Shift + クリック</span><span lang="en">Shift + click</span><small><span lang="ja">（Mapping Panel 以外）</span>' in outside
    only = Binding("F キー", "F", only=("Folder Tree",))
    assert '<small><span lang="ja">（Folder Tree Panel）</span>' in binding_html(only)
    assert binding_html(only, "Folder Tree") == '<kbd><span lang="ja">F キー</span><span lang="en">F</span></kbd>'


def row(kind: str, menu: str, **fields) -> dict:
    return {"menu": menu, "kind": kind, **fields}


PAGED_MENUS = [
    row("submenu", "", name="File"),
    row("command", "File", id="file.open"),
    row("command", "File", id="file.secret"),
    row("submenu", "", name="Widgets"),
    row("label", "Widgets", text="Manager"),
    row("command", "Widgets", id="setting.manager"),
    row("submenu", "Widgets", name="Folder Tree"),
    row("command", "Widgets/Folder Tree", id="ft.add"),
    row("submenu", "Widgets/Folder Tree", name="Sort"),
    row("command", "Widgets/Folder Tree/Sort", id="ft.sort"),
    row("command", "Widgets/Folder Tree", id="file.open"),
    row("submenu", "Widgets", name="Empty"),
    row("submenu", "", name="Query"),
    row("submenu", "Query", name="Sort By"),
    row("command", "Query/Sort By", id="qry.by_name"),
]
PAGED_COMMANDS = [command(i) for i in ("file.open", "setting.manager", "ft.add", "ft.sort", "qry.by_name", "ws.new")] + [command("file.secret", "Secret", "private")]


def test_each_top_menu_is_a_page_and_each_submenu_of_widgets_too_then_the_commands_no_menu_shows():
    pages = command_pages(app_lists(commands=PAGED_COMMANDS, menus=PAGED_MENUS))
    assert {page: (entry.menu, entry.ja, entry.ids) for page, entry in pages.items()} == {
        "commands-file": ("File", "File", ("file.open",)),
        "commands-widgets": ("Widgets", "Widgets", ("setting.manager",)),
        "commands-widgets-folder-tree": ("Widgets/Folder Tree", "Folder Tree", ("ft.add", "ft.sort", "file.open")),
        "commands-query": ("Query", "Query", ("qry.by_name",)),
        "commands-no-menu": ("", "メニューにないコマンド", ("ws.new",)),
    }


def test_the_commands_only_the_webui_or_tray_menu_has_are_on_the_page_of_their_menu_there(wiki):
    webui_menus = [
        {"menu": "", "kind": "submenu", "name": "File"},
        {"menu": "File", "kind": "command", "id": "file.open", "checked": None, "radio": False},
        {"menu": "File", "kind": "command", "id": "webui.settings", "checked": None, "radio": False},
        {"menu": "", "kind": "submenu", "name": "Server"},
        {"menu": "Server", "kind": "command", "id": "webui.restart", "checked": None, "radio": False},
    ]
    tray_menus = [
        {"menu": "", "kind": "submenu", "name": "File"},
        {"menu": "File", "kind": "command", "id": "file.open", "checked": None, "radio": False},
        {"menu": "File", "kind": "command", "id": "tray.quit", "checked": None, "radio": False},
        {"menu": "", "kind": "submenu", "name": "Server"},
        {"menu": "Server", "kind": "command", "id": "webui.restart", "checked": None, "radio": False},
    ]
    commands = [*app_lists().commands, command("webui.settings", "Settings..."), command("webui.restart", "Restart WebUI"), command("tray.quit", "Quit Tray")]
    lists_ = app_lists(commands=commands, webui_menus=webui_menus, tray_menus=tray_menus)
    pages = command_pages(lists_)
    assert {page: (entry.ids, entry.others) for page, entry in pages.items()} == {
        "commands-file": (("file.open", "webui.settings", "tray.quit"), {"webui": ("webui.settings",), "tray": ("tray.quit",)}),
        "commands-panel": (("panel.pad",), {}),
        "commands-server": (("webui.restart",), {"webui": ("webui.restart",), "tray": ("webui.restart",)}),
        "commands-no-menu": (("file.hidden",), {}),
    }
    save(wiki, lists_)
    assert not [name for name in missing(lists_, load_nav(wiki), load_panels(wiki)) if name.startswith(("command webui.", "command tray."))]


def test_the_contents_hold_the_widgets_pages_in_a_folder_of_their_own():
    items = lists.nav_items(app_lists(commands=PAGED_COMMANDS, menus=PAGED_MENUS), [], "commands")
    assert items == [
        ("commands-file", "File", "File"),
        ("Widgets", "Widgets", [("commands-widgets", "Widgets", "Widgets"), ("commands-widgets-folder-tree", "Folder Tree", "Folder Tree")]),
        ("commands-query", "Query", "Query"),
        ("commands-no-menu", "メニューにないコマンド", "Not in the menu"),
    ]


def test_panels_are_named_as_the_app_and_in_the_folders_of_the_panel_menu(tmp_path):
    menus = [*MENUS, row("label", "Panel", text="Plugin"), row("command", "Panel", id="panel.map")]
    panels = [{"page": "map", "app": "Map View"}, {"page": "pad", "app": "Pad View"}]
    app = app_lists(commands=[command("panel.pad", "Pad View"), command("panel.map", "Map View")], panels=[{"id": "Pad View"}, {"id": "Map View"}], menus=menus)
    assert lists.nav_items(app, panels, "panels") == [
        (*lists.PANEL_FOLDERS["Core"], [("panel-pad", "Pad View Panel", "Pad View Panel")]),
        (*lists.PANEL_FOLDERS["Plugin"], [("panel-map", "Map View Panel", "Map View Panel")]),
    ]


def test_a_panel_menu_label_without_a_folder_name_stops_the_build():
    menus = [*MENUS, row("label", "Panel", text="Brand New"), row("command", "Panel", id="panel.map")]
    app = app_lists(commands=[command("panel.pad", "Pad View"), command("panel.map", "Map View")], panels=[{"id": "Map View"}], menus=menus)
    with pytest.raises(WikiError, match="Brand New"):
        lists.nav_items(app, [{"page": "map", "app": "Map View"}], "panels")


def test_panels_out_of_the_panel_menus_order_are_reported_in_its_order():
    menus = [*MENUS, row("command", "Panel", id="panel.map"), row("label", "Panel", text="Plugin"), row("command", "Panel", id="panel.ext")]
    app = app_lists(commands=[command("panel.pad", "Pad View"), command("panel.map", "Map View"), command("panel.ext", "Ext View")], menus=menus)
    listed = [{"page": "ext", "app": "Ext View"}, {"page": "pad", "app": "Pad View"}, {"page": "lone", "app": "Lone"}, {"page": "map", "app": "Map View"}]
    assert lists.panel_order(app, listed) == ["Pad View", "Map View", "Ext View"]
    assert lists.panel_order(app, [listed[1], listed[3], listed[2], listed[0]]) is None


def test_private_commands_are_left_out():
    ids = [command_id for entry in command_pages(app_lists()).values() for command_id in entry.ids]
    assert "file.open" in ids and "file.secret" not in ids


def test_missing_names_new_panel_and_extension_while_a_new_command_lands_on_the_no_menu_page(wiki):
    lists_now = app_lists(
        commands=[command("file.open"), command("brandnew.go"), command("panel.pad", "Pad View")],
        panels=[{"id": "Pad View", "title": "Pad View"}, {"id": "Brand New", "title": "Brand New"}],
        plugins=[{"kind": KIND, "name": "plain", "extension": "", "enabled": True}, {"kind": "newkind", "name": "odd", "extension": "newext", "enabled": False}],
        extensions=[EXTENSION, "newext"],
    )
    save(wiki, lists_now)
    found = missing(load(wiki), load_nav(wiki), load_panels(wiki))
    assert found == ["panel Brand New", "extension newext", "kind newkind"]


def test_nothing_is_missing_when_every_list_is_in_the_contents(wiki):
    assert missing(load(wiki), load_nav(wiki), load_panels(wiki)) == []


def test_a_list_left_out_of_the_contents_is_missing(wiki):
    (wiki / "nav.toml").write_text(NAV.replace('  { ja = "コマンド", en = "Commands", from = "lists:commands" },\n', ""), encoding="utf-8")
    assert missing(load(wiki), load_nav(wiki), load_panels(wiki)) == ["command file.open", "command file.hidden", "command panel.pad"]


def test_lists_round_trip(tmp_path):
    original = app_lists()
    save(tmp_path, original)
    assert load(tmp_path) == original


def test_no_lists_file_means_empty_lists(tmp_path):
    assert load(tmp_path) == AppLists([], [], [], [])


def test_dump_reads_the_app_with_the_menus_a_released_app_shows_and_the_extension_folders(tmp_path):
    options = [{"name": "size", "required": False, "description": "Badge size", "shown": "Badge size", "default": 8}]

    webui_menus = [{"menu": "Process", "kind": "command", "id": command_id, "checked": None, "radio": False} for command_id in ("a.b", "webui.restart")]
    tray_menus = [{"menu": "Process", "kind": "command", "id": command_id, "checked": None, "radio": False} for command_id in ("a.b", "webui.restart", "tray.quit")]

    class FakeApp:
        def target(self, role):
            return f"{role}:9"

        def op(self, name, process=None, **args):
            if process == "webui:9":
                commands = [{**command(command_id), "params": []} for command_id in ("a.b", "webui.restart", "webui.unlisted")]
                return {"list_commands": commands, "list_menus": webui_menus}[name]
            if process == "tray:9":
                commands = [{**command(command_id), "params": []} for command_id in ("a.b", "webui.restart", "tray.quit", "tray.unlisted")]
                return {"list_commands": commands, "list_menus": tray_menus}[name]
            return {
                "list_commands": [{**command("a.b"), "params": options}, {**command(lists.HIDDEN_IN_DEBUG[0], "Check", "hidden"), "params": []}],
                "list_panels": [{"id": "Pad", "title": "Pad"}],
                "list_plugins": [{"kind": "panel", "name": "pad", "extension": "padext", "enabled": False}],
                "list_menus": [{"menu": "Pad", "kind": "command", "id": command_id, "checked": None, "radio": False} for command_id in ["a.b", *args.get("shown", [])]],
            }[name]

    for name, package in (("padext", True), ("loose", False)):
        (tmp_path / "extensions" / name).mkdir(parents=True)
        if package:
            (tmp_path / "extensions" / name / "__init__.py").write_text("", encoding="utf-8")
    dumped = lists.dump(FakeApp(), tmp_path)
    released = command(lists.HIDDEN_IN_DEBUG[0], "Check", "normal")
    menus = [{"menu": "Pad", "kind": "command", "id": command_id, "checked": None, "radio": False} for command_id in ("a.b", lists.HIDDEN_IN_DEBUG[0])]
    with_options = {**command("a.b"), "params": [{"name": "Badge size", "default": 8}]}
    webui_only, tray_only = command("webui.restart"), command("tray.quit")
    panels, plugins = [{"id": "Pad", "title": "Pad"}], [{"kind": "panel", "name": "pad", "extension": "padext", "enabled": False}]
    assert dumped == AppLists([with_options, tray_only, released, webui_only], panels, plugins, ["padext"], menus, webui_menus, tray_menus)


def test_build_fills_the_list_folders_and_makes_command_pages(wiki, tmp_path):
    out = tmp_path / "site"
    site = build(wiki, out, version="1.0")
    for page in (f"kind-{KIND}", f"extension-{EXTENSION}", "panel-pad", "commands-file"):
        assert (out / f"{page}.html").is_file(), page
    html = (out / "commands-file.html").read_text("utf-8")
    assert '<div class="mi" id="file.open">' in html
    assert "このページは準備中です。" in (out / "panel-pad.html").read_text("utf-8")
    nav = (out / "intro.html").read_text("utf-8")
    assert '<a href="panel-pad.html">Pad View Panel</a>' in nav
    row = next(r for r in site.index if r["u"] == "commands-file.html#file.open")
    assert row["p"] == ["コマンド / File", "Commands / File"]


def test_pager_reaches_the_list_pages_and_names_a_command_page_like_its_cards(wiki, tmp_path):
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / "intro.md").write_text("title: はじめに\n", encoding="utf-8")
    (wiki / "pages" / "ja" / f"extension-{EXTENSION}.md").write_text(f"title: {EXTENSION}\n", encoding="utf-8")
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    assert 'href="extension-' + EXTENSION + '.html" rel="next"' in (out / "intro.html").read_text("utf-8")
    pad = (out / "panel-pad.html").read_text("utf-8")
    assert f'href="extension-{EXTENSION}.html" rel="prev"' in pad
    assert '<a href="commands-file.html" rel="next"><b><span lang="ja">次のページ</span><span lang="en">Next</span></b><span>File Commands</span>' in pad
    assert 'rel="next"' not in (out / "commands-no-menu.html").read_text("utf-8")


def test_panel_alias_is_searchable_on_a_written_panel_page(wiki, tmp_path):
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / "panel-pad.md").write_text("title: Pad View Panel\n\n## 開く {#open}\n\n開きます。\n", encoding="utf-8")
    site = build(wiki, tmp_path / "site", version="1.0")
    row = next(r for r in site.index if r["u"] == "panel-pad.html")
    assert "Pad View" in row["a"] and "パッド" in row["a"]


def test_a_written_command_page_stops_the_build(wiki, tmp_path):
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / "commands-file.md").write_text("title: x\n", encoding="utf-8")
    with pytest.raises(WikiError, match="commands-file"):
        build(wiki, tmp_path / "site", version="1.0")


LEAD_THEN_CARD = re.compile(r'<p class="lead"[^>]*>.*?</p>\s*<div class="cards related"[^>]*><ul><li><a href="([\w-]+)\.html">(.*?)</a>')


def with_command_panel(wiki: Path) -> None:
    (wiki / "lists" / "panels.toml").write_text('panels = [{ page = "pad", app = "Pad View", alias = "パッド" }, { page = "own", app = "Own View" }]\n', encoding="utf-8")
    menus = [*MENUS, row("command", "Panel", id="panel.own"), row("submenu", "", name="Widgets"), row("submenu", "Widgets", name="OwnView"), row("command", "Widgets/OwnView", id="own.open")]
    commands = [command("file.open", "Open"), command("panel.pad", "Pad View"), command("panel.own", "Own View"), command("own.open", "Open")]
    save(wiki, app_lists(commands=commands, panels=[{"id": "Pad View", "title": "Pad View"}, {"id": "Own View", "title": "Own View"}], menus=menus))
    (wiki / "lists" / "commands").mkdir(parents=True, exist_ok=True)
    (wiki / "lists" / "commands" / "widgets-ownview.toml").write_text('lead = { ja = "Own View のコマンドです。" }\n', encoding="utf-8")


def card_of(html: str) -> tuple[str, str] | None:
    match = LEAD_THEN_CARD.search(html)
    return match and (match.group(1), re.sub(r"(?:<[^>]+>)+", "|", match.group(2)))


def test_a_panel_page_and_the_page_of_its_widgets_menu_link_to_each_other_right_after_the_lead(wiki, tmp_path):
    with_command_panel(wiki)
    (wiki / "pages" / "ja").mkdir(parents=True)
    (wiki / "pages" / "ja" / "panel-own.md").write_text("title: Own View Panel\nlead: 並べます。\n\n## 開く {#open}\n\n開きます。\n", encoding="utf-8")
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    target, words = card_of((out / "panel-own.html").read_text("utf-8"))
    assert target == "commands-widgets-ownview" and "Widgets › OwnView Commands" in words
    assert words.endswith("|関連ページ：|Related page:| |一覧|Reference| /| |コマンド|Commands| /| |Widgets|")  # the contents' folders it sits in
    target, words = card_of((out / "commands-widgets-ownview.html").read_text("utf-8"))
    assert target == "panel-own" and words.endswith("|Related page:| |一覧|Reference| /| |パネル|Panels| /| |標準パネル|Core|")


def test_a_command_page_links_to_its_panel_page_while_that_is_not_written(wiki, tmp_path):
    with_command_panel(wiki)
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    assert card_of((out / "commands-widgets-ownview.html").read_text("utf-8"))[0] == "panel-own"
    assert (out / "panel-own.html").is_file()


def test_a_panel_without_commands_gets_no_card(wiki, tmp_path):
    with_command_panel(wiki)
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    assert 'class="cards' not in (out / "panel-pad.html").read_text("utf-8")


def with_extension_plugins(wiki: Path) -> None:
    """Own View has a command page; the extension adds the Pad View panel and fills Widgets/OwnView with two plugins."""
    with_command_panel(wiki)
    app = load(wiki)
    app.panels = [{"id": "Pad View", "title": "Pad View", "plugin": "Pad View"}, {"id": "Own View", "title": "Own View", "plugin": ""}]
    app.plugins = [
        {"kind": "panel", "name": "Pad View", "extension": EXTENSION, "enabled": True},
        {"kind": "command", "name": "Widgets › OwnView (Grid)", "extension": EXTENSION, "enabled": True},
        {"kind": "command", "name": "Widgets › OwnView (Viewer)", "extension": EXTENSION, "enabled": True},
        {"kind": "command", "name": "File", "extension": "", "enabled": True},
    ]
    save(wiki, app)


def test_related_pages_tie_panels_command_pages_and_the_extensions_whose_plugins_add_them(wiki):
    with_extension_plugins(wiki)
    related = lists.related_pages(load(wiki), load_panels(wiki))
    page = f"extension-{EXTENSION}"
    assert related.pages == {
        "panel-own": ["commands-widgets-ownview", page],
        "commands-widgets-ownview": ["panel-own", page],
        "panel-pad": [page],
    }
    assert related.plugin_cards == {
        page: {
            ("panel", "Pad View"): ["panel-pad"],
            ("command", "Widgets › OwnView (Grid)"): ["panel-own", "commands-widgets-ownview"],
            ("command", "Widgets › OwnView (Viewer)"): ["panel-own", "commands-widgets-ownview"],
        }
    }


def test_a_plugin_whose_menu_has_no_page_stops_the_build(wiki, tmp_path):
    with_extension_plugins(wiki)
    app = load(wiki)
    app.plugins.append({"kind": "command", "name": "Widgets › Gone", "extension": EXTENSION, "enabled": True})
    save(wiki, app)
    with pytest.raises(WikiError, match="Widgets/Gone"):
        build(wiki, tmp_path / "site", version="1.0")


def test_the_cards_lead_to_each_related_page_once_and_a_plugin_frame_shows_its_own(wiki, tmp_path):
    with_extension_plugins(wiki)
    (wiki / "pages" / "ja").mkdir(parents=True)
    frame = "#### 概要 {{#{0}-a}}\n\n加えます。\n\n"
    (wiki / "pages" / "ja" / f"extension-{EXTENSION}.md").write_text(
        f"title: {EXTENSION}\n\n## PanelPlugin {{#panel}}\n\n### Pad View {{#panel-pad}}\n\n" + frame.format("pad")
        + "## CommandPlugin {#command}\n\n### Widgets › OwnView (Grid) {#command-grid}\n\n" + frame.format("grid"),
        encoding="utf-8",
    )
    out = tmp_path / "site"
    build(wiki, out, version="1.0")
    command_cards = re.findall(r'<a href="([\w-]+)\.html"><b>', (out / "commands-widgets-ownview.html").read_text("utf-8").split('<div class="menu">')[0])
    assert command_cards == ["panel-own", f"extension-{EXTENSION}"]
    extension = (out / f"extension-{EXTENSION}.html").read_text("utf-8")
    grid = extension.split('id="command-grid"')[1].split('<div class="item"')[0]
    assert re.findall(r'href="([\w-]+)\.html"', grid) == ["panel-own", "commands-widgets-ownview"]
    pad = extension.split('id="panel-pad"')[1].split('<div class="item"')[0]
    assert re.findall(r'href="([\w-]+)\.html"', pad) == ["panel-pad"]
    assert "拡張機能" in (out / "panel-pad.html").read_text("utf-8").split("<footer>")[0]
