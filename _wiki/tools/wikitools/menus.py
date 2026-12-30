# ruff: noqa: RUF001
# The pages are Japanese, so full-width parentheses are the point.

"""A command page: one menu of the app (lists/app.json "menus") drawn as the app shows it, row by row, each row with its
description, its options (lists/commands/<page>.toml) and its default keys and mouse buttons. Under it, the rows of the same
menu that only the menu of another program has (the Wafer WebUI window's Menu, the Tray icon's menu), in a box of their own
under a heading for each. The commands no menu shows have a page of their own, in the same boxes: one for those that three panels share, then one under a
heading for each panel they work in."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from html import escape

import markdown

from wikitools import lists
from wikitools.parts import Converter, ImageMarkerExtension, Media, WikiError, bilingual, parse, serialize

OPTIONS_PAGE = "menu"  # the page that tells how the options button at the right end of an item works
OPTIONS_HEADING = "options"  # the heading of that page about it
OPTIONS_NOTE = f'※ オプションの指定のしかたは「<a href="{OPTIONS_PAGE}.html#{OPTIONS_HEADING}">メニューの使い方</a>」をご覧ください。'  # English once the Japanese is approved
PLACE_LEAD = ("{} で動くコマンドです。", "Commands that work in the {}.")
# The panels whose keys and mouse buttons run a command that needs no panel of its own
SHARED_PANELS_LEAD = (
    "GridViewer Panel・FileViewer Panel・Mapping Panel のどれかにカーソルを合わせて使うコマンドです。",
    "Commands to use with the pointer over the GridViewer Panel, the FileViewer Panel or the Mapping Panel.",
)
SHARED_PANELS_ID = "any-panel"
HEAD = (("名前", "Name"), ("説明", "Description"), ("オプション", "Options"), ("初期設定の割り当て", "Default"))
DEFAULT = ("初期値", "Default")
ON_OFF = {True: ("オン", "On"), False: ("オフ", "Off")}
NOTHING = ("空欄", "Empty")


@dataclass(frozen=True)
class OtherMenu:
    """The section of a command page that shows the rows only the menu of another program (lists.OTHER_MENUS) has: its
    heading, the page and heading about the program, the sentence under the heading ("{}" is the heading's words, a link to
    that page), and the names to choose before the menu's own in the line of the way to it."""

    title: tuple[str, str]
    page: tuple[str, str]
    lead: tuple[str, str]
    before: tuple[str, ...] = ()


OTHER_MENUS = {
    "webui": OtherMenu(
        ("Wafer WebUI のウィンドウ", "Wafer WebUI window"),
        ("webui-start", "window"),
        ("{} の Menu にだけあるコマンドです。Menu のほかのコマンドは、Viewer のメニューにもあります。", "Commands only in the Menu of the {}. Its other commands are in the Viewer's menus too."),
        ("Menu",),
    ),
    "tray": OtherMenu(
        ("Tray", "Tray"),
        ("structure", "tray"),
        (
            "タスクバーの Wafer のアイコン（{}）を右クリックすると表示されるメニューにだけあるコマンドです。このメニューのほかのコマンドは、Viewer のメニューにもあります。",
            "Commands found only in the menu that opens when you right-click the Wafer icon ({}) in the taskbar. Its other commands are in the Viewer's menus too.",
        ),
    ),
}


@dataclass
class Row:
    kind: str  # "command", "label", "separator", "submenu" or "page" (a submenu with a page of its own)
    key: str = ""  # the command id, the submenu's key (lists.SUBMENU), or the page id of a "page" row
    text: str = ""
    rows: list["Row"] = field(default_factory=list)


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
                rows.append(Row("command", raw["id"]))
            elif kind == "action":
                rows.append(Row("command", raw["text"], raw["text"]))
            elif kind == "label":
                rows.append(Row("label", text=raw["text"]))
            elif kind == "separator":
                rows.append(Row("separator"))
            elif kind == "submenu":
                key = f"{below}{raw['name']}{lists.SUBMENU}"
                rows.append(Row("submenu", key, raw["name"], rows=build(f"{path}/{raw['name']}", key)))
        return _tidy(rows, path.rsplit("/", 1)[-1])

    return build(folder, "")


