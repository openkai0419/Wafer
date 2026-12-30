"""What a machine can tell right from wrong: the pages against the app (names, lists, defaults, order) and what is broken
(links, media, private data, how the built pages look). How sentences read is left to the writer and the review."""

# ruff: noqa: RUF001
# The rules are named in Japanese, full-width characters and all.

import os
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html import unescape
from pathlib import Path

from wikitools import lists, menus
from wafer.plugin.registry import MENU_PATH_DISPLAY_SEPARATOR
from wikitools.parts import RELATED, Body, Node, is_plugin, parse
from wikitools.site import STUB_TEXT, Site, load_nav, scan_media

TEXT_TAGS = ("h1", "h2", "h3", "h4", "p", "li", "th", "td", "summary", "small")
# words that tell of something moving on the screen (playing, scrolling, animating), which a still cannot show
MOTION = re.compile(r"再生が始ま|再生され|再生中|再生してい|スクロールし|スクロールさ|スクロールが|自動スクロール|アニメーション(?!画像)|動いて|動き出")
CONTRAST_RATIO = 4.5
NO_HOVER_PREFIX = "panel-"
VIEWPORT_WIDTHS = (1440, 1100, 390)
HOVER_WIDTH = 1440
THEMES = ("dark", "light")
LIGHT_NAME = re.compile(r"(media\/[^@.\s]+?)(-light)?(?=[@.])")  # as setTheme in theme/wiki.js renames them

RULE_UNKNOWN_PANEL = "一覧にないパネル名"
RULE_JAPANESE_SUFFIX = "名前の後ろの語が日本語（Panel・Commands・Menu・Tab・Command にする）"
# A panel, command page, menu, tab or command named with the Japanese word after it; "Plugin のコマンド" (a plugin's commands) is plain words
JAPANESE_SUFFIX = re.compile(r"[A-Za-z)]パネル|(?<=[A-Za-z])(?<!Plugin) のコマンド|(?<=[A-Za-z*]) ?(?:メニュー|タブ|コマンド)")
RULE_MENU_NAME = "アプリのメニューに無いメニュー名"
RULE_ONE_TO_ONE = "画像が等倍でない"
RULE_UNKNOWN_MEDIA = "載せた画像・動画が media にない"
RULE_EMPTY_MEDIA = "空の画像・動画"
RULE_MISSING = "一覧にあるのに目次にない"
RULE_PRIVATE = "個人の情報が含まれている"
RULE_BROKEN_IMAGE = "壊れた画像"
RULE_JS_ERROR = "JS エラー"
RULE_HOVER_COLOR = "ホバーしても色が変わらない文字"
RULE_HOVER_GROUND = "ホバーで背景色が変わる"
RULE_BROKEN_LINK = "リンク切れ"
RULE_ONE_ASIDE = "文章の右に画像・動画が 2 つ以上並ぶ"
RULE_STILL_MOTION = "動きを説明する見出しの横が静止画"
RULE_NOTE_MISSING = "コマンドの説明が無い・空"
RULE_NOTE_EXTRA = "ページに無いコマンドの説明"
RULE_OPTION_MISSING = "オプションの説明が無い・空"
RULE_OPTION_EXTRA = "アプリに無いオプションの説明"
RULE_LEAD_MISSING = "コマンドのページの説明文が無い・空"
RULE_PANEL_ORDER = "パネルの並びが Panel Menu の順でない"
RULE_PLUGIN_MISSING = "拡張機能のページに無いプラグイン"
RULE_PLUGIN_EXTRA = "アプリに無いプラグイン"
RULE_PLUGIN_DEFAULT = "プラグインの初期設定がアプリと違う"
RULE_KIND_ORDER = "種類の見出しが目次の種類の順（Plugin Manager Panel のカードの行の順）でない"
RULE_LOCAL_LINK = "ページ内のリンク先が無い"
RULE_EXTENSION_ORDER = "拡張機能の表が目次の順でない"
RULE_RELATED_ONE_WAY = "関連ページのカードが片側にしかない"
RULE_THEME_ID = "ひな形（theme/template.html）の部品と同じ id"
THEME_ID = re.compile(r'(?<![\w-])id="([^"{}]+)"')
# told to the writer without failing: a motion word does not always need a clip, so the writer decides
RULE_UNWRITTEN_COUNT = "準備中のページの数"  # the release counts them until every page is written (release.STOP_UNWRITTEN)
RULE_UNDESCRIBED_COUNT = "説明の無いコマンドとオプションの数"
NOTICES = frozenset({RULE_STILL_MOTION, RULE_UNWRITTEN_COUNT, RULE_UNDESCRIBED_COUNT})
RELATED_CARDS = re.compile(r'<div class="cards ' + RELATED + r'"[^>]*>.*?<ul>(.*?)</ul></div>', re.S)
DEFAULTS = {True: "オン", False: "オフ"}
NOTE_RULES = {"missing": RULE_NOTE_MISSING, "extra": RULE_NOTE_EXTRA, "option missing": RULE_OPTION_MISSING, "option extra": RULE_OPTION_EXTRA, "lead missing": RULE_LEAD_MISSING}


