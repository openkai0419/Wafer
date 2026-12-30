import json
from pathlib import Path

import pytest
from PIL import Image
from wikitools import check, lists
from wikitools.check import Finding, check_links, check_lists, check_media, check_private, check_text
from wikitools.lists import AppLists, save
from wikitools.parts import Body, Media, render_body
from wikitools.site import MEDIA_FILE, Site, render

REPO = Path(__file__).resolve().parents[3]

PANELS = [{"page": "grid", "app": "GridViewer"}, {"page": "folder-manager", "app": "Folder Manager"}]


def site_of(html: str, title: str = "画面", lead: str = "") -> Site:
    return Site({"p": Body(title, lead, "", html, [])}, [])


def rules(findings: list[Finding]) -> set[str]:
    return {finding.rule for finding in findings}


def test_stub_pages_are_not_checked():
    assert check_text(Site({"stub": Body("準備中", "", "", "", [])}, []), []) == []


def test_panel_name_must_be_in_the_list():
    assert "一覧にないパネル名" in rules(check_text(site_of("<p>OtherViewer Panel に表示します。</p>"), PANELS))
    assert "一覧にないパネル名" not in rules(check_text(site_of("<p>GridViewer Panel に表示します。</p>"), PANELS))


def test_a_panel_name_is_written_as_the_app_writes_it_spaces_and_all():
    assert check_text(site_of("<p>Folder Manager Panel に表示します。</p>"), PANELS) == []
    assert "一覧にないパネル名" in rules(check_text(site_of("<p>FolderManager Panel に表示します。</p>"), PANELS))


def test_a_command_name_with_panel_in_it_is_not_a_panel_name():
    html = '<p>Panel Menu の <a href="commands-panel.html#panel.reset_layout"><strong>Reset Panel Layout</strong></a> をクリックします。</p>'
    assert "一覧にないパネル名" not in rules(check_text(site_of(html), PANELS))
    assert "一覧にないパネル名" in rules(check_text(site_of("<p><strong>Reset Panel Layout</strong> をクリックします。</p>"), PANELS))


def test_a_name_with_the_japanese_word_after_it_is_stopped():
    for old in ("GridViewerパネルに表示します。", "「Widgets › GridViewer のコマンド」をご覧ください。", "Panel メニューの順です。", "**Order** タブで選択します。", "AutoScroll コマンドを実行します。"):
        assert rules(check_text(site_of(f"<p>{old}</p>"), PANELS)) == {check.RULE_JAPANESE_SUFFIX}, old
    for plain in ("Widgets › Video (Viewer) Plugin のコマンドで操作できます。", "3. メニューの項目を選択します。", "パネルを開きます。"):
        assert check_text(site_of(f"<p>{plain}</p>"), PANELS) == [], plain


def test_english_spans_are_left_out():
    html = '<p><span lang="ja">GridViewer Panel で開きます。</span><span lang="en">Opens in the GridView Panel.</span></p>'
    assert "一覧にないパネル名" not in rules(check_text(site_of(html), PANELS))


def picture(path: Path, size=(324, 174)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size).save(path)


def test_media_must_be_placed_at_its_own_size(tmp_path):
    picture(tmp_path / "media" / "shot.webp")
    same = '<img src="media/shot.webp" width="324" height="174" alt="">'
    scaled = '<img src="media/shot.webp" width="162" height="87" alt="">'
    assert check_media(site_of(same), tmp_path) == []
    assert rules(check_media(site_of(scaled), tmp_path)) == {"画像が等倍でない"}


@pytest.fixture(scope="module")
def real_site() -> Site:
    return render(REPO / "_wiki", version="test")


def mirror_media(root: Path) -> Path:
    """The real media folder with every file but the dark pictures (whose sizes the check reads) left empty."""
    (root / "media").mkdir(parents=True)
    for path in (REPO / "_wiki" / "media").iterdir():
        match = MEDIA_FILE.fullmatch(path.name)
        dark = match and match["ext"] == "webp" and not match["light"] and not match["retina"]
        (root / "media" / path.name).write_bytes(path.read_bytes() if dark else b"")
    return root


