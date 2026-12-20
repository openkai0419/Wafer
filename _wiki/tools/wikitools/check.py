"""The agreed rules a machine can check: wording, media, lists, private data, and how the built pages look."""

# ruff: noqa: RUF001
# The rules are about full-width characters and the like, so ambiguous characters are the point.

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from html import unescape
from pathlib import Path

from wikitools import lists, menus
from wikitools.parts import PATH_SEPARATOR, PLUGIN_ITEMS, Body, Node, is_item, is_plugin, parse
from wikitools.site import STUB_TEXT, Site, load_nav, scan_media

WORDS = {
    "大きさを変え": "サイズを変更", "並べ方": "レイアウト", "置き方": "レイアウト", "順番を変え": "並べ替え",
    "選んで": "選択し", "選びます": "選択します", "入れ方": "インストール", "デフォルト": "初期設定", "標準": "初期設定", "最初から": "初期設定",
    "Web ブラウザ": "ブラウザ", "ブラウザー": "ブラウザ", "スマホ": "スマートフォン", "PC": "パソコン", "アニメ画像": "アニメーション画像", ".zip": "ZIP ファイル",
    "中クリック": "ホイールクリック", "左クリック": "クリック", "ことができ": "〜できます", "することが可能": "〜できます",
    "詳しくは": "くわしくは", "下さい": "ください", "ユーザー": "（省く）", "右クリックし": "メニューの〜", "右クリックメニュー": "メニュー", "右端のボタン": "オプション",
    "フォルダー": "フォルダ", "サムネール": "サムネイル", "グリッド": "GridViewerパネル", "ビューア": "FileViewerパネル", "フォルダツリー": "Folder Treeパネル", "ツールバー": "Toolbarパネル", "Viwer": "Viewer",
    "前後の": "次・前の", "パネルの一覧": "パネル名だけで指す", "一覧で前後": "次・前", "除く": "除外する", "除け": "除外でき", "使い分け": "切り替え", "表示中の": "パネル名で指す", "既定": "初期設定", "選べ": "選択でき", "選んだ": "選択した", "ホイールを押": "ホイールクリック", "事ができ": "〜できる形", "一覧で表示": "サムネイルで・パネル名で", "一覧表示": "並べて表示", "自動のスクロール": "自動スクロール",
    "画像・動画など": "ファイル", "画像や動画など": "ファイル", "サムネイルなど": "（例を足さない）", "対応予定": "（書かない）", "将来": "（書かない）", "今後": "（書かない）",
}  # fmt: skip
JA = "ぁ-んァ-ヶー一-龥"
BARE_PANEL_NAMES = ("Grid", "GridView", "GridViewer", "FileViewer", "FolderTree", "MetaInfo", "MetaViewer")
MENU = r"メニューの ?§.+?§ ?(（\d）)?(を選択すると|をオンにすると|をオフにすると|から、|のオプションで、)"
RIGHT_CLICK_MENU = "右クリックし、メニューの"  # a menu that only a right click opens: "〜を右クリックし、メニューの A を選択すると"
CONTRAST_RATIO = 4.5
NO_HOVER_PREFIX = "panel-"
VIEWPORT_WIDTHS = (1440, 1100, 390)
HOVER_WIDTH = 1440
THEMES = ("dark", "light")
LIGHT_NAME = re.compile(r"(media\/[^@.\s]+?)(-light)?(?=[@.])")  # as setTheme in theme/wiki.js renames them

