import re
from pathlib import Path

import pytest
from wikitools import check, lists, menus
from wikitools.lists import AppLists, save
from wikitools.parts import WikiError
from wikitools.site import build

REPO = Path(__file__).resolve().parents[3]
GROUP = lists.COMMAND_GROUPS[0][0]
PAGE = f"commands-{GROUP}"
OWN = lists.COMMAND_GROUPS[0][1]
MENU = "Widgets/Pad"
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
PANELS = """
[[folder]]
ja = "表示"
en = "Browse"
panels = [{ page = "pad", name = "PadView", app = "Pad View" }, { page = "own", name = "OwnView", app = "Own View" }]
"""


def command(command_id: str, display: str, visibility: str = "normal") -> dict:
    return {"id": command_id, "display": display, "visibility": visibility}


def row(kind: str, menu: str = MENU, **fields) -> dict:
    if kind == "command":
        fields = {"checked": None, "radio": False, **fields}
    return {"menu": menu, "kind": kind, **fields}


MENU_ROWS = [
    row("label", text="Pad"),
    row("separator"),
    row("label", text="Pick"),
    row("command", id=f"{GROUP}.pick"),
    row("command", id="file.show"),
    row("separator"),
    row("separator"),
    row("command", id=f"{GROUP}.badges", checked=True),
    row("submenu", name="Order"),
    row("label", menu=f"{MENU}/Order", text="Order"),
    row("command", menu=f"{MENU}/Order", id=f"{GROUP}.by_name", checked=True, radio=True),
    row("command", menu=f"{MENU}/Order", id=f"{GROUP}.by_size", checked=False, radio=True),
    row("separator"),
]
COMMANDS = [
    command(f"{GROUP}.pick", "Pick"),
    command(f"{GROUP}.badges", "Badges"),
    command(f"{GROUP}.by_name", "By Name"),
    command(f"{GROUP}.by_size", "By Size"),
    command(f"{GROUP}.drag", "Drag Out"),
    command(f"{GROUP}.secret", "Secret", "private"),
    command("file.show", "Show File"),
]
NOTES = f'''menu = "{MENU}"

["{GROUP}.pick"]
ja = """
選択します。OwnViewパネルと PadViewパネルで使います。

二段落目です。
"""

["file.show"]
ja = "表示します。"

["{GROUP}.badges"]
ja = "**Badges** を表示します。"

["Order/"]
ja = "並べ替えます。"

["{GROUP}.by_name"]
ja = """
名前の順です。

![名前の順](shot)
"""

["{GROUP}.by_size"]
ja = "大きさの順です。"

["{GROUP}.drag"]
ja = "ドラッグします。"
'''


def app_lists(**changes) -> AppLists:
    fields = {"commands": COMMANDS, "panels": [{"id": "Pad View", "title": "Pad View"}, {"id": "Own View", "title": "Own View"}], "plugins": [], "extensions": [], "menus": MENU_ROWS}
    return AppLists(**{**fields, **changes})


def write_notes(wiki: Path, text: str, group: str = GROUP) -> None:
    folder = wiki / "lists" / "commands"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{group}.toml").write_text(text, encoding="utf-8")


@pytest.fixture
def wiki(tmp_path):
    root = tmp_path / "_wiki"
    (root / "theme").mkdir(parents=True)
    (root / "nav.toml").write_text(NAV, encoding="utf-8")
    for name in ("template.html", "wiki.css", "wiki.js"):
        (root / "theme" / name).write_text((REPO / "_wiki" / "theme" / name).read_text("utf-8"), encoding="utf-8")
    (root / "lists").mkdir()
    (root / "lists" / "panels.toml").write_text(PANELS.replace("OwnView", OWN.removesuffix("パネル")), encoding="utf-8")
    (root / "media").mkdir()
    (root / "media" / "shot.webp").write_bytes((REPO / "_wiki" / "media" / "layout_justified.webp").read_bytes())
    save(root, app_lists())
    write_notes(root, NOTES.replace("OwnViewパネル", OWN))
    for kind, items in (("key", [{"key": {"modifier": "Control", "key": "P"}, "scopes": {"*": {"id": f"{GROUP}.pick", "args": {}}}}]), ("mouse", [])):
        folder = tmp_path / "_resources" / f"{kind}_bindings"
        folder.mkdir(parents=True)
        (folder / "standard.json").write_text(__import__("json").dumps({"items": items}), encoding="utf-8")
    return root


def built(wiki: Path, tmp_path: Path) -> str:
    build(wiki, tmp_path / "site", version="1.0")
    return (tmp_path / "site" / f"{PAGE}.html").read_text("utf-8")


