import codecs
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image
from wikitools.parts import WikiError
from wikitools import site
from wikitools.site import build, scan_media

REPO = Path(__file__).resolve().parents[3]
NAV = """
[[group]]
ja = "使い方"
en = "Guide"
items = [
  { page = "intro", ja = "はじめに", en = "Getting started" },
  { ja = "ここ", en = "Here", items = [{ page = "view", ja = "表示", en = "Browse" }] },
  { page = "later", ja = "あとで", en = "Later" },
]

[[group]]
ja = "一覧"
en = "Reference"
items = [{ ja = "コマンド", en = "Commands", from = "lists:commands" }]
"""
INTRO = """title: はじめに
lead: 最初のページです。
alias: 入門

## 始める {#start data-alias="スタート"}

本文です。[表示](view.md#show)

![図](shot)
"""
VIEW = """title: 画像の表示
lead: 表示します。

## 開く {#show}

ここで開きます。
"""


def image(path: Path, size=(324, 174)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size).save(path)


@pytest.fixture
def wiki(tmp_path):
    root = tmp_path / "_wiki"
    (root / "pages" / "ja").mkdir(parents=True)
    (root / "theme").mkdir()
    (root / "nav.toml").write_text(NAV, encoding="utf-8")
    (root / "pages" / "ja" / "intro.md").write_text(INTRO, encoding="utf-8")
    (root / "pages" / "ja" / "view.md").write_text(VIEW, encoding="utf-8")
    template = (REPO / "_wiki" / "theme" / "template.html").read_text("utf-8")
    (root / "theme" / "template.html").write_text(template, encoding="utf-8")
    (root / "theme" / "wiki.css").write_text("body{}", encoding="utf-8")
    image(root / "media" / "shot.webp")
    return root


def test_build_writes_every_nav_page_and_index_html(wiki, tmp_path):
    out = tmp_path / "site"
    site = build(wiki, out)
    for name in ("intro", "view", "later"):
        assert (out / f"{name}.html").is_file()
    assert (out / "search-index.js").is_file()
    assert (out / "wiki.css").is_file()
    assert (out / "media" / "shot.webp").is_file()
    assert set(site.pages) == {"intro", "view", "later"}


def test_build_replaces_the_previous_output(wiki, tmp_path):
    out = tmp_path / "site"
    build(wiki, out)
    (out / "old.html").write_text("x", encoding="utf-8")
    build(wiki, out)
    assert not (out / "old.html").exists()


def test_index_html_is_intro(wiki, tmp_path):
    out = tmp_path / "site"
    build(wiki, out)
    html = (out / "index.html").read_text("utf-8")
    assert html == (out / "intro.html").read_text("utf-8")
    assert "<h1>はじめに</h1>" in html and '<p class="lead">最初のページです。</p>' in html
    assert 'href="view.html#show"' in html


def test_current_page_shows_its_headings_in_nav(wiki, tmp_path):
    out = tmp_path / "site"
    build(wiki, out)
    html = (out / "intro.html").read_text("utf-8")
    assert 'class="page here"' in html
    assert '<ul class="toc"><li><a href="#start">始める</a></li></ul>' in html
    other = (out / "view.html").read_text("utf-8")
    assert '<a href="#start">' not in other
    assert "<details open>" in other
    assert "<details open>" not in html


def test_empty_list_folder_is_left_out_of_nav(wiki, tmp_path):
    out = tmp_path / "site"
    build(wiki, out)
    assert "コマンド" not in (out / "intro.html").read_text("utf-8")


def test_media_size_follows_the_file(wiki, tmp_path):
    out = tmp_path / "site"
    build(wiki, out)
    assert 'width="324" height="174"' in (out / "intro.html").read_text("utf-8")
    image(wiki / "media" / "shot.webp", (400, 200))
    build(wiki, out)
    assert 'width="400" height="200"' in (out / "intro.html").read_text("utf-8")


def test_scan_media_reads_variants_from_file_names(tmp_path):
    image(tmp_path / "a.webp")
    image(tmp_path / "a@2x.webp", (648, 348))
    image(tmp_path / "a-light.webp")
    image(tmp_path / "clip.webp", (790, 606))
    (tmp_path / "clip.mp4").write_bytes(b"")
    found = scan_media(tmp_path)
    assert (found["a"].width, found["a"].height) == (324, 174)
    assert (found["a"].retina, found["a"].themed, found["a"].video) == (True, True, False)
    assert (found["clip"].video, found["clip"].retina, found["clip"].themed) == (True, False, False)
    assert (found["clip"].width, found["clip"].height) == (395, 303)