def test_every_file_the_pages_load_is_in_media(real_site):
    assert check_media(real_site, REPO / "_wiki") == []


@pytest.mark.parametrize("variant", ["-light@2x.webp", "@2x.webp", "-light.webp", "-light.mp4"])
def test_a_missing_variant_of_a_placed_media_is_found(real_site, tmp_path, variant):
    pages = "".join(body.html for body in real_site.pages.values())
    names = sorted(path.name for path in (REPO / "_wiki" / "media").iterdir())
    bases = [name.removesuffix(variant) for name in names if name.endswith(variant) and "-light" not in name.removesuffix(variant)]
    base = next(b for b in bases if f'"media/{b}.' in pages and (variant != "-light.webp" or f"{b}.mp4" in names))
    root = mirror_media(tmp_path / "_wiki")
    assert check_media(real_site, root) == []
    (root / "media" / f"{base}{variant}").unlink()
    assert {(f.rule, f.text) for f in check_media(real_site, root)} == {("載せた画像・動画が media にない", f"media/{base}{variant}")}


def test_a_themed_name_with_capitals_digits_and_hyphens_has_light_variants(tmp_path):
    picture(tmp_path / "media" / "layout_2x2-Wide.webp")
    (tmp_path / "media" / "layout_2x2-Wide@2x.webp").write_bytes(b"")
    themed = '<img data-themed src="media/layout_2x2-Wide.webp" srcset="media/layout_2x2-Wide@2x.webp 2x" width="324" height="174" alt="">'
    found = [f.text for f in check_media(site_of(themed), tmp_path)]
    assert found == ["media/layout_2x2-Wide-light.webp", "media/layout_2x2-Wide-light@2x.webp"]


def test_an_empty_media_file_is_found(tmp_path):
    picture(tmp_path / "media" / "shot.webp")
    (tmp_path / "media" / "shot@2x.webp").write_bytes(b"")
    assert check.check_empty_media(tmp_path) == [Finding("media", "空の画像・動画", "shot@2x.webp")]


def test_no_media_file_is_empty():
    assert check.check_empty_media(REPO / "_wiki") == []


def test_the_theme_switch_renames_media_as_the_check_does():
    script = (REPO / "_wiki" / "theme" / "wiki.js").read_text("utf-8")
    assert f"/{check.LIGHT_NAME.pattern}/g" in script


def test_private_path_in_shot_record(tmp_path):
    (tmp_path / "shots").mkdir()
    (tmp_path / "shots" / "x.json").write_text(json.dumps({"path": "C:/Users/someone/pictures"}), encoding="utf-8")
    (tmp_path / "shots" / "clean.json").write_text(json.dumps({"path": "D:/pictures"}), encoding="utf-8")
    assert [(f.page, f.rule) for f in check_private(tmp_path)] == [("x", "個人の情報が含まれている")]


def test_user_name_in_page_text(tmp_path, monkeypatch):
    monkeypatch.setattr(check.os, "getlogin", lambda: "tester9")
    pages = tmp_path / "pages" / "ja"
    pages.mkdir(parents=True)
    (pages / "a.md").write_text("title: a\n\nsaved by Tester9 here\n", encoding="utf-8")
    (pages / "b.md").write_text("title: b\n\nnothing\n", encoding="utf-8")
    assert [f.page for f in check_private(tmp_path)] == ["a"]


def test_user_path_in_a_command_description(tmp_path):
    commands = tmp_path / "lists" / "commands"
    commands.mkdir(parents=True)
    (commands / "file.toml").write_text('ja = "C:/Users/someone/pictures を開く"\n', encoding="utf-8")
    (commands / "query.toml").write_text('ja = "D:/pictures を開く"\n', encoding="utf-8")
    assert [f.page for f in check_private(tmp_path)] == ["file"]


