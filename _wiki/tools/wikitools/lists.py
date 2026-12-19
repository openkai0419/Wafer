# ruff: noqa: RUF001
# The command pages are Japanese, so full-width parentheses are the point.

import json
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field, fields
from html import escape
from pathlib import Path

from wikitools.parts import WikiError, bilingual

REPO = Path(__file__).resolve().parents[3]
LISTS_FILE = "lists/app.json"
PANELS_FILE = "lists/panels.toml"
NOTES_DIR = "lists/commands"
MENU_KEY = "menu"
COMMAND_FIELDS = ("id", "display", "visibility")
PRIVATE = "private"
HIDDEN = "hidden"
NORMAL = "normal"
# Commands the app makes private only in debug profiles (lists are read from one); users see them as normal.
PRIVATE_ONLY_IN_DEBUG = ("update.check",)
KIND_PAGE = "kind-{}"
EXTENSION_PAGE = "extension-{}"
PANEL_PAGE = "panel-{}"
COMMAND_PAGE = "commands-{}"

KEY_NAMES = {"Control": "Ctrl", "CTRL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt"}
ARROWS = {"Up": "↑", "Down": "↓", "Left": "←", "Right": "→"}
EVERYWHERE = "*"
# Binding scope -> the panel (its wiki name) whose widget has it.
SCOPE_PANELS = {
    "GridView": "GridViewer",
    "ImageView": "FileViewer",
    "VideoView": "FileViewer",
    "AnimatedView": "FileViewer",
    "MappingView": "Mapping",
    "FolderTree": "FolderTree",
    "FolderManagerTree": "FolderManager",
}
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

# (command id prefix, ja, en): one command page each, in this order in the contents.
COMMAND_GROUPS = (
    ("grid", "GridViewerパネル", "GridViewer panel"),
    ("fv", "FileViewerパネル", "FileViewer panel"),
    ("imgv", "画像", "Images"),
    ("vview", "動画（FileViewerパネル）", "Video (FileViewer panel)"),
    ("vgrid", "動画（GridViewerパネル）", "Video (GridViewer panel)"),
    ("aview", "アニメーション画像", "Animated images"),
    ("zip", "ZIP", "ZIP"),
    ("ft", "FolderTreeパネル", "FolderTree panel"),
    ("folder_manager", "FolderManagerパネル", "FolderManager panel"),
    ("file", "ファイル", "Files"),
    ("mark", "マーク", "Marks"),
    ("mapping", "Mappingパネル", "Mapping panel"),
    ("qry", "検索", "Search"),
    ("query_preset", "検索のプリセット", "Search presets"),
    ("path_preset", "フォルダのプリセット", "Folder presets"),
    ("ui_preset", "画面のプリセット", "Window presets"),
    ("ws", "Workspace", "Workspace"),
    ("panel", "パネル", "Panels"),
    ("win", "ウィンドウ", "Window"),
    ("db", "データベース", "Databases"),
    ("setting", "設定", "Settings"),
    ("webui", "WebUI", "WebUI"),
    ("update", "更新", "Update"),
    ("help", "ヘルプ", "Help"),
    ("show", "メニュー", "Menus"),
)
MENU_GROUP = "show"
MENU_PREFIXES = ("show", "allmenu")
RECOLLECT_PREFIX = "file.recollect."
RECOLLECT_TARGETS = {"all_db": "すべてのデータベース", "db": "データベース", "files": "ファイル", "folder": "フォルダ"}
# Extensions and plugin kinds in the order of the contents.
EXTENSIONS = ("image", "video", "animated", "zip", "exiftool", "ffmpeg", "text_generation", "wd14", "florence", "color", "duplicate", "mapping", "additional_filters", "additional_layout")
KINDS = ("viewer", "grid", "grid_overlay", "imageloader", "collector", "parser", "filter", "sort", "layout", "panel", "key_value_panel", "rename_source", "command")
BINDING_ONLY = f" <small>{bilingual('（割り当て専用）', '(binding only)')}</small>"

NavItem = tuple[str, str, str] | tuple[str, str, list[tuple[str, str, str]]]


@dataclass(frozen=True)
class Binding:
    """A default key or mouse button of a command: works only in the `only` panels, or everywhere but the `outside` ones."""

    ja: str
    en: str
    only: tuple[str, ...] = ()
    outside: tuple[str, ...] = ()


@dataclass(frozen=True)
class PageNotes:
    """The descriptions of one command page (lists/commands/<group>.toml). With `menu`, the "/"-path of a menu of the app,
    the page shows that menu row by row with a description each; without it, the table of the group's commands."""

    menu: str
    notes: dict[str, tuple[str, str]]


@dataclass
class AppLists:
    commands: list[dict]
    panels: list[dict]
    plugins: list[dict]  # {kind, name, extension, enabled}: every plugin the app can load, enabled or not
    extensions: list[str]
    menus: list[dict] = field(default_factory=list)  # every row of the menus in order, as a new user finds them (debug op list_menus)


