import json
import os
import re
import shutil
import time
import tomllib
from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

from wafer.plugin.wiki import WIKI_URL
from wikitools import lists, menus
from wikitools.parts import Body, Media, WikiError, bilingual, cards, render_body

MEDIA_FILE = re.compile(r"(?P<name>.+?)(?P<light>-light)?(?P<retina>@2x)?\.(?P<ext>webp|mp4)")
BUILD_MARKER = ".wiki-build"
MARKER_TEXT = "made by wiki build\n"
NEW_SUFFIX = ".wiki-new"
OLD_SUFFIX = ".wiki-old"
SWAP_TRIES = 20
SWAP_WAIT = 0.1
TEMPLATE_FIELD = re.compile(r"\{\{(\w+)\}\}")
LEAD = re.compile(r'<p class="lead">(.*?)</p>', re.DOTALL)
TAG = re.compile(r"<[^>]+>")
STUB_TEXT = ("このページは準備中です。", "Not written yet.")
PREV = ("前のページ", "Previous")
NEXT = ("次のページ", "Next")


@dataclass(frozen=True)
class Leaf:
    page: str
    ja: str
    en: str


@dataclass(frozen=True)
class Folder:
    ja: str
    en: str
    items: tuple["Leaf | Folder", ...]


@dataclass(frozen=True)
class Group:
    ja: str
    en: str
    items: tuple["Leaf | Folder", ...]


@dataclass
class Site:
    pages: dict[str, Body]
    index: list[dict]
    files: dict[str, str] = field(default_factory=dict)
    """The text files build writes, by name; the theme's other files and the media are copied as they are."""


def scan_media(folder: Path) -> dict[str, Media]:
    found: dict[str, dict] = {}
    if not folder.is_dir():
        return {}
    for path in sorted(folder.iterdir()):
        match = MEDIA_FILE.fullmatch(path.name)
        if not match:
            continue
        entry = found.setdefault(match["name"], {"video": False, "retina": False, "themed": False, "size": None})
        if match["ext"] == "mp4":
            entry["video"] = True
        elif match["retina"]:
            entry["retina"] = True
        elif not match["light"]:
            with Image.open(path) as image:
                entry["size"] = image.size
        if match["light"]:
            entry["themed"] = True
    return {name: media_of(name, entry) for name, entry in found.items() if entry["size"]}


def media_of(name: str, entry: dict) -> Media:
    """A clip is recorded at twice its page size, so its poster (the first frame) is too."""
    width, height = entry["size"]
    if entry["video"]:
        width, height = width // 2, height // 2
    return Media(name, width, height, video=entry["video"], retina=entry["retina"], themed=entry["themed"])


def list_entries(root: Path, source: str) -> list[Leaf | Folder]:
    """Entries of a `from = "lists:<name>"` folder. Empty while lists/app.json does not exist."""
    kind, _, name = source.partition(":")
    if kind != "lists":
        raise WikiError(f"nav.toml: from = {source!r} is not a list (use lists:<name>)")
    entries: list[Leaf | Folder] = []
    for item in lists.nav_items(lists.load(root), lists.load_panels(root), name):
        if isinstance(item[2], list):
            entries.append(Folder(item[0], item[1], tuple(Leaf(*page) for page in item[2])))
        else:
            entries.append(Leaf(*item))
    return entries


def parse_items(root: Path, raw_items: list[dict]) -> tuple[Leaf | Folder, ...]:
    items: list[Leaf | Folder] = []
    for raw in raw_items:
        if "page" in raw:
            items.append(Leaf(raw["page"], raw["ja"], raw["en"]))
            continue
        children = list_entries(root, raw["from"]) if "from" in raw else parse_items(root, raw.get("items", []))
        if children:
            items.append(Folder(raw["ja"], raw["en"], tuple(children)))
    return tuple(items)


def load_nav(root: Path) -> list[Group]:
    try:
        data = tomllib.loads((root / "nav.toml").read_text("utf-8-sig"))
        return [Group(g["ja"], g["en"], parse_items(root, g["items"])) for g in data["group"]]
    except (OSError, tomllib.TOMLDecodeError, KeyError) as exc:
        raise WikiError(f"nav.toml: {exc!r}") from exc


def leaves(items, trail):
    for item in items:
        if isinstance(item, Folder):
            yield from leaves(item.items, trail + [(item.ja, item.en)])
        else:
            yield item, trail


