# ruff: noqa: RUF001
# The command pages are Japanese, so full-width parentheses are the point.

import json
import re
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field, fields
from html import escape
from pathlib import Path

from wafer.plugin.kinds import PLUGIN_KIND_COMMAND, PLUGIN_KIND_PANEL, PLUGIN_KINDS
from wafer.plugin.registry import MENU_PATH_DISPLAY_SEPARATOR
from wikitools.parts import WikiError, bilingual

REPO = Path(__file__).resolve().parents[3]
LISTS_FILE = "lists/app.json"
PANELS_FILE = "lists/panels.toml"
PANEL_MENU = "Panel"
NOTES_DIR = "lists/commands"
COMPLETE_KEY = "complete"
LEAD_KEY = "lead"
OPTIONS_KEY = "options"
COMMAND_FIELDS = ("id", "display", "visibility", "widgets", "requires", "file")
PRIVATE = "private"
NORMAL = "normal"
# Commands the app hides only in debug profiles (lists are read from one); users find them in the menus as normal.
HIDDEN_IN_DEBUG = ("update.check",)
KIND_PAGE = "kind-{}"
KINDS_PAGE = ("kinds", "種類の一覧", "All plugin types")  # leads the plugin types: the groups and where each type works
EXTENSION_PAGE = "extension-{}"
PANEL_PAGE = "panel-{}"
COMMAND_PAGE = "commands-{}"
# The menus of the other programs that may hold commands the Viewer's menus lack: the Wafer WebUI window's Menu and the
# Tray icon's menu. Each is the role of the program, as debug targets name it, and its rows are AppLists.<role>_menus.
OTHER_MENUS = ("webui", "tray")

KEY_NAMES = {"Control": "Ctrl", "CTRL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt"}
ARROWS = {"Up": "↑", "Down": "↓", "Left": "←", "Right": "→"}
EVERYWHERE = "*"
# Binding scope -> the panel (its name in the app) whose widget has it.
SCOPE_PANELS = {
    "GridView": "GridViewer",
    "ImageView": "FileViewer",
    "VideoView": "FileViewer",
    "AnimatedView": "FileViewer",
    "MappingView": "Mapping",
    "FolderTree": "Folder Tree",
    "FolderManagerTree": "Folder Manager",
}
# What a command's target widgets and @require instances need -> the panel (its name in the app) it works in. The window-wide
# ones need no panel.
INSTANCE_PANELS = {**SCOPE_PANELS, "FileViewerController": "FileViewer"}
WINDOW_INSTANCES = ("MainWindow",)
ANY_SHARED_PANEL = ""  # the place of a command nothing ties to one panel, listed under SHARED_PANELS
SHARED_PANELS = ("3 つのパネルで共通", "Shared by three panels")
# The labels of the app's Panel menu -> the names (ja, en) of their folders of the contents.
PANEL_FOLDERS = {"Core": ("標準パネル", "Core"), "Builtin": ("ビルトインパネル", "Builtin"), "Plugin": ("プラグインパネル", "Plugin")}
MOUSE_BUTTONS = {"LEFT": ("", "Left "), "RIGHT": ("右", "Right "), "MIDDLE": ("ホイール", "Middle "), "X1": ("X1 ", "X1 "), "X2": ("X2 ", "X2 ")}
CLICKS = {
    "SINGLE": ("クリック", "click"),
    "DOUBLE": ("ダブルクリック", "double-click"),
    "DRAG_START": ("ドラッグ", "drag"),
    "WHEEL_UP": ("ホイール上", "Wheel up"),
    "WHEEL_DOWN": ("ホイール下", "Wheel down"),
    "DROP": ("ドロップ", "Drop"),
}
BUTTONLESS_CLICKS = frozenset({"WHEEL_UP", "WHEEL_DOWN", "DROP"})

SUBMENU = "/"  # ends the key of a submenu in the notes: its path below the page's menu
# Top menus whose submenus get a page each; the page of the menu itself keeps only its own items.
SPLIT_MENUS = ("Widgets",)
NO_MENU = "no-menu"
NO_MENU_TITLE = ("メニューにないコマンド", "Not in the menu")
# Extensions in the order of the contents; the plugin types follow the app (PLUGIN_KINDS: grouped by where they work).
EXTENSIONS = ("image", "video", "animated", "zip", "exiftool", "ffmpeg", "text_generation", "wd14", "florence", "color", "duplicate", "mapping", "additional_filters", "additional_layout")
KINDS = tuple(PLUGIN_KINDS)