def extension_folders(repo: Path) -> list[str]:
    folder = repo / "extensions"
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if (path / "__init__.py").is_file())


def _as_released(entry: dict) -> dict:
    command = {key: entry[key] for key in COMMAND_FIELDS}
    if command["id"] in PRIVATE_ONLY_IN_DEBUG:
        command["visibility"] = NORMAL
    return command


def dump(app, repo: Path = REPO) -> AppLists:
    """Reads the lists from the running debug app (`App`); the extensions from the extensions folder."""
    commands = [_as_released(entry) for entry in app.op("list_commands")]
    return AppLists(commands, app.op("list_panels"), app.op("list_plugins"), extension_folders(repo), app.op("list_menus"))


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
    """The folders of panels.toml: {ja, en, panels: [{page, name, app, alias}]}."""
    path = root / PANELS_FILE
    if not path.is_file():
        return []
    try:
        folders = tomllib.loads(path.read_text("utf-8")).get("folder", [])
    except tomllib.TOMLDecodeError as exc:
        raise WikiError(f"{PANELS_FILE}: {exc}") from exc
    for folder in folders:
        _require(folder, ("ja", "en", "panels"), "a folder")
        for panel in folder["panels"]:
            _require(panel, ("page", "name", "app"), f"a panel of {folder['ja']}")
    return folders