RULE_WORDS = "words"
RULE_UNKNOWN_PANEL = "一覧にないパネル名"
RULE_PANEL_FORM = "パネル名が「GridViewerパネル」の形でない"
RULE_ASCII_GAP = "英数字と日本語の間に空白がない"
RULE_FULL_WIDTH = "丸数字・全角の英数字"
RULE_PLUS_GAP = "＋の前後に空白がない"
RULE_PERIOD = "見出し・表・手順に句点がある"
RULE_TITLE_NOUN = "ページ名が名詞でない"
RULE_STEP_END = "手順が「〜する」で終わらない"
RULE_SENTENCE_END = "文の終わりが「〜ます。」などでない"
RULE_SEE_ALSO = "案内が「くわしくは「〜」をご覧ください。」でない"
RULE_MENU = "メニューの案内が決まった形でない"
RULE_MENU_NAME = "アプリのメニューに無いメニュー名"
RULE_ONE_TO_ONE = "画像が等倍でない"
RULE_UNKNOWN_MEDIA = "載せた画像・動画が media にない"
RULE_MISSING = "一覧にあるのに目次にない"
RULE_PRIVATE = "個人の情報が含まれている"
RULE_BROKEN_IMAGE = "壊れた画像"
RULE_JS_ERROR = "JS エラー"
RULE_HOVER_COLOR = "ホバーしても色が変わらない文字"
RULE_HOVER_GROUND = "ホバーで背景色が変わる"
RULE_BROKEN_LINK = "リンク切れ"
RULE_ONE_ASIDE = "1 つの見出しの右に画像・動画・表が 2 つ以上ある"
RULE_NOTE_MISSING = "コマンドの説明が無い・空"
RULE_NOTE_EXTRA = "ページに無いコマンドの説明"
RULE_OPTION_MISSING = "オプションの説明が無い・空"
RULE_OPTION_EXTRA = "アプリに無いオプションの説明"
RULE_LEAD_MISSING = "コマンドのページの説明文が無い・空"
RULE_PANEL_ORDER = "パネルの並びが Panel メニューの順でない"
RULE_PLUGIN_MISSING = "拡張機能のページに無いプラグイン"
RULE_PLUGIN_EXTRA = "アプリに無いプラグイン"
RULE_PLUGIN_DEFAULT = "プラグインの初期設定がアプリと違う"
RULE_KIND_ORDER = "種類の見出しが種類の一覧の順でない"
RULE_LOCAL_LINK = "ページ内のリンク先が無い"
FILES_ITEM = PLUGIN_ITEMS[1]  # its text is the extensions alone, not a sentence
DEFAULTS = {True: "オン", False: "オフ"}
NOTE_RULES = {"missing": RULE_NOTE_MISSING, "extra": RULE_NOTE_EXTRA, "option missing": RULE_OPTION_MISSING, "option extra": RULE_OPTION_EXTRA, "lead missing": RULE_LEAD_MISSING}


@dataclass(frozen=True)
class Finding:
    page: str
    rule: str
    text: str


def is_written(body: Body) -> bool:
    """Stub pages have no html."""
    return bool(body.html)


def _walk(nodes: Iterable, above: tuple[Node, ...] = ()) -> Iterable[tuple[Node, tuple[Node, ...]]]:
    for node in nodes:
        if isinstance(node, str):
            continue
        yield node, above
        yield from _walk(node.children, (*above, node))


def _text(node: Node | str, drop: tuple[str, ...] = (), mark_path: bool = False) -> str:
    if isinstance(node, str):
        return unescape(node)
    if node.get("lang") == "en" or node.tag in drop:
        return ""
    if "path" in (node.get("class") or "").split():
        names = [_text(c, drop).strip() for c in node.children if not (isinstance(c, Node) and c.tag == "i")]
        joined = PATH_SEPARATOR.join(names)
        return f"§{joined}§" if mark_path else joined
    return "".join(_text(c, drop, mark_path) for c in node.children)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _has_class(node: Node, name: str) -> bool:
    return name in (node.get("class") or "").split()