NavItem = tuple[str, str, str] | tuple[str, str, list[tuple[str, str, str]]]


@dataclass(frozen=True)
class Binding:
    """A default key or mouse button of a command: works only in the `only` panels, or everywhere but the `outside` ones."""

    ja: str
    en: str
    only: tuple[str, ...] = ()
    outside: tuple[str, ...] = ()


@dataclass(frozen=True)
class CommandPage:
    """One command page: the menu `menu` of the app ("/"-path; "" for the commands no menu shows) and the public commands
    it holds, its submenus' included; `others`, by OTHER_MENUS role, those of them only that program's menu has under the
    same menu."""

    menu: str
    ja: str
    en: str
    ids: tuple[str, ...]
    others: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class PageNotes:
    """The descriptions of one command page (lists/commands/<page>.toml): (ja, en) by command id or submenu
    ("<path>/"), and by command id those of its options by name; `lead`, the page's own sentence under its title.
    `complete`: every row and option must have one."""

    complete: bool
    notes: dict[str, tuple[str, str]]
    options: dict[str, dict[str, tuple[str, str]]] = field(default_factory=dict)
    lead: tuple[str, str] | None = None


@dataclass
class AppLists:
    commands: list[dict]
    panels: list[dict]
    plugins: list[dict]  # {kind, name, extension, enabled}: every plugin the app can load, enabled or not
    extensions: list[str]
    menus: list[dict] = field(default_factory=list)  # every row of the menus in order, as a new user finds them (debug op list_menus)
    webui_menus: list[dict] = field(default_factory=list)  # every row of the Menu of the Wafer WebUI window, in the same form
    tray_menus: list[dict] = field(default_factory=list)  # every row of the menu of the Tray icon, in the same form

    def other_menus(self) -> dict[str, list[dict]]:
        """The rows of each OTHER_MENUS program's menu, by its role."""
        return {role: getattr(self, f"{role}_menus") for role in OTHER_MENUS}


def extension_folders(repo: Path) -> list[str]:
    folder = repo / "extensions"
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if (path / "__init__.py").is_file())


def _as_released(entry: dict) -> dict:
    command = {key: entry[key] for key in COMMAND_FIELDS}
    command["params"] = [{"name": param["shown"], "default": param["default"]} for param in entry["params"]]
    if command["id"] in HIDDEN_IN_DEBUG:
        command["visibility"] = NORMAL
    return command


def dump(app, repo: Path = REPO) -> AppLists:
    """Reads the lists from the running debug app (`App`): the Viewer's, and the menus of the OTHER_MENUS programs, whose
    commands that the Viewer lacks are added to the Viewer's. The extensions are read from the extensions folder."""
    commands = [_as_released(entry) for entry in app.op("list_commands")]
    menus = app.op("list_menus", shown=list(HIDDEN_IN_DEBUG))
    others: dict[str, list[dict]] = {}
    for role in OTHER_MENUS:
        target = app.target(role)
        others[role] = app.op("list_menus", process=target, shown=list(HIDDEN_IN_DEBUG))
        known = {entry["id"] for entry in commands}
        in_menu = {row["id"] for row in others[role] if row["kind"] == "command"}
        commands += [_as_released(entry) for entry in app.op("list_commands", process=target) if entry["id"] in in_menu - known]
    commands.sort(key=lambda entry: entry["id"])
    rows = {f"{role}_menus": found for role, found in others.items()}
    return AppLists(commands, app.op("list_panels"), app.op("list_plugins"), extension_folders(repo), menus, **rows)


def _json_items(items: list) -> str:
    if not items:
        return "[]"
    return "[\n" + ",\n".join(f"    {json.dumps(item, ensure_ascii=False)}" for item in items) + "\n  ]"


def save(root: Path, lists: AppLists) -> None:
    path = root / LISTS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = [f'  "{name}": {_json_items(items)}' for name, items in asdict(lists).items()]
    path.write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8")