def test_missing_list_items_are_findings(tmp_path):
    (tmp_path / "nav.toml").write_text('[[group]]\nja = "使い方"\nen = "Guide"\nitems = [{ page = "intro", ja = "はじめに", en = "Start" }]\n', encoding="utf-8")
    save(tmp_path, AppLists([], [{"id": "Pad View"}], [], []))
    assert [f.text for f in check_lists(tmp_path)] == ["panel Pad View"]


def test_link_fragment_must_exist_in_the_target_page():
    pages = {
        "a": Body("A", "", "", '<p><a href="b.html#here">良い</a>です。<a href="b.html#gone">悪い</a>です。<a href="b.html">全体</a>です。</p>', []),
        "b": Body("B", "", "", '<section id="here"><h2>ここ</h2></section>', []),
    }
    assert [(f.page, f.rule, f.text) for f in check_text(Site(pages, []), [])] == [("a", "リンク切れ", "b.html#gone")]


def test_link_to_a_dotted_row_id_is_checked():
    written = render_body("a", "title: A\n\n## S {#s}\n\n[良い](b.md#grid.row)です。[悪い](b.md#grid.gone)です。\n", {}, {"a", "b"})
    pages = {"a": written, "b": Body("B", "", "", '<table><tr id="grid.row"><th>x</th></tr></table>', [])}
    assert [(f.page, f.text) for f in check_links(Site(pages, []))] == [("a", "b.html#grid.gone")]


def test_the_theme_ids_are_read_from_the_template(tmp_path):
    (tmp_path / "theme").mkdir()
    (tmp_path / "theme" / "template.html").write_text('<div id="search" data-id="no"><input id="q"></div><main id="top">{{main}}</main>', "utf-8")
    assert check.theme_ids(tmp_path) == {"search", "q", "top"}


def test_the_real_template_gives_the_search_box_its_id():
    assert "search" in check.theme_ids(REPO / "_wiki")


def test_an_id_of_a_page_the_same_as_a_theme_id_is_found(tmp_path):
    (tmp_path / "theme").mkdir()
    (tmp_path / "theme" / "template.html").write_text('<div id="search"></div><nav id="nav"></nav>{{main}}', "utf-8")
    written = render_body("a", "title: A\n\n## 文字で検索する {#search}\n\n本文です。\n\n## 文字 {#text}\n\n本文です。\n", {}, {"a"})
    rows = Body("B", "", "", '<table><tr id="nav"><th>x</th></tr></table>', [])
    found = check.check_theme_ids(Site({"a": written, "b": rows}, []), tmp_path)
    assert [(f.page, f.rule, f.text) for f in found] == [("a", check.RULE_THEME_ID, "#search"), ("b", check.RULE_THEME_ID, "#nav")]


def test_no_page_takes_a_theme_id(real_site):
    assert check.check_theme_ids(real_site, REPO / "_wiki") == []


def test_one_picture_or_clip_beside_the_text_of_a_heading():
    def found(md: str, heading: str = "{#s}", text: str = "開きます。") -> bool:
        media = {n: Media(n, 400, 300, False, False, False) for n in "ab"}
        site = Site({"p": render_body("p", f"title: 画面\n\n## 見出し {heading}\n\n{text}\n\n{md}", media, {"p"})}, [])
        return "文章の右に画像・動画が 2 つ以上並ぶ" in rules(check_text(site, []))

    table = "| 種類 | 操作 |\n|---|---|\n| 画像 | 拡大 |"
    two = "![説明](a)\n\n![説明](b)"
    assert found(two)
    assert not found("![説明](a) ![説明](b)")
    assert not found(f"{table}\n\n![説明](b)")
    assert not found(two, heading="{#s .stack}")
    assert not found(two, text="※ 補足です。")


def chromium(playwright):
    try:
        return playwright.chromium.launch(args=[check.READ_STYLESHEETS])
    except Exception as exc:
        pytest.skip(f"no Chromium: {exc}")