@dataclass(frozen=True)
class Finding:
    page: str
    rule: str
    text: str

    @property
    def fails(self) -> bool:
        """A broken rule fails the check; a notice (NOTICES) is only told."""
        return self.rule not in NOTICES


def is_written(body: Body) -> bool:
    """Stub pages have no html."""
    return bool(body.html)


def _walk(nodes: Iterable, above: tuple[Node, ...] = ()) -> Iterable[tuple[Node, tuple[Node, ...]]]:
    for node in nodes:
        if isinstance(node, str):
            continue
        yield node, above
        yield from _walk(node.children, (*above, node))


def _text(node: Node | str, skip: Callable[[Node], bool] | None = None) -> str:
    if isinstance(node, str):
        return unescape(node)
    if node.get("lang") == "en" or (skip and skip(node)):
        return ""
    if "path" in (node.get("class") or "").split():
        return MENU_PATH_DISPLAY_SEPARATOR.join(_text(c, skip).strip() for c in node.children)
    return "".join(_text(c, skip) for c in node.children)


def _command_link(node: Node) -> bool:
    """A link to a row of a command page: its text is a command's name as the app writes it (Reset Panel Layout)."""
    return node.tag == "a" and (node.get("href") or "").startswith("commands-")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _has_class(node: Node, name: str) -> bool:
    return name in (node.get("class") or "").split()


def page_texts(body: Body, skip: Callable[[Node], bool] | None = None) -> list[str]:
    """The texts of a written page: its title, lead, and each heading, paragraph, item and cell. English spans, and the nodes
    `skip` picks, are left out."""
    texts = [body.title, body.lead, *(_text(node, skip) for node, _ in _walk(parse(body.html)) if node.tag in TEXT_TAGS)]
    return list(dict.fromkeys(_squash(text) for text in texts if text.strip()))


def panel_names(panels: list[dict]) -> set[str]:
    return {panel["app"] for panel in panels}


def check_panel_names(page: str, body: Body, panels: list[dict]) -> list[Finding]:
    """Each "〇〇 Panel" names a panel of the Panel Menu as the app writes it, spaces and all (`panels`: lists.load_panels),
    a link to a command aside; and no name takes the Japanese word after it (〇〇パネル, 〇〇 のコマンド, 〇〇 メニュー, 〇〇 タブ,
    〇〇 コマンド)."""
    names = sorted(panel_names(panels), key=len, reverse=True)
    found = []
    for text in page_texts(body, _command_link):
        rest = text
        for name in names:
            rest = rest.replace(f"{name} {lists.PANEL_WORD}", "")
        if re.search(rf"[A-Za-z0-9-] {lists.PANEL_WORD}\b", rest):
            found.append(Finding(page, RULE_UNKNOWN_PANEL, text[:60]))
    for text in page_texts(body):
        found += [Finding(page, RULE_JAPANESE_SUFFIX, text[max(0, m.start() - 20) : m.end()]) for m in JAPANESE_SUFFIX.finditer(text)]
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