def load(root: Path) -> AppLists:
    path = root / LISTS_FILE
    if not path.is_file():
        return AppLists([], [], [], [])
    try:
        data = json.loads(path.read_text("utf-8"))
        return AppLists(**{field.name: data[field.name] for field in fields(AppLists)})
    except (ValueError, KeyError, TypeError) as exc:
        raise WikiError(f"{LISTS_FILE}: {exc!r}") from exc


def load_panels(root: Path) -> list[dict]:
    """The panels of panels.toml in the order of the contents: {page, app, alias}."""
    path = root / PANELS_FILE
    if not path.is_file():
        return []
    try:
        panels = tomllib.loads(path.read_text("utf-8")).get("panels", [])
    except tomllib.TOMLDecodeError as exc:
        raise WikiError(f"{PANELS_FILE}: {exc}") from exc
    for panel in panels:
        _require(panel, ("page", "app"), "a panel")
    return panels


PANEL_WORD = "Panel"  # after a panel's name, in both languages, as Plugin is after a plugin's
COMMANDS_WORD = "Commands"  # after a menu's place, naming its command page
OLD_PANEL_WORD = "パネル"  # the Japanese name the search still finds a panel by


def panel_name(panel: dict) -> tuple[str, str]:
    """A panel's name in the wiki, (ja, en): its name in the app, then Panel."""
    name = f"{panel['app']} {PANEL_WORD}"
    return name, name


def menu_panels(app: "AppLists") -> dict[str, str]:
    """The name of each item of the app's Panel menu -> the label above it, in the menu's order."""
    display = {entry["id"]: entry["display"] for entry in app.commands}
    label, found = "", {}
    for row in app.menus:
        if row["menu"] == PANEL_MENU and row["kind"] == "label":
            label = row["text"]
        elif row["menu"] == PANEL_MENU and row["kind"] == "command":
            found.setdefault(display.get(row["id"]), label)
    return found


def panel_folders(app: "AppLists", panels: list[dict]) -> list[tuple[str, list[dict]]]:
    """The panels by the label above their item in the app's Panel menu, in the menu's order. A panel the menu does not
    show is left out."""
    folder_of = menu_panels(app)
    folders = [(label, [p for p in panels if folder_of.get(p["app"]) == label]) for label in dict.fromkeys(folder_of.values())]
    return [(label, members) for label, members in folders if members]


def panel_order(app: "AppLists", panels: list[dict]) -> list[str] | None:
    """The panels of panels.toml that the Panel menu shows, in the menu's order, when panels.toml has them in another."""
    listed = [p["app"] for p in panels if p["app"] in menu_panels(app)]
    wanted = [name for name in menu_panels(app) if name in listed]
    return wanted if listed != wanted else None


def _note(entry: object, where: str) -> tuple[str, str]:
    if not isinstance(entry, dict) or not isinstance(entry.get("ja"), str):
        raise WikiError(f"{where} has no ja")
    return entry["ja"].strip(), entry.get("en", entry["ja"]).strip()


