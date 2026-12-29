import json
import re
from pathlib import Path

import pytest
from wikitools import check, lists, menus
from wikitools.lists import AppLists, save
from wikitools.parts import WikiError
from wikitools.site import build

REPO = Path(__file__).resolve().parents[3]
MENU = "Widgets/Pad"
PAGE = "commands-widgets-pad"
NO_MENU_PAGE = lists.COMMAND_PAGE.format(lists.NO_MENU)
NAV = """
[[group]]
ja = "使い方"
en = "Guide"
items = [{ page = "intro", ja = "はじめに", en = "Getting started" }]

[[group]]
ja = "一覧"
en = "Reference"
items = [
  { ja = "パネル", en = "Panels", from = "lists:panels" },
  { ja = "コマンド", en = "Commands", from = "lists:commands" },
]
"""
PANELS = 'panels = [{ page = "pad", app = "Pad" }, { page = "other", app = "Other View" }]\n'


def command(command_id: str, display: str, visibility: str = "normal", params: list | None = None, widgets: tuple = (), requires: tuple = ()) -> dict:
    return {"id": command_id, "display": display, "visibility": visibility, "params": params or [], "widgets": list(widgets), "requires": list(requires)}


def row(kind: str, menu: str = MENU, **fields) -> dict:
    if kind == "command":
        fields = {"checked": None, "radio": False, **fields}
    return {"menu": menu, "kind": kind, **fields}


MENU_ROWS = [
    row("submenu", menu="", name="Widgets"),
    row("submenu", menu="Widgets", name="Pad"),
    row("label", text="Pad"),
    row("separator"),
    row("label", text="Pick"),
    row("command", id="pad.pick"),
    row("command", id="file.show"),
    row("separator"),
    row("separator"),
    row("command", id="pad.badges", checked=True),
    row("submenu", name="Order"),
    row("label", menu=f"{MENU}/Order", text="Order"),
    row("command", menu=f"{MENU}/Order", id="pad.by_name", checked=True, radio=True),
    row("command", menu=f"{MENU}/Order", id="pad.by_size", checked=False, radio=True),
    row("separator"),
    row("submenu", menu="", name="Panel"),
    row("label", menu="Panel", text="Core"),
    row("command", menu="Panel", id="panel.pad"),
    row("label", menu="Panel", text="Plugin"),
    row("command", menu="Panel", id="panel.other"),
]
COMMANDS = [
    command("pad.pick", "Pick"),
    command("pad.badges", "Badges", params=[{"name": "size", "default": 8}, {"name": "round", "default": True}, {"name": "label", "default": ""}]),
    command("pad.by_name", "By Name"),
    command("pad.by_size", "By Size"),
    command("pad.drag", "Drag Out", params=[{"name": "on_conflict", "default": "ask"}]),
    command("pad.secret", "Secret", "private"),
    command("file.show", "Show File"),
    command("panel.pad", "Pad"),
    command("panel.other", "Other View"),
]
LEAD = 'lead = { ja = "選択と並べ替えのコマンドです。" }\n'
NOTES = '''complete = true
''' + LEAD + '''

["pad.pick"]
ja = """
選択します。Pad Panel と Other View Panel で使います。

二段落目です。
"""

["file.show"]
ja = "表示します。"

["pad.badges"]
ja = "**Badges** を表示します。"

["pad.badges".options]
size = { ja = "バッジのサイズです。" }
round = { ja = "オンにすると丸くします。" }
label = { ja = "バッジの文字です。" }

["Order/"]
ja = "並べ替えます。"

["pad.by_name"]
ja = """
名前の順です。

![名前の順](shot)
"""

["pad.by_size"]
ja = "大きさの順です。"
'''


def app_lists(**changes) -> AppLists:
    fields = {"commands": COMMANDS, "panels": [{"id": "Pad", "title": "Pad"}, {"id": "Other View", "title": "Other View"}], "plugins": [], "extensions": [], "menus": MENU_ROWS}
    return AppLists(**{**fields, **changes})


def write_notes(wiki: Path, text: str, page: str = PAGE) -> None:
    folder = wiki / "lists" / "commands"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{page.removeprefix('commands-')}.toml").write_text(text, encoding="utf-8")


