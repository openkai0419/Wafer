# ruff: noqa: RUF001
# The pages are Japanese, so full-width parentheses are the point.

"""The menu form of a command page: one menu of the app (lists/app.json "menus") drawn as the app shows it, row by row,
each row with its description (lists/commands/<group>.toml) and default keys and mouse buttons; the commands of the group
that no menu shows follow in a box of their own."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from html import escape

import markdown

from wikitools import lists
from wikitools.parts import Converter, ImageMarkerExtension, Media, WikiError, bilingual, parse, serialize

SUBMENU = "/"  # the key of a submenu in the notes: its path below the page's menu, then this
CHECKED, CHOSEN = "✓", "●"
OUTSIDE_ID = "outside"
LEGEND = ("※ ✓ は初期設定でオン、● は初期設定で選択されている項目です。右の列は初期設定の割り当てです。", "※ ✓ and ● mark what is on by default. On the right: the default keys and mouse buttons.")
OPTIONS_PAGE = "menu"  # the page that tells how the options button at the right end of an item works
OPTIONS_NOTE = f'※ 右端のボタンの使い方について、くわしくは「<a href="{OPTIONS_PAGE}.html#choose">メニューの使い方</a>」をご覧ください。'  # English once the Japanese is approved
OUTSIDE_TITLE = ("メニューにない操作", "Not in the menu")
OUTSIDE_LEAD = ("メニューには表示されず、キーやマウスの割り当てで実行する操作です。", "Actions the menu does not show; keys and mouse buttons run them.")


@dataclass
class Row:
    kind: str  # "command", "label", "separator" or "submenu"
    key: str = ""  # the command id, or the submenu's key (SUBMENU)
    text: str = ""
    mark: str = ""
    rows: list["Row"] = field(default_factory=list)


def submenu_id(key: str) -> str:
    """The id of a submenu's row, for links to it: its path below the page's menu ("Keep Position/" is keep-position)."""
    return re.sub(r"[^a-z0-9]+", "-", key.rstrip(SUBMENU).lower()).strip("-")


def _mark(row: dict) -> str:
    if not row.get("checked"):
        return ""
    return CHOSEN if row.get("radio") else CHECKED


def _tidy(rows: list[Row], name: str) -> list[Row]:
    """Leaves out a label at the top that only repeats the menu's name, and separators at either end or after another,
    which Qt hides too."""
    if rows and rows[0].kind == "label" and rows[0].text == name:
        rows = rows[1:]
    out: list[Row] = []
    for row in rows:
        if row.kind == "separator" and (not out or out[-1].kind == "separator"):
            continue
        out.append(row)
    while out and out[-1].kind == "separator":
        out.pop()
    return out


def menu_rows(menus: list[dict], folder: str) -> list[Row]:
    """The rows of the menu `folder` ("Widgets/GridViewer") and of its submenus, in the app's order."""
    by_menu: dict[str, list[dict]] = {}
    for row in menus:
        by_menu.setdefault(row["menu"], []).append(row)
    if folder not in by_menu:
        raise WikiError(f"{lists.LISTS_FILE}: there is no menu {folder}")

    def build(path: str, below: str) -> list[Row]:
        rows: list[Row] = []
        for raw in by_menu.get(path, []):
            kind = raw["kind"]
            if kind == "command":
                rows.append(Row("command", raw["id"], mark=_mark(raw)))
            elif kind == "action":
                rows.append(Row("command", raw["text"], raw["text"], _mark(raw)))
            elif kind == "label":
                rows.append(Row("label", text=raw["text"]))
            elif kind == "separator":
                rows.append(Row("separator"))
            elif kind == "submenu":
                key = f"{below}{raw['name']}{SUBMENU}"
                rows.append(Row("submenu", key, raw["name"], rows=build(f"{path}/{raw['name']}", key)))
        return _tidy(rows, path.rsplit("/", 1)[-1])

    return build(folder, "")


def _walk(rows: list[Row]) -> Iterator[Row]:
    for row in rows:
        yield row
        yield from _walk(row.rows)


def outside_ids(app: lists.AppLists, page: str, rows: list[Row]) -> list[str]:
    """The group's commands that the page's menu does not show. One that another menu shows stops the build: the page
    would call it not in the menu."""
    shown = {row.key for row in _walk(rows) if row.kind == "command"}
    elsewhere = {row["id"]: row["menu"] for row in app.menus if row["kind"] == "command"}
    ids = [i for i in lists.command_groups(app)[page][2] if i not in shown]
    for command_id in ids:
        if command_id in elsewhere:
            raise WikiError(f"{lists.NOTES_DIR}: {command_id} of {page} is in the menu {elsewhere[command_id]}, not in the page's menu")
    return ids


def wanted_keys(app: lists.AppLists, page: str, menu: str) -> list[str]:
    """Every key the notes of a menu page must describe: the commands and submenus of its menu, then the rest of its group."""
    rows = menu_rows(app.menus, menu)
    keys = [row.key for row in _walk(rows) if row.kind in ("command", "submenu")]
    return list(dict.fromkeys(keys + outside_ids(app, page, rows)))