def menu_of(html: str) -> str:
    return html.split('<div class="menu">', 1)[1].split('<div class="notes">', 1)[0]


def test_menu_rows_follow_the_app_without_a_label_repeating_the_menu_or_idle_separators():
    rows = menus.menu_rows(MENU_ROWS, MENU)
    assert [(r.kind, r.key or r.text) for r in rows] == [
        ("label", "Pick"),
        ("command", f"{GROUP}.pick"),
        ("command", "file.show"),
        ("separator", ""),
        ("command", f"{GROUP}.badges"),
        ("submenu", "Order/"),
    ]
    assert [(r.key, r.mark) for r in rows[-1].rows] == [(f"{GROUP}.by_name", menus.CHOSEN), (f"{GROUP}.by_size", "")]
    assert rows[4].mark == menus.CHECKED


def test_a_menu_the_app_does_not_have_stops_the_build():
    with pytest.raises(WikiError, match="Widgets/Nothing"):
        menus.menu_rows(MENU_ROWS, "Widgets/Nothing")


def test_a_page_with_a_menu_draws_it_in_order_with_marks_names_and_keys(wiki, tmp_path):
    html = built(wiki, tmp_path)
    assert '<table class="cmds">' not in html
    assert '<div class="where"><span lang="ja">メニュー</span><span lang="en">Menu</span><b class="path"><span>Widgets</span><i></i><span>Pad</span></b></div>' in html
    menu = menu_of(html)
    order = re.findall(r'<div class="ml">(\w+)</div>|<b class="nm">([^<]+)</b>|(<hr class="ms">)|<button class="nm"[^>]*>([^<]+)</button>', menu)
    assert ["".join(found) for found in order] == ["Pick", "Pick", "Show File", '<hr class="ms">', "Badges", "Order", "By Name", "By Size"]
    badges = menu.split(f'id="{GROUP}.badges"')[1].split('<div class="mi')[0]
    assert f'<span class="mk">{menus.CHECKED}</span>' in menu.split(f'id="{GROUP}.badges"')[1][:40] and "<b>Badges</b>" in badges
    assert f'<span class="mk">{menus.CHOSEN}</span><b class="nm">By Name</b>' in menu
    pick = menu.split(f'id="{GROUP}.pick"')[1].split('<div class="mi')[0]
    assert "Ctrl + P キー" in pick and '<div class="tx"><p>選択します。' in pick and "<p>二段落目です。</p>" in pick


def test_a_submenu_opens_below_its_row_as_a_hidden_popup_and_its_row_can_be_linked_to(wiki, tmp_path):
    menu = menu_of(built(wiki, tmp_path))
    sub = menu.split('<div class="mi sub" id="order">')[1]
    assert sub.startswith('<button class="nm" type="button" aria-expanded="false">Order</button><div class="ds"><div class="tx"><p>並べ替えます。</p>')
    nested = sub.split('<div class="nested" hidden>', 1)[1]
    assert f'id="{GROUP}.by_name"' in nested and "Order</div>" not in nested


def test_names_of_other_panels_link_to_their_pages_but_not_the_pages_own(wiki, tmp_path):
    pick = built(wiki, tmp_path).split(f'id="{GROUP}.pick"')[1].split("</div></div>")[0]
    assert '<a href="panel-pad.html">PadViewパネル</a>' in pick
    assert f"{OWN}と" in pick and "panel-own.html" not in pick


def test_a_picture_of_a_description_is_a_framed_figure(wiki, tmp_path):
    note = built(wiki, tmp_path).split(f'id="{GROUP}.by_name"')[1].split('<span class="kb">')[0]
    assert '<figure><div class="shot"><img src="media/shot.webp"' in note and 'alt="名前の順"' in note


def test_commands_of_the_group_outside_the_menu_get_a_box_of_their_own(wiki, tmp_path):
    html = built(wiki, tmp_path)
    outside = html.split(f'<section id="{menus.OUTSIDE_ID}">')[1]
    assert re.findall(r'<b class="nm">([^<]+)</b>', outside) == ["Drag Out"]
    assert "Secret" not in html


def test_a_command_of_the_group_in_another_menu_stops_the_build(wiki, tmp_path):
    save(wiki, app_lists(menus=[*MENU_ROWS, row("command", menu="File", id=f"{GROUP}.drag")]))
    with pytest.raises(WikiError, match=f"{GROUP}.drag"):
        built(wiki, tmp_path)