@pytest.mark.parametrize(("text", "readable"), [("#3c3f45", True), ("#d0d2d6", False)])
def test_contrast_reads_a_background_mixed_with_color_mix(tmp_path, text, readable):
    playwright = pytest.importorskip("playwright.sync_api")
    page_file = tmp_path / "p.html"
    style = f"background: color-mix(in srgb, #f1f2f4 55%, #d8dce3); color: {text}; font: 400 15px sans-serif"
    page_file.write_text(f'<!DOCTYPE html><body style="background:#fbfbfc"><div style="{style}">文字</div></body>', "utf-8")
    with playwright.sync_playwright() as p:
        browser = chromium(p)
        page = browser.new_page()
        page.goto(page_file.as_uri())
        found = [why for why, _ in page.evaluate(check.LOOK)]
        browser.close()
    assert ("文字が背景に対して読みにくい" not in found) is readable


MENU_APP = AppLists(
    commands=[{"id": "grid.reset", "display": "Reset Scale"}, {"id": "webui.restart", "display": "Restart WebUI"}, {"id": "tray.quit", "display": "Quit Tray"}],
    panels=[],
    plugins=[],
    extensions=[],
    menus=[
        {"menu": "", "kind": "submenu", "name": "Widgets"},
        {"menu": "Widgets", "kind": "submenu", "name": "GridViewer"},
        {"menu": "Widgets/GridViewer", "kind": "command", "id": "grid.reset"},
    ],
    webui_menus=[
        {"menu": "", "kind": "submenu", "name": "Process"},
        {"menu": "Process", "kind": "command", "id": "webui.restart"},
    ],
    tray_menus=[
        {"menu": "", "kind": "submenu", "name": "Process"},
        {"menu": "Process", "kind": "command", "id": "tray.quit"},
    ],
)


def path_page(*names: str) -> Site:
    inner = "".join(f"<span>{name}<i></i></span>" for name in names[:-1]) + f"<span>{names[-1]}</span>"
    return site_of(f'<p>メニューの <b class="path">{inner}</b> を選択すると戻ります。</p>')


@pytest.mark.parametrize(
    ("names", "flagged"),
    [
        (("Widgets", "GridViewer", "Reset Scale"), False),
        (("Widgets", "GridViewer"), False),
        (("Widgets", "GridViewer", "サイズを戻す"), True),
        (("Widgets", "Grid Viewer"), True),
        (("圧縮先...", "ZIP ファイル"), False),
        (("Process", "Restart WebUI"), False),
        (("Process", "Restart Web"), True),
        (("Process", "Quit Tray"), False),
    ],
)
def test_a_menu_path_starting_at_an_app_menu_names_its_items_as_the_app_shows_them(names, flagged):
    found = check.check_menu_names(path_page(*names), MENU_APP)
    assert [(f.rule, f.text) for f in found] == ([(check.RULE_MENU_NAME, " › ".join(names))] if flagged else [])


