import re
import pytest
from wikitools.parts import Media, WikiError, render_body

MEDIA = {
    "a": Media("a", 324, 174, video=False, retina=True, themed=True),
    "b": Media("b", 100, 50, video=False, retina=False, themed=False),
    "next": Media("next", 790, 606, video=True, retina=False, themed=True),
}
HEAD = "title: T\nlead: L\nalias: 別名\n\n"


def render(text, page="intro", pages=("folders", "intro")):
    return render_body(page, HEAD + text, MEDIA, set(pages))


def test_meta():
    body = render("## S {#s}\n\nx\n")
    assert (body.title, body.lead, body.alias) == ("T", "L", "別名")


def test_heading_opens_section_with_alias():
    html = render('## 追加する {#add data-alias="登録"}\n\ntext\n').html
    assert '<section id="add" data-alias="登録"><h2>追加する</h2>' in html
    assert html.rstrip().endswith("</section>")


def test_heading_class_moves_to_section():
    html = render("## X {#x .stack}\n\ntext\n").html
    assert '<section id="x" class="stack"><h2>X</h2>' in html


def test_image_paragraph_becomes_figure_with_sizes():
    html = render("## S {#s}\n\n![説明](a)\n").html
    assert (
        '<figure><div class="shot"><img data-themed src="media/a.webp" '
        'srcset="media/a@2x.webp 2x" width="324" height="174" loading="lazy" '
        'alt="説明"></div></figure>' in html
    )


def test_plain_image_has_no_srcset_or_themed():
    html = render("## S {#s}\n\n![x](b)\n").html
    assert "data-themed" not in html and "srcset" not in html


def test_two_images_share_one_figure():
    html = render("## S {#s}\n\n![x](a)\n![y](b)\n").html
    assert html.count("<figure") == 1
    assert html.count('class="shot"') == 2


def test_video_gets_play_button_and_poster():
    html = render("## S {#s}\n\n![動く](next)\n").html
    assert '<figure class="clip">' in html
    assert (
        '<button class="play" type="button"><span class="stop">動画を停止</span>'
        '<span class="go">動画を再生</span></button>' in html
    )
    assert (
        '<video data-themed src="media/next.mp4" poster="media/next.webp" '
        'width="790" height="606" muted loop playsinline aria-label="動く"></video>' in html
    )


def test_note_paragraph():
    html = squash(render("## S {#s}\n\n※ 対応 OS は Windows です。\n").html)
    assert '<div class="notes"><p>※ 対応 OS は Windows です。</p></div>' in html


def test_notes_in_a_row_become_one_block():
    html = squash(render("## S {#s}\n\ntext\n\n※ a です。\n\n※ b です。\n").html)
    assert '<p>text</p><div class="notes"><p>※ a です。</p><p>※ b です。</p></div>' in html


def test_notes_follow_the_table_or_picture_wherever_written():
    table = "| a | b |\n|---|---|\n| 1 | 2 |\n"
    before = squash(render(f"## S {{#s}}\n\ntext\n\n※ a です。\n\n{table}\n※ b です。\n").html)
    assert re.search(r'<p>text</p><div class="table"><table>.*</table></div><div class="notes"><p>※ a です。</p><p>※ b です。</p></div></section>', before)
    picture = squash(render("## S {#s}\n\n※ a です。\n\n![x](b)\n").html)
    assert re.search(r'<h2>S</h2><figure>.*</figure><div class="notes"><p>※ a です。</p></div></section>', picture)


def test_notes_follow_the_picture_in_a_plugin_item():
    html = squash(render("## K {#k}\n\n### p {#p}\n\n#### できること {#p-can}\n\ntext\n\n※ a です。\n\n![x](b)\n").html)
    assert re.search(r'<div class="body"><p>text</p><figure>.*</figure><div class="notes"><p>※ a です。</p></div></div>', html)


def test_warning_paragraph_becomes_its_frame_and_splits_the_notes():
    html = squash(render("## S {#s}\n\n※ a です。\n\n! **ほかの人**にも見られます。\n\n※ b です。\n").html)
    assert '<div class="notes"><p>※ a です。</p></div><div class="warning"><p><b>ほかの人</b>にも見られます。</p></div><div class="notes"><p>※ b です。</p></div>' in html