@pytest.fixture
def wiki(tmp_path):
    root = tmp_path / "_wiki"
    (root / "theme").mkdir(parents=True)
    (root / "nav.toml").write_text(NAV, encoding="utf-8")
    for name in ("template.html", "wiki.css", "wiki.js"):
        (root / "theme" / name).write_text((REPO / "_wiki" / "theme" / name).read_text("utf-8"), encoding="utf-8")
    (root / "lists").mkdir()
    (root / "lists" / "panels.toml").write_text(PANELS, encoding="utf-8")
    (root / "media").mkdir()
    (root / "media" / "shot.webp").write_bytes((REPO / "_wiki" / "media" / "layout_justified.webp").read_bytes())
    save(root, app_lists())
    write_notes(root, NOTES)
    write_notes(root, 'lead = { ja = "パネルを表示します。" }\n', "commands-panel")
    write_notes(root, 'lead = { ja = "メニューには表示されない操作です。" }\n', NO_MENU_PAGE)
    for kind, items in (("key", [{"key": {"modifier": "Control", "key": "P"}, "scopes": {"*": {"id": "pad.pick", "args": {}}}}]), ("mouse", [])):
        folder = tmp_path / "_resources" / f"{kind}_bindings"
        folder.mkdir(parents=True)
        (folder / "standard.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    return root


def built(wiki: Path, tmp_path: Path, page: str = PAGE) -> str:
    build(wiki, tmp_path / "site", version="1.0")
    return (tmp_path / "site" / f"{page}.html").read_text("utf-8")


def menu_of(html: str) -> str:
    return html.split('<div class="menu">', 1)[1].split('<div class="notes">', 1)[0]


def row_of(html: str, ident: str) -> str:
    return html.split(f'id="{ident}"', 1)[1].split('<div class="mi', 1)[0]


def test_menu_rows_follow_the_app_without_a_label_repeating_the_menu_or_idle_separators():
    rows = menus.menu_rows(MENU_ROWS, MENU)
    assert [(r.kind, r.key or r.text) for r in rows] == [
        ("label", "Pick"),
        ("command", "pad.pick"),
        ("command", "file.show"),
        ("separator", ""),
        ("command", "pad.badges"),
        ("submenu", "Order/"),
    ]
    assert [r.key for r in rows[-1].rows] == ["pad.by_name", "pad.by_size"]


WEBUI_ROWS = [
    row("submenu", menu="", name="Widgets"),
    row("submenu", menu="Widgets", name="Pad"),
    row("label", text="Pick"),
    row("command", id="pad.pick"),
    row("separator"),
    row("label", text="Server"),
    row("command", id="webui.settings"),
    row("separator"),
    row("command", id="webui.restart"),
]
WEBUI_COMMANDS = [command("webui.settings", "Settings..."), command("webui.restart", "Restart WebUI")]


def test_the_rows_only_the_webui_menu_has_follow_the_menu_in_a_box_under_a_heading_of_their_own(wiki, tmp_path):
    save(wiki, app_lists(commands=COMMANDS + WEBUI_COMMANDS, webui_menus=WEBUI_ROWS))
    write_notes(wiki, LEAD)
    html = built(wiki, tmp_path)
    viewer, webui = html.split('<section id="webui">', 1)
    assert "Restart WebUI" not in viewer and 'id="pad.pick"' in viewer
    assert webui.startswith('<h2><span lang="ja">Wafer WebUI のウィンドウ</span><span lang="en">Wafer WebUI window</span></h2>')
    assert "の Menu にだけあるコマンドです。Menu のほかのコマンドは、Viewer のメニューにもあります。" in webui
    assert '<b class="path"><span>Menu<i></i></span><span>Widgets<i></i></span><span>Pad</span></b>' in webui
    order = re.findall(r'<div class="ml">(\w+)</div>|<b class="nm">([^<]+)</b>|(<hr class="ms">)', menu_of(webui))
    assert ["".join(found) for found in order] == ["Server", "Settings...", '<hr class="ms">', "Restart WebUI"]
    assert '<a href="#webui">' in html


TRAY_ROWS = [
    row("submenu", menu="", name="Widgets"),
    row("submenu", menu="Widgets", name="Pad"),
    row("command", id="tray.show_window"),
    row("separator"),
    row("label", text="Pick"),
    row("command", id="pad.pick"),
    row("separator"),
    row("command", id="tray.quit"),
]
TRAY_COMMANDS = [command("tray.show_window", "Show/Hide Viewer"), command("tray.quit", "Quit Tray")]


def test_the_rows_only_the_tray_menu_has_follow_the_webui_ones_in_a_box_under_a_heading_of_their_own(wiki, tmp_path):
    save(wiki, app_lists(commands=COMMANDS + WEBUI_COMMANDS + TRAY_COMMANDS, webui_menus=WEBUI_ROWS, tray_menus=TRAY_ROWS))
    write_notes(wiki, LEAD)
    html = built(wiki, tmp_path)
    rest, tray = html.split('<section id="tray">', 1)
    assert '<section id="webui">' in rest and "Quit Tray" not in rest
    assert tray.startswith("<h2>Tray</h2>")
    assert "タスクバーの Wafer のアイコン（" in tray and "）を右クリックすると表示されるメニューにだけあるコマンドです。このメニューのほかのコマンドは、Viewer のメニューにもあります。" in tray
    assert '<b class="path"><span>Widgets<i></i></span><span>Pad</span></b>' in tray
    order = re.findall(r'<div class="ml">(\w+)</div>|<b class="nm">([^<]+)</b>|(<hr class="ms">)', menu_of(tray))
    assert ["".join(found) for found in order] == ["Show/Hide Viewer", '<hr class="ms">', "Quit Tray"]
    assert html.index('<a href="#webui">') < html.index('<a href="#tray">')


def test_a_menu_the_app_does_not_have_stops_the_build():
    with pytest.raises(WikiError, match="Widgets/Nothing"):
        menus.menu_rows(MENU_ROWS, "Widgets/Nothing")


def test_a_page_draws_its_menu_in_order_under_a_row_of_headings_without_check_marks(wiki, tmp_path):
    html = built(wiki, tmp_path)
    assert '<div class="where"><span lang="ja">メニュー</span><span lang="en">Menu</span><b class="path"><span>Widgets<i></i></span><span>Pad</span></b></div>' in html
    menu = menu_of(html)
    assert menu.startswith('<div class="mi hd" data-noindex><span class="nm"><span lang="ja">名前</span>')
    order = re.findall(r'<div class="ml">(\w+)</div>|<b class="nm">([^<]+)</b>|(<hr class="ms">)|<button class="nm"[^>]*>([^<]+)</button>', menu)
    assert ["".join(found) for found in order] == ["Pick", "Pick", "Show File", '<hr class="ms">', "Badges", "Order", "By Name", "By Size"]
    assert "✓" not in menu and "●" not in menu and 'class="mk"' not in menu
    pick = row_of(menu, "pad.pick")
    assert "Ctrl + P キー" in pick and '<div class="ds"><p>選択します。' in pick and "<p>二段落目です。</p>" in pick


def test_a_submenu_opens_below_its_row_as_a_hidden_popup_and_its_row_can_be_linked_to(wiki, tmp_path):
    menu = menu_of(built(wiki, tmp_path))
    sub = menu.split('<div class="mi sub" id="order">')[1]
    assert sub.startswith('<button class="nm" type="button" aria-expanded="false">Order</button><div class="ds"><p>並べ替えます。</p>')
    nested = sub.split('<div class="nested" hidden>', 1)[1]
    assert 'id="pad.by_name"' in nested and "Order</div>" not in nested


SHADES = """() => {
  document.querySelectorAll('.mi > button.nm').forEach((b) => b.click());
  const shade = (el) => getComputedStyle(el).backgroundColor;
  return { menu: shade(document.querySelector('.menu')), levels: [...document.querySelectorAll('.nested')].map(shade) };
}"""


def test_submenus_alternate_their_own_color_and_the_menus_down_the_levels(wiki, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    deep = [row("submenu", menu=f"{MENU}/Order", name="Deep"), row("submenu", menu=f"{MENU}/Order/Deep", name="Deeper"), row("command", menu=f"{MENU}/Order/Deep/Deeper", id="pad.by_size")]
    save(wiki, app_lists(menus=[*MENU_ROWS[:13], *deep, *MENU_ROWS[14:]]))
    built(wiki, tmp_path)
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:
            pytest.skip(f"no Chromium: {exc}")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "site" / f"{PAGE}.html").as_uri())
        found = {}
        for theme in ("dark", "light"):
            page.evaluate(f"document.documentElement.dataset.theme = '{theme}'")
            found[theme] = page.evaluate(SHADES)
            page.reload()
        browser.close()
    for shades in found.values():
        one, two, three = shades["levels"]
        assert one == three != two == shades["menu"]
    assert found["dark"]["levels"] != found["light"]["levels"]