MOUSE_HOVER = """(e) => {
  const probe = document.createElement('i'); document.body.append(probe);
  const tone = (v) => { probe.style.color = `var(--${v})`; return getComputedStyle(probe).color; };
  const wanted = tone(e.matches('.cards a, .brand, #nav .page > a') && !e.matches('.toc a') ? 'blue' : 'green'); probe.remove();
  const words = [...e.querySelectorAll('*'), e].filter((x) => x.checkVisibility() && [...x.childNodes].some((n) => n.nodeType === 3 && n.data.trim()));
  return [words.filter((x) => getComputedStyle(x).color !== wanted).map((x) => x.textContent), getComputedStyle(e).backgroundColor];
}"""
HOVER_PAGE = """<!DOCTYPE html><html><head><link rel="stylesheet" href="p.css"></head><body>
<a class="brand" href="#">Wafer</a>
<nav id="nav"><details open><summary>フォルダ</summary><div class="page"><a href="#">ページ</a></div><div class="toc"><a href="#">見出し</a><a class="dim" href="#">暗い見出し</a></div></details></nav>
<main>
<div class="cards"><a href="#"><b>青い札</b><span>説明</span></a><a class="fill" href="#"><b>地が変わる札</b></a></div>
<button>押す</button><button class="stuck">変わらない</button>
<div class="wrap"><button class="by-parent">親で変わる</button></div>
<div class="opts"><label><input type="radio" name="o"><span>選ぶ</span></label><label class="cover"><input type="radio" name="o"><span>上の部品</span></label></div>
<div style="height: 1600px"></div><button class="far">遠い</button>
</main></body></html>"""
HOVER_CSS = """:root { --blue: rgb(0, 0, 255); --green: rgb(0, 128, 0); }
body { color: rgb(20, 20, 20); }
.opts label { position: relative; display: block; } .opts input { position: absolute; inset: 0; opacity: 0; }
:is(button, summary, .opts label, #nav .toc a):hover, :is(button, summary, .opts label, #nav .toc a):hover * { color: var(--green); }
:is(.cards a, .brand, #nav .page > a):hover, :is(.cards a, .brand, #nav .page > a):hover * { color: var(--blue); }
@media (min-width: 1px) { #nav .toc a.dim:hover { color: rgb(90, 90, 90); } }
.cards a.fill:hover { background: rgb(200, 0, 0); }
button.stuck:not(:hover) { color: rgb(1, 1, 1) !important; } button.stuck:hover { color: rgb(2, 2, 2) !important; }
.by-parent:hover { color: rgb(3, 3, 3) !important; } .wrap:hover .by-parent { color: var(--green) !important; }
.opts label.cover input:hover + span { color: rgb(4, 4, 4) !important; }
"""