def text_rows(body: Body) -> list[tuple[str, str]]:
    """(kind, text) of every sentence-like part of a written page. English spans are left out."""
    rows: list[tuple[str, str]] = [("h1", _squash(body.title))]
    if body.lead:
        rows.append(("p", _squash(body.lead)))
    for node, above in _walk(parse(body.html)):
        parent = above[-1] if above else None
        in_steps = any(a.tag == "ol" and _has_class(a, "steps") for a in above)
        in_opts = any(_has_class(a, "opts") for a in above)
        kind, drop = None, ()
        item = next((a for a in reversed(above) if is_item(a)), None)
        if node.tag == "h2":
            kind, drop = "h2", ("em",)
        elif node.tag == "span" and parent is not None and parent.tag == "h3":
            kind = "label"  # a plugin's name, as the app shows it
        elif node.tag == "li" and item is not None and parent is not None and parent.tag == "ul":
            kind = "p"
        elif node.tag == "p" and item is not None and item.children[0].text() == FILES_ITEM and not node.text().startswith("※ "):
            kind = "files"
        elif node.tag == "span" and parent is not None and parent.tag == "li" and in_steps:
            kind, drop = "step", ("small",)
        elif node.tag == "small" and in_steps:
            kind = "note"
        elif node.tag == "small" and in_opts:
            kind = "td"
        elif node.tag == "b" and in_opts:
            kind = "b"
        elif node.tag in ("p", "th", "td", "summary"):
            kind = node.tag
        elif node.tag == "b" and any(_has_class(a, "ds") for a in above):
            kind = "label"  # words of the app in a command's description, like the items of a menu path
        if kind and (text := _squash(_text(node, drop))):
            rows.append((kind, text))
        if node.tag == "p" and any(_has_class(n, "path") for n, _ in _walk(node.children)):
            rows.append(("path", _squash(_text(node, mark_path=True))))
    return [row for row in rows if row[1]]


def panel_names(panels: list[dict]) -> set[str]:
    return {panel["app"] for panel in panels}


def check_words(page: str, rows: list[tuple[str, str]], panels: list[dict] | None = None) -> list[Finding]:
    found: list[Finding] = []
    known = panel_names(panels) if panels is not None else None
    bare = "|".join(sorted({*BARE_PANEL_NAMES, *(known or ())}, key=len, reverse=True))
    labels = {m for kind, t in rows if kind == "path" for m in re.findall(r"§(.+?)§", t)} | {p for kind, t in rows if kind == "label" for p in (t, *t.split("/"))}
    labels = sorted(labels, key=len, reverse=True)  # menu items and plugin names (each part of Widgets/Video/Video Grid) are the app's own words

    def say(rule: str, text: str) -> None:
        found.append(Finding(page, rule, text[:60]))

    for kind, t in rows:
        if kind == "label":
            continue
        worded = t.replace(RIGHT_CLICK_MENU, "")
        for folder, _ in lists.PANEL_FOLDERS.values():
            worded = worded.replace(folder, "")
        for word, use in WORDS.items():
            if word in worded:
                say(RULE_WORDS, f"{word} → {use}: {t}")
        if known is not None:
            rest = t
            for name in sorted(known, key=len, reverse=True):
                rest = rest.replace(f"{name}パネル", "")
            if re.search(r"[A-Za-z0-9-]パネル", rest):
                say(RULE_UNKNOWN_PANEL, t)
        bare_text = t
        for label in labels:
            bare_text = bare_text.replace(f"§{label}§", "").replace(label, "").replace(label.replace(PATH_SEPARATOR, ""), "")
        if re.search(r"[A-Za-z0-9] パネル", bare_text) or (re.search(rf"[{JA}]", bare_text) and re.search(rf"(?<!MultiSpan )(?<![>›] )\b({bare})\b(?!パネル)", bare_text, re.A)):
            say(RULE_PANEL_FORM, t)
        if re.search(rf"[{JA}][A-Za-z0-9]|[A-Za-z0-9](?!パネル)[{JA}]", t):
            say(RULE_ASCII_GAP, t)
        if re.search(r"[①-⑳❶-❿Ａ-Ｚａ-ｚ０-９]", t):
            say(RULE_FULL_WIDTH, t)
        if re.search(rf"[A-Za-z{JA}]\+|\+[A-Za-z{JA}]", t):
            say(RULE_PLUS_GAP, t)
        if kind in ("th", "td", "h1", "h2", "step", "b", "summary") and t.endswith("。"):
            say(RULE_PERIOD, t)
        if kind == "h1" and re.search(r"(する|える|です|ます)$", t):
            say(RULE_TITLE_NOUN, t)
        if kind == "step" and not re.search(r"(る|く|む|(?<!ま)す)$", t):
            say(RULE_STEP_END, t)
        if kind in ("p", "note"):
            for sentence in filter(None, re.split(r"(?<=。)", t)):
                if not re.search(r"(ます|ません|です|ください|どうぞ)。$", sentence):
                    say(RULE_SENTENCE_END, sentence)
        if "くわしくは" in t and not re.search(r"くわしくは「[^」]+」をご覧ください。", t):
            say(RULE_SEE_ALSO, t)
        if kind == "path" and not re.search(MENU, t):
            say(RULE_MENU, t)
    return found