def test_a_command_with_options_gets_a_button_and_a_box_of_each_option_its_initial_value_and_description(wiki, tmp_path):
    badges = row_of(menu_of(built(wiki, tmp_path)), "pad.badges")
    assert '<button class="ot" type="button" aria-expanded="false"><span lang="ja">オプション（3）</span>' in badges
    options = badges.split('<div class="ox">', 1)[1]
    found = re.findall(r'<code>(\w+)</code><span class="ov"><i>.*?</i>(?:<span lang="ja">)?([^<]+).*?<p>([^<]+)</p>', options)
    assert found == [("size", "8", "バッジのサイズです。"), ("round", "オン", "オンにすると丸くします。"), ("label", "空欄", "バッジの文字です。")]
    assert '<span class="op"></span>' in row_of(menu_of(built(wiki, tmp_path)), "pad.pick")


def test_names_of_other_panels_link_to_their_pages_but_not_the_pages_own(wiki, tmp_path):
    pick = row_of(built(wiki, tmp_path), "pad.pick")
    assert '<a href="panel-other.html">Other View Panel</a>' in pick
    assert "Pad Panel と" in pick and "panel-pad.html" not in pick


def test_a_picture_of_a_description_is_a_framed_figure(wiki, tmp_path):
    note = row_of(built(wiki, tmp_path), "pad.by_name")
    assert '<figure><div class="shot"><img src="media/shot.webp"' in note and 'alt="名前の順"' in note