def nav_html(groups: list[Group], current: str, toc: list[tuple[str, ...]]) -> str:
    def entry(item) -> str:
        if isinstance(item, Folder):
            inside = [leaf.page for leaf, _ in leaves(item.items, [])]
            opened = " open" if current in inside else ""
            children = "".join(entry(child) for child in item.items)
            return f"<li><details{opened}><summary>{bilingual(item.ja, item.en)}<em>{len(inside)}</em></summary><ul>{children}</ul></details></li>"
        here = item.page == current
        sub = ""
        if here and toc:
            sub = '<ul class="toc">' + "".join(f'<li{" class=sub" if mark else ""}><a href="#{i}">{t}</a></li>' for i, t, *mark in toc) + "</ul>"
        return f'<li class="page{" here" if here else ""}"><a href="{item.page}.html"{" aria-current=page" if here else ""}>{bilingual(item.ja, item.en)}</a>{sub}</li>'

    return "".join(f"<div class=group><h2>{bilingual(g.ja, g.en)}</h2><ul>{''.join(entry(i) for i in g.items)}</ul></div>" for g in groups)


class SectionIndexer(HTMLParser):
    """Collects the text of each section, per language."""

    def __init__(self, ja: str, en: str, alias: str, place: tuple[str, str] | None = None):
        super().__init__()
        self.ja, self.en = ja, en
        self.place = list(place or (ja, en))
        self.stack: list[tuple[str, str | None, bool, bool]] = []  # tag, lang, left out of the index, the name of a row
        self.rows: list[dict] = []
        self.current: dict = {}
        self.start("", alias)

    def start(self, ident: str, alias: str = "") -> None:
        self.current = {"id": ident, "h": {"ja": "", "en": ""}, "t": {"ja": "", "en": ""}, "a": alias}
        self.rows.append(self.current)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("img", "br", "input", "source"):
            return
        if tag == "section" and "data-noindex" not in a:
            self.start(a.get("id", ""), a.get("data-alias", ""))
        if tag in ("tr", "div") and "." in a.get("id", ""):
            self.start(a["id"])
        self.stack.append((tag, a.get("lang"), "data-noindex" in a, tag == "th" or "nm" in (a.get("class") or "").split()))

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()[0] != tag:
            pass

    def handle_data(self, data):
        if not data.strip() or any(skip for _, _, skip, _ in self.stack):
            return
        tags = [t for t, *_ in self.stack]
        if {"em", "script", "thead", "button", "h4"} & set(tags):
            return
        if "small" in tags:
            self.current["a"] += " " + data
            return
        lang = next((lang for _, lang, _, _ in reversed(self.stack) if lang), None)
        heading = bool({"h1", "h2", "h3"} & set(tags)) or (any(name for *_, name in self.stack) and "." in self.current["id"])
        where = "h" if heading else "t"
        for code in (lang,) if lang else ("ja", "en"):
            self.current[where][code] += data.strip() + " "

    def entries(self, page: str) -> list[dict]:
        out = []
        for r in self.rows:
            if any(r["h"].values()) or any(r["t"].values()):
                out.append(
                    {
                        "u": f"{page}.html" + (f"#{r['id']}" if r["id"] else ""),
                        "p": self.place,
                        "h": [r["h"]["ja"].strip() or self.ja, r["h"]["en"].strip() or self.en],
                        "t": [r["t"]["ja"].strip(), r["t"]["en"].strip()],
                        "a": r["a"].strip(),
                    }
                )
        return out


def page_main(body: Body, stub: Leaf | None, card: str = "") -> str:
    if stub:
        return f'<h1>{bilingual(stub.ja, stub.en)}</h1><p class="lead" data-noindex>{bilingual(*STUB_TEXT)}</p>\n{card}'
    lead = f'\n<p class="lead">{escape(body.lead)}</p>' if body.lead else ""
    return f"<h1>{escape(body.title)}</h1>{lead}\n{card}{body.html}"


def related_cards(app_lists: lists.AppLists, panels: list[dict], nav: dict[str, tuple[Leaf, list]]) -> tuple[dict[str, str], dict[str, dict[tuple[str, str], str]]]:
    """The cards to the related pages (lists.related_pages), one for each page: by panel or command page id, those under
    its lead; by extension page, by (kind heading, plugin name), those of a plugin's frame. Pages not in the contents
    (nav: page -> (leaf, [group, folder, ...])) are left out. A card shows the page's name (a command page its menu) and,
    as its note, where the page sits in the contents: its group and folders."""
    pages = lists.command_pages(app_lists)

    def link(page: str) -> tuple[str, str, str]:
        leaf, trail = nav[page]
        title = lists.link_title(pages[page]) if page in pages else (leaf.ja, leaf.en)
        return page, bilingual(*title), trail

    def block(targets: list[str]) -> str:
        shown = [link(page) for page in targets if page in nav]
        return cards(shown) if shown else ""

    related = lists.related_pages(app_lists, panels)
    page_cards = {page: html for page, targets in related.pages.items() if page in nav and (html := block(targets))}
    plugin_cards = {page: {(lists.kind_title(kind), name): html for (kind, name), targets in by_plugin.items() if (html := block(targets))} for page, by_plugin in related.plugin_cards.items()}
    return page_cards, plugin_cards