def _ids(body: Body) -> set[str]:
    return {node.get("id") for node, _ in _walk(parse(body.html)) if node.get("id")}


def check_links(site: Site) -> list[Finding]:
    """A link to `<page>.html#<id>` needs that id (a section or a table row) in the page."""
    found: list[Finding] = []
    ids = {page: _ids(body) for page, body in site.pages.items()}
    for page, body in site.pages.items():
        for node, _ in _walk(parse(body.html)):
            href = (node.get("href") or "") if node.tag == "a" else ""
            match = re.fullmatch(r"([\w-]+)\.html#(.+)", href)
            if match and match[2] not in ids.get(match[1], set()):
                found.append(Finding(page, RULE_BROKEN_LINK, f"{match[1]}.html#{match[2]}"))
            if href.startswith("#") and href[1:] not in ids[page]:
                found.append(Finding(page, RULE_LOCAL_LINK, href))
    return found


def check_aside(page: str, body: Body) -> list[Finding]:
    """A section holds at most one picture, clip or table: they stand to the right of its text, one per heading."""
    found = []
    for node, _ in _walk(parse(body.html)):
        holder = node.tag == "section" or (node.tag == "div" and _has_class(node, "body"))
        if holder:
            beside = [c for c in node.children if isinstance(c, Node) and c.tag in ("figure", "table")]
            if len(beside) > 1:
                found.append(Finding(page, RULE_ONE_ASIDE, f"#{node.get('id')}: {len(beside)}"))
    return found


def check_text(site: Site, panels: list[dict]) -> list[Finding]:
    """Wording rules over every written page (`panels`: lists.load_panels), the links to a part of a page, and one
    picture, clip or table beside each heading's text."""
    found = check_links(site)
    for page, body in site.pages.items():
        if is_written(body):
            found += check_words(page, text_rows(body), panels) + check_aside(page, body)
    return found


def loaded_files(node: Node) -> set[str]:
    """The media files a picture or clip loads: its src, srcset and poster, and their light names when it is themed."""
    urls = [node.get("src"), node.get("poster"), *(part.split()[0] for part in (node.get("srcset") or "").split(",") if part.strip())]
    files = {url for url in urls if url and url.startswith("media/")}
    themed = any(key == "data-themed" for key, _ in node.attrs)
    return files | {LIGHT_NAME.sub(r"\1-light", file) for file in files} if themed else files


def check_media(site: Site, root: Path) -> list[Finding]:
    """Every file a picture or clip loads in either theme is in media, and each is placed at its own size (1:1)."""
    media = scan_media(root / "media")
    found: list[Finding] = []
    for page, body in site.pages.items():
        for node, _ in _walk(parse(body.html)):
            if node.tag not in ("img", "video"):
                continue
            found += [Finding(page, RULE_UNKNOWN_MEDIA, file) for file in sorted(loaded_files(node)) if not (root / file).is_file()]
            match = re.fullmatch(r"media/(.+)\.(webp|mp4)", node.get("src") or "")
            if match and (entry := media.get(match[1])) and (node.get("width"), node.get("height")) != (str(entry.width), str(entry.height)):
                found.append(Finding(page, RULE_ONE_TO_ONE, f"{match[1]}: {node.get('width')}x{node.get('height')} (file {entry.width}x{entry.height})"))
    return found