def test_the_commands_no_menu_shows_have_a_page_of_their_own(wiki, tmp_path):
    html = built(wiki, tmp_path, NO_MENU_PAGE)
    assert re.findall(r'<b class="nm">([^<]+)</b>', menu_of(html)) == ["Drag Out"]
    assert '<div class="where">' not in html and '<p class="lead">メニューには表示されない操作です。</p>' in html
    assert "Secret" not in html


def test_the_commands_no_menu_shows_sit_under_the_panel_they_work_in_then_under_every_panel(wiki, tmp_path, monkeypatch):
    monkeypatch.setattr(lists, "INSTANCE_PANELS", {"PadView": "Pad", "OtherController": "Other View"})
    monkeypatch.setattr(lists, "SCOPE_PANELS", {"PadView": "Pad"})
    extra = [
        command("pad.drag", "Drag Out", widgets=("PadView",)),
        command("pad.flip", "Flip", requires=("OtherController",)),
        command("ws.new", "New", requires=("MainWindow",)),
        command("app.all", "All"),
    ]
    save(wiki, app_lists(commands=[c for c in COMMANDS if c["id"] != "pad.drag"] + extra))
    keys = tmp_path / "_resources" / "key_bindings" / "standard.json"
    keys.write_text(json.dumps({"items": [{"key": {"key": "D"}, "scopes": {"PadView": {"id": "pad.drag", "args": {}}}}]}), encoding="utf-8")
    html = built(wiki, tmp_path, NO_MENU_PAGE)
    sections = re.findall(r'<section id="([^"]+)"><h2>(?:<span lang="ja">)?([^<]+).*?</h2>\n<p><span lang="ja">(.*?)</span>.*?</p>(.*?)</section>', html, re.S)
    found = [(ident, name, lead, re.findall(r'<b class="nm">([^<]+)</b>', box)) for ident, name, lead, box in sections]
    assert found == [
        ("any-panel", *(ja for ja, _ in (lists.SHARED_PANELS, menus.SHARED_PANELS_LEAD)), ["New", "All"]),
        ("pad", "Pad Panel", '<a href="panel-pad.html">Pad Panel</a> で動くコマンドです。', ["Drag Out"]),
        ("other-view", "Other View Panel", '<a href="panel-other.html">Other View Panel</a> で動くコマンドです。', ["Flip"]),
    ]
    assert "D キー" in html and "（Pad Panel）" not in html  # noqa: RUF001
    toc = html.split('<ul class="toc">', 1)[1].split("</ul>", 1)[0]
    assert re.findall(r'href="#([^"]+)"', toc) == ["any-panel", "pad", "other-view"]


