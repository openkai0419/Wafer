from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from collections.abc import Iterable

from .core import CommandMeta, CommandRegistry, MenuAction, register_command_defs
from .menu import MenuHub, MenuPath, MENU_SEPARATOR, MENU_SECTION_PREFIX, is_section_token, is_sep_token, split_menu_path, normalize_command_meta
from ....core.logs import AppLogger


@dataclass(frozen=True)
class PlanItem:
    token: str
    kind: str
    command_id: str
    canonical_path: str
    action: MenuAction | None = None


class MenuPlan:
    def __init__(self, hub: MenuHub, items: list[PlanItem], *, has_inline: bool = False):
        self._hub = hub
        self.items = list(items)
        self.has_inline = has_inline

    def hide(self, targets: Iterable[str]) -> MenuPlan:
        ts = [str(t).strip().strip("/") for t in list(targets or []) if str(t).strip()]
        if not ts:
            return self
        items = list(self.items)
        for t in ts:
            before = len(items)
            prefix = t + "/"
            items = [
                x
                for x in items
                if not (x.token.startswith(prefix) or (x.kind in ("cmd", "action") and (t in (x.command_id, x.token.strip("/"), x.canonical_path.strip("/")) or x.canonical_path.startswith(prefix))))
            ]
            if len(items) == before:
                AppLogger.warning(f"[MenuPlan.hide] target not found, skipped: {t}")
        return MenuPlan(self._hub, items, has_inline=self.has_inline)

    def add(self, items: Any) -> MenuPlan:
        extra, extra_inline = self._resolve_items(items)
        return MenuPlan(self._hub, list(self.items) + extra, has_inline=self.has_inline or extra_inline)

    def insert(self, target: str, items: Any) -> MenuPlan:
        t = str(target or "").strip().strip("/")
        if not t:
            raise ValueError("insert target is required")
        extra, extra_inline = self._resolve_items(items)
        out = list(self.items)
        idxs = self._find_target_indexes(t)
        if not idxs:
            raise ValueError(f"insert target not found: {t}")
        shift = 0
        for i in idxs:
            at = i + 1 + shift
            out[at:at] = list(extra)
            shift += len(extra)
        return MenuPlan(self._hub, out, has_inline=self.has_inline or extra_inline)

    def _find_target_indexes(self, t: str) -> list[int]:
        if "/" in t:
            token_matches = [i for i, x in enumerate(self.items) if x.kind in ("cmd", "action") and x.token.strip("/") == t]
            if token_matches:
                if len(token_matches) > 1:
                    raise ValueError(f"insert target is ambiguous: {t}")
                return token_matches
            canon_matches = [i for i, x in enumerate(self.items) if x.kind in ("cmd", "action") and x.canonical_path.strip("/") == t]
            if canon_matches and len(canon_matches) > 1:
                raise ValueError(f"insert target is ambiguous: {t}")
            return canon_matches
        return [i for i, x in enumerate(self.items) if x.kind in ("cmd", "action") and x.command_id == t]

    def _resolve_items(self, raw_items: Any) -> tuple[list[PlanItem], bool]:
        out: list[PlanItem] = []
        has_inline = False
        for entry in MenuMaker._normalize_menu_items(raw_items):
            if isinstance(entry, CommandMeta):
                out.append(MenuMaker._meta_to_resolved(entry))
                has_inline = True
                continue
            if isinstance(entry, MenuAction):
                out.append(MenuMaker._action_to_resolved(entry))
                has_inline = True
                continue
            for it in MenuMaker._resolve_one(self._hub, str(entry)):
                out.append(it)
        return out, has_inline