def test_pages_and_nav_saved_with_a_bom_are_read(wiki, tmp_path):
    for path in (wiki / "nav.toml", wiki / "pages" / "ja" / "intro.md"):
        path.write_bytes(codecs.BOM_UTF8 + path.read_bytes())
    site = build(wiki, tmp_path / "site")
    assert site.pages["intro"].title == "はじめに"
    assert "<h1>はじめに</h1>" in (tmp_path / "site" / "intro.html").read_text("utf-8")


def test_search_index_has_one_row_per_section(wiki, tmp_path):
    site = build(wiki, tmp_path / "site")
    rows = [r for r in site.index if r["u"].startswith("intro.html")]
    assert [r["u"] for r in rows] == ["intro.html", "intro.html#start"]
    assert rows[0]["a"] == "入門"
    assert rows[1]["a"] == "スタート"
    assert rows[1]["h"] == ["始める", "始める"]
    assert "本文です。" in rows[1]["t"][0]
    assert rows[1]["p"] == ["はじめに", "Getting started"]
    script = (tmp_path / "site" / "search-index.js").read_text("utf-8")
    assert json.loads(script.removeprefix("window.WIKI_INDEX=")) == site.index


def test_unwritten_page_is_a_stub_and_not_indexed(wiki, tmp_path):
    site = build(wiki, tmp_path / "site")
    html = (tmp_path / "site" / "later.html").read_text("utf-8")
    assert "このページは準備中です。" in html and '<h1><span lang="ja">あとで</span>' in html
    assert not [r for r in site.index if r["u"].startswith("later.html")]


PAGER_LINK = re.compile(r'<a href="([\w-]+)\.html" rel="(prev|next)">')


def pager_of(out: Path, page: str) -> dict[str, str]:
    """rel -> the page the pager at the foot of `page` leads to."""
    return {rel: target for target, rel in PAGER_LINK.findall((out / f"{page}.html").read_text("utf-8"))}


def test_pager_follows_the_contents_across_folders(wiki, tmp_path):
    (wiki / "pages" / "ja" / "later.md").write_text("title: あとで\n", encoding="utf-8")
    out = tmp_path / "site"
    build(wiki, out)
    assert pager_of(out, "intro") == {"next": "view"}
    assert pager_of(out, "view") == {"prev": "intro", "next": "later"}
    assert pager_of(out, "later") == {"prev": "view"}


def test_pager_passes_over_unwritten_pages_and_still_shows_on_them(wiki, tmp_path):
    (wiki / "pages" / "ja" / "view.md").unlink()
    (wiki / "pages" / "ja" / "later.md").write_text("title: あとで\n", encoding="utf-8")
    out = tmp_path / "site"
    build(wiki, out)
    assert pager_of(out, "intro") == {"next": "later"}
    assert pager_of(out, "later") == {"prev": "intro"}
    assert pager_of(out, "view") == {"prev": "intro", "next": "later"}


def test_pager_names_the_page_and_stays_out_of_the_search(wiki, tmp_path):
    out = tmp_path / "site"
    site = build(wiki, out)
    html = (out / "view.html").read_text("utf-8")
    assert '<a href="intro.html" rel="prev"><b><span lang="ja">前のページ</span><span lang="en">Previous</span></b><span><span lang="ja">はじめに</span>' in html
    assert not [r for r in site.index if "前のページ" in r["t"][0] or "次のページ" in r["t"][0]]


def test_unknown_link_target_stops_the_build(wiki, tmp_path):
    (wiki / "pages" / "ja" / "view.md").write_text(VIEW + "\n[x](nowhere.md)\n", encoding="utf-8")
    with pytest.raises(WikiError, match=r"view:\d+:"):
        build(wiki, tmp_path / "site")


def run_cli(*args):
    return subprocess.run([sys.executable, str(REPO / "scripts" / "wiki.py"), *args], capture_output=True, text=True, encoding="utf-8")


def test_cli_build_reports_wiki_error_with_exit_1(wiki, tmp_path):
    (wiki / "pages" / "ja" / "view.md").write_text(VIEW + "\n[x](nowhere.md)\n", encoding="utf-8")
    result = run_cli("build", "--root", str(wiki), "--out", str(tmp_path / "site"))
    assert result.returncode == 1
    assert result.stderr.startswith("view:") and "nowhere" in result.stderr
    assert "Traceback" not in result.stderr


def test_cli_build_succeeds_with_exit_0(wiki, tmp_path):
    result = run_cli("build", "--root", str(wiki), "--out", str(tmp_path / "site"))
    assert result.returncode == 0
    assert (tmp_path / "site" / "index.html").is_file()


def test_footer_shows_the_given_version(wiki, tmp_path):
    build(wiki, tmp_path / "site", version="1.2.3")
    assert "<footer>Wafer v1.2.3</footer>" in (tmp_path / "site" / "intro.html").read_text("utf-8")