def menu_paths(app: lists.AppLists) -> set[tuple[str, ...]]:
    """Every submenu and command of the app's menus as the path of names the app shows: ("Widgets", "GridViewer", "Layout")."""
    names = {command["id"]: command["display"] for command in app.commands}
    paths: set[tuple[str, ...]] = set()
    for row in app.menus:
        folder = tuple(row["menu"].split(lists.SUBMENU)) if row["menu"] else ()
        if row["kind"] == "submenu":
            paths.add((*folder, row["name"]))
        elif row["kind"] == "command" and row["id"] in names:
            paths.add((*folder, names[row["id"]]))
    return paths


def check_menu_names(site: Site, app: lists.AppLists) -> list[Finding]:
    """A menu path (**Widgets › GridViewer › Layout**) that starts at a menu of the app names its items as the app shows
    them; paths of other programs' menus (Explorer) are left alone."""
    paths = menu_paths(app)
    tops = {path[0] for path in paths}
    found: list[Finding] = []
    for page, body in site.pages.items():
        for node, _ in _walk(parse(body.html)):
            if not _has_class(node, "path"):
                continue
            names = tuple(_text(c).strip() for c in node.children if not (isinstance(c, Node) and c.tag == "i"))
            if names[0] in tops and names not in paths:
                found.append(Finding(page, RULE_MENU_NAME, PATH_SEPARATOR.join(names)))
    return found


def page_plugins(body: Body) -> list[tuple[str, str, str]]:
    """(kind, name, default) of the plugins an extension page shows: each ### under the ## of its kind (ViewerPlugin)."""
    kinds = {lists.kind_title(kind): kind for kind in lists.KINDS}
    found, kind = [], ""
    for node in parse(body.html):
        if not isinstance(node, Node) or node.tag != "section":
            continue
        heading = node.children[0]
        if is_plugin(node):
            name = _text(heading.children[0]).strip()
            default = next((_text(c).split()[-1] for c in heading.children[1:] if isinstance(c, Node) and c.tag == "small"), "")
            found.append((kind, name, default))
        else:
            kind = kinds.get(_text(heading).strip(), "")
    return found


def check_plugins(site: Site, app: lists.AppLists) -> list[Finding]:
    """An extension page shows each plugin of the extension once, under its type's heading in the order of the types,
    with the app's default (on or off); and none the app does not have."""
    found: list[Finding] = []
    for extension in app.extensions:
        page = lists.EXTENSION_PAGE.format(extension)
        body = site.pages.get(page)
        if body is None or not is_written(body):
            continue
        shown = page_plugins(body)
        wanted = {(p["kind"], p["name"]): DEFAULTS[p["enabled"]] for p in app.plugins if p["extension"] == extension}
        for kind, name, default in shown:
            if (kind, name) not in wanted:
                found.append(Finding(page, RULE_PLUGIN_EXTRA, f"{kind} {name}"))
            elif default != wanted[(kind, name)]:
                found.append(Finding(page, RULE_PLUGIN_DEFAULT, f"{kind} {name}: {default or '（なし）'} → {wanted[(kind, name)]}"))
        found += [Finding(page, RULE_PLUGIN_MISSING, f"{kind} {name}") for kind, name in wanted if (kind, name) not in {s[:2] for s in shown}]
        ranks = [lists.KINDS.index(kind) for kind, _, _ in shown if kind in lists.KINDS]
        if ranks != sorted(ranks):
            found.append(Finding(page, RULE_KIND_ORDER, " → ".join(dict.fromkeys(lists.kind_title(k) for k, _, _ in shown if k))))
    return found


def check_lists(root: Path) -> list[Finding]:
    """What the app has and no page lists, and panels.toml out of the Panel menu's order."""
    app, panels = lists.load(root), lists.load_panels(root)
    found = [Finding("lists", RULE_MISSING, name) for name in lists.missing(app, load_nav(root), panels)]
    if order := lists.panel_order(app, panels):
        found.append(Finding("lists", RULE_PANEL_ORDER, " → ".join(order)))
    return found


