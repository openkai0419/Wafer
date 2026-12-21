from __future__ import annotations
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from typing import Any
from ....core.profiling import profiler
from .core import register_command_defs, CommandMeta, CommandVisibility
from ....core.logs import AppLogger
from ....plugin.registry import PluginBase

MENU_SEPARATOR = "-"
MENU_PATH_DISPLAY_SEPARATOR = " › "
MENU_SECTION_PREFIX = ":"


class MenuPath:
    FILE = "File"
    SELECTION = "Selection"
    QUERY = "Query"
    WIDGETS = "Widgets"
    PANEL = "Panel"
    WORKSPACE = "Workspace"
    PROCESS = "Process"
    SETTING = "Setting"
    ROOTS = (FILE, SELECTION, QUERY, WIDGETS, PANEL, WORKSPACE, PROCESS, SETTING)

    FOLDER_TREE = f"{WIDGETS}/FolderTree"
    GRID_VIEW = f"{WIDGETS}/GridViewer"
    FILE_VIEWER = f"{WIDGETS}/FileViewer"
    WINDOW = f"{WIDGETS}/Window"
    MENUS = f"{WIDGETS}/Menus"


def split_menu_path(raw: str) -> list[str]:
    return [p for p in raw.split("/") if p]


def is_sep_token(s: Any) -> bool:
    if not isinstance(s, str):
        return False
    parts = split_menu_path(s.strip())
    return bool(parts) and parts[-1] == MENU_SEPARATOR


def sep_path(s: str) -> list[str]:
    parts = split_menu_path(s.strip())
    return parts[:-1] if parts and parts[-1] == MENU_SEPARATOR else []


def is_section_token(s: Any) -> bool:
    if not isinstance(s, str):
        return False
    parts = split_menu_path(s)
    return bool(parts) and str(parts[-1]).startswith(MENU_SECTION_PREFIX)


def section_parts(s: str) -> list[str]:
    parts = split_menu_path(s)
    if not parts:
        return []
    head = parts[:-1]
    label = parts[-1][1:] if parts[-1].startswith(MENU_SECTION_PREFIX) else parts[-1]
    return head + [label]


def prefixed_path(base_parts: list[str], p: str) -> str:
    pparts = split_menu_path(p)
    if not base_parts:
        return "/".join(pparts)
    if pparts[: len(base_parts)] == base_parts:
        return "/".join(pparts)
    return "/".join(base_parts + pparts)


def prefixed_item_token(base_parts: list[str], s: str) -> str:
    if not base_parts:
        return s
    if is_sep_token(s):
        sparts = sep_path(s)
        return "/".join(base_parts + sparts + [MENU_SEPARATOR])
    if is_section_token(s):
        sparts = section_parts(s)
        if not sparts:
            return s
        head, label = sparts[:-1], sparts[-1]
        if head[: len(base_parts)] == base_parts:
            return "/".join(head + [MENU_SECTION_PREFIX + label])
        return "/".join(base_parts + head + [MENU_SECTION_PREFIX + label])
    return prefixed_path(base_parts, s)


def normalize_command_meta(base_parts: list[str], meta: CommandMeta) -> CommandMeta:
    if not meta.path:
        raise ValueError("CommandMeta.path is required and id is derived from its last segment")
    full_path = prefixed_path(base_parts, str(meta.path))
    parts = split_menu_path(full_path)
    if not parts or parts[-1] == MENU_SEPARATOR or str(parts[-1]).startswith(MENU_SECTION_PREFIX):
        raise ValueError(f"Invalid command path: {full_path}")
    meta.id = parts[-1]
    meta.path = "/".join(parts)
    return meta


