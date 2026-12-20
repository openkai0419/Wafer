import json

import pytest
from wikitools import check
from wikitools.check import Finding, check_links, check_lists, check_media, check_private, check_text
from wikitools.lists import AppLists, save
from wikitools.parts import Body, Media, render_body
from wikitools.site import Site

PANELS = [{"ja": "表示", "en": "Browse", "panels": [{"page": "grid", "name": "GridViewer", "app": "GridViewer"}]}]


def site_of(html: str, title: str = "画面", lead: str = "") -> Site:
    return Site({"p": Body(title, lead, "", html, [])}, [])


def rules(findings: list[Finding]) -> set[str]:
    return {finding.rule for finding in findings}


def test_word_table_flags_forbidden_word():
    found = check_text(site_of("<p>デフォルトで開きます。</p>"), [])
    assert [(f.page, f.rule) for f in found] == [("p", "words")]


def test_word_table_flags_long_vowel_browser_but_not_browser():
    assert rules(check_text(site_of("<p>ブラウザーで開きます。</p>"), [])) == {"words"}
    assert check_text(site_of("<p>ブラウザで開きます。</p>"), []) == []


def test_sentence_may_end_with_douzo_but_not_plain_form():
    assert check_text(site_of("<p>こちらへどうぞ。</p>"), []) == []
    assert rules(check_text(site_of("<p>こちらへ送る。</p>"), [])) == {"文の終わりが「〜ます。」などでない"}


def test_stub_and_command_pages_are_not_checked():
    pages = {"stub": Body("準備中", "", "", "", []), "cmds": Body("コマンド", "", "", '<table class="cmds"><tr><td>デフォルト</td></tr></table>', [])}
    assert check_text(Site(pages, []), []) == []


def test_panel_name_needs_panel_suffix():
    assert "パネル名が「GridViewerパネル」の形でない" in rules(check_text(site_of("<p>GridViewer に表示します。</p>"), []))
    assert "パネル名が「GridViewerパネル」の形でない" not in rules(check_text(site_of("<p>GridViewerパネルに表示します。</p>"), []))


def test_panel_name_must_be_in_the_list():
    assert "一覧にないパネル名" in rules(check_text(site_of("<p>OtherViewerパネルに表示します。</p>"), PANELS))
    assert "一覧にないパネル名" not in rules(check_text(site_of("<p>GridViewerパネルに表示します。</p>"), PANELS))


def test_menu_phrase():
    wrong = '<p>メニューの <b class="path">A<i></i>B</b> を押すと、開きます。</p>'
    right = '<p>メニューの <b class="path">A<i></i>B</b> を選択すると、開きます。</p>'
    assert "メニューの案内が決まった形でない" in rules(check_text(site_of(wrong), []))
    assert "メニューの案内が決まった形でない" not in rules(check_text(site_of(right), []))


def test_menu_phrase_may_turn_an_item_off():
    off = '<p>メニューの <b class="path">A<i></i>B</b> をオフにすると、隠れます。</p>'
    assert "メニューの案内が決まった形でない" not in rules(check_text(site_of(off), []))


def test_menu_items_are_read_apart_by_the_gap_rule():
    path = '<p>メニューの <b class="path">圧縮先<i></i>ZIP ファイル</b> を選択すると、まとまります。</p>'
    joined = "<p>圧縮先ZIP ファイルにまとまります。</p>"
    assert "英数字と日本語の間に空白がない" not in rules(check_text(site_of(path), []))
    assert "英数字と日本語の間に空白がない" in rules(check_text(site_of(joined), []))


def test_menu_item_naming_a_panel_is_not_a_bare_panel_name():
    html = '<p>メニューの <b class="path">Widgets<i></i>GridViewer<i></i>Sync with FileViewer</b> を選択すると、開きます。</p>'
    assert "パネル名が「GridViewerパネル」の形でない" not in rules(check_text(site_of(html), []))


def test_english_spans_are_left_out():
    html = '<p><span lang="ja">開きます。</span><span lang="en">Open the デフォルト file and more than fifty five characters of english words.</span></p>'
    assert check_text(site_of(html), []) == []


def test_media_must_be_placed_at_its_own_size():
    media = {"shot": Media("shot", 324, 174, video=False, retina=False, themed=False)}
    same = '<img src="media/shot.webp" width="324" height="174" alt="">'
    scaled = '<img src="media/shot.webp" width="162" height="87" alt="">'
    assert check_media(site_of(same), media) == []
    assert rules(check_media(site_of(scaled), media)) == {"画像が等倍でない"}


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


def test_one_picture_clip_or_table_beside_a_heading():
    def page(md: str) -> Site:
        media = {n: Media(n, 400, 300, False, False, False) for n in "ab"}
        return Site({"p": render_body("p", f"title: 画面\n\n## 見出し {{#s}}\n\n開きます。\n\n{md}", media, {"p"})}, [])

    table = "| 種類 | 操作 |\n|---|---|\n| 画像 | 拡大 |"
    assert "1 つの見出しの右に画像・動画・表が 2 つ以上ある" in rules(check_text(page(f"{table}\n\n![説明](b)"), []))
    assert "1 つの見出しの右に画像・動画・表が 2 つ以上ある" in rules(check_text(page("![説明](a)\n\n![説明](b)"), []))
    assert "1 つの見出しの右に画像・動画・表が 2 つ以上ある" not in rules(check_text(page("![説明](a) ![説明](b)"), []))


@pytest.mark.parametrize("text", ["画像・動画などのファイルを表示します。", "今後は音声にも対応します。", "3D は対応予定です。"])
def test_the_whole_of_wafer_is_told_without_examples_or_plans(text):
    assert rules(check_text(site_of(f"<p>{text}</p>"), [])) == {"words"}