def load_notes(root: Path, lists: AppLists) -> dict[str, PageNotes]:
    """Command page id -> its notes, from lists/commands/<name>.toml (the page commands-<name>): `complete`, `lead` = {ja, en}
    and, by command id ("<submenu>/" for a submenu), {ja, en, options = {<name> = {ja, en}}}; en is ja until it is translated."""
    folder = root / NOTES_DIR
    pages = command_pages(lists)
    found: dict[str, PageNotes] = {}
    for path in sorted(folder.glob("*.toml")) if folder.is_dir() else []:
        where = f"{NOTES_DIR}/{path.name}"
        page = COMMAND_PAGE.format(path.stem)
        if page not in pages:
            raise WikiError(f"{where}: there is no command page {page} (the file name is the page's, without commands-)")
        try:
            entries = tomllib.loads(path.read_text("utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise WikiError(f"{where}: {exc}") from exc
        complete = entries.pop(COMPLETE_KEY, False)
        if not isinstance(complete, bool):
            raise WikiError(f"{where}: {COMPLETE_KEY} must be true or false")
        lead = _note(entries.pop(LEAD_KEY), f"{where}: {LEAD_KEY}") if LEAD_KEY in entries else None
        notes = {key: _note(entry, f"{where}: {key}") for key, entry in entries.items()}
        options = {}
        for key, entry in entries.items():
            raw = entry.get(OPTIONS_KEY, {})
            if not isinstance(raw, dict):
                raise WikiError(f"{where}: {key}.{OPTIONS_KEY} must hold the options by name")
            if raw:
                options[key] = {name: _note(option, f"{where}: {key} option {name}") for name, option in raw.items()}
        found[page] = PageNotes(complete, notes, options, lead)
    return found


def _require(entry: dict, keys: tuple[str, ...], what: str) -> None:
    absent = [key for key in keys if key not in entry]
    if absent:
        raise WikiError(f"{PANELS_FILE}: {what} has no {', '.join(absent)}")


def _key_label(key: dict) -> tuple[str, str]:
    modifier = KEY_NAMES.get(key.get("modifier"), key.get("modifier"))
    ja = " + ".join(filter(None, [modifier, ARROWS.get(key["key"], key["key"])]))
    en = " + ".join(filter(None, [modifier, key["key"]]))
    return f"{ja} キー", en


def _mouse_label(key: dict) -> tuple[str, str]:
    modifiers = [KEY_NAMES.get(m, m) for m in key.get("modifiers", [])]
    held = [MOUSE_BUTTONS[button] for button in key.get("held", [])]
    click = CLICKS.get(key["click"], (key["click"],) * 2)
    button = ("", "") if key["click"] in BUTTONLESS_CLICKS else MOUSE_BUTTONS.get(key["button"], ("", ""))
    ja = " + ".join(modifiers + [(h[0] or "左") + "ボタン" for h in held] + [button[0] + click[0]])
    en = " + ".join(modifiers + [h[1] + "button" for h in held] + [button[1] + click[1]])
    return ja, en


def _panels(scopes: Iterable[str], path: Path) -> tuple[str, ...]:
    unknown = [scope for scope in scopes if scope not in SCOPE_PANELS]
    if unknown:
        raise WikiError(f"{path}: the binding scope {unknown[0]} has no panel (add it to lists.SCOPE_PANELS)")
    return tuple(dict.fromkeys(SCOPE_PANELS[scope] for scope in scopes))


def _bindings(item: dict, label: tuple[str, str], path: Path) -> Iterator[tuple[str, Binding]]:
    """(command id, binding) for each command one key or button runs; a scope of its own wins over everywhere."""
    scopes: dict[str, list[str]] = {}
    for scope, target in item["scopes"].items():
        scopes.setdefault(target["id"], []).append(scope)
    for command_id, own in scopes.items():
        if EVERYWHERE in own:
            others = [scope for scope in item["scopes"] if scope not in own]
            yield command_id, Binding(*label, outside=_panels(others, path))
        else:
            yield command_id, Binding(*label, only=_panels(own, path))


def default_inputs(repo: Path) -> dict[str, list[Binding]]:
    """Command id -> its default keys and mouse buttons."""
    inputs: dict[str, list[Binding]] = {}
    for kind, label in (("key", _key_label), ("mouse", _mouse_label)):
        path = repo / "_resources" / f"{kind}_bindings" / "standard.json"
        try:
            items = json.loads(path.read_text("utf-8"))["items"]
            for item in items:
                for command_id, binding in _bindings(item, label(item["key"]), path):
                    inputs.setdefault(command_id, []).append(binding)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise WikiError(f"{path}: {exc!r}") from exc
    return inputs


def public_commands(lists: AppLists) -> list[dict]:
    return [entry for entry in lists.commands if entry["visibility"] != PRIVATE]


def slug(path: str) -> str:
    """A menu path in plain letters, for ids: "Widgets/Folder Manager" is widgets-folder-manager."""
    return re.sub(r"[^a-z0-9]+", "-", path.rstrip(SUBMENU).lower()).strip("-")


def _by_menu(rows: list[dict]) -> dict[str, list[dict]]:
    by_menu: dict[str, list[dict]] = {}
    for row in rows:
        by_menu.setdefault(row["menu"], []).append(row)
    return by_menu


def only_in(lists: AppLists, role: str) -> set[str]:
    """The commands the menu of the OTHER_MENUS program `role` shows and no menu of the Viewer does."""
    viewer = {row["id"] for row in lists.menus if row["kind"] == "command"}
    return {row["id"] for row in lists.other_menus()[role] if row["kind"] == "command"} - viewer


def command_pages(lists: AppLists) -> dict[str, CommandPage]:
    """Command page id -> its page, in the order of the contents: each top menu of the app (a SPLIT_MENUS one with its
    own items, then each of its submenus), then the commands no menu shows. The commands only the menu of an OTHER_MENUS
    program has are on the page of their menu there (only_in). Menus without public commands are left out."""
    by_menu = _by_menu(lists.menus)
    by_other = {role: _by_menu(rows) for role, rows in lists.other_menus().items()}
    all_menus = (by_menu, *by_other.values())
    public = [entry["id"] for entry in public_commands(lists)]
    only = {role: only_in(lists, role) for role in OTHER_MENUS}

    def ids(menus: dict[str, list[dict]], path: str, deep: bool) -> list[str]:
        found = []
        for row in menus.get(path, []):
            if row["kind"] == "command" and row["id"] in public:
                found.append(row["id"])
            elif row["kind"] == "submenu" and deep:
                found += ids(menus, f"{path}/{row['name']}", deep)
        return found

    pages: dict[str, CommandPage] = {}

    def add(path: str, deep: bool = True) -> None:
        own = tuple(dict.fromkeys(ids(by_menu, path, deep)))
        others = {role: tuple(dict.fromkeys(i for i in ids(by_other[role], path, deep) if i in only[role])) for role in OTHER_MENUS}
        others = {role: found for role, found in others.items() if found}
        name = path.rsplit("/", 1)[-1]
        if own or others:
            pages[COMMAND_PAGE.format(slug(path))] = CommandPage(path, name, name, tuple(dict.fromkeys(own + sum(others.values(), ()))), others)

    tops = [row["name"] for menus in all_menus for row in menus.get("", []) if row["kind"] == "submenu"]
    for top in dict.fromkeys(tops):
        add(top, deep=top not in SPLIT_MENUS)
        if top in SPLIT_MENUS:
            subs = [row["name"] for menus in all_menus for row in menus.get(top, []) if row["kind"] == "submenu"]
            for name in dict.fromkeys(subs):
                add(f"{top}/{name}")
    shown = {command_id for page in pages.values() for command_id in page.ids}
    rest = tuple(command_id for command_id in public if command_id not in shown)
    if rest:
        pages[COMMAND_PAGE.format(NO_MENU)] = CommandPage("", *NO_MENU_TITLE, rest)
    return pages


def command_place(entry: dict) -> str:
    """The panel (its name in the app) a command works in, from its target widgets and the instances it requires, or
    ANY_SHARED_PANEL. A need lists.INSTANCE_PANELS does not know, or needs of two panels, stop the build."""
    needs = [*entry["widgets"], *entry["requires"]]
    unknown = [need for need in needs if need not in INSTANCE_PANELS and need not in WINDOW_INSTANCES]
    if unknown:
        raise WikiError(f"{LISTS_FILE}: {entry['id']} needs {unknown[0]}, which no panel is known for (add it to lists.INSTANCE_PANELS or WINDOW_INSTANCES)")
    places = list(dict.fromkeys(INSTANCE_PANELS[need] for need in needs if need in INSTANCE_PANELS))
    if len(places) > 1:
        raise WikiError(f"{LISTS_FILE}: {entry['id']} needs the panels {', '.join(places)}; the wiki lists a command under one")
    return places[0] if places else ANY_SHARED_PANEL


def places(lists: AppLists, ids: Iterable[str], panels: list[dict]) -> list[tuple[str, list[str]]]:
    """The commands `ids` by the panel they work in (command_place): ANY_SHARED_PANEL first, then the panels in
    the order of the contents."""
    entries = {entry["id"]: entry for entry in lists.commands}
    found: dict[str, list[str]] = {}
    for command_id in ids:
        found.setdefault(command_place(entries[command_id]), []).append(command_id)
    order = [ANY_SHARED_PANEL, *(p["app"] for p in panels)]
    unknown = [place for place in found if place not in order]
    if unknown:
        raise WikiError(f"{PANELS_FILE}: there is no panel {unknown[0]}, which {found[unknown[0]][0]} works in")
    return [(place, found[place]) for place in order if place in found]


def _plain_name(name: str) -> str:
    return name.replace(" ", "").lower()


def panel_command_pages(lists: AppLists, panels: list[dict]) -> dict[str, str]:
    """Panel page id -> its command page id: the page of the submenu of a SPLIT_MENUS menu named as the panel in the app,
    spaces and case aside ("Widgets/FolderTree" is the Folder Tree panel's)."""
    by_name = {_plain_name(entry.menu.split("/", 1)[1]): page for page, entry in command_pages(lists).items() if "/" in entry.menu}
    return {PANEL_PAGE.format(p["page"]): by_name[_plain_name(p["app"])] for p in panels if _plain_name(p["app"]) in by_name}


@dataclass(frozen=True)
class Related:
    """The related pages: by panel or command page id, the pages it leads to (its counterpart, then the extensions whose
    plugins add the panel or the menu, in the order of the contents); by extension page, by (kind, plugin name) of its
    CommandPlugins and PanelPlugins, the panel and command page of what the plugin adds."""

    pages: dict[str, list[str]]
    plugin_cards: dict[str, dict[tuple[str, str], list[str]]]


def plugin_menu(name: str) -> str:
    """The menu a CommandPlugin fills, from its Plugin Manager name: "Widgets › Video (Grid)" fills Widgets/Video.

    The app's lists give only that name (wafer.plugin.registry.plugin_title), so this undoes it: takes off the " (TITLE)"
    that tells two rows of one menu apart, and puts "/" back for MENU_PATH_DISPLAY_SEPARATOR."""
    return re.sub(r" \([^)]*\)$", "", name).replace(MENU_PATH_DISPLAY_SEPARATOR, "/")


def related_pages(lists: AppLists, panels: list[dict]) -> Related:
    """Ties a panel page and its command page (panel_command_pages), an extension's CommandPlugin and the command page of
    the menu it fills, an extension's PanelPlugin and the page of the panel it adds. A plugin of an extension whose menu
    or panel has no page stops the build."""
    units: dict[str, list[str]] = {}
    for panel, commands in panel_command_pages(lists, panels).items():
        units[panel] = units[commands] = [panel, commands]
    by_menu = {entry.menu: page for page, entry in command_pages(lists).items() if entry.menu}
    panel_pages = {p["app"]: PANEL_PAGE.format(p["page"]) for p in panels}
    by_plugin = {entry["plugin"]: panel_pages.get(entry["id"]) for entry in lists.panels if entry.get("plugin")}
    extensions: dict[str, set[str]] = {}
    plugin_cards: dict[str, dict[tuple[str, str], list[str]]] = {}
    for plugin in lists.plugins:
        kind, name, extension = plugin["kind"], plugin["name"], plugin["extension"]
        if not extension or kind not in (PLUGIN_KIND_COMMAND, PLUGIN_KIND_PANEL):
            continue
        page = by_menu.get(plugin_menu(name)) if kind == PLUGIN_KIND_COMMAND else by_plugin.get(name)
        if page is None:
            what = f"the menu {plugin_menu(name)}" if kind == PLUGIN_KIND_COMMAND else "its panel"
            raise WikiError(f"{LISTS_FILE}: the {kind_title(kind)} {name} of {extension} adds {what}, which has no page")
        unit = units.setdefault(page, [page])
        plugin_cards.setdefault(EXTENSION_PAGE.format(extension), {})[(kind, name)] = unit
        for member in unit:
            extensions.setdefault(member, set()).add(extension)
    pages: dict[str, list[str]] = {}
    for page, unit in units.items():
        found = [EXTENSION_PAGE.format(e) for e in EXTENSIONS if e in extensions.get(page, ())]
        pages[page] = [member for member in unit if member != page] + found
    return Related(pages, plugin_cards)


def link_title(entry: CommandPage) -> tuple[str, str]:
    """The words of a link or card to a command page, (ja, en): its menu, then Commands."""
    if not entry.menu:
        return entry.ja, entry.en
    path = MENU_PATH_DISPLAY_SEPARATOR.join(entry.menu.split("/"))
    return f"{path} {COMMANDS_WORD}", f"{path} {COMMANDS_WORD}"


def _where(binding: Binding, own: str) -> tuple[str, str]:
    """Where a binding works, (ja, en); nothing when it works everywhere or only in `own`, the panel the page is about."""
    if binding.outside:
        names = binding.outside
        return "（" + "・".join(f"{name} {PANEL_WORD}" for name in names) + " 以外）", " (not in the " + ", ".join(f"{name} {PANEL_WORD}" for name in names) + ")"
    if binding.only and binding.only != (own,):
        names = binding.only
        return "（" + "・".join(f"{name} {PANEL_WORD}" for name in names) + "）", " (" + ", ".join(f"{name} {PANEL_WORD}" for name in names) + ")"
    return "", ""


def binding_html(binding: Binding, own: str = "") -> str:
    where = _where(binding, own)
    note = f"<small>{bilingual(*map(escape, where))}</small>" if where[0] else ""
    return f"<kbd>{bilingual(escape(binding.ja), escape(binding.en))}{note}</kbd>"


def nav_items(lists: AppLists, panels: list[dict], name: str) -> list[NavItem]:
    """Contents of a `lists:<name>` folder: pages (page, ja, en) and, for panels, folders (ja, en, pages)."""
    if name == "kinds":
        present = {plugin["kind"] for plugin in lists.plugins}
        return [KINDS_PAGE] + [(KIND_PAGE.format(kind), *[kind_title(kind)] * 2) for kind in KINDS if kind in present]
    if name == "extensions":
        return [(EXTENSION_PAGE.format(extension), extension, extension) for extension in EXTENSIONS if extension in lists.extensions]
    if name == "panels":
        present = {panel["id"] for panel in lists.panels}
        folders: list[NavItem] = []
        for label, members in panel_folders(lists, panels):
            pages = [(PANEL_PAGE.format(p["page"]), *panel_name(p)) for p in members if p["app"] in present]
            if pages:
                if label not in PANEL_FOLDERS:
                    raise WikiError(f"the Panel menu's label {label!r} has no folder name in lists.PANEL_FOLDERS")
                folders.append((*PANEL_FOLDERS[label], pages))
        return folders
    if name == "commands":
        items: list[NavItem] = []
        folders: dict[str, list[tuple[str, str, str]]] = {}
        for page, entry in command_pages(lists).items():
            top = entry.menu.split("/", 1)[0]
            if top not in SPLIT_MENUS:
                items.append((page, entry.ja, entry.en))
                continue
            if top not in folders:
                folders[top] = []
                items.append((top, top, folders[top]))
            folders[top].append((page, entry.ja, entry.en))
        return items
    raise WikiError(f"nav.toml: there is no list {name!r} (use kinds, extensions, panels or commands)")


def kind_title(kind: str) -> str:
    """A plugin type as the wiki writes it everywhere: the app's badge with Plugin (ViewerPlugin)."""
    return f"{PLUGIN_KINDS[kind].label}Plugin"


def page_aliases(panels: list[dict]) -> dict[str, str]:
    """Page id -> the words the search also finds a panel page by: its name in the app, its Japanese name (〇〇パネル) and
    the aliases of panels.toml."""
    return {PANEL_PAGE.format(p["page"]): f"{p['app']} {p['app']}{OLD_PANEL_WORD} {p.get('alias', '')}".strip() for p in panels}


def _nav_pages(items: Iterable) -> Iterator[str]:
    for item in items:
        if hasattr(item, "page"):
            yield item.page
        else:
            yield from _nav_pages(item.items)


def missing(lists: AppLists, nav: Iterable, panels: list[dict]) -> list[str]:
    """Panels, commands, extensions and plugin kinds of the app that no page of the contents (nav groups) lists."""
    pages = set(_nav_pages(nav))
    panel_pages = {p["app"]: PANEL_PAGE.format(p["page"]) for p in panels}
    shown = {command_id: page for page, entry in command_pages(lists).items() for command_id in entry.ids}
    wanted = [(f"panel {panel['id']}", panel_pages.get(panel["id"])) for panel in lists.panels]
    wanted += [(f"command {entry['id']}", shown.get(entry["id"])) for entry in public_commands(lists)]
    wanted += [(f"extension {e}", EXTENSION_PAGE.format(e) if e in EXTENSIONS else None) for e in lists.extensions]
    kinds = dict.fromkeys(plugin["kind"] for plugin in lists.plugins)
    wanted += [(f"kind {kind}", KIND_PAGE.format(kind) if kind in KINDS else None) for kind in kinds]
    return [name for name, page in wanted if page not in pages]