def load_notes(root: Path, lists: AppLists) -> dict[str, PageNotes]:
    """Command page id -> its notes, from lists/commands/<group>.toml: `menu` and, by command id ("<submenu>/" for a
    submenu), {ja, en}; en is ja until it is translated."""
    folder = root / NOTES_DIR
    pages = command_groups(lists)
    found: dict[str, PageNotes] = {}
    for path in sorted(folder.glob("*.toml")) if folder.is_dir() else []:
        where = f"{NOTES_DIR}/{path.name}"
        page = COMMAND_PAGE.format(path.stem)
        if page not in pages:
            raise WikiError(f"{where}: there is no command page {page} (the file name is the group of its commands)")
        try:
            entries = tomllib.loads(path.read_text("utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise WikiError(f"{where}: {exc}") from exc
        menu = entries.pop(MENU_KEY, "")
        if not isinstance(menu, str):
            raise WikiError(f"{where}: {MENU_KEY} must be the path of a menu, such as \"Widgets/GridViewer\"")
        for key, entry in entries.items():
            if not isinstance(entry, dict) or not isinstance(entry.get("ja"), str):
                raise WikiError(f"{where}: {key} has no ja")
        found[page] = PageNotes(menu, {key: (entry["ja"].strip(), entry.get("en", entry["ja"]).strip()) for key, entry in entries.items()})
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


def _group_of(command_id: str) -> str:
    return MENU_GROUP if command_id.startswith(MENU_PREFIXES) else command_id.split(".", 1)[0]


def command_groups(lists: AppLists) -> dict[str, tuple[str, str, list[str]]]:
    """Command page id -> (ja, en, command ids). Groups without commands are left out."""
    own: dict[str, list[str]] = {}
    for entry in public_commands(lists):
        own.setdefault(_group_of(entry["id"]), []).append(entry["id"])
    return {COMMAND_PAGE.format(key): (ja, en, own[key]) for key, ja, en in COMMAND_GROUPS if key in own}


def panel_command_pages(lists: AppLists, panels: list[dict]) -> dict[str, str]:
    """Panel page id -> its command page id, for the panels whose name is a command group's ("<name>パネル")."""
    by_title = {ja: page for page, (ja, *_) in command_groups(lists).items()}
    return {PANEL_PAGE.format(p["page"]): by_title[f"{p['name']}パネル"] for folder in panels for p in folder["panels"] if f"{p['name']}パネル" in by_title}


def command_title(ja: str, en: str) -> tuple[str, str]:
    return ja + (" " if ja[-1].isascii() else "") + "のコマンド", en + " commands"


def command_name(entry: dict) -> str:
    name = escape(entry["display"])
    if entry["id"].startswith(RECOLLECT_PREFIX):
        target = entry["id"].split(".")[2]
        name += f"（{RECOLLECT_TARGETS.get(target, target)}）"
    return name


def _where(binding: Binding, title: str) -> tuple[str, str]:
    """Where a binding works, (ja, en); nothing when it works everywhere or only in the panel the page is about."""
    if binding.outside:
        names = binding.outside
        return "（" + "・".join(f"{name}パネル" for name in names) + "以外）", " (not in the " + ", ".join(names) + " panel)"
    if binding.only and not all(f"{name}パネル" in title for name in binding.only):
        names = binding.only
        return "（" + "・".join(f"{name}パネル" for name in names) + "）", " (" + ", ".join(names) + " panel)"
    return "", ""


def binding_html(binding: Binding, title: str) -> str:
    where = _where(binding, title)
    note = f"<small>{bilingual(*map(escape, where))}</small>" if where[0] else ""
    return f"<kbd>{bilingual(escape(binding.ja), escape(binding.en))}{note}</kbd>"


def _command_row(entry: dict, inputs: list[Binding], description: tuple[str, str] | None, title: str) -> str:
    hidden = BINDING_ONLY if entry["visibility"] == HIDDEN else ""
    keys = " ".join(binding_html(binding, title) for binding in inputs)
    about = "" if description is None else f"<td>{bilingual(*map(escape, description))}</td>"
    return f'<tr id="{escape(entry["id"])}"><th scope="row">{command_name(entry)}{hidden}</th>{about}<td>{keys}</td></tr>'


def command_head(page: str, lists: AppLists, card: str) -> str:
    """The top of a command page: heading, lead (with the number of its commands) and the card to its panel's page."""
    ja, en, ids = command_groups(lists)[page]
    lead = bilingual(f"メニュー・キーボード・マウスで実行できる操作（{len(ids)} 件）の一覧です。", f"Every action you can run from the menu, a key or the mouse ({len(ids)}).")
    return f'<h1>{bilingual(*command_title(ja, en))}</h1>\n<p class="lead">{lead}</p>\n{card}'


def command_page(lists: AppLists, page: str, inputs: dict[str, list[Binding]], card: str = "", descriptions: dict[str, tuple[str, str]] | None = None) -> str:
    """The whole main of a command page in the table form: its head and the table of its commands, with a column of
    descriptions when any of them has one."""
    ja, _, ids = command_groups(lists)[page]
    commands = {entry["id"]: entry for entry in lists.commands}
    descriptions = descriptions or {}
    described = any(command_id in descriptions for command_id in ids)
    rows = "".join(_command_row(commands[i], inputs.get(i, []), descriptions.get(i, ("", "")) if described else None, ja) for i in ids)
    about = f'<th scope="col">{bilingual("説明", "Description")}</th>' if described else ""
    head = f'<thead><tr><th scope="col">{bilingual("コマンド", "Command")}</th>{about}<th scope="col">{bilingual("初期設定の割り当て", "Default")}</th></tr></thead>'
    return f'{command_head(page, lists, card)}<table class="cmds">{head}<tbody>{rows}</tbody></table>'


def nav_items(lists: AppLists, panels: list[dict], name: str) -> list[NavItem]:
    """Contents of a `lists:<name>` folder: pages (page, ja, en) and, for panels, folders (ja, en, pages)."""
    if name == "kinds":
        present = {plugin["kind"] for plugin in lists.plugins}
        return [(KIND_PAGE.format(kind), kind, kind) for kind in KINDS if kind in present]
    if name == "extensions":
        return [(EXTENSION_PAGE.format(extension), extension, extension) for extension in EXTENSIONS if extension in lists.extensions]
    if name == "panels":
        present = {panel["id"] for panel in lists.panels}
        folders: list[NavItem] = []
        for folder in panels:
            pages = [(PANEL_PAGE.format(p["page"]), f"{p['name']}パネル", f"{p['name']} panel") for p in folder["panels"] if p["app"] in present]
            if pages:
                folders.append((folder["ja"], folder["en"], pages))
        return folders
    if name == "commands":
        return [(page, ja, en) for page, (ja, en, _) in command_groups(lists).items()]
    raise WikiError(f"nav.toml: there is no list {name!r} (use kinds, extensions, panels or commands)")


def page_aliases(panels: list[dict]) -> dict[str, str]:
    """Page id -> the words the search also finds a panel page by."""
    return {PANEL_PAGE.format(p["page"]): f"{p['app']} {p.get('alias', '')}".strip() for folder in panels for p in folder["panels"]}


def _nav_pages(items: Iterable) -> Iterator[str]:
    for item in items:
        if hasattr(item, "page"):
            yield item.page
        else:
            yield from _nav_pages(item.items)


def missing(lists: AppLists, nav: Iterable, panels: list[dict]) -> list[str]:
    """Panels, commands, extensions and plugin kinds of the app that no page of the contents (nav groups) lists."""
    pages = set(_nav_pages(nav))
    panel_pages = {p["app"]: PANEL_PAGE.format(p["page"]) for folder in panels for p in folder["panels"]}
    command_pages = {command_id: page for page, (*_, ids) in command_groups(lists).items() for command_id in ids}
    wanted = [(f"panel {panel['id']}", panel_pages.get(panel["id"])) for panel in lists.panels]
    wanted += [(f"command {entry['id']}", command_pages.get(entry["id"])) for entry in public_commands(lists)]
    wanted += [(f"extension {e}", EXTENSION_PAGE.format(e) if e in EXTENSIONS else None) for e in lists.extensions]
    kinds = dict.fromkeys(plugin["kind"] for plugin in lists.plugins)
    wanted += [(f"kind {kind}", KIND_PAGE.format(kind) if kind in KINDS else None) for kind in kinds]
    return [name for name, page in wanted if page not in pages]