def test_menu_rows_are_found_by_the_search_under_their_names(wiki, tmp_path):
    site = build(wiki, tmp_path / "site", version="1.0")
    found = next(r for r in site.index if r["u"] == f"{PAGE}.html#{GROUP}.pick")
    assert found["h"][0] == "Pick" and "選択します。" in found["t"][0]


def test_notes_are_checked_for_missing_empty_and_extra_keys(wiki):
    assert check.check_notes(wiki) == []
    text = NOTES.replace('["file.show"]\nja = "表示します。"', '["file.show"]\nja = ""').replace('["Order/"]\nja = "並べ替えます。"\n', "")
    write_notes(wiki, text + '\n["grid.gone"]\nja = "ありません。"\n')
    found = {(f.page, f.rule, f.text) for f in check.check_notes(wiki)}
    assert found == {(PAGE, check.RULE_NOTE_MISSING, "file.show"), (PAGE, check.RULE_NOTE_MISSING, "Order/"), (PAGE, check.RULE_NOTE_EXTRA, "grid.gone")}


def test_a_table_page_needs_no_note_for_every_command_but_takes_none_of_another_page(wiki):
    write_notes(wiki, f'"{GROUP}.pick" = {{ ja = "選択" }}\n"file.show" = {{ ja = "表示" }}\n')
    assert [(f.rule, f.text) for f in check.check_notes(wiki)] == [(check.RULE_NOTE_EXTRA, "file.show")]


def test_descriptions_are_checked_like_written_text_but_app_words_are_not(wiki, tmp_path):
    write_notes(wiki, NOTES.replace("OwnViewパネル", OWN).replace("ドラッグします。", "デフォルトでドラッグします。").replace("**Badges**", "**Show at PadView**"))
    site = build(wiki, tmp_path / "site", version="1.0")
    found = check.check_text(site, lists.load_panels(wiki))
    assert [(f.page, f.rule) for f in found] == [(PAGE, check.RULE_WORDS)]


OPEN_RULES = """async () => {
  const row = (id) => document.getElementById(id);
  const state = () => ({
    short: row('grid.by_size').className, long: row('grid.pick').className, picture: row('grid.by_name').className,
    nested: document.querySelector('.nested').hidden,
  });
  const out = {};
  document.querySelector('.mi > button.nm').click();
  out.opened = state();
  const ds = row('grid.pick').querySelector('.ds');
  ds.querySelector('p').click();
  out.clicked = row('grid.pick').className;
  ds.querySelector('a').addEventListener('click', (e) => e.preventDefault());
  ds.querySelector('a').click();
  out.link = row('grid.pick').className;
  ds.click();
  out.closed = row('grid.pick').className;
  row('grid.by_size').querySelector('.ds').click();
  out.short_clicked = row('grid.by_size').className;
  document.querySelector('.mi > button.nm').click();
  out.shut = document.querySelector('.nested').hidden;
  return out;
}"""


def test_a_description_opens_only_when_it_has_more_than_two_lines_or_a_picture(wiki, tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    write_notes(wiki, NOTES.replace("二段落目です。", "二段落目です。" * 40))
    built(wiki, tmp_path)
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium: {exc}")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "site" / f"{PAGE}.html").as_uri())
        assert page.evaluate("document.getElementById('grid.pick').className") == "mi can"
        out = page.evaluate(OPEN_RULES)
        page.set_viewport_size({"width": 390, "height": 900})
        page.wait_for_timeout(100)
        narrow = page.evaluate("document.getElementById('grid.badges').className")
        browser.close()
    assert out["opened"] == {"short": "mi", "long": "mi can", "picture": "mi can", "nested": False}
    assert (out["clicked"], out["link"], out["closed"]) == ("mi can open", "mi can open", "mi can")
    assert out["short_clicked"] == "mi" and out["shut"] is True
    assert narrow == "mi"


@pytest.mark.parametrize(("key", "ident"), [("Keep Position/", "keep-position"), ("Layout/Orientation/", "layout-orientation")])
def test_the_id_of_a_submenu_row_is_its_path_in_plain_letters(key, ident):
    assert menus.submenu_id(key) == ident


def test_the_legend_leads_to_how_the_options_button_works_when_that_page_is_written(wiki, tmp_path):
    assert 'href="menu.html#choose"' not in built(wiki, tmp_path)
    (wiki / "nav.toml").write_text(NAV.replace('items = [{ page = "intro"', 'items = [{ page = "menu", ja = "メニューの使い方", en = "Menus" }, { page = "intro"'), "utf-8")
    assert 'href="menu.html#choose"' in built(wiki, tmp_path)
