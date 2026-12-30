# ruff: noqa: RUF001
# Pages are Japanese, so full-width parentheses and the path separator are the point.

import re
from collections.abc import Mapping
from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser

import markdown
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor

from wafer.plugin.registry import MENU_PATH_DISPLAY_SEPARATOR

VOID = {"img", "br", "hr", "input", "meta", "link", "col", "source"}
BLOCKS = {"p", "ul", "ol", "pre", "table", "blockquote", "div", "figure", "section"}
PLAY_BUTTON = '<button class="play" type="button"><span class="stop">動画を停止</span><span class="go">動画を再生</span></button>'
INLINE_NUMBER = re.compile(r"（(\d+)）")
PAGE_LINK = re.compile(r"([\w-]+)\.md(#[^\s#?/]+)?")
# The fixed items of a plugin (#### under its ### name), in this order; a plugin leaves out the ones it has no use for.
PLUGIN_ITEMS = ("概要", "対応拡張子", "追加されるもの", "できること")
PLUGIN = "plugin"
ITEM = "item"
WARNING = "! "  # a paragraph starting with it is a warning (group_notes)
SUB = "sub"  # marks a contents entry one step in (a plugin under its kind)


MARKDOWN_IMAGE = "data-markdown"


class ImageMarker(Treeprocessor):
    def run(self, root):
        for image in root.iter("img"):
            image.set(MARKDOWN_IMAGE, "")


class ImageMarkerExtension(Extension):
    def extendMarkdown(self, md):
        md.treeprocessors.register(ImageMarker(md), "image_marker", 5)


@dataclass(frozen=True)
class Media:
    name: str
    width: int
    height: int
    video: bool
    retina: bool
    themed: bool


class WikiError(Exception):
    pass


def bilingual(ja: str, en: str) -> str:
    return f'<span lang="ja">{ja}</span><span lang="en">{en}</span>' if ja != en else ja


RELATED = "related"
RELATED_LABEL = ("関連ページ：", "Related page:")  # heads each card's note, telling them from the cards that lead on
# After the label: a break and no space in Japanese, a space in English ("·" read as "・", listing the label beside the folders).
RELATED_BREAK = bilingual("<wbr>", " ")


def cards(links: list[tuple[str, str, list[tuple[str, str]]]]) -> str:
    """Cards (page, title, folders) to the related pages, one for each page, noted "関連ページ：group / folder / ..."
    ("Related page: group / ..."; the contents' folders the page sits in, "/" for folders as "›" is a menu's place),
    breaking only after the label's colon or "/"; kept out of the search (they only lead on)."""
    def note(folders: list[tuple[str, str]]) -> str:
        parts = [(folder, " /") for folder in folders[:-1]] + [(folders[-1], "")]
        path = " ".join(f"<span>{bilingual(*words)}{mark}</span>" for words, mark in parts)
        return f"<span>{bilingual(*RELATED_LABEL)}</span>{RELATED_BREAK}{path}"

    items = "".join(f'<li><a href="{page}.html"><b>{title}</b><span>{note(folders)}</span></a></li>' for page, title, folders in links)
    return f'<div class="cards {RELATED}" data-noindex><ul>{items}</ul></div>\n'


@dataclass
class Body:
    title: str
    lead: str
    alias: str
    html: str
    toc: list[tuple[str, ...]]  # (id, text), or (id, text, SUB) for an entry one step in


class Node:
    def __init__(self, tag, attrs=()):
        self.tag = tag
        self.attrs = list(attrs)
        self.children = []

    def get(self, key):
        return next((v for k, v in self.attrs if k == key), None)

    def text(self):
        return "".join(c if isinstance(c, str) else c.text() for c in self.children)


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.root = Node("")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)

    def handle_entityref(self, name):
        self.stack[-1].children.append(f"&{name};")

    def handle_charref(self, name):
        self.stack[-1].children.append(f"&#{name};")

    def handle_comment(self, data):
        self.stack[-1].children.append(f"<!--{data}-->")


def parse(html):
    builder = TreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root.children


def open_tag(node):
    parts = [node.tag]
    for key, value in node.attrs:
        parts.append(key if value is None else f'{key}="{escape(value, quote=True)}"')
    return "<" + " ".join(parts) + ">"