def _only(rows: list[Row], keep: set[str]) -> list[Row]:
    """The rows that are commands in `keep` or submenus holding one, with the labels and separators among them; a label
    with none of them right under it is left out."""
    out: list[Row] = []
    for row in rows:
        if row.kind == "submenu":
            if inner := _only(row.rows, keep):
                out.append(replace(row, rows=inner))
        elif row.kind != "command" or row.key in keep:
            out.append(row)
    shown = [row for i, row in enumerate(out) if row.kind != "label" or (i + 1 < len(out) and out[i + 1].kind in ("command", "submenu"))]
    return _tidy(shown, "")


def other_rows(app: lists.AppLists, page: str) -> dict[str, list[Row]]:
    """By lists.OTHER_MENUS role, the rows of a command page's menu that only that program's menu has (lists.only_in); the
    programs without any are left out."""
    entry = lists.command_pages(app)[page]
    menus = app.other_menus()
    return {role: _only(menu_rows(menus[role], entry.menu), set(ids)) for role, ids in entry.others.items()}


def page_rows(app: lists.AppLists, page: str) -> list[Row]:
    """The rows a command page shows: its menu, where a submenu with a page of its own is a row that leads to that page; or
    its commands. A menu only another program has shows none here (other_rows)."""
    pages = lists.command_pages(app)
    entry = pages[page]
    if not entry.menu:
        return [Row("command", command_id) for command_id in entry.ids]
    if not any(row["menu"] == entry.menu for row in app.menus):
        return []
    rows = menu_rows(app.menus, entry.menu)
    if entry.menu in lists.SPLIT_MENUS:
        leads = {row.key: lists.COMMAND_PAGE.format(lists.slug(f"{entry.menu}/{row.key}")) for row in rows if row.kind == "submenu"}
        rows = [Row("page", leads[row.key], row.text) if row.kind == "submenu" else row for row in rows]
        rows = _tidy([row for row in rows if row.kind != "page" or row.key in pages], entry.menu)
    return rows


def _walk(rows: list[Row]) -> Iterator[Row]:
    for row in rows:
        yield row
        yield from _walk(row.rows)


def has_options(app: lists.AppLists, rows: list[Row]) -> bool:
    """Whether a command of the rows, its submenus' included, has options: the menu shows the options button for it."""
    params = {entry["id"] for entry in app.commands if entry.get("params")}
    return any(row.kind == "command" and row.key in params for row in _walk(rows))


def wanted_keys(app: lists.AppLists, page: str) -> list[str]:
    """Every key the notes of a page may describe: its commands and submenus, the other programs' included."""
    rows = page_rows(app, page) + sum(other_rows(app, page).values(), [])
    return list(dict.fromkeys(row.key for row in _walk(rows) if row.kind in ("command", "submenu")))


def own_panel(app: lists.AppLists, page: str, panels: list[dict]) -> str:
    """The app's name of the panel whose commands the page holds, or ""."""
    panel_pages = {command_page: panel_page for panel_page, command_page in lists.panel_command_pages(app, panels).items()}
    return next((p["app"] for p in panels if lists.PANEL_PAGE.format(p["page"]) == panel_pages.get(page)), "")


def shown_value(value: object) -> tuple[str, str]:
    """An option's initial value as the options dialog shows it: a check box on or off, an empty box empty."""
    if isinstance(value, bool):
        return ON_OFF[value]
    if value is None or value == "":
        return NOTHING
    return str(value), str(value)