class NoteRenderer:
    """Turns the Markdown of a description into HTML as pages are: links, pictures (media), app words. Each name of another
    panel becomes a link to that panel's page."""

    def __init__(self, source: str, media: Mapping[str, Media], pages: set[str], panels: list[dict], own: str):
        self.source = source
        self.media = media
        self.pages = pages
        links = {f"{p['name']}パネル": lists.PANEL_PAGE.format(p["page"]) for folder in panels for p in folder["panels"]}
        self.links = {name: page for name, page in links.items() if page in pages and name != own}
        names = "|".join(map(re.escape, sorted(self.links, key=len, reverse=True)))
        self.pattern = re.compile(rf"(?<![\[A-Za-z0-9])({names})(?![\]A-Za-z0-9])") if names else None

    def linked(self, text: str) -> str:
        if self.pattern is None:
            return text
        return self.pattern.sub(lambda m: f"[{m[1]}]({self.links[m[1]]}.md)", text)

    def one(self, key: str, text: str) -> str:
        text = self.linked(text)
        md = markdown.Markdown(extensions=["attr_list", ImageMarkerExtension()])
        converter = Converter(f"{self.source} [{key}]", text, self.media, self.pages)
        nodes = [converter.block(node) for node in parse(md.convert(text))]
        return "".join(serialize(node) for node in nodes if not (isinstance(node, str) and not node.strip()))

    def __call__(self, key: str, note: tuple[str, str] | None) -> str:
        if note is None:
            return ""
        ja, en = note
        if ja == en:
            return self.one(key, ja)
        return f'<div lang="ja">{self.one(key, ja)}</div><div lang="en">{self.one(key, en)}</div>'


@dataclass
class MenuPage:
    app: lists.AppLists
    page: str
    notes: lists.PageNotes
    inputs: dict[str, list[lists.Binding]]
    render: NoteRenderer

    @property
    def title(self) -> str:
        return lists.command_groups(self.app)[self.page][0]

    def keys(self, command_id: str) -> str:
        return "".join(lists.binding_html(binding, self.title) for binding in self.inputs.get(command_id, []))

    def description(self, key: str) -> str:
        return f'<div class="ds"><div class="tx">{self.render(key, self.notes.notes.get(key))}</div></div>'

    def command(self, key: str, mark: str = "") -> str:
        entry = next((e for e in self.app.commands if e["id"] == key), None)
        name = lists.command_name(entry) if entry else escape(key)
        ident = f' id="{escape(key)}"' if entry else ""
        return f'<div class="mi"{ident}><span class="mk">{mark}</span><b class="nm">{name}</b>{self.description(key)}<span class="kb">{self.keys(key)}</span></div>'

    def rows(self, rows: list[Row]) -> str:
        out = []
        for row in rows:
            if row.kind == "label":
                out.append(f'<div class="ml">{escape(row.text)}</div>')
            elif row.kind == "separator":
                out.append('<hr class="ms">')
            elif row.kind == "submenu":
                out.append(f'<div class="mi sub" id="{submenu_id(row.key)}"><button class="nm" type="button" aria-expanded="false">{escape(row.text)}</button>{self.description(row.key)}<span class="kb"></span></div>')
                out.append(f'<div class="nested" hidden>{self.rows(row.rows)}</div>')
            else:
                out.append(self.command(row.key, row.mark))
        return "\n".join(out)

    def html(self, card: str) -> str:
        rows = menu_rows(self.app.menus, self.notes.menu)
        where = '<i></i>'.join(f"<span>{escape(name)}</span>" for name in self.notes.menu.split("/"))
        body = [
            lists.command_head(self.page, self.app, card),
            f'<div class="where">{bilingual("メニュー", "Menu")}<b class="path">{where}</b></div>',
            f'<div class="menu">{self.rows(rows)}</div>',
            f'<div class="notes"><p>{bilingual(*LEGEND)}</p>{f"<p>{OPTIONS_NOTE}</p>" if OPTIONS_PAGE in self.render.pages else ""}</div>',
        ]
        outside = outside_ids(self.app, self.page, rows)
        if outside:
            boxes = "\n".join(self.command(key) for key in outside)
            body.append(f'<section id="{OUTSIDE_ID}"><h2>{bilingual(*OUTSIDE_TITLE)}</h2>\n<p>{bilingual(*OUTSIDE_LEAD)}</p>\n<div class="menu">{boxes}</div></section>')
        return "\n".join(body)


def menu_page(
    app: lists.AppLists,
    page: str,
    notes: lists.PageNotes,
    inputs: dict[str, list[lists.Binding]],
    card: str,
    media: Mapping[str, Media],
    pages: set[str],
    panels: list[dict],
) -> str:
    """The whole main of a command page in the menu form."""
    own = lists.command_groups(app)[page][0]
    render = NoteRenderer(f"{lists.NOTES_DIR}/{page.removeprefix('commands-')}.toml", media, pages, panels, own)
    return MenuPage(app, page, notes, inputs, render).html(card)


def note_problems(app: lists.AppLists, notes: Mapping[str, lists.PageNotes]) -> Iterator[tuple[str, str, str]]:
    """(page, problem, key): a description a menu page lacks or leaves empty, and one no page shows."""
    for page, page_notes in notes.items():
        if page_notes.menu:
            wanted = wanted_keys(app, page, page_notes.menu)
        else:
            wanted = lists.command_groups(app)[page][2]
        for key in wanted:
            note = page_notes.notes.get(key)
            if page_notes.menu and (note is None or not note[0]):
                yield page, "missing", key
        for key, note in page_notes.notes.items():
            if key not in wanted:
                yield page, "extra", key
            elif not page_notes.menu and not note[0]:
                yield page, "missing", key