def pagers(order: list[str], stubs: set[str], names: dict[str, tuple[str, str]]) -> dict[str, str]:
    """Page id -> the links to the pages before and after it in the contents, so that Next alone reads every page.
    Unwritten pages are passed over (a reader would stop on an empty page), but carry the links themselves."""
    written = [page for page in order if page not in stubs]
    place = {page: i for i, page in enumerate(order)}
    out: dict[str, str] = {}
    for page in order:
        before = [p for p in written if place[p] < place[page]]
        after = [p for p in written if place[p] > place[page]]
        links = [(rel, words, near) for rel, words, near in (("prev", PREV, before[-1:]), ("next", NEXT, after[:1])) if near]
        items = "".join(f'<li class="{rel}"><a href="{near[0]}.html" rel="{rel}"><b>{bilingual(*words)}</b><span>{bilingual(*names[near[0]])}</span></a></li>' for rel, words, near in links)
        out[page] = f'<nav class="pager" data-noindex><ul>{items}</ul></nav>' if items else ""
    return out


def fill(template: str, fields: dict[str, str]) -> str:
    def field(match: re.Match) -> str:
        if match[1] not in fields:
            raise WikiError(f"theme/template.html: unknown field {match[0]}")
        return fields[match[1]]

    return TEMPLATE_FIELD.sub(field, template)


def page_url(page: str) -> str:
    """The one address search engines keep of a page: index.html is a copy of the page intro."""
    return WIKI_URL if page == "intro" else f"{WIKI_URL}{page}.html"


def description(main: str) -> str:
    """The page's lead for the search engines to show under its title; a page without one has none."""
    lead = LEAD.search(main)
    return f'<meta name="description" content="{TAG.sub("", lead[1]).replace(chr(34), "&quot;")}">' if lead else ""


def sitemap(pages: list[str]) -> str:
    urls = "".join(f"<url><loc>{page_url(page)}</loc></url>\n" for page in pages)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'


def app_version() -> str:
    """The release the site belongs to: a commit after its tag (the merge into main) still shows that release."""
    from wafer import __version__

    return __version__.split(".dev")[0]


def made_by_build(folder: Path) -> bool:
    return not any(folder.iterdir()) or (folder / BUILD_MARKER).is_file()


def mark(folder: Path) -> None:
    (folder / BUILD_MARKER).write_text(MARKER_TEXT, encoding="utf-8")


def tidy(folder: Path) -> None:
    """Deletes what it can of a folder build made. Files another program holds stay, marked, for a later build to delete."""
    shutil.rmtree(folder, ignore_errors=True)
    if folder.is_dir():
        mark(folder)


def discard(folder: Path) -> None:
    """Deletes a folder build made, or stops the build if it cannot."""
    if not folder.exists():
        return
    if not made_by_build(folder):
        raise WikiError(f"refusing to delete {folder}: it was not made by build (no {BUILD_MARKER})")
    tidy(folder)
    if folder.exists():
        raise WikiError(f"could not delete {folder}: a program holds a file in it")


def stage(root: Path, out: Path) -> Path:
    """An empty folder next to `out` to build the site in; `out` stays as it is until swap."""
    if out == root or root.is_relative_to(out):
        raise WikiError(f"refusing to build into {out}: it contains {root}")
    if out.exists() and not made_by_build(out):
        raise WikiError(f"refusing to delete {out}: it was not made by build (no {BUILD_MARKER})")
    new = out.with_name(out.name + NEW_SUFFIX)
    discard(new)
    new.mkdir(parents=True)
    mark(new)
    return new


def swap(new: Path, out: Path) -> None:
    """Puts the built site in place of `out`. While a program holds a file in `out`, retries briefly, then gives up and keeps `out`."""
    old = out.with_name(out.name + OLD_SUFFIX)
    discard(old)
    for attempt in range(SWAP_TRIES):
        try:
            if out.exists():
                os.replace(out, old)
            os.replace(new, out)
            break
        except PermissionError as exc:
            if attempt == SWAP_TRIES - 1:
                if old.exists() and not out.exists():
                    os.replace(old, out)
                tidy(new)
                raise WikiError(f"could not replace {out}: it is in use ({exc}); the previous site stays") from exc
            time.sleep(SWAP_WAIT)
    tidy(old)


def build(root: Path, out: Path, version: str | None = None) -> Site:
    site = render(root, version)
    root, out = root.resolve(), out.resolve()
    new = stage(root, out)
    try:
        write_site(root, new, site.files)
    except BaseException:
        tidy(new)
        raise
    swap(new, out)
    return site