class MenuGroup(PluginBase):
    SCOPE: str = "viewer"
    _flags: dict[type, bool] = {}

    @classmethod
    def display_name(cls) -> str:
        """The menu the group fills, as the wiki writes menu paths (Widgets › Video)."""
        return cls.DISPLAY_NAME or MENU_PATH_DISPLAY_SEPARATOR.join(split_menu_path(cls.NAME))

    @classmethod
    def commands(cls) -> list:
        return []

    @classmethod
    @profiler.profile
    def register(cls) -> None:
        if cls._flags.get(cls, False):
            return
        res = cls.commands()
        base_parts = split_menu_path(cls.NAME) if cls.NAME else []
        defs: list[CommandMeta] = []
        items: list[str] = []
        cmd_paths: dict[str, str] = {}
        placed_ids: set[str] = set()
        if not isinstance(res, list):
            raise ValueError("commands() must return list[str|CommandMeta]")
        for e in res:
            if isinstance(e, str):
                items.append(prefixed_item_token(base_parts, e))
                continue
            if isinstance(e, CommandMeta):
                meta = normalize_command_meta(base_parts, e)
                defs.append(meta)
                if meta.visibility is not CommandVisibility.PRIVATE:
                    items.append(meta.path)
                continue
            raise ValueError("commands must be list[str|CommandMeta]")
        for meta in defs:
            cid = meta.id
            path = meta.path
            if not cid or not path:
                continue
            if cid in cmd_paths and cmd_paths[cid] != path:
                raise ValueError(f"Duplicate command id in {cls.__name__}: {cid}")
            cmd_paths[cid] = path
        for s in items:
            if not isinstance(s, str) or not s or is_section_token(s) or is_sep_token(s):
                continue
            parts = [p for p in s.split("/") if p]
            if not parts:
                continue
            cid = parts[-1]
            if cid in cmd_paths:
                if cmd_paths[cid] != s:
                    raise ValueError(f"Duplicate command id in {cls.__name__}: {cid}")
                continue
            cmd_paths[cid] = s
            placed_ids.add(cid)
        if defs:
            register_command_defs(defs)
        try:
            hidden_paths = {meta.path for meta in defs if meta.visibility is CommandVisibility.HIDDEN}
            MenuHub.instance().register_paths(cls, cmd_paths, items, placed_ids=placed_ids, hidden_paths=hidden_paths)
        except Exception as e:
            AppLogger.warning(f"MenuHub.register_paths failed: {cls.__name__}", exc=e)
        cls._flags[cls] = True


class DragMenuGroup(MenuGroup):
    @classmethod
    @profiler.profile
    def register(cls) -> None:
        if cls._flags.get(cls, False):
            return
        res = cls.commands()
        base_parts = split_menu_path(cls.NAME) if cls.NAME else []
        defs: list[CommandMeta] = []
        if not isinstance(res, list):
            raise ValueError("commands() must return list[CommandMeta]")
        for e in res:
            if isinstance(e, CommandMeta):
                defs.append(normalize_command_meta(base_parts, e))
                continue
            raise ValueError("commands() must return list[CommandMeta]")
        if defs:
            register_command_defs(defs)
        cls._flags[cls] = True