def test_text_between_notes_splits_the_block():
    html = squash(render("## S {#s}\n\n※ a です。\n\ntext\n\n※ b です。\n").html)
    assert '<div class="notes"><p>※ a です。</p></div><p>text</p><div class="notes"><p>※ b です。</p></div>' in html


def test_steps_number_and_small():
    text = (
        "## S {#s}\n\n"
        "1. **Install** をクリックする\n\n    再起動後に…\n\n"
        "2. 次へ\n"
    )
    html = render(text).html
    assert '<ol class="steps">' in html
    assert (
        '<li><i class="n">1</i><div><b>Install</b> をクリックする'
        "<small>再起動後に…</small></div></li>" in html
    )
    assert '<li><i class="n">2</i><div>次へ</div></li>' in html


def test_code_keeps_its_lines_and_is_not_read_as_text():
    html = render("## S {#s}\n\nx\n\n```python\ndef f(a):\n    ※ **b** （1） <c>\n\n    return a\n```\n").html
    assert "<p>x</p>" in html
    assert ">def f(a):\n    ※ **b** （1） &lt;c&gt;\n\n    return a\n</code></pre>" in html


def test_code_in_a_step_stays_under_its_text():
    html = render("## S {#s}\n\n1. first\n\n        python main.py\n\n    It starts.\n\n2. second\n").html
    assert "<div>first\n<pre><code>python main.py\n</code></pre><small>It starts.</small></div>" in html


def test_steps_note_under_a_step():
    """A ※ under a step stays with that step, styled as the section's notes; the steps after it go on numbering."""
    text = "## S {#s}\n\n1. 開く\n2. **Save** をクリックする\n\n    ※ 確認の画面が出ます。\n\n    ※ 2 つ目。\n\n3. 閉じる\n\n※ 節全体の注。\n"
    html = squash(render(text).html)
    assert (
        '<li><i class="n">2</i><div><b>Save</b> をクリックする'
        '<div class="notes"><p>※ 確認の画面が出ます。</p><p>※ 2 つ目。</p></div></div></li>' in html
    )
    assert '<li><i class="n">3</i><div>閉じる</div></li></ol><div class="notes"><p>※ 節全体の注。</p></div>' in html


def test_inline_number():
    html = render("## S {#s}\n\n＋（1）を\n").html
    assert "＋（<i class=\"n\">1</i>）を" in html


def test_menu_path():
    html = render("## S {#s}\n\n**Widgets › FolderTree › Add Folder**\n").html
    assert '<b class="path"><span>Widgets<i></i></span><span>FolderTree<i></i></span><span>Add Folder</span></b>' in html


def test_plain_bold():
    assert "<b>x</b>" in render("## S {#s}\n\n**x**\n").html


def test_page_link_rewritten():
    html = render("## S {#s}\n\n[追加](folders.md#add) [前](folders.md)\n").html
    assert 'href="folders.html#add"' in html
    assert 'href="folders.html"' in html


def test_page_link_with_a_dotted_fragment_is_rewritten():
    html = render("## S {#s}\n\n[x](folders.md#grid.layout_justified)\n").html
    assert 'href="folders.html#grid.layout_justified"' in html


def test_unknown_page_link_with_a_dotted_fragment_raises():
    with pytest.raises(WikiError, match=r"intro:\d+: .*nowhere"):
        render("## S {#s}\n\n[x](nowhere.md#a.b)\n")


@pytest.mark.parametrize("href", ["sub/folders.md", "../folders.md#add", "folders.md#", "folders.md?x"])
def test_page_link_of_another_shape_raises(href):
    with pytest.raises(WikiError, match=r"intro:\d+: .*" + re.escape(href)):
        render(f"## S {{#s}}\n\n[x]({href})\n")


def test_external_link_untouched():
    html = render("## S {#s}\n\n[x](https://example.com/a.md)\n").html
    assert 'href="https://example.com/a.md"' in html


def test_unknown_page_link_raises():
    with pytest.raises(WikiError, match=r"intro:\d+: .*nowhere"):
        render("## S {#s}\n\n[x](nowhere.md)\n")


def test_unknown_media_raises():
    with pytest.raises(WikiError, match=r"intro:\d+: .*missing"):
        render("## S {#s}\n\n![x](missing)\n")


def test_error_line_points_at_source():
    with pytest.raises(WikiError, match=r"^intro:9: "):
        render("## S {#s}\n\nok\n\n[x](nowhere.md)\n")