def render(root: Path, version: str | None = None) -> Site:
    """The site build makes from the wiki at `root`, without writing it."""
    groups = load_nav(root)
    entries: list[tuple[Leaf, list]] = []
    for group in groups:
        entries += [(leaf, [(group.ja, group.en)] + trail) for leaf, trail in leaves(group.items, [])]
    ids = [leaf.page for leaf, _ in entries]
    if len(set(ids)) != len(ids):
        raise WikiError(f"nav.toml: page '{next(i for i in ids if ids.count(i) > 1)}' is listed twice")
    if "intro" not in ids:
        raise WikiError("nav.toml: page 'intro' is missing")

    pages_dir = root / "pages" / "ja"
    for source in sorted(pages_dir.glob("*.md")) if pages_dir.is_dir() else []:
        if source.stem not in ids:
            raise WikiError(f"pages/ja/{source.name} is not listed in nav.toml")

    media = scan_media(root / "media")
    page_ids = set(ids)
    app_lists = lists.load(root)
    command_pages = lists.command_pages(app_lists)
    inputs = lists.default_inputs(root.parent) if command_pages.keys() & page_ids else {}
    panels = lists.load_panels(root)
    cards, plugin_cards = related_cards(app_lists, panels, {leaf.page: (leaf, trail) for leaf, trail in entries})
    notes = lists.load_notes(root, app_lists)
    bodies: dict[str, Body] = {}
    stubs: set[str] = set()
    generated: set[str] = set()
    for leaf, _ in entries:
        source = root / "pages" / "ja" / f"{leaf.page}.md"
        if leaf.page in command_pages:
            if source.is_file():
                raise WikiError(f"pages/ja/{source.name}: command pages are made from {lists.LISTS_FILE}, not written")
            page_notes = notes.get(leaf.page, lists.PageNotes(False, {}))
            html, toc = menus.menu_page(app_lists, leaf.page, page_notes, inputs, cards.get(leaf.page, ""), media, page_ids, panels)
            bodies[leaf.page] = Body(command_pages[leaf.page].ja, "", "", html, toc)
            generated.add(leaf.page)
        elif source.is_file():
            bodies[leaf.page] = render_body(leaf.page, source.read_text("utf-8-sig"), media, page_ids, plugin_cards.get(leaf.page))
        else:
            bodies[leaf.page] = Body(leaf.ja, "", "", "", [])
            stubs.add(leaf.page)

    names = {leaf.page: lists.link_title(command_pages[leaf.page]) if leaf.page in command_pages else (leaf.ja, leaf.en) for leaf, _ in entries}
    feet = pagers(ids, stubs, names)
    files, index = site_files(root, groups, entries, bodies, stubs, generated, cards, feet, version or app_version())
    return Site(bodies, index, files)


def site_files(root: Path, groups, entries, bodies, stubs, generated, cards: dict[str, str], feet: dict[str, str], version: str) -> tuple[dict[str, str], list[dict]]:
    template = (root / "theme" / "template.html").read_text("utf-8")
    files: dict[str, str] = {}
    aliases = lists.page_aliases(lists.load_panels(root))
    index: list[dict] = []
    for leaf, trail in entries:
        body = bodies[leaf.page]
        stub = leaf.page in stubs
        main = body.html if leaf.page in generated else page_main(body, leaf if stub else None, cards.get(leaf.page, ""))
        crumb = "".join(f"<span>{bilingual(*names)}</span>" for names in trail)
        html = fill(
            template,
            {
                "title": escape(body.title),
                "description": description(main),
                "url": page_url(leaf.page),
                "nav": nav_html(groups, leaf.page, body.toc),
                "crumb": crumb,
                "main": main,
                "pager": feet[leaf.page],
                "version": escape(version),
            },
        )
        files[f"{leaf.page}.html"] = html
        if leaf.page == "intro":
            files["index.html"] = html
        if not stub:
            place = (f"{trail[-1][0]} / {leaf.ja}", f"{trail[-1][1]} / {leaf.en}") if leaf.page in generated else None
            alias = " ".join(filter(None, [body.alias, aliases.get(leaf.page, "")]))
            indexer = SectionIndexer(leaf.ja, leaf.en, alias, place)
            indexer.feed(main)
            index += indexer.entries(leaf.page)

    files["sitemap.xml"] = sitemap([leaf.page for leaf, _ in entries if leaf.page not in stubs])
    files["search-index.js"] = "window.WIKI_INDEX=" + json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    return files, index


def write_site(root: Path, out: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")
    for path in (root / "theme").iterdir():
        if path.name != "template.html":
            shutil.copy2(path, out / path.name)
    if (root / "media").is_dir():
        shutil.copytree(root / "media", out / "media")