@pytest.mark.parametrize("version", ["1.2.3", "1.2.3.dev1+g0123abc"])
def test_footer_shows_the_release_on_a_commit_after_its_tag(wiki, tmp_path, monkeypatch, version):
    monkeypatch.setattr("wafer.__version__", version)
    build(wiki, tmp_path / "site")
    assert "<footer>Wafer v1.2.3</footer>" in (tmp_path / "site" / "intro.html").read_text("utf-8")


def test_page_file_missing_from_nav_stops_the_build(wiki, tmp_path):
    (wiki / "pages" / "ja" / "foo.md").write_text(VIEW, encoding="utf-8")
    with pytest.raises(WikiError, match="pages/ja/foo.md is not listed in nav.toml"):
        build(wiki, tmp_path / "site")


def test_out_containing_the_wiki_is_refused(wiki):
    with pytest.raises(WikiError, match="contains"):
        build(wiki, wiki.parent)
    assert (wiki / "nav.toml").is_file()


def test_foreign_non_empty_out_is_refused_and_kept(wiki, tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    (out / "mine.txt").write_text("x", encoding="utf-8")
    with pytest.raises(WikiError, match="not made by build"):
        build(wiki, out)
    assert (out / "mine.txt").is_file()


def snapshot(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr(site, "SWAP_WAIT", 0)


def test_a_held_site_is_kept_whole_and_the_next_build_replaces_it(wiki, tmp_path, monkeypatch, no_wait):
    out = tmp_path / "site"
    build(wiki, out)
    before = snapshot(out)
    real = os.replace

    def held(src, dst):
        if Path(src) == out.resolve():
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real(src, dst)

    monkeypatch.setattr(os, "replace", held)
    with pytest.raises(WikiError, match="in use"):
        build(wiki, out, version="2")
    assert snapshot(out) == before
    monkeypatch.setattr(os, "replace", real)
    build(wiki, out, version="2")
    assert "Wafer v2" in (out / "intro.html").read_text("utf-8")


def test_an_interrupted_delete_of_the_old_site_does_not_block_later_builds(wiki, tmp_path, monkeypatch):
    out = tmp_path / "site"
    build(wiki, out)
    real = shutil.rmtree

    def interrupted(path, *args, **kwargs):
        path = Path(path)
        (path / site.BUILD_MARKER).unlink()
        (path / "view.html").unlink()
        if kwargs.get("ignore_errors"):
            return
        raise PermissionError(32, "The process cannot access the file because it is being used by another process")

    monkeypatch.setattr(shutil, "rmtree", interrupted)
    build(wiki, out, version="2")
    assert "Wafer v2" in (out / "intro.html").read_text("utf-8")
    monkeypatch.setattr(shutil, "rmtree", real)
    build(wiki, out, version="3")
    assert "Wafer v3" in (out / "intro.html").read_text("utf-8")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["_wiki", "site"]


def test_a_failed_build_keeps_the_previous_site(wiki, tmp_path):
    out = tmp_path / "site"
    build(wiki, out)
    before = snapshot(out)
    template = wiki / "theme" / "template.html"
    template.write_text(template.read_text("utf-8").replace("{{title}}", "{{titel}}"), encoding="utf-8")
    with pytest.raises(WikiError, match="titel"):
        build(wiki, out, version="2")
    assert snapshot(out) == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["_wiki", "site"]


def test_search_engines_get_the_name_the_lead_and_one_address_of_a_page(wiki, tmp_path):
    (wiki / "pages" / "ja" / "view.md").write_text('title: 表示\nlead: 画像を "大きく" 表示します。\n', encoding="utf-8")
    build(wiki, tmp_path / "site")
    view, intro, index = ((tmp_path / "site" / f"{name}.html").read_text("utf-8") for name in ("view", "intro", "index"))
    assert "<title>表示 - ファイルビューアー Wafer</title>" in view
    assert '<meta name="description" content="画像を &quot;大きく&quot; 表示します。">' in view
    assert '<link rel="canonical" href="https://openkai0419.github.io/Wafer/view.html">' in view
    assert '<link rel="canonical" href="https://openkai0419.github.io/Wafer/">' in intro
    assert index == intro


def test_sitemap_lists_the_written_pages(wiki, tmp_path):
    site = build(wiki, tmp_path / "site")
    listed = re.findall(r"<loc>https://openkai0419\.github\.io/Wafer/(.*?)</loc>", (tmp_path / "site" / "sitemap.xml").read_text("utf-8"))
    unwritten = {page for page, body in site.pages.items() if not body.html}
    assert unwritten
    assert set(listed) == {"" if page == "intro" else f"{page}.html" for page in site.pages.keys() - unwritten}