def test_a_command_is_placed_by_what_it_needs_and_a_need_of_no_known_panel_or_of_two_stops_the_build():
    def place(widgets=(), requires=()):
        return lists.command_place({"id": "x.y", "widgets": list(widgets), "requires": list(requires)})

    assert (place(("GridView",)), place(requires=("FileViewerController",)), place(requires=("MainWindow",)), place()) == ("GridViewer", "FileViewer", "", "")
    with pytest.raises(WikiError, match="x.y needs Gadget"):
        place(requires=("Gadget",))
    with pytest.raises(WikiError, match="GridViewer, FileViewer"):
        place(("GridView",), ("FileViewerController",))


def test_menu_rows_are_found_by_the_search_under_their_names(wiki, tmp_path):
    site = build(wiki, tmp_path / "site", version="1.0")
    found = next(r for r in site.index if r["u"] == f"{PAGE}.html#pad.pick")
    assert found["h"][0] == "Pick" and "選択します。" in found["t"][0]
    assert not any("初期設定の割り当て" in r["t"][0] for r in site.index)


def test_a_complete_page_is_checked_for_missing_empty_and_extra_descriptions_and_options(wiki):
    assert check.check_notes(wiki) == []
    text = NOTES.replace('["file.show"]\nja = "表示します。"', '["file.show"]\nja = ""').replace('["Order/"]\nja = "並べ替えます。"\n', "")
    text = text.replace('round = { ja = "オンにすると丸くします。" }\n', 'shape = { ja = "形です。" }\n')
    write_notes(wiki, text + '\n["pad.gone"]\nja = "ありません。"\n')
    found = {(f.page, f.rule, f.text) for f in check.check_notes(wiki)}
    assert found == {
        (PAGE, check.RULE_NOTE_MISSING, "file.show"),
        (PAGE, check.RULE_NOTE_MISSING, "Order/"),
        (PAGE, check.RULE_NOTE_EXTRA, "pad.gone"),
        (PAGE, check.RULE_OPTION_MISSING, "pad.badges round"),
        (PAGE, check.RULE_OPTION_EXTRA, "pad.badges shape"),
    }


def test_a_page_not_yet_complete_needs_no_description_for_every_row_but_takes_none_it_does_not_show(wiki):
    write_notes(wiki, LEAD + '"pad.pick" = { ja = "選択します。" }\n"pad.drag" = { ja = "持ち出します。" }\n')
    assert [(f.rule, f.text) for f in check.check_notes(wiki)] == [(check.RULE_NOTE_EXTRA, "pad.drag")]


def test_notes_of_a_page_that_does_not_exist_stop_the_build(wiki, tmp_path):
    write_notes(wiki, '"pad.pick" = { ja = "選択します。" }\n', "commands-pad")
    with pytest.raises(WikiError, match="pad.toml"):
        built(wiki, tmp_path)


def test_a_note_or_option_without_ja_stops_the_build(wiki, tmp_path):
    write_notes(wiki, '"pad.pick" = { en = "Picks" }\n')
    with pytest.raises(WikiError, match="pad.pick has no ja"):
        built(wiki, tmp_path)
    write_notes(wiki, '["pad.badges"]\nja = "表示します。"\n\n["pad.badges".options]\nsize = { en = "Size" }\n')
    with pytest.raises(WikiError, match="pad.badges option size has no ja"):
        built(wiki, tmp_path)


def test_the_panel_names_of_descriptions_are_checked_like_written_text(wiki, tmp_path):
    write_notes(wiki, NOTES.replace("大きさの順です。", "OtherView Panel で大きさの順です。"))
    site = build(wiki, tmp_path / "site", version="1.0")
    found = check.check_text(site, lists.load_panels(wiki))
    assert [(f.page, f.rule) for f in found if f.page == PAGE] == [(PAGE, check.RULE_UNKNOWN_PANEL)]