def test_hovering_every_part_in_one_call_finds_what_a_mouse_finds(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    (tmp_path / "p.css").write_text(HOVER_CSS, "utf-8")
    (tmp_path / "p.html").write_text(HOVER_PAGE, "utf-8")
    with playwright.sync_playwright() as p:
        browser = chromium(p)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto((tmp_path / "p.html").as_uri())
        page.mouse.move(1438, 890)
        found = check.hover_findings(page, "p")
        mouse = []
        for element in page.query_selector_all(check.PRESS):
            if element.is_visible():
                still = element.evaluate("(e) => getComputedStyle(e).backgroundColor")
                element.hover()
                unchanged, ground = element.evaluate(MOUSE_HOVER)
                mouse += [Finding("p", check.RULE_HOVER_COLOR, text.strip()[:60]) for text in unchanged]
                mouse += [Finding("p", check.RULE_HOVER_GROUND, element.inner_text()[:40])] if ground != still else []
        browser.close()
    assert found == mouse
    assert {(f.rule, f.text) for f in found} == {
        (check.RULE_HOVER_COLOR, "暗い見出し"),
        (check.RULE_HOVER_COLOR, "変わらない"),
        (check.RULE_HOVER_COLOR, "上の部品"),
        (check.RULE_HOVER_GROUND, "地が変わる札"),
    }


def test_the_light_theme_switched_in_place_finds_what_a_fresh_load_finds(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    theme = REPO / "_wiki" / "theme"
    (tmp_path / "wiki.js").write_text((theme / "wiki.js").read_text("utf-8"), "utf-8")
    light_only = '[data-theme="light"] main p { color: #eee; } [data-theme="light"] main summary:hover { color: var(--blue) !important; }'
    (tmp_path / "wiki.css").write_text((theme / "wiki.css").read_text("utf-8") + light_only, "utf-8")
    (tmp_path / "search-index.js").write_text("window.WIKI_INDEX=[]", "utf-8")
    (tmp_path / "media").mkdir()
    for icon in ("icon.png", "icon@2x.png"):
        (tmp_path / "media" / icon).write_bytes((REPO / "_wiki" / "media" / icon).read_bytes())
    Image.new("RGB", (40, 20)).save(tmp_path / "media" / "a.webp")
    (tmp_path / "media" / "a-light.webp").write_bytes(b"broken")
    main = '<section><h2>見出し</h2><p>本文です。</p><figure class="shot"><img src="media/a.webp" data-themed alt="図" width="40" height="20"></figure></section><details><summary>開く</summary><p>中です。</p></details>'
    html = (theme / "template.html").read_text("utf-8")
    for field, value in {"title": "p", "nav": "", "crumb": "", "main": main, "version": "test"}.items():
        html = html.replace(f"{{{{{field}}}}}", value)
    (tmp_path / "p.html").write_text(html, "utf-8")
    in_place = check.check_browser(tmp_path)
    fresh = []
    with playwright.sync_playwright() as p:
        browser = chromium(p)
        page = browser.new_page()
        for width in check.VIEWPORT_WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            for name in check.THEMES:
                page.goto((tmp_path / "p.html").as_uri())
                page.evaluate(f"setTheme('{name}'); document.querySelectorAll('main details').forEach((d) => {{ d.open = true; }})")
                page.mouse.move(width - 2, 890)
                page.wait_for_timeout(80)
                fresh += [Finding("p", why, f"{width} {name}: {what}") for why, what in page.evaluate(check.LOOK)]
                fresh += [Finding("p", check.RULE_BROKEN_IMAGE, f"{width} {name}: {src}") for src in page.evaluate(check.BROKEN_IMAGES)]
                if width == check.HOVER_WIDTH:
                    fresh += check.hover_findings(page, f"p {name}")
        browser.close()
    assert set(in_place) == set(fresh)
    assert {f.rule for f in in_place if " light" in f.text or f.page.endswith("light")} >= {check.RULE_BROKEN_IMAGE, "文字が背景に対して読みにくい", check.RULE_HOVER_COLOR}
    assert not [f for f in in_place if "dark" in f.text or f.page.endswith("dark")]


def test_the_browser_opens_only_the_pages_it_is_given(tmp_path):
    pytest.importorskip("playwright.sync_api")
    theme = REPO / "_wiki" / "theme"
    for name in ("wiki.js", "wiki.css"):
        (tmp_path / name).write_text((theme / name).read_text("utf-8"), "utf-8")
    (tmp_path / "search-index.js").write_text("window.WIKI_INDEX=[]", "utf-8")
    (tmp_path / "media").mkdir()
    for icon in ("icon.png", "icon@2x.png"):
        (tmp_path / "media" / icon).write_bytes((REPO / "_wiki" / "media" / icon).read_bytes())
    main = '<section><h2>見出し</h2><p>本文です。</p><figure class="shot"><img src="media/gone.webp" alt="図" width="40" height="20"></figure></section>'
    for page in ("p", "q"):
        html = (theme / "template.html").read_text("utf-8")
        for field, value in {"title": page, "nav": "", "crumb": "", "main": main, "version": "test"}.items():
            html = html.replace(f"{{{{{field}}}}}", value)
        (tmp_path / f"{page}.html").write_text(html, "utf-8")
    assert {f.page for f in check.check_browser(tmp_path, {"q"}) if f.rule == check.RULE_BROKEN_IMAGE} == {"q"}


def plugin_page(text: str) -> Site:
    body = render_body("extension-pack", "title: pack\n\n" + text, {}, {"extension-pack"})
    return Site({"extension-pack": body}, [])


def app_of(plugins: list[dict]) -> AppLists:
    return AppLists(commands=[], panels=[], plugins=plugins, extensions=["pack"], menus=[])


def test_an_extension_page_shows_the_apps_plugins_with_their_defaults_in_the_order_of_the_types():
    site = plugin_page(
        '## ViewerPlugin {#viewer}\n\n### shown {#viewer-shown data-default="オン"}\n\n#### 概要 {#a}\n\n加えます。\n\n'
        '## GridPlugin {#grid}\n\n### clip {#grid-clip data-default="オン"}\n\n#### 概要 {#b}\n\n加えます。\n\n'
        '### gone {#grid-gone data-default="オン"}\n\n#### 概要 {#c}\n\n加えます。\n'
    )
    app = app_of(
        [
            {"kind": "viewer", "name": "shown", "extension": "pack", "enabled": True},
            {"kind": "grid", "name": "clip", "extension": "pack", "enabled": False},
            {"kind": "grid", "name": "left", "extension": "pack", "enabled": True},
        ]
    )
    found = {(f.rule, f.text) for f in check.check_plugins(site, app)}
    assert found == {
        (check.RULE_PLUGIN_DEFAULT, "grid clip: オン → オフ"),
        (check.RULE_PLUGIN_EXTRA, "grid gone"),
        (check.RULE_PLUGIN_MISSING, "grid left"),
        (check.RULE_KIND_ORDER, "ViewerPlugin → GridPlugin"),
    }


def test_a_link_within_the_page_needs_its_target():
    site = site_of('<section id="here"><h2>H</h2><p><a href="#here">こちら</a>と<a href="#gone">そちら</a>です。</p></section>')
    assert [(f.rule, f.text) for f in check_links(site)] == [(check.RULE_LOCAL_LINK, "#gone")]


STILL = '<figure class="shot"><img src="media/a.webp" alt="図" width="40" height="20"></figure>'
CLIP = '<figure class="shot"><video src="media/a.mp4" poster="media/a.webp" width="40" height="20"></video></figure>'


@pytest.mark.parametrize("text", ["カーソルを合わせると、そのセルの中で再生が始まります。", "ホイールクリックで自動スクロールします。", "アニメーションが繰り返されます。"])
def test_a_still_beside_a_text_of_motion_is_told_without_failing(text):
    found = check_text(site_of(f'<section id="s"><h2>見出し</h2><p>{text}</p>{STILL}</section>'), [])
    assert [(f.rule, f.text.split(":")[0], f.fails) for f in found] == [("動きを説明する見出しの横が静止画", "#s", False)]


def test_a_plugin_item_is_read_by_its_own_text_and_named_by_its_item():
    item = f'<div class="item" id="grid-video-summary"><h4>概要</h4><div class="body"><p>選択すると再生が始まります。</p>{STILL}</div></div>'
    found = check_text(site_of(f'<section class="plugin" id="grid-video"><h3>video</h3>{item}</section>'), [])
    assert [f.text for f in found] == ["#grid-video-summary: 再生が始ま"]


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("カーソルを合わせると、そのセルの中で再生が始まります。", CLIP),
        ("自動で再生する条件を変更できます。", STILL),
        ("アニメーション画像を表示します。", STILL),
        ("新しいデータベースが追加され、表示が切り替わります。", STILL),
    ],
)
def test_a_clip_or_a_text_without_motion_passes(text, shown):
    assert check_text(site_of(f'<section id="s"><h2>見出し</h2><p>{text}</p>{shown}</section>'), []) == []


