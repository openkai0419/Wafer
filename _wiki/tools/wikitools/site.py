import json
import re
import shutil
import tomllib
from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image

from wikitools import lists
from wikitools.parts import Body, Media, WikiError, bilingual, render_body

MEDIA_FILE = re.compile(r"(?P<name>.+?)(?P<light>-light)?(?P<retina>@2x)?\.(?P<ext>webp|mp4)")
BUILD_MARKER = ".wiki-build"
TEMPLATE_FIELD = re.compile(r"\{\{(\w+)\}\}")
STUB_TEXT = ("このページは準備中です。", "Not written yet.")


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
        data = tomllib.loads((root / "nav.toml").read_text("utf-8"))
        return [Group(g["ja"], g["en"], parse_items(root, g["items"])) for g in data["group"]]
    except (OSError, tomllib.TOMLDecodeError, KeyError) as exc:
        raise WikiError(f"nav.toml: {exc!r}") from exc


def leaves(items, trail):
    for item in items:
        if isinstance(item, Folder):
            yield from leaves(item.items, trail + [(item.ja, item.en)])
        else:
            yield item, trail


def nav_html(groups: list[Group], current: str, toc: list[tuple[str, str]]) -> str:
    def entry(item) -> str:
        if isinstance(item, Folder):
            inside = [leaf.page for leaf, _ in leaves(item.items, [])]
            opened = " open" if current in inside else ""
            children = "".join(entry(child) for child in item.items)
            return f"<li><details{opened}><summary>{bilingual(item.ja, item.en)}<em>{len(inside)}</em></summary><ul>{children}</ul></details></li>"
        here = item.page == current
        sub = ""
        if here and toc:
            sub = '<ul class="toc">' + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in toc) + "</ul>"
        return f'<li class="page{" here" if here else ""}"><a href="{item.page}.html"{" aria-current=page" if here else ""}>{bilingual(item.ja, item.en)}</a>{sub}</li>'

    return "".join(f"<div class=group><h2>{bilingual(g.ja, g.en)}</h2><ul>{''.join(entry(i) for i in g.items)}</ul></div>" for g in groups)


class SectionIndexer(HTMLParser):
    """Collects the text of each section, per language."""

    def __init__(self, ja: str, en: str, alias: str, place: tuple[str, str] | None = None):
        super().__init__()
        self.ja, self.en = ja, en
        self.place = list(place or (ja, en))
        self.stack: list[tuple[str, str | None, bool]] = []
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
        if tag == "tr" and "." in a.get("id", ""):
            self.start(a["id"])
        self.stack.append((tag, a.get("lang"), "data-noindex" in a))

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()[0] != tag:
            pass

    def handle_data(self, data):
        if not data.strip() or any(skip for *_, skip in self.stack):
            return
        tags = [t for t, *_ in self.stack]
        if {"em", "script", "thead", "button"} & set(tags):
            return
        if "small" in tags:
            self.current["a"] += " " + data
            return
        lang = next((lang for _, lang, _ in reversed(self.stack) if lang), None)
        heading = "h2" in tags or "h1" in tags or ("th" in tags and "." in self.current["id"])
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


def page_main(body: Body, stub: Leaf | None) -> str:
    if stub:
        return f'<h1>{bilingual(stub.ja, stub.en)}</h1><p class="lead" data-noindex>{bilingual(*STUB_TEXT)}</p>'
    lead = f'\n<p class="lead">{escape(body.lead)}</p>' if body.lead else ""
    return f"<h1>{escape(body.title)}</h1>{lead}\n{body.html}"


def fill(template: str, fields: dict[str, str]) -> str:
    return TEMPLATE_FIELD.sub(lambda m: fields[m[1]], template)


def app_version() -> str:
    from wafer import __version__

    return __version__


def prepare_out(root: Path, out: Path) -> None:
    root, out = root.resolve(), out.resolve()
    if out == root or root.is_relative_to(out):
        raise WikiError(f"refusing to build into {out}: it contains {root}")
    if out.exists():
        if any(out.iterdir()) and not (out / BUILD_MARKER).is_file():
            raise WikiError(f"refusing to delete {out}: it was not made by build (no {BUILD_MARKER})")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / BUILD_MARKER).write_text("made by wiki build\n", encoding="utf-8")


def build(root: Path, out: Path, version: str | None = None) -> Site:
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
    template = (root / "theme" / "template.html").read_text("utf-8")
    page_ids = set(ids)
    app_lists = lists.load(root)
    command_groups = lists.command_groups(app_lists)
    inputs = lists.default_inputs(root.parent) if command_groups.keys() & page_ids else {}
    aliases = lists.page_aliases(lists.load_panels(root))
    bodies: dict[str, Body] = {}
    stubs: set[str] = set()
    generated: set[str] = set()
    for leaf, _ in entries:
        source = root / "pages" / "ja" / f"{leaf.page}.md"
        if leaf.page in command_groups:
            if source.is_file():
                raise WikiError(f"pages/ja/{source.name}: command pages are made from {lists.LISTS_FILE}, not written")
            html = lists.command_page(app_lists, leaf.page, inputs)
            bodies[leaf.page] = Body(lists.command_title(command_groups[leaf.page][0]), "", "", html, [])
            generated.add(leaf.page)
        elif source.is_file():
            bodies[leaf.page] = render_body(leaf.page, source.read_text("utf-8"), media, page_ids)
        else:
            bodies[leaf.page] = Body(leaf.ja, "", "", "", [])
            stubs.add(leaf.page)

    prepare_out(root, out)
    version = version or app_version()
    index: list[dict] = []
    for leaf, trail in entries:
        body = bodies[leaf.page]
        stub = leaf.page in stubs
        main = body.html if leaf.page in generated else page_main(body, leaf if stub else None)
        crumb = "".join(f"<span>{bilingual(*names)}</span>" for names in trail)
        html = fill(
            template,
            {
                "title": escape(body.title),
                "nav": nav_html(groups, leaf.page, body.toc),
                "crumb": crumb,
                "main": main,
                "version": escape(version),
            },
        )
        (out / f"{leaf.page}.html").write_text(html, encoding="utf-8")
        if leaf.page == "intro":
            (out / "index.html").write_text(html, encoding="utf-8")
        if not stub:
            place = (f"{trail[-1][0]} / {leaf.ja}", f"{trail[-1][1]} / {leaf.en}") if leaf.page in generated else None
            alias = " ".join(filter(None, [body.alias, aliases.get(leaf.page, "")]))
            indexer = SectionIndexer(leaf.ja, leaf.en, alias, place)
            indexer.feed(main)
            index += indexer.entries(leaf.page)

    script = "window.WIKI_INDEX=" + json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    (out / "search-index.js").write_text(script, encoding="utf-8")
    for path in (root / "theme").iterdir():
        if path.name != "template.html":
            shutil.copy2(path, out / path.name)
    if (root / "media").is_dir():
        shutil.copytree(root / "media", out / "media")
    return Site(bodies, index)