def theme_ids(root: Path) -> set[str]:
    """The ids theme/template.html gives the parts around every page (the search box, the contents)."""
    return set(THEME_ID.findall((root / "theme" / "template.html").read_text("utf-8")))


def check_theme_ids(site: Site, root: Path) -> list[Finding]:
    """No id of a page (a heading's, a row's) is one of the template's: a link to it would go to that part instead."""
    taken = theme_ids(root)
    return [Finding(page, RULE_THEME_ID, f"#{ident}") for page, body in site.pages.items() for ident in sorted(_ids(body) & taken)]


def check_aside(page: str, body: Body) -> list[Finding]:
    """At most one picture or clip stands to the right of a heading's text. The heading's layout follows wiki.css:
    a table, text of notes only or `.stack` put everything under the text, where any number may follow."""
    found = []
    for node, _ in _walk(parse(body.html)):
        if node.tag != "section" or _has_class(node, "stack"):
            continue
        children = [c for c in node.children if isinstance(c, Node)]
        tags = {c.tag for c in children}
        figures = [c for c in children if c.tag == "figure"]
        tables = [c for c in children if _has_class(c, "table")]
        if not tables and tags & {"p", "ol"} and len(figures) > 1:
            found.append(Finding(page, RULE_ONE_ASIDE, f"#{node.get('id')}: {len(figures)}"))
    return found


def check_motion(page: str, body: Body) -> list[Finding]:
    """A heading whose text tells of something moving and holds a still, not a clip: a still cannot show the motion, but
    not every such text needs one, so these are notices (NOTICES)."""
    found = []
    for node, above in _walk(parse(body.html)):
        if not (node.tag == "section" or (node.tag == "div" and _has_class(node, "body"))):
            continue
        kids = [c for c in node.children if isinstance(c, Node)]
        shown = [n.tag for c in kids if c.tag == "figure" for n, _ in _walk(c.children) if n.tag in ("img", "video")]
        if not shown or "video" in shown:
            continue
        text = " ".join(_text(c) for c in kids if c.tag in ("p", "ul", "ol") or _has_class(c, "notes"))
        if words := sorted(set(MOTION.findall(text))):
            where = next((a.get("id") for a in (node, *reversed(above)) if a.get("id")), "")
            found.append(Finding(page, RULE_STILL_MOTION, f"#{where}: {'・'.join(words)}"))
    return found


def check_extension_order(page: str, body: Body) -> list[Finding]:
    """A table whose rows start with links to extension pages lists them in the order of the contents."""
    found = []
    for node, _ in _walk(parse(body.html)):
        if node.tag != "table":
            continue
        rows = [n for n, _ in _walk(node.children) if n.tag == "tr"]
        firsts = [next((c for c in row.children if isinstance(c, Node) and c.tag in ("td", "th")), None) for row in rows]
        hrefs = [a.get("href") or "" for cell in firsts if cell for a, _ in _walk(cell.children) if a.tag == "a"]
        names = [m[1] for href in hrefs if (m := re.fullmatch(r"extension-(\w+)\.html", href)) and m[1] in lists.EXTENSIONS]
        if names != sorted(names, key=lists.EXTENSIONS.index):
            found.append(Finding(page, RULE_EXTENSION_ORDER, " → ".join(names)))
    return found


def check_text(site: Site, panels: list[dict]) -> list[Finding]:
    """The links to a part of a page, and on every written page the panel names, and at most one picture or clip beside
    each heading's text, a clip beside a text that tells of motion, tables of extensions in the contents' order."""
    found = check_links(site)
    for page, body in site.pages.items():
        if is_written(body):
            found += check_panel_names(page, body, panels) + check_aside(page, body) + check_motion(page, body) + check_extension_order(page, body)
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


def check_empty_media(root: Path) -> list[Finding]:
    """No file of media is empty: the browser opens the pages in one theme and size, so it does not meet the others."""
    return [Finding("media", RULE_EMPTY_MEDIA, path.name) for path in sorted((root / "media").glob("*")) if not path.stat().st_size]