def test_a_table_of_extensions_follows_the_contents():
    def table(*names: str) -> str:
        rows = "".join(f'<tr><th scope="row"><a href="extension-{n}.html">{n}</a></th><td><a href="extension-zip.html">zip</a></td></tr>' for n in names)
        return f"<table><tr><th>拡張機能</th><th>機能</th></tr>{rows}</table>"

    assert check.check_extension_order("p", Body("t", "", "", table("zip", "exiftool", "additional_layout"), [])) == []
    found = check.check_extension_order("p", Body("t", "", "", table("exiftool", "zip"), []))
    assert found == [Finding("p", check.RULE_EXTENSION_ORDER, "exiftool → zip")]


def test_a_related_card_needs_one_back_unless_the_page_is_not_written(tmp_path):
    def page(name: str, links: list[str], stub: bool = False) -> None:
        cards = "".join(f'<li><a href="{link}.html"><b>x</b></a></li>' for link in links)
        lead = "このページは準備中です。" if stub else "書いた"
        (tmp_path / f"{name}.html").write_text(f'<main><p class="lead">{lead}</p><div class="cards related" data-noindex><ul>{cards}</ul></div></main>', encoding="utf-8")

    page("panel-a", ["commands-a", "extension-x"])
    page("commands-a", ["panel-a"])
    page("extension-x", [], stub=True)
    page("panel-b", ["commands-b"])
    page("commands-b", [])
    assert check.check_related(tmp_path) == [Finding("panel-b", check.RULE_RELATED_ONE_WAY, "→ commands-b")]