class NoteRenderer:
    """Turns the Markdown of a description into HTML as pages are: links, pictures (media), app words. Each name of another
    panel becomes a link to that panel's page."""

    def __init__(self, source: str, media: Mapping[str, Media], pages: set[str], panels: list[dict], own: str):
        self.source = source
        self.media = media
        self.pages = pages
        links = {lists.panel_name(p)[0]: lists.PANEL_PAGE.format(p["page"]) for p in panels if p["app"] != own}
        self.links = {name: page for name, page in links.items() if page in pages}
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
    own: str
    panels: list[dict]

    def keys(self, command_id: str) -> str:
        return "".join(lists.binding_html(binding, self.own) for binding in self.inputs.get(command_id, []))

    def description(self, key: str) -> str:
        return f'<div class="ds">{self.render(key, self.notes.notes.get(key))}</div>'

    def options(self, key: str, params: list[dict]) -> str:
        """The options button and the box it opens: each option's name, initial value and description."""
        if not params:
            return '<span class="op"></span>'
        notes = self.notes.options.get(key, {})
        items = []
        for param in params:
            value = bilingual(*map(escape, shown_value(param["default"])))
            about = self.render(f"{key} {param['name']}", notes.get(param["name"]))
            items.append(f'<div class="oi"><code>{escape(param["name"])}</code><span class="ov"><i>{bilingual(*DEFAULT)}</i>{value}</span>{about}</div>')
        count = len(params)
        button = f'<button class="ot" type="button" aria-expanded="false">{bilingual(f"オプション（{count}）", f"Options ({count})")}</button>'
        return f'<span class="op">{button}</span><div class="ox">{"".join(items)}</div>'

    def command(self, key: str) -> str:
        entry = next((e for e in self.app.commands if e["id"] == key), None)
        name = escape(entry["display"] if entry else key)
        ident = f' id="{escape(key)}"' if entry else ""
        options = self.options(key, entry.get("params", []) if entry else [])
        return f'<div class="mi"{ident}><b class="nm">{name}</b>{self.description(key)}{options}<span class="kb">{self.keys(key)}</span></div>'

    def rows(self, rows: list[Row], depth: int = 0) -> str:
        """The rows of a menu `depth` submenus down; a submenu two, four... down is marked even for its own shade."""
        out = []
        for row in rows:
            if row.kind == "label":
                out.append(f'<div class="ml">{escape(row.text)}</div>')
            elif row.kind == "separator":
                out.append('<hr class="ms">')
            elif row.kind == "submenu":
                name = f'<button class="nm" type="button" aria-expanded="false">{escape(row.text)}</button>'
                out.append(f'<div class="mi sub" id="{lists.slug(row.key)}">{name}{self.description(row.key)}<span class="op"></span><span class="kb"></span></div>')
                shade = " even" if depth % 2 else ""
                out.append(f'<div class="nested{shade}" hidden>{self.rows(row.rows, depth + 1)}</div>')
            elif row.kind == "page":
                name = f'<a class="nm" href="{row.key}.html">{escape(row.text)}</a>' if row.key in self.render.pages else f'<b class="nm">{escape(row.text)}</b>'
                out.append(f'<div class="mi sub">{name}<span class="ds"></span><span class="op"></span><span class="kb"></span></div>')
            else:
                out.append(self.command(row.key))
        return "\n".join(out)

    def box(self, rows: list[Row]) -> str:
        head = "".join(f'<span class="{part}">{bilingual(*words)}</span>' for part, words in zip(("nm", "ds", "op", "kb"), HEAD, strict=True))
        return f'<div class="menu"><div class="mi hd" data-noindex>{head}</div>\n{self.rows(rows)}</div>'

    def place(self, place: str, ids: list[str]) -> tuple[str, tuple[str, str]]:
        """A section of the commands no menu shows that work in the panel `place` (lists.ANY_SHARED_PANEL for the shared panels), and its line of contents."""
        if place == lists.ANY_SHARED_PANEL:
            ident, (ja, en), lead = SHARED_PANELS_ID, lists.SHARED_PANELS, bilingual(*SHARED_PANELS_LEAD)
        else:
            panel = next(p for p in self.panels if p["app"] == place)
            ident, (ja, en) = lists.slug(place), lists.panel_name(panel)
            page = lists.PANEL_PAGE.format(panel["page"])
            name = (f'<a href="{page}.html">{escape(ja)}</a>', f'<a href="{page}.html">{escape(en)}</a>') if page in self.render.pages else (escape(ja), escape(en))
            lead = bilingual(PLACE_LEAD[0].format(name[0]), PLACE_LEAD[1].format(name[1]))
        title = bilingual(escape(ja), escape(en))
        box = replace(self, own=place).box([Row("command", command_id) for command_id in ids])
        return f'<section id="{ident}"><h2>{title}</h2>\n<p>{lead}</p>\n{box}\n</section>', (ident, title)

    def where(self, names: list[str]) -> str:
        """The line above a box that tells the way to its menu: the names to choose, in order."""
        path = "<i></i></span><span>".join(map(escape, names))
        return f'<div class="where">{bilingual("メニュー", "Menu")}<b class="path"><span>{path}</span></b></div>'

    def other(self, role: str, menu: str, rows: list[Row]) -> tuple[str, tuple[str, str]]:
        """The section of the rows of `menu` only the menu of the program `role` (OTHER_MENUS) has, and its line of contents."""
        other = OTHER_MENUS[role]
        page, heading = other.page
        name = tuple(map(escape, other.title))
        if page in self.render.pages:
            name = tuple(f'<a href="{page}.html#{heading}">{words}</a>' for words in name)
        lead = bilingual(other.lead[0].format(name[0]), other.lead[1].format(name[1]))
        title = bilingual(*map(escape, other.title))
        where = self.where([*other.before, *menu.split("/")])
        return f'<section id="{role}"><h2>{title}</h2>\n<p>{lead}</p>\n{where}\n{self.box(rows)}{self.options_note(rows)}\n</section>', (role, title)

    def options_note(self, rows: list[Row]) -> str:
        """Right under a menu box with options, the way to the page about the options button; "" under one without."""
        if OPTIONS_PAGE in self.render.pages and has_options(self.app, rows):
            return f'\n<div class="notes"><p>{OPTIONS_NOTE}</p></div>'
        return ""

    def html(self, card: str) -> tuple[str, list[tuple[str, str]]]:
        """The main of the page and its contents."""
        entry = lists.command_pages(self.app)[self.page]
        lead = f'\n<p class="lead">{bilingual(*map(escape, self.notes.lead))}</p>' if self.notes.lead else ""
        body = [f"<h1>{bilingual(entry.ja, entry.en)}</h1>{lead}\n{card}"]
        toc = []
        if entry.menu:
            rows = page_rows(self.app, self.page)
            others = other_rows(self.app, self.page)
            if rows:
                body.append(self.where(entry.menu.split("/")))
                body.append(self.box(rows) + self.options_note(rows))
            for role, other in others.items():
                section, line = self.other(role, entry.menu, other)
                body.append(section)
                toc.append(line)
        else:
            for place, ids in lists.places(self.app, entry.ids, self.panels):
                section, line = self.place(place, ids)
                body.append(section)
                toc.append(line)
        return "\n".join(body), toc