class MenuHub:
    _instance: MenuHub | None = None

    @classmethod
    def instance(cls) -> MenuHub:
        if cls._instance is None:
            inst = object.__new__(cls)
            inst._all_paths = {}
            inst._by_menu = {}
            inst._menu_items = {}
            inst._hidden_paths = {}
            inst._folder_blocks = {}
            inst._folder_set = set()
            inst._folder_prefix_map = {}
            inst._block_sort = None
            inst._placed_only = set()
            inst._index_dirty = False
            cls._instance = inst
        return cls._instance

    def set_block_order(self, sort: Callable[[Iterable[type]], list[type]]) -> None:
        self._block_sort = sort
        self._index_dirty = True

    def ordered_menu_classes(self) -> list[type]:
        if self._block_sort is None:
            return list(self._menu_items)
        return self._block_sort(self._menu_items)

    @profiler.profile
    def register_paths(
        self,
        menu_cls: type,
        cmd_paths: dict[str, str],
        items: list[str] | None = None,
        *,
        placed_ids: set[str] | frozenset[str] = frozenset(),
        hidden_paths: set[str] | frozenset[str] = frozenset(),
    ):
        if cmd_paths:
            self._by_menu[menu_cls] = dict(cmd_paths)
            for k, v in cmd_paths.items():
                existing = self._all_paths.get(k)
                if k in placed_ids:
                    if existing is None:
                        self._all_paths[k] = v
                        self._placed_only.add(k)
                    continue
                if existing is not None and existing != v and k not in self._placed_only:
                    AppLogger.warning(f"Command '{k}' path conflict: '{existing}' vs '{v}', keeping existing")
                    continue
                self._all_paths[k] = v
                self._placed_only.discard(k)
        if items is not None:
            self._menu_items[menu_cls] = list(items)
            self._hidden_paths[menu_cls] = frozenset(hidden_paths)
        self._index_dirty = True

    def menu_items(self, menu_cls: type, *, include_hidden: bool = False) -> list[str]:
        items = self._menu_items[menu_cls]
        if include_hidden:
            return items
        hidden = self._hidden_paths.get(menu_cls, frozenset())
        return [s for s in items if s not in hidden]

    @contextmanager
    def showing(self, command_ids: Iterable[str]) -> Iterator[None]:
        """Menus built inside show the hidden commands `command_ids` where they are placed, as if they were not hidden."""
        paths = {self._all_paths[command_id] for command_id in command_ids if command_id in self._all_paths}
        saved = self._hidden_paths
        self._hidden_paths = {cls: hidden - paths for cls, hidden in saved.items()}
        self._index_dirty = True
        try:
            yield
        finally:
            self._hidden_paths = saved
            self._index_dirty = True

    def ensure_index(self) -> None:
        if not self._index_dirty:
            return
        self._rebuild_folder_caches()
        self._folder_blocks.clear()
        for cls in self.ordered_menu_classes():
            for include_hidden in (False, True):
                self._index_folder_blocks(self.menu_items(cls, include_hidden=include_hidden), include_hidden)
        self._index_dirty = False

    def get_path_by_command_id(self, command_id: str) -> str:
        return self._all_paths.get(command_id, "")

    def has_folder(self, folder: str) -> bool:
        self.ensure_index()
        f = folder.strip("/")
        return f in self._folder_set if f else False

    def find_folder_prefixes(self, name: str) -> list[str]:
        self.ensure_index()
        n = name.strip("/")
        return self._folder_prefix_map.get(n, []) if n else []

    @profiler.profile
    def _rebuild_folder_caches(self):
        self._folder_set.clear()
        self._folder_prefix_map.clear()
        for p in self._all_paths.values():
            parts = split_menu_path(p)
            if len(parts) <= 1:
                continue
            for i in range(len(parts) - 1):
                folder_name = parts[i]
                folder_path = "/".join(parts[: i + 1])
                self._folder_set.add(folder_path)
                if folder_name not in self._folder_prefix_map:
                    self._folder_prefix_map[folder_name] = []
                if folder_path not in self._folder_prefix_map[folder_name]:
                    self._folder_prefix_map[folder_name].append(folder_path)

    @profiler.profile
    def collect_items_by_folder(self, folder: str, rebase_to: str | None = None, *, include_hidden: bool = False) -> list[str]:
        self.ensure_index()
        f = folder.strip("/")
        fparts = split_menu_path(f)
        filtered: list[list[str]] = self._folder_blocks.get((include_hidden, f), [])
        out: list[str] = []
        pre = rebase_to.strip("/") if rebase_to else f
        prev_submenu: str | None = None
        for i, b in enumerate(filtered):
            submenu = self._single_submenu(b, fparts)
            if i > 0 and not (prev_submenu and submenu):
                out.append(f"{pre}/{MENU_SEPARATOR}")
            prev_submenu = submenu
            for s in b:
                if not isinstance(s, str) or not s:
                    continue
                if is_sep_token(s):
                    src = sep_path(str(s))
                    if not src:
                        out.append(f"{pre}/{MENU_SEPARATOR}")
                        continue
                    if src[: len(fparts)] != fparts:
                        continue
                    rel = src[len(fparts) :]
                    out.append("/".join([pre] + rel + [MENU_SEPARATOR]))
                    continue
                if is_section_token(s):
                    parts = section_parts(s)
                    if not parts:
                        continue
                    head = parts[:-1]
                    label = parts[-1]
                    if head[: len(fparts)] != fparts:
                        continue
                    rel = head[len(fparts) :]
                    out.append("/".join([pre] + rel + [MENU_SECTION_PREFIX + label]))
                    continue
                if "/" in s:
                    pfull = s
                else:
                    pfull = self._all_paths.get(s, "")
                if pfull and pfull.startswith(f + "/"):
                    rel = pfull[len(f) + 1 :]
                    out.append(f"{pre}/{rel}".lstrip("/"))
        return out

    def _token_parts(self, s: str) -> list[str]:
        if is_sep_token(s) or is_section_token(s) or "/" in s:
            return split_menu_path(s)
        return split_menu_path(self._all_paths.get(s, ""))

    def _single_submenu(self, block: list[str], fparts: list[str]) -> str | None:
        submenus: set[str] = set()
        for s in block:
            if not isinstance(s, str) or not s:
                continue
            parts = self._token_parts(s)
            if parts[: len(fparts)] != fparts:
                continue
            rel = parts[len(fparts) :]
            if len(rel) < 2:
                return None
            submenus.add(rel[0])
        return submenus.pop() if len(submenus) == 1 else None

    @profiler.profile
    def _index_folder_blocks(self, items: list[str], include_hidden: bool):
        cur: list[str] = []

        def _flush():
            nonlocal cur
            if not cur:
                return
            folders: dict[str, None] = {}
            for s in cur:
                if not isinstance(s, str) or not s or is_sep_token(s) or is_section_token(s):
                    continue
                if "/" in s:
                    pfull = s
                else:
                    pfull = self._all_paths.get(s, "")
                if not pfull:
                    continue
                parts = split_menu_path(pfull)
                for i in range(1, len(parts)):
                    f = "/".join(parts[:i])
                    if f not in folders:
                        folders[f] = None
            for f in folders:
                self._folder_blocks.setdefault((include_hidden, f), []).append(list(cur))
            cur = []

        for s in items:
            if is_sep_token(s) and not sep_path(str(s)):
                _flush()
                continue
            cur.append(s)
        _flush()