OPEN_RULES = """() => {
  const row = document.getElementById('pad.badges');
  const button = row.querySelector('.ot');
  const box = () => getComputedStyle(row.querySelector('.ox')).display;
  const out = { closed: box() };
  button.click();
  out.opened = [box(), button.getAttribute('aria-expanded')];
  button.click();
  out.shut = [box(), button.getAttribute('aria-expanded')];
  const sub = document.querySelector('.mi > button.nm');
  sub.click();
  out.sub = document.querySelector('.nested').hidden;
  sub.click();
  out.sub_shut = document.querySelector('.nested').hidden;
  return out;
}"""


def test_the_options_box_and_a_submenu_open_and_close_on_their_buttons(wiki, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    built(wiki, tmp_path)
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium: {exc}")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "site" / f"{PAGE}.html").as_uri())
        out = page.evaluate(OPEN_RULES)
        browser.close()
    assert out == {"closed": "none", "opened": ["block", "true"], "shut": ["none", "false"], "sub": False, "sub_shut": True}


@pytest.mark.parametrize(("key", "ident"), [("Keep Position/", "keep-position"), ("Layout/Orientation/", "layout-orientation")])
def test_the_id_of_a_submenu_row_is_its_path_in_plain_letters(key, ident):
    assert lists.slug(key) == ident


def test_a_menu_with_options_leads_to_how_the_options_button_works_when_that_page_is_written(wiki, tmp_path):
    assert 'href="menu.html#options"' not in built(wiki, tmp_path)
    (wiki / "nav.toml").write_text(NAV.replace('items = [{ page = "intro"', 'items = [{ page = "menu", ja = "メニューの使い方", en = "Menus" }, { page = "intro"'), "utf-8")
    assert 'href="menu.html#options"' in built(wiki, tmp_path)
    assert 'href="menu.html#options"' not in built(wiki, tmp_path, "commands-panel")
    assert 'href="menu.html#options"' not in built(wiki, tmp_path, NO_MENU_PAGE)


def test_the_options_note_stays_under_the_box_with_options_above_another_programs_section(wiki, tmp_path):
    (wiki / "nav.toml").write_text(NAV.replace('items = [{ page = "intro"', 'items = [{ page = "menu", ja = "メニューの使い方", en = "Menus" }, { page = "intro"'), "utf-8")
    save(wiki, app_lists(commands=COMMANDS + TRAY_COMMANDS, tray_menus=TRAY_ROWS))
    viewer, tray = built(wiki, tmp_path).split('<section id="tray">', 1)
    assert 'href="menu.html#options"' in viewer.split('<div class="menu">', 1)[1] and 'href="menu.html#options"' not in tray


def test_a_page_has_its_own_sentence_under_its_title_and_one_without_it_is_reported(wiki, tmp_path):
    assert '<p class="lead">選択と並べ替えのコマンドです。</p>' in built(wiki, tmp_path)
    write_notes(wiki, NOTES.replace(LEAD, ""))
    assert [(f.page, f.rule) for f in check.check_notes(wiki)] == [(PAGE, check.RULE_LEAD_MISSING)]
    assert '<p class="lead">' not in built(wiki, tmp_path)


def test_the_widgets_page_has_each_submenu_with_a_page_where_the_menu_has_it_as_a_link_to_that_page(wiki, tmp_path):
    top = [
        row("label", menu="Widgets", text="Tools"),
        row("command", menu="Widgets", id="pad.pick"),
        row("separator", menu="Widgets"),
        row("submenu", menu="Widgets", name="Empty"),
        row("command", menu="Widgets/Empty", id="pad.secret"),
    ]
    save(wiki, app_lists(menus=[MENU_ROWS[0], *top, *MENU_ROWS[1:]]))
    menu = menu_of(built(wiki, tmp_path, "commands-widgets"))
    order = re.findall(r'<div class="ml">(\w+)</div>|<b class="nm">([^<]+)</b>|(<hr class="ms">)|<a class="nm" href="([^"]+)">([^<]+)</a>', menu)
    assert ["".join(found) for found in order] == ["Tools", "Pick", '<hr class="ms">', "commands-widgets-pad.htmlPad"]
    assert "<button" not in menu