def test_section_without_figure_has_no_figure_child():
    assert "<figure" not in render("## S {#s}\n\ntext\n").html


def test_table_with_br():
    html = render("## S {#s}\n\n| a | b |\n|---|---|\n| x<br>y | z |\n").html
    assert "<table>" in html and "x<br>y" in html


def squash(html):
    return re.sub(r">\s+<", "><", html)


def test_table_headers_and_row_headers():
    html = squash(render("## S {#s}\n\n| 操作 | 動作 |\n|---|---|\n| **A › B** | z |\n").html)
    assert '<th scope="col">操作</th><th scope="col">動作</th>' in html
    assert '<th scope="row"><b class="path"><span>A<i></i></span><span>B</span></b></th><td>z</td>' in html


def test_table_inside_details():
    html = render('## S {#s}\n\n<details markdown="1">\n<summary>開く</summary>\n\n| a | b |\n|---|---|\n| x | y |\n\n</details>\n').html
    html = squash(html)
    assert '<details><summary>開く</summary>' in html
    assert '<th scope="row">x</th><td>y</td>' in html


def test_raw_html_kept():
    html = render('## S {#s}\n\n<div class="feats"><p>raw</p></div>\n').html
    assert '<div class="feats"><p>raw</p></div>' in html


def test_toc_lists_sections_in_order():
    body = render("## 一 {#one}\n\nx\n\n## 二 {#two}\n\ny\n")
    assert body.toc == [("one", "一"), ("two", "二")]


def test_tight_step_keeps_space_between_inline_parts():
    html = render("## S {#s}\n\n1. **A** **B** 末尾\n").html
    assert "<div><b>A</b> <b>B</b> 末尾</div>" in html


def test_image_mixed_with_text_raises():
    with pytest.raises(WikiError, match=r"intro:\d+: .*'a'"):
        render("## S {#s}\n\n![x](a) text\n")


def test_image_in_step_sub_paragraph_raises():
    with pytest.raises(WikiError, match=r"intro:\d+: .*'a'"):
        render("## S {#s}\n\n1. one\n\n    ![x](a)\n")


def test_unresolved_image_in_text_raises():
    with pytest.raises(WikiError, match=r"intro:\d+: .*'typo'"):
        render("## S {#s}\n\ntext ![x](typo)\n")


def test_raw_html_image_passes_through_unchanged():
    raw = (
        '<ul class="feats"><li><div class="shot"><img data-themed src="media/f_list.webp" '
        'srcset="media/f_list@2x.webp 2x" width="532" height="352" loading="lazy" alt="x"></div>'
        '<a href="index.html">サムネイル</a></li></ul>'
    )
    assert raw in render(f"## S {{#s}}\n\n{raw}\n").html


def test_image_with_title_reports_its_line():
    with pytest.raises(WikiError, match=r"^intro:7: .*'typo'"):
        render('## S {#s}\n\n![x](typo "t")\n')


PLUGIN = "## GridPlugin {#grid}\n\n### clip {#grid-clip data-default=\"オン\"}\n\n"


def test_a_plugin_is_a_frame_with_its_default_and_one_step_in_in_the_contents():
    body = render(PLUGIN + "#### 概要 {#grid-clip-summary}\n\n加えます。\n\n#### できること {#grid-clip-actions}\n\n- 再生します。\n")
    assert '<section id="grid-clip" class="plugin"><h3><span>clip</span><small class="default">初期設定 オン</small></h3>' in body.html
    assert '<div class="item" id="grid-clip-summary"><h4>概要</h4><div class="body"><p>加えます。</p></div></div>' in body.html
    assert body.toc == [("grid", "GridPlugin"), ("grid-clip", "clip", "sub")]


def test_plugin_items_come_in_the_fixed_order():
    with pytest.raises(WikiError, match="order"):
        render(PLUGIN + "#### できること {#a}\n\nx\n\n#### 概要 {#b}\n\ny\n")


def test_a_plugin_item_must_be_one_of_the_fixed_names():
    with pytest.raises(WikiError, match="plugin items"):
        render(PLUGIN + "#### 内容 {#a}\n\nx\n")


def test_a_plugins_text_must_be_under_an_item():
    with pytest.raises(WikiError, match="under one of its"):
        render(PLUGIN + "加えます。\n")