def check_notes(root: Path) -> list[Finding]:
    """The descriptions of the command pages (lists/commands/): on a complete page every command, submenu and option has
    one; none is empty, and none is of a row or an option the page does not show."""
    app = lists.load(root)
    return [Finding(page, NOTE_RULES[problem], key) for page, problem, key in menus.note_problems(app, lists.load_notes(root, app))]


def user_name() -> str:
    try:
        return os.getlogin()
    except OSError:
        return Path.home().name


def check_private(root: Path) -> list[Finding]:
    """The user's name and user-folder paths must not be in the shot records or the page text."""
    name = user_name()
    patterns = [re.escape("C:/Users"), re.escape("C:\\Users")]
    if name:
        patterns.append(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])")
    found: list[Finding] = []
    sources = [*sorted((root / "shots").glob("*.json")), *sorted((root / "pages" / "ja").glob("*.md"))]
    for path in sources:
        text = path.read_text("utf-8")
        for pattern in patterns:
            if match := re.search(pattern, text, re.I):
                line = text.count("\n", 0, match.start()) + 1
                found.append(Finding(path.stem, RULE_PRIVATE, f"{path.name}:{line}"))
    return found


LOOK = r"""() => {
  const out = [];
  const say = (why, e) => out.push([why, `${e.id || e.className || e.tagName} ${(e.innerText || '').slice(0, 24)}`]);
  const cs = (e, p) => getComputedStyle(e, p);
  const seen = (e) => e.offsetParent;
  const all = (q, f) => document.querySelectorAll(q).forEach((e) => seen(e) && f(e));
  const probe = (n) => { const i = document.body.appendChild(document.createElement('i')); i.style.color = `var(${n})`; const c = cs(i).color; i.remove(); return c; };
  const blue = probe('--blue'), green = probe('--green');
  const rgb = (s) => { const v = s.match(/[\d.]+/g).map(Number); return s.startsWith('color(') ? [...v.slice(0, 3).map((x) => x * 255), ...v.slice(3)] : v; };
  const lum = (c) => { const v = c.slice(0, 3).map((x) => ((x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4)); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const behind = (e) => { for (; e; e = e.parentElement) { const c = rgb(cs(e).backgroundColor); if (c.length < 4 || c[3] > 0) return c; } return [0, 0, 0]; };
  const TYPE = ['34px/700', '24px/700', '17px/700', '15px/700', '13px/700', '15px/400', '15px/500', '13px/400', '13px/500'];
  const walk = document.createTreeWalker(document.body, 4);
  for (let n; n = walk.nextNode();) {
    const e = n.parentElement;
    if (!n.data.trim() || !seen(e) || e.matches('script')) continue;
    const c = cs(e), kind = `${c.fontSize}/${c.fontWeight}`, a = lum(rgb(c.color)), b = lum(behind(e));
    if (!TYPE.includes(kind)) say(`文字の大きさ・太さが表にない ${kind}`, e);
    if ((Math.max(a, b) + .05) / (Math.min(a, b) + .05) < __RATIO__) say('文字が背景に対して読みにくい', e);
    if (c.fontWeight === '700' && !e.closest('h1,h2,h3,h4,button,summary,.brand,.cards a,.opts,.menu,.where')) say('文中の太字', e);
  }
  const colors = (e) => [e, ...e.querySelectorAll('*')].flatMap((x) => [null, '::before', '::after'].flatMap((p) => {
    const c = cs(x, p); if (p && c.content === 'none') return [];
    return [c.color, c.backgroundColor, c.fill, c.borderTopWidth === '0px' ? '' : c.borderTopColor];
  }));
  all('button, summary', (e) => { if (!colors(e).includes(green)) say('操作するボタンに緑の印がない', e); });
  all('button, summary, .opts, .cards a', (e) => { const c = colors(e); if (c.includes(green) && c.includes(blue)) say('1 つの部品に青と緑が混ざっている', e); });
  all('.opts', (e) => { if ([...e.querySelectorAll('span')].filter((x) => cs(x).borderTopColor === green).length !== 1) say('1 つ選ぶ一覧の緑が 1 行でない', e); });
  all('main a[href^="#"]', (e) => { if (!document.getElementById(e.getAttribute('href').slice(1))?.matches('section.plugin')) say('本文にページ内移動がある', e); });
  all('main :is(img, video)', (e) => {
    if (!e.closest('.shot')) say('画像にフチがない', e);
    if (e.closest('.map')) return;
    if (!e.getAttribute('alt') && !e.getAttribute('aria-label')) say('画像に説明がない', e);
    const w = e.naturalWidth || e.videoWidth, h = e.naturalHeight || e.videoHeight;
    if (w && Math.abs(w / h - e.getAttribute('width') / e.getAttribute('height')) > .01) say('画像の縦横比が元と違う', e);
    if (innerWidth >= 1440 && !e.closest('.menu') && Math.abs(e.getBoundingClientRect().width - e.getAttribute('width')) > .5) say('画像が等倍でない', e);
  });
  all('main .shot :is(button, a)', (e) => say('画像の上に押せるものがある', e));
  all('main section > h2', (h) => {
    const r = h.getBoundingClientRect();
    if ([...h.parentElement.children].some((e) => { if (e === h || !seen(e)) return false; const b = e.getBoundingClientRect(); return b.top < r.bottom && b.bottom > r.top; })) say('見出しの横に何か並んでいる', h);
  });
  const DIST = [0, 8, 12, 20, 28, innerWidth <= 900 ? 48 : 64], CORNER = ['0px', '10px', '6px', '16px', '50%'];
  all('main *', (e) => {
    if (e.closest('.map') || e.matches('.path *') || e.closest('.opts') || e.closest('.menu')) return;
    const c = cs(e);
    for (const p of ['marginTop', 'marginBottom']) if (!DIST.includes(parseFloat(c[p]))) say(`余白が決めた値でない ${c[p]}`, e);
    if (c.borderTopWidth !== '0px' && !c.borderTopLeftRadius.split(' ').every((x) => CORNER.includes(x))) say(`角の丸みが決めた値でない ${c.borderTopLeftRadius}`, e);
  });
  if (document.documentElement.scrollWidth > innerWidth) say('横にはみ出している', document.body);
  return out;
}""".replace("__RATIO__", str(CONTRAST_RATIO))