def serialize(item):
    if isinstance(item, str):
        return item
    inner = "".join(serialize(c) for c in item.children)
    if item.tag in VOID:
        return open_tag(item)
    return f"{open_tag(item)}{inner}</{item.tag}>"


def serialize_blocks(items):
    return "\n".join(serialize(i) for i in items if not (isinstance(i, str) and not i.strip()))


def element(tag, children, **attrs):
    node = Node(tag, [(k.rstrip("_").replace("_", "-"), v) for k, v in attrs.items()])
    node.children = list(children)
    return node


class Converter:
    def __init__(self, page, source, media, pages, plugin_cards=None):
        self.page = page
        self.lines = source.splitlines()
        self.media = media
        self.pages = pages
        self.plugin_cards = plugin_cards or {}
        self.kind = ""

    def fail(self, needle, reason):
        line = next((n for n, text in enumerate(self.lines, 1) if needle in text), 1)
        raise WikiError(f"{self.page}:{line}: {reason}")

    def inline(self, children):
        for i, child in enumerate(children):
            if isinstance(child, str):
                children[i] = INLINE_NUMBER.sub(r'（<i class="n">\1</i>）', child)
                continue
            if child.tag in ("code", "pre"):
                continue
            if child.tag == "img" and child.get(MARKDOWN_IMAGE) is not None:
                src = child.get("src")
                self.fail(f"]({src}", f"image '{src}' must be a paragraph of its own")
            if child.tag == "strong":
                self.bold(child)
            elif child.tag == "a":
                self.link(child)
            self.inline(child.children)

    def bold(self, node):
        node.tag = "b"
        text = node.text()
        if MENU_PATH_DISPLAY_SEPARATOR not in text:
            return
        names = [name.strip() for name in text.split(MENU_PATH_DISPLAY_SEPARATOR)]
        node.attrs = [("class", "path")]
        node.children = [element("span", [name, element("i", [])]) for name in names[:-1]] + [element("span", [names[-1]])]

    def link(self, node):
        href = node.get("href") or ""
        match = PAGE_LINK.fullmatch(href)
        if not match:
            if "://" not in href and re.search(r"\.md(?:[#?/]|$)", href):
                self.fail(href, f"link '{href}' must be <page>.md or <page>.md#<id>")
            return
        name, fragment = match.group(1), match.group(2) or ""
        if name not in self.pages:
            self.fail(href, f"unknown page '{name}'")
        node.attrs = [("href", f"{name}.html{fragment}") if k == "href" else (k, v) for k, v in node.attrs]

    def figure(self, paragraph):
        images = [c for c in paragraph.children if not isinstance(c, str)]
        if not images or any(c.tag != "img" or c.get(MARKDOWN_IMAGE) is None for c in images):
            return None
        if any(isinstance(c, str) and c.strip() for c in paragraph.children):
            return None
        shots = []
        clip = False
        for image in images:
            src = image.get("src")
            media = self.media.get(src)
            if media is None:
                self.fail(f"]({src}", f"unknown media '{src}'")
            alt = image.get("alt") or ""
            base = f"media/{media.name}"
            if media.video:
                clip = True
                attrs = [("data-themed", None)] if media.themed else []
                attrs += [
                    ("src", f"{base}.mp4"),
                    ("poster", f"{base}.webp"),
                    ("width", str(media.width)),
                    ("height", str(media.height)),
                    ("muted", None),
                    ("loop", None),
                    ("playsinline", None),
                    ("aria-label", alt),
                ]
                inner = Node("video", attrs)
            else:
                attrs = [("data-themed", None)] if media.themed else []
                attrs.append(("src", f"{base}.webp"))
                if media.retina:
                    attrs.append(("srcset", f"{base}@2x.webp 2x"))
                attrs += [
                    ("width", str(media.width)),
                    ("height", str(media.height)),
                    ("loading", "lazy"),
                    ("alt", alt),
                ]
                inner = Node("img", attrs)
            shots.append(element("div", [inner], class_="shot"))
        figure = Node("figure", [("class", "clip")] if clip else [])
        if clip:
            figure.children.append(PLAY_BUTTON)
        figure.children += shots
        return figure

    def steps(self, ol):
        ol.attrs = [("class", "steps")]
        number = int(ol.get("start") or 1)
        for li in ol.children:
            if isinstance(li, str):
                continue
            main, code, small, rest = [], [], [], []
            for child in li.children:
                if isinstance(child, str) and not child.strip() and not (main and not small and not rest):
                    continue
                is_p = isinstance(child, Node) and child.tag == "p"
                if is_p and not main:
                    main = child.children
                elif is_p:
                    small.append(child.children)
                elif isinstance(child, Node) and child.tag == "pre":
                    code.append(child)
                elif (isinstance(child, Node) and child.tag in BLOCKS) or small or rest:
                    rest.append(child)
                else:
                    main.append(child)
            notes = [p for p in small if is_note(element("p", p))]
            body = element("div", strip(main))
            body.children += code  # what to run or paste is the step itself: before what the step says about it
            body.children += [element("small", strip(p)) for p in small if not is_note(element("p", p))]
            if notes:  # a note under a step stays with it, styled as the section's notes
                body.children.append(element("div", [element("p", strip(p)) for p in notes], class_="notes"))
            body.children += rest
            self.inline(body.children)
            li.children = [element("i", [str(number)], class_="n"), body]
            number += 1

    def table(self, table):
        for section in table.children:
            if isinstance(section, str) or section.tag not in ("thead", "tbody"):
                continue
            for row in section.children:
                if isinstance(row, str):
                    continue
                cells = [c for c in row.children if not isinstance(c, str)]
                if section.tag == "thead":
                    for cell in cells:
                        cell.attrs = [("scope", "col")]
                elif cells and cells[0].tag == "td":
                    cells[0].tag = "th"
                    cells[0].attrs = [("scope", "row")]

    def block(self, node):
        if isinstance(node, str):
            return node
        if node.tag == "p":
            figure = self.figure(node)
            if figure:
                return figure
        if node.tag == "ol":
            self.steps(node)
            return node
        if node.tag == "table":
            self.table(node)
            self.inline(node.children)
            return element("div", [node], class_="table")
        if node.tag == "details":
            node.children = group_notes([self.block(c) for c in node.children])
            return node
        self.inline(node.children)
        return node

    def heading(self, node):
        ident = node.get("id")
        if not ident:
            self.fail(node.text(), f"heading '{node.text()}' has no id")
        return ident

    def plugin(self, node):
        """### <plugin name>: a frame of its own, its name in the contents one step in under the kind's ##.

        Every page goes through here, so a ### is always a plugin's frame: the extension pages name a plugin with its
        Plugin Manager row (Widgets › Video (Grid)), and a page of another kind has no ###. The frame takes its related
        cards by that name (plugin_cards, from lists.related_pages)."""
        ident, title, default = self.heading(node), node.text(), node.get("data-default")
        attrs = [("id", ident), ("class", PLUGIN)] + [(k, node.get(k)) for k in ("data-alias",) if node.get(k) is not None]
        node.attrs = []
        self.inline(node.children)
        node.children = [element("span", node.children)]
        if default:
            node.children.append(element("small", [f"初期設定 {default}"], class_="default"))
        section = element("section", [node])
        section.attrs = attrs
        if related := self.plugin_cards.get((self.kind, title)):
            section.children.append(related)
        return section, (ident, title, SUB)

    def item(self, node, plugin):
        """#### <item> of a plugin: a row, its name on the left and its text, picture or table on the right."""
        name = node.text()
        if name not in PLUGIN_ITEMS:
            self.fail(f"#### {name}", f"'{name}' is not one of the plugin items {', '.join(PLUGIN_ITEMS)}")
        before = [PLUGIN_ITEMS.index(item.children[0].text()) for item in plugin.children if is_item(item)]
        if before and PLUGIN_ITEMS.index(name) <= max(before):
            self.fail(f"#### {name}", f"'{name}' must come in the order {', '.join(PLUGIN_ITEMS)}")
        ident = self.heading(node)
        node.attrs = []
        return element("div", [node, element("div", [], class_="body")], class_=ITEM, id=ident)

    def sections(self, nodes):
        out, current = [], None
        toc = []
        for node in nodes:
            tag = node.tag if isinstance(node, Node) else None
            if tag == "h2":
                ident = self.heading(node)
                attrs = [(k, node.get(k)) for k in ("id", "data-alias", "class") if node.get(k) is not None]
                node.attrs = []
                self.inline(node.children)
                current = element("section", [node])
                current.attrs = attrs
                out.append(current)
                toc.append((ident, node.text()))
                self.kind = node.text()
            elif tag == "h3":
                current, entry = self.plugin(node)
                out.append(current)
                toc.append(entry)
            elif tag == "h4":
                if not is_plugin(current):
                    self.fail(f"#### {node.text()}", f"'{node.text()}' must be under a ### plugin name")
                current.children.append(self.item(node, current))
            elif is_plugin(current):
                if isinstance(node, str) and not node.strip():
                    continue
                if not is_item(current.children[-1]):
                    self.fail(node.text() if isinstance(node, Node) else node, "a plugin's text must be under one of its #### items")
                current.children[-1].children[1].children.append(self.block(node))
            elif current is not None:
                current.children.append(self.block(node))
            else:
                out.append(self.block(node))
        for node in out:
            if isinstance(node, Node) and node.tag == "section":
                node.children = group_notes(notes_after_aside(node.children))
                for item in filter(is_item, node.children):
                    item.children[1].children = group_notes(notes_after_aside(item.children[1].children))
        return group_notes(out), toc