def menu_paths(app: lists.AppLists) -> set[tuple[str, ...]]:
    """Every submenu and command of the app's menus, the other programs' (lists.OTHER_MENUS) included, as the path of names
    the app shows: ("Widgets", "GridViewer", "Layout")."""
    names = {command["id"]: command["display"] for command in app.commands}
    paths: set[tuple[str, ...]] = set()
    for row in app.menus + sum(app.other_menus().values(), []):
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
            names = tuple(_text(c).strip() for c in node.children)
            if names[0] in tops and names not in paths:
                found.append(Finding(page, RULE_MENU_NAME, MENU_PATH_DISPLAY_SEPARATOR.join(names)))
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
    """The user's name and user-folder paths must not be in the shot records, the page text or the lists (the command pages)."""
    name = user_name()
    patterns = [re.escape("C:/Users"), re.escape("C:\\Users")]
    if name:
        patterns.append(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])")
    found: list[Finding] = []
    lists = [path for path in sorted((root / "lists").rglob("*")) if path.suffix in (".toml", ".json")]
    sources = [*sorted((root / "shots").rglob("*.json")), *sorted((root / "pages" / "ja").glob("*.md")), *lists]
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
    if (c.fontWeight === '700' && !e.closest('h1,h2,h3,h4,button,summary,.brand,.cards a,.pager a,.opts,.menu,.where')) say('文中の太字', e);
  }
  const colors = (e) => [e, ...e.querySelectorAll('*')].flatMap((x) => [null, '::before', '::after'].flatMap((p) => {
    const c = cs(x, p); if (p && c.content === 'none') return [];
    return [c.color, c.backgroundColor, c.fill, c.borderTopWidth === '0px' ? '' : c.borderTopColor];
  }));
  all('button, summary', (e) => { if (!colors(e).includes(green)) say('操作するボタンに緑の印がない', e); });
  all('button, summary, .opts, .cards a, .pager a', (e) => { const c = colors(e); if (c.includes(green) && c.includes(blue)) say('1 つの部品に青と緑が混ざっている', e); });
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
    const wanted = e.matches('.cards a, .pager a, .brand, #nav .page > a') && !e.matches('.toc a') ? blue : green;
    const words = [...e.querySelectorAll('*'), e].filter((x) => x.checkVisibility() && [...x.childNodes].some((n) => n.nodeType === 3 && n.data.trim()));
    out.push([words.filter((x) => getComputedStyle(x).color !== wanted).map((x) => x.textContent), getComputedStyle(e).backgroundColor === still ? null : e.innerText]);
    chain.forEach((x) => x.classList.remove(HOVERED));
  }
  rules.forEach(([r, s]) => { r.selectorText = s; });
  scrollTo(0, 0);
  return out;
}"""
OPEN_MENUS = "document.querySelectorAll('.mi > button.nm, .mi .ot').forEach((b) => b.click());"
PRESS = ".cards a, .pager a, .brand, main summary, main button, .opts label, #nav summary, #nav .page > a, #nav .toc a"
READ_STYLESHEETS = "--allow-file-access-from-files"  # HOVER rewrites the :hover rules, and a file page may not read its stylesheets otherwise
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


def related_links(html: str) -> set[str]:
    """The pages the related cards of a built page lead to (those of its plugins included)."""
    return {href.split("#")[0].removesuffix(".html") for block in RELATED_CARDS.findall(html) for href in re.findall(r'href="([^"]+)"', block)}


def check_related(out: Path) -> list[Finding]:
    """A related card leads both ways: the page it leads to has one back. A page not written yet is passed over as a
    target (the cards of an extension's plugins are not there yet)."""
    pages = {path.stem: path.read_text("utf-8") for path in sorted(out.glob("*.html")) if path.name != "index.html"}
    links = {page: related_links(html) for page, html in pages.items()}
    written = built_pages(out).keys()
    return [Finding(page, RULE_RELATED_ONE_WAY, f"→ {target}") for page in sorted(links) for target in sorted(links[page]) if target in written and page not in links.get(target, ())]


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