HOVER = r"""(press) => {
  const HOVERED = 'wiki-check-hover';
  const rules = [];
  const collect = (list) => { for (const r of list) { if (r.selectorText?.includes(':hover')) rules.push([r, r.selectorText]); if (r.cssRules) collect(r.cssRules); } };
  for (const sheet of document.styleSheets) collect(sheet.cssRules);
  rules.forEach(([r, s]) => { r.selectorText = s.replaceAll(':hover', `.${HOVERED}`); });
  const probe = document.createElement('i'); document.body.append(probe);
  const tone = (v) => { probe.style.color = `var(--${v})`; return getComputedStyle(probe).color; };
  const blue = tone('blue'), green = tone('green'); probe.remove();
  const visible = (e) => { const r = e.getBoundingClientRect(); return e.checkVisibility() && getComputedStyle(e).visibility === 'visible' && r.width > 0 && r.height > 0; };
  const out = [];
  for (const e of [...document.querySelectorAll(press)].filter(visible)) {
    const still = getComputedStyle(e).backgroundColor;
    e.scrollIntoView({ block: 'center', inline: 'center' });
    const r = e.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const chain = [];
    for (let x = hit && e.contains(hit) ? hit : e; x; x = x.parentElement) chain.push(x);
    chain.forEach((x) => x.classList.add(HOVERED));
    const wanted = e.matches('.cards a, .brand, #nav .page > a') && !e.matches('.toc a') ? blue : green;
    const words = [...e.querySelectorAll('*'), e].filter((x) => x.checkVisibility() && [...x.childNodes].some((n) => n.nodeType === 3 && n.data.trim()));
    out.push([words.filter((x) => getComputedStyle(x).color !== wanted).map((x) => x.textContent), getComputedStyle(e).backgroundColor === still ? null : e.innerText]);
    chain.forEach((x) => x.classList.remove(HOVERED));
  }
  rules.forEach(([r, s]) => { r.selectorText = s; });
  scrollTo(0, 0);
  return out;
}"""
OPEN_MENUS = "document.querySelectorAll('.mi > button.nm, .mi .ot').forEach((b) => b.click());"
PRESS = ".cards a, .brand, main summary, main button, .opts label, #nav summary, #nav .page > a, #nav .toc a"
READ_STYLESHEETS = "--allow-file-access-from-files"  # HOVER rewrites the :hover rules, and a file page may not read its stylesheets otherwise
NAV_TEXT = r"""() => [...document.querySelectorAll('#nav a, #nav summary')].map((e) => {
  const c = e.cloneNode(true); c.querySelectorAll('[lang=en],em').forEach((x) => x.remove());
  return c.textContent.replace(/\s+/g, ' ').trim();
}).filter(Boolean)"""
BROKEN_IMAGES = """async () => {
  const images = [...document.querySelectorAll('img')];
  images.forEach((i) => { i.loading = 'eager'; });
  const failed = [];
  await Promise.all(images.map((i) => i.decode().catch(() => failed.push(i.getAttribute('src')))));
  return failed;
}"""