def is_plugin(node) -> bool:
    return isinstance(node, Node) and node.tag == "section" and node.get("class") == PLUGIN


def is_item(node) -> bool:
    return isinstance(node, Node) and node.get("class") == ITEM


def is_note(node) -> bool:
    return isinstance(node, Node) and node.tag == "p" and bool(node.children) and isinstance(node.children[0], str) and node.children[0].startswith("※ ")


def is_aside(node) -> bool:
    return isinstance(node, Node) and (node.tag == "figure" or (node.tag == "div" and node.get("class") == "table"))


def notes_after_aside(children: list) -> list:
    """The notes of a heading that has a picture or table follow it, wherever they were written: stacked, the heading
    reads text, picture or table, notes (a note may be about the picture). Beside the text, the grid places them the same."""
    rest = [c for c in children if not is_note(c)]
    asides = [i for i, c in enumerate(rest) if is_aside(c)]
    if not asides:
        return children
    at = asides[-1] + 1
    return rest[:at] + [c for c in children if is_note(c)] + rest[at:]


def is_warning(node) -> bool:
    return isinstance(node, Node) and node.tag == "p" and bool(node.children) and isinstance(node.children[0], str) and node.children[0].startswith(WARNING)


def group_notes(children: list) -> list:
    """Notes (paragraphs starting with ※) that follow each other become one block; a paragraph starting with "! " becomes
    a warning, the red frame kept for what goes wrong unless the reader knows it."""
    out, group = [], None
    for child in children:
        if is_warning(child):
            group = None
            out.append(element("div", [element("p", strip([child.children[0][len(WARNING):], *child.children[1:]]))], class_="warning"))
        elif is_note(child):
            if group is None:
                group = element("div", [], class_="notes")
                out.append(group)
            group.children.append(child)
        elif group is not None and isinstance(child, str) and not child.strip():
            continue
        else:
            group = None
            out.append(child)
    return out