def menu_page(
    app: lists.AppLists,
    page: str,
    notes: lists.PageNotes,
    inputs: dict[str, list[lists.Binding]],
    card: str,
    media: Mapping[str, Media],
    pages: set[str],
    panels: list[dict],
) -> tuple[str, list[tuple[str, str]]]:
    """The whole main of a command page, and its contents (the headings of the commands no menu shows)."""
    own = own_panel(app, page, panels)
    render = NoteRenderer(f"{lists.NOTES_DIR}/{page.removeprefix(lists.COMMAND_PAGE.format(''))}.toml", media, pages, panels, own)
    return MenuPage(app, page, notes, inputs, render, own, panels).html(card)


def note_problems(app: lists.AppLists, notes: Mapping[str, lists.PageNotes]) -> Iterator[tuple[str, str, str]]:
    """(page, problem, key): a page without its sentence under the title (lead) or with an empty one; a description of a
    row or an option that a complete page lacks, an empty one, and one of a row or an option the page does not show."""
    params = {entry["id"]: [p["name"] for p in entry.get("params", [])] for entry in app.commands}
    for page in lists.command_pages(app):
        lead = notes[page].lead if page in notes else None
        if lead is None or not lead[0]:
            yield page, "lead missing", lists.LEAD_KEY
    for page, page_notes in notes.items():
        wanted = wanted_keys(app, page)
        for key in wanted:
            note = page_notes.notes.get(key)
            if (page_notes.complete and note is None) or (note is not None and not note[0]):
                yield page, "missing", key
            options = page_notes.options.get(key, {})
            for name in params.get(key, []):
                option = options.get(name)
                if (page_notes.complete and option is None) or (option is not None and not option[0]):
                    yield page, "option missing", f"{key} {name}"
            for name in options:
                if name not in params.get(key, []):
                    yield page, "option extra", f"{key} {name}"
        for key in page_notes.notes:
            if key not in wanted:
                yield page, "extra", key