def hover_findings(page, name: str) -> list[Finding]:
    """Hovers every visible part one presses, in one call: the :hover rules are made to follow a class for the time, which
    is set on the element under the part's center and its ancestors, as a mouse there would hover them."""
    found = []
    for unchanged, ground in page.evaluate(HOVER, PRESS):
        found += [Finding(name, RULE_HOVER_COLOR, text.strip()[:60]) for text in unchanged]
        if ground is not None:
            found.append(Finding(name, RULE_HOVER_GROUND, ground[:40]))
    return found


def built_pages(out: Path) -> dict[str, Path]:
    """The written pages of a built site and the command pages: not index.html (a copy of intro) or the stubs."""
    pages = {}
    for path in sorted(out.glob("*.html")):
        html = path.read_text("utf-8")
        if path.name != "index.html" and STUB_TEXT[0] not in html:
            pages[path.stem] = path
    return pages


def check_browser(out: Path, only: set[str] | None = None) -> list[Finding]:
    """Opens each written page in Chromium, or those of `only`: sizes, spacing, colors (contrast 4.5), hover colors,
    broken images. A page opens once per width and is measured dark, then switched to light in place."""
    from playwright.sync_api import sync_playwright

    found: list[Finding] = []
    written = built_pages(out)
    if not written:
        return found
    pages = written if only is None else {name: path for name, path in written.items() if name in only}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=[READ_STYLESHEETS])
        page = browser.new_page()
        page.on("pageerror", lambda error: found.append(Finding("browser", RULE_JS_ERROR, str(error)[:60])))
        page.goto(next(iter(written.values())).as_uri())
        found += check_words("nav", [("nav", text) for text in page.evaluate(NAV_TEXT)])
        for width in VIEWPORT_WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            for name, path in pages.items():
                page.goto(path.as_uri())
                page.evaluate(f"document.querySelectorAll('main details').forEach((d) => {{ d.open = true; }}); {OPEN_MENUS}")
                page.mouse.move(width - 2, 890)
                for theme in THEMES:
                    page.evaluate(f"window.setTheme && setTheme('{theme}')")
                    page.wait_for_timeout(80)
                    where = f"{width} {theme}"
                    found += [Finding(name, why, f"{where}: {what}") for why, what in page.evaluate(LOOK)]
                    found += [Finding(name, RULE_BROKEN_IMAGE, f"{where}: {src}") for src in page.evaluate(BROKEN_IMAGES)]
                    if width == HOVER_WIDTH and not name.startswith(NO_HOVER_PREFIX):
                        found += hover_findings(page, f"{name} {theme}")
        browser.close()
    return list(dict.fromkeys(found))