class MenuMaker:
    def __init__(self):
        self._hub = MenuHub.instance()

    @staticmethod
    def _normalize_menu_items(items: Any) -> list[Any]:
        if items is None:
            return []
        if isinstance(items, str):
            s = items.strip()
            return [s] if s else []
        if isinstance(items, (list, tuple)):
            out: list[Any] = []
            for x in items:
                if x is None:
                    continue
                if isinstance(x, CommandMeta):
                    out.append(x)
                    continue
                if isinstance(x, MenuAction):
                    out.append(x)
                    continue
                s = str(x).strip()
                if s:
                    out.append(s)
            return out
        raise TypeError(f"items must be str or list[str], got: {type(items).__name__}")

    @staticmethod
    def _meta_to_resolved(meta: CommandMeta) -> PlanItem:
        m = normalize_command_meta([], meta)
        register_command_defs([m])
        return PlanItem(token=str(m.path), kind="cmd", command_id=str(m.id), canonical_path=str(m.path))

    @staticmethod
    def _action_to_resolved(action: MenuAction) -> PlanItem:
        if not action.path:
            raise ValueError("MenuAction.path is required")
        parts = split_menu_path(str(action.path))
        if not parts or parts[-1] == MENU_SEPARATOR:
            raise ValueError(f"Invalid menu action path: {action.path}")
        kind = "section" if str(parts[-1]).startswith(MENU_SECTION_PREFIX) else "action"
        if kind == "section" and (not action.display or action.func is not None or action.checked is not None):
            raise ValueError(f"A header action needs a display and takes no func or checked: {action.path}")
        return PlanItem(token=str(action.path), kind=kind, command_id=parts[-1], canonical_path=str(action.path), action=action)

    @staticmethod
    def _item_to_resolved(hub: MenuHub, token: str) -> PlanItem:
        if is_sep_token(token):
            return PlanItem(token=str(token), kind="sep", command_id="", canonical_path="")
        if is_section_token(token):
            return PlanItem(token=str(token), kind="section", command_id="", canonical_path="")
        parts = split_menu_path(str(token))
        cid = parts[-1] if parts else str(token)
        canon = hub.get_path_by_command_id(cid)
        if not canon:
            if CommandRegistry.instance().has_command(cid):
                canon = str(token)
            else:
                return PlanItem(token=str(token), kind="unfound", command_id=cid, canonical_path="")
        return PlanItem(token=str(token), kind="cmd", command_id=cid, canonical_path=str(canon))

    @staticmethod
    def _resolve_one(hub: MenuHub, it: str) -> list[PlanItem]:
        s = str(it or "").strip()
        if not s:
            return []
        if is_sep_token(s) or is_section_token(s):
            return [MenuMaker._item_to_resolved(hub, s)]
        if "/" in s:
            parts = split_menu_path(s)
            if len(parts) >= 2:
                orig_folder = parts[-1]
                if hub.has_folder(orig_folder):
                    prefs = hub.find_folder_prefixes(orig_folder)
                    if not prefs:
                        raise ValueError(f"Unknown folder: {orig_folder}")
                    if len(prefs) > 1:
                        raise ValueError(f"Ambiguous folder: {orig_folder}")
                    names = hub.collect_items_by_folder(prefs[0], rebase_to=s)
                    return [MenuMaker._item_to_resolved(hub, n) for n in names]
            if hub.has_folder(s):
                names = hub.collect_items_by_folder(s, rebase_to=s)
                return [MenuMaker._item_to_resolved(hub, n) for n in names]
            cid = split_menu_path(s)[-1]
            if not hub.get_path_by_command_id(cid):
                return [PlanItem(token=s, kind="unfound", command_id=cid, canonical_path="")]
            return [MenuMaker._item_to_resolved(hub, s)]
        canon = hub.get_path_by_command_id(s)
        if canon:
            return [MenuMaker._item_to_resolved(hub, s)]
        prefs = hub.find_folder_prefixes(s)
        if len(prefs) > 1:
            raise ValueError(f"Ambiguous folder: {s}")
        if len(prefs) == 1:
            names = hub.collect_items_by_folder(prefs[0], rebase_to=s)
            return [MenuMaker._item_to_resolved(hub, n) for n in names]
        if hub.has_folder(s):
            names = hub.collect_items_by_folder(s, rebase_to=s)
            return [MenuMaker._item_to_resolved(hub, n) for n in names]
        return [PlanItem(token=s, kind="unfound", command_id=s, canonical_path="")]

    @staticmethod
    def items_from_names(names: list[str]) -> list[PlanItem]:
        out: list[PlanItem] = []
        for name in names:
            token = str(name)
            if is_sep_token(token):
                out.append(PlanItem(token=token, kind="sep", command_id="", canonical_path=""))
            elif is_section_token(token):
                out.append(PlanItem(token=token, kind="section", command_id="", canonical_path=""))
            else:
                parts = split_menu_path(token)
                out.append(PlanItem(token=token, kind="cmd", command_id=parts[-1] if parts else token, canonical_path=token))
        return out

    @staticmethod
    def _flatten_for_use(token: str, base: str) -> str:
        bparts = split_menu_path(base)
        parts = split_menu_path(str(token).strip())
        if parts[: len(bparts)] != bparts:
            return str(token)
        return "/".join(parts[len(bparts) :])

    def menu(self, items: Any) -> MenuPlan:
        resolved: list[PlanItem] = []
        has_inline = False
        for it in self._normalize_menu_items(items):
            if isinstance(it, CommandMeta):
                resolved.append(self._meta_to_resolved(it))
                has_inline = True
                continue
            if isinstance(it, MenuAction):
                resolved.append(self._action_to_resolved(it))
                has_inline = True
                continue
            resolved.extend(self._resolve_one(self._hub, str(it)))
        return MenuPlan(self._hub, resolved, has_inline=has_inline)

    def from_folder(self, folder: str | list[str]) -> MenuPlan:
        items: list[str] = []
        for name in [folder] if isinstance(folder, str) else folder:
            if items:
                items.append(MENU_SEPARATOR)
            items.extend(self.folder_items(name))
        return self.menu(items)

    def folder_items(self, folder: str) -> list[str]:
        s = (str(folder or "")).strip("/")
        if not s:
            raise ValueError("Folder is required")
        if self._hub.get_path_by_command_id(s):
            raise ValueError(f"Command id is not allowed: {s}")
        if "/" in s:
            if not self._hub.has_folder(s):
                raise ValueError(f"Unknown folder: {s}")
            names = self._hub.collect_items_by_folder(s, rebase_to=s)
        else:
            prefs = self._hub.find_folder_prefixes(s)
            if not self._hub.has_folder(s) and not prefs:
                raise ValueError(f"Unknown folder: {s}")
            if len(prefs) > 1:
                raise ValueError(f"Ambiguous folder: {s}")
            pref = prefs[0] if prefs else s
            names = self._hub.collect_items_by_folder(pref, rebase_to=s)
        if not names:
            raise ValueError(f"No items under folder: {s}")
        return [self._flatten_for_use(n, s) for n in names]

    def all_roots(self) -> MenuPlan:
        root_priority: dict[str, int] = {}
        for cls, items in self._hub._menu_items.items():
            priority = getattr(cls, "PRIORITY", 0)
            for s in items:
                if not isinstance(s, str) or not s or s.startswith(MENU_SECTION_PREFIX):
                    continue
                parts = split_menu_path(s)
                if len(parts) < 2:
                    continue
                r = parts[0]
                if r not in root_priority or priority < root_priority[r]:
                    root_priority[r] = priority
        if not root_priority:
            raise ValueError("No top-level menus registered")
        root_index = {name: i for i, name in enumerate(MenuPath.ROOTS)}
        order_map = {name: i for i, name in enumerate(self._hub._menu_order)}

        def root_key(r: str) -> tuple[int, int]:
            if r in root_index:
                return (0, root_index[r])
            if r in order_map:
                return (2, order_map[r])
            return (1, root_priority[r])

        roots = sorted(root_priority, key=root_key)
        return self.menu(roots)