def strip(children):
    children = list(children)
    if children and isinstance(children[0], str):
        children[0] = children[0].lstrip()
    if children and isinstance(children[-1], str):
        children[-1] = children[-1].rstrip()
    return [c for c in children if c != ""]


def section_html(node):
    heading, *rest = [c for c in node.children if not (isinstance(c, str) and not c.strip())]
    inner = serialize(heading) + "".join("\n" + serialize(c) for c in rest)
    return f"{open_tag(node)}{inner}\n</section>"


def render_body(page: str, text: str, media: Mapping[str, Media], pages: set[str], plugin_cards: Mapping[tuple[str, str], str] | None = None) -> Body:
    """`plugin_cards`: by (kind heading, plugin name), the cards a plugin's frame shows under its name."""
    md = markdown.Markdown(extensions=["meta", "attr_list", "fenced_code", "tables", "md_in_html", ImageMarkerExtension()])
    html = md.convert(text)
    meta = {key: " ".join(values) for key, values in md.Meta.items()}
    converter = Converter(page, text, media, pages, plugin_cards)
    if "title" not in meta:
        raise WikiError(f"{page}:1: missing title")
    nodes, toc = converter.sections(parse(html))
    parts = [section_html(n) if isinstance(n, Node) and n.tag == "section" else serialize(n) for n in nodes]
    body_html = "\n".join(p for p in parts if p.strip())
    return Body(meta["title"], meta.get("lead", ""), meta.get("alias", ""), body_html, toc)
