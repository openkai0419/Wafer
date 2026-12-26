from __future__ import annotations
from typing import Any
from collections.abc import Callable
import shiboken6
from PySide6 import QtCore, QtGui, QtWidgets
from ....core.lang.manager import t
from ....core.profiling import profiler
from ...theme import ThemeManager
from .core import COMMAND_MENU_MARKER, CommandMeta, CommandRegistry, MenuAction, call_with_matching_args, persistent_args
from .context import CommandContext
from .failure import report_command_failure
from ....core.logs import AppLogger
from .payload import CommandPayload
from .state import CommandOptionStore
from .menu import split_menu_path, sep_path, section_parts
from .maker import MenuMaker, MenuPlan, PlanItem
from .menu_item import CommandMenuRow
from .option_dialog import CommandOptionsDialog


class StickyMenu(QtWidgets.QMenu):
    _STICKY_DURATION_MS = 1000

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._sticky_action: QtGui.QAction | None = None
        self._sticky_timer = QtCore.QTimer(self)
        self._sticky_timer.setSingleShot(True)
        self._sticky_timer.timeout.connect(self._release_sticky)

    def _release_sticky(self):
        self._sticky_action = None

    def mouseReleaseEvent(self, event):
        action = self.actionAt(event.position().toPoint())
        if action and action.menu():
            if self._sticky_action == action:
                self._sticky_action = None
                self._sticky_timer.stop()
            else:
                self._sticky_action = action
                self._sticky_timer.start(self._STICKY_DURATION_MS)
            return
        self._sticky_action = None
        self._sticky_timer.stop()
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._sticky_action is not None:
            hover_action = self.actionAt(event.position().toPoint())
            if hover_action is not None and hover_action.menu() is not None and hover_action != self._sticky_action:
                return
        super().mouseMoveEvent(event)

    def hideEvent(self, event):
        self._sticky_action = None
        self._sticky_timer.stop()
        super().hideEvent(event)


class CommandMenuBuilder:
    _instance: CommandMenuBuilder | None = None
    _menu_cache: dict[tuple, MenuTree] = {}
    _watched_parents: set[int] = set()

    @classmethod
    def instance(cls) -> CommandMenuBuilder:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.registry = CommandRegistry.instance()

    @classmethod
    def clear_menu_cache(cls) -> None:
        trees = list(cls._menu_cache.values())
        cls._menu_cache.clear()
        for tree in trees:
            if shiboken6.isValid(tree.root) and not tree.root.isVisible():
                tree.root.deleteLater()

    @classmethod
    def watch_parent(cls, parent: QtWidgets.QWidget) -> None:
        parent_id = id(parent)
        if parent_id in cls._watched_parents:
            return
        cls._watched_parents.add(parent_id)
        parent.destroyed.connect(lambda *_: cls.forget_parent(parent_id))

    @classmethod
    def forget_parent(cls, parent_id: int) -> None:
        cls._watched_parents.discard(parent_id)
        for key in [key for key in cls._menu_cache if key[0] == parent_id]:
            del cls._menu_cache[key]

    @classmethod
    def release_after_exec(cls, menu: QtWidgets.QMenu) -> None:
        if shiboken6.isValid(menu) and not any(tree.root is menu for tree in cls._menu_cache.values()):
            menu.deleteLater()

    @classmethod
    def exec_and_release(cls, menu: QtWidgets.QMenu, pos: QtCore.QPoint) -> QtGui.QAction | None:
        result = menu.exec(pos)
        cls.release_after_exec(menu)
        return result

    def menu_context(self, parent: QtWidgets.QWidget | None, command_id: str, seed_ctx: CommandContext | None, args: dict[str, Any] | None = None) -> CommandContext:
        if parent is None:
            return CommandContext.create(None, "*", source="menu", event=None, seed=seed_ctx)
        scope = parent.binding_scope() if callable(getattr(parent, "binding_scope", None)) else ""
        ctx = CommandContext.create(parent, scope, source="menu", event=None)
        if callable(getattr(parent, "extend_context", None)):
            try:
                more = parent.extend_context(ctx, CommandPayload(command_id, dict(args or {})), event=None, key=None, source="menu")
                if isinstance(more, dict) and more:
                    ctx.merge(more)
            except Exception as e:
                AppLogger.warning(f"menu extend_context failed: {command_id}", exc=e)
        return CommandContext.merge_seed(ctx, seed_ctx)

    @profiler.profile
    def _execute(self, name: str, parent: QtWidgets.QWidget | None = None, checked: bool | None = None, *, seed_ctx: CommandContext | None = None):
        from ..bridge import Command

        ctx = self.menu_context(parent, name, seed_ctx)
        if checked is not None:
            ctx.put("checked", bool(checked))
        try:
            Command.invoke(name, ctx=ctx, parent=parent)
        except Exception as e:
            report_command_failure(name, e, source=parent)

    def execute_action(self, action: MenuAction, parent: QtWidgets.QWidget | None, checked: bool | None = None, *, seed_ctx: CommandContext | None = None):
        if not callable(action.func):
            return
        ctx = self.menu_context(parent, action.path, seed_ctx)
        if checked is not None:
            ctx.put("checked", bool(checked))
        try:
            call_with_matching_args(action.func, {"ctx": ctx, "checked": checked})
        except Exception as e:
            report_command_failure(action.path, e, source=parent, name=t(action.display) if action.translate else action.display)

    @profiler.profile
    def _show_options(self, command_name: str, parent: QtWidgets.QWidget, selection_callback: Callable[[Any], None] | None = None, *, seed_ctx: CommandContext | None = None):
        command = self.registry.get_command(command_name)
        if not command:
            return

        def _exec_from_dialog(opts: dict[str, Any]):
            ctx = self.menu_context(parent, command_name, seed_ctx, opts)
            if command.meta.checkable:
                ctx.put("checked", self._get_checked(command.meta))
            self.registry.execute(command_name, ctx=ctx, **dict(opts))

        dialog = CommandOptionsDialog(command, parent, execute_callback=_exec_from_dialog, binding_mode=bool(selection_callback))
        if dialog.exec() != QtWidgets.QDialog.Accepted or not dialog.did_save():
            return
        options = dialog.get_values()
        if callable(selection_callback):
            try:
                selection_callback(CommandPayload(command_name, options))
            except Exception as e:
                AppLogger.warning(f"Failed to call selection callback for '{command_name}'", exc=e)
            return
        store = CommandOptionStore.instance()
        store.set(command_name, persistent_args(command.meta, options))
        if not store.commit():
            AppLogger.warning(f"Failed to save command options: {command_name}")

    @profiler.profile
    def _get_checked(self, source: CommandMeta | MenuAction) -> bool:
        return bool(source.checked()) if source.checked is not None else False

    def _resolve_hotkeys_batch(self, parent: QtWidgets.QWidget) -> dict[str, str]:
        try:
            from ..binding.manager import BindingManager
            from ..binding.key.shortcutmanager import ShortcutManager
        except (ImportError, RuntimeError):
            return {}
        if parent is None:
            return {}
        bm = BindingManager.instance()
        bw = bm.find_registered_ancestor(parent)
        if bw is None:
            return {}
        try:
            result: dict[str, str] = {}
            for k, payload in ShortcutManager.instance().get_bindings(bw).items():
                if isinstance(payload, CommandPayload) and payload.id and k:
                    key_str = str(k).strip()
                    if key_str and payload.id not in result:
                        result[payload.id] = key_str
            return result
        except Exception as e:
            AppLogger.warning("resolve hotkeys batch failed", exc=e)
            return {}

    def _align_hotkeys_in_menu(self, menu: QtWidgets.QMenu) -> None:
        labels: list[QtWidgets.QLabel] = []
        for action in menu.actions():
            row = action.defaultWidget() if isinstance(action, QtWidgets.QWidgetAction) else None
            if not isinstance(row, CommandMenuRow):
                continue
            row.ensure_initialized()
            if row._hotkey_label is not None and row._hotkey_label.text().strip():
                labels.append(row._hotkey_label)
        if not labels:
            return
        width = max(label.fontMetrics().horizontalAdvance(label.text()) for label in labels) + CommandMenuRow._ensure_px()["pad"]
        for label in labels:
            label.setFixedWidth(width)
        menu.adjustSize()

    def _update_checkmark(self, row: CommandMenuRow, state: bool):
        row._chk.setText("✓" if state else "")

    @profiler.profile
    def _create_row_widget(self, menu: QtWidgets.QMenu, text: str, hotkey: str, icon: str | None, on_options: Callable[[], None] | None) -> CommandMenuRow:
        row = CommandMenuRow(menu, text, hotkey, icon, on_options is not None, menu)
        row._on_options_callback = on_options
        return row

    def _create_section_action(self, menu: QtWidgets.QMenu, text: str) -> QtWidgets.QWidgetAction:
        a = QtWidgets.QWidgetAction(menu)
        w = QtWidgets.QWidget(menu)
        l = QtWidgets.QHBoxLayout(w)
        s = CommandMenuRow._ensure_px()["sec"]
        l.setContentsMargins(int(s * 1.6), int(s / 4), int(s * 1.6), 0)
        lbl = QtWidgets.QLabel(text)
        lbl.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        lbl.setStyleSheet(f"color: {ThemeManager.instance().palette.text_secondary}; font-size: {s}px;")
        lbl.setSizePolicy(QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Maximum)
        l.addWidget(lbl)
        a.setDefaultWidget(w)
        return a


def new_root_menu(parent: QtWidgets.QWidget | None) -> StickyMenu:
    menu = StickyMenu(parent)
    menu.setProperty(COMMAND_MENU_MARKER, True)
    return menu


class MenuTree:
    def __init__(
        self,
        items: list[PlanItem],
        root: QtWidgets.QMenu,
        parent: QtWidgets.QWidget,
        *,
        seed_ctx: CommandContext | None,
        selection_callback: Callable[[Any], None] | None,
        allow_options_with_selection: bool,
    ):
        self.builder = CommandMenuBuilder.instance()
        self.root = root
        self.parent = parent
        self.seed_ctx = seed_ctx
        self.selection_callback = selection_callback
        self.allow_options_with_selection = allow_options_with_selection
        self.hotkeys = self.builder._resolve_hotkeys_batch(parent)
        self.action_groups: dict[str, QtGui.QActionGroup] = {}
        self.entries = self.layout(items)
        self.filled: set[tuple[str, ...]] = set()
        self.checkables: dict[tuple[str, ...], list[tuple[QtWidgets.QWidgetAction, CommandMenuRow, CommandMeta | MenuAction]]] = {}
        self.fill(root, ())
        self.watch(root, ())

    @staticmethod
    def container(item: PlanItem) -> tuple[str, ...] | None:
        if item.kind == "unfound":
            return ()
        if item.kind == "sep":
            return tuple(sep_path(item.token))
        if item.kind == "section":
            parts = section_parts(item.token)
            return tuple(parts[:-1]) if parts else None
        return tuple(split_menu_path(item.token)[:-1])

    @classmethod
    def layout(cls, items: list[PlanItem]) -> dict[tuple[str, ...], list[PlanItem | tuple[str, ...]]]:
        entries: dict[tuple[str, ...], list[PlanItem | tuple[str, ...]]] = {(): []}
        for item in items:
            path = cls.container(item)
            if path is None:
                continue
            for depth in range(1, len(path) + 1):
                if path[:depth] not in entries:
                    entries[path[:depth]] = []
                    entries[path[: depth - 1]].append(path[:depth])
            entries[path].append(item)
        return entries

    def watch(self, menu: QtWidgets.QMenu, path: tuple[str, ...]) -> None:
        menu.aboutToShow.connect(lambda: self.on_show(menu, path))

    def on_show(self, menu: QtWidgets.QMenu, path: tuple[str, ...]) -> None:
        try:
            if path in self.filled:
                self.refresh(path)
            else:
                self.fill(menu, path)
            self.builder._align_hotkeys_in_menu(menu)
        except Exception as e:
            AppLogger.warning(f"Failed to show menu: {'/'.join(path) or 'top'}", exc=e)

    @profiler.profile
    def fill(self, menu: QtWidgets.QMenu, path: tuple[str, ...]) -> None:
        self.filled.add(path)
        for entry in self.entries[path]:
            if isinstance(entry, tuple):
                sub = StickyMenu(t(entry[-1]) or entry[-1], menu)
                menu.addMenu(sub)
                self.watch(sub, entry)
            else:
                self.add_item(menu, path, entry)

    def refresh(self, path: tuple[str, ...]) -> None:
        for widget_action, row, source in self.checkables.get(path, ()):
            checked = self.builder._get_checked(source)
            widget_action.blockSignals(True)
            widget_action.setChecked(checked)
            widget_action.blockSignals(False)
            self.builder._update_checkmark(row, checked)

    def add_item(self, menu: QtWidgets.QMenu, path: tuple[str, ...], item: PlanItem) -> None:
        if item.kind == "unfound":
            menu.addAction(f"- Unenabled {item.command_id}").setEnabled(False)
        elif item.kind == "sep":
            menu.addSeparator()
        elif item.kind == "section":
            action = item.action
            text = section_parts(item.token)[-1] if action is None else action.display
            translate = action is None or action.translate
            menu.addAction(self.builder._create_section_action(menu, (t(text) or text) if translate else text))
        elif item.kind == "action":
            self.add_action_row(menu, path, item.action)
        else:
            self.add_command_row(menu, path, item.command_id)

    def add_command_row(self, menu: QtWidgets.QMenu, path: tuple[str, ...], name: str) -> None:
        command = self.builder.registry.get_command(name)
        if not command:
            AppLogger.warning(f"Skipping unknown command id in menu: {name}")
            return
        meta = command.meta
        picking = self.selection_callback is not None
        with_options = meta.has_options and (self.allow_options_with_selection or not picking)
        on_options = (lambda: self.show_options(menu, name)) if with_options else None
        if picking:
            on_trigger = lambda checked=False: self.select(menu, name)
        else:
            on_trigger = lambda checked=False: self.run_command(menu, name, checked if meta.checkable else None)
        self.add_row(menu, path, name, t(meta.display), self.hotkeys.get(name, ""), meta.icon or None, on_options, meta, on_trigger)

    def add_action_row(self, menu: QtWidgets.QMenu, path: tuple[str, ...], action: MenuAction) -> None:
        raw_text = action.display or action.path
        if self.selection_callback is None:
            on_trigger = lambda checked=False: self.run_action(menu, action, checked if action.checkable else None)
        else:
            on_trigger = lambda checked=False: self.select(menu, action.path)
        self.add_row(menu, path, action.path, t(raw_text) if action.translate else raw_text, "", action.icon or None, None, action, on_trigger)

    @profiler.profile
    def add_row(
        self,
        menu: QtWidgets.QMenu,
        path: tuple[str, ...],
        key: str,
        text: str,
        hotkey: str,
        icon: str | None,
        on_options: Callable[[], None] | None,
        source: CommandMeta | MenuAction,
        on_trigger: Callable[[bool], None],
    ) -> None:
        widget_action = QtWidgets.QWidgetAction(menu)
        widget_action.setData(key)
        row = self.builder._create_row_widget(menu, text, hotkey, icon, on_options)
        widget_action.setDefaultWidget(row)
        if source.checkable and self.selection_callback is None:
            widget_action.setCheckable(True)
            checked = self.builder._get_checked(source)
            widget_action.setChecked(checked)
            self.builder._update_checkmark(row, checked)
            group_name = getattr(source, "action_group", "")
            if group_name:
                self.action_group(group_name).addAction(widget_action)
            widget_action.toggled.connect(lambda state: self.builder._update_checkmark(row, state))
            self.checkables.setdefault(path, []).append((widget_action, row, source))

        def trigger_on_left_release(event):
            if event.button() == QtCore.Qt.LeftButton:
                widget_action.trigger()

        row._main.mouseReleaseEvent = trigger_on_left_release
        widget_action.triggered.connect(on_trigger)
        menu.addAction(widget_action)

    def action_group(self, name: str) -> QtGui.QActionGroup:
        group = self.action_groups.get(name)
        if group is None:
            group = self.action_groups[name] = QtGui.QActionGroup(self.root)
            group.setExclusive(True)
        return group

    def run_command(self, menu: QtWidgets.QMenu, name: str, checked: bool | None) -> None:
        menu.close()
        self.builder._execute(name, self.parent, checked, seed_ctx=self.seed_ctx)

    def run_action(self, menu: QtWidgets.QMenu, action: MenuAction, checked: bool | None) -> None:
        menu.close()
        self.builder.execute_action(action, self.parent, checked, seed_ctx=self.seed_ctx)

    def select(self, menu: QtWidgets.QMenu, key: str) -> None:
        menu.close()
        try:
            self.selection_callback(CommandPayload(key, {}))
        except Exception as e:
            AppLogger.warning(f"Failed to execute selection callback for '{key}'", exc=e)

    def show_options(self, menu: QtWidgets.QMenu, name: str) -> None:
        menu.close()
        self.builder._show_options(name, self.parent, self.selection_callback if self.allow_options_with_selection else None, seed_ctx=self.seed_ctx)


class MenuBuilder:
    def __init__(self, maker: MenuMaker, parent: QtWidgets.QWidget | None = None, *, seed_ctx: CommandContext | None = None):
        self._maker = maker
        self._ctx_parent = parent
        self._seed_ctx = seed_ctx

    def _new_tree(self, items: list[PlanItem], selection_callback: Callable[[Any], None] | None, allow_options_with_selection: bool) -> MenuTree:
        root = new_root_menu(self._ctx_parent)
        return MenuTree(
            items,
            root,
            self._ctx_parent if self._ctx_parent is not None else root,
            seed_ctx=self._seed_ctx,
            selection_callback=selection_callback,
            allow_options_with_selection=allow_options_with_selection,
        )

    @profiler.profile
    def build(self, plan: MenuPlan, selection_callback: Callable[[Any], None] | None = None, allow_options_with_selection: bool = False) -> QtWidgets.QMenu:
        parent = self._ctx_parent
        if plan.has_inline or selection_callback is not None or parent is None:
            return self._new_tree(plan.items, selection_callback, allow_options_with_selection).root
        key = (id(parent), tuple((item.kind, item.token) for item in plan.items), allow_options_with_selection)
        tree = CommandMenuBuilder._menu_cache.get(key)
        if tree is not None:
            tree.seed_ctx = self._seed_ctx
            return tree.root
        tree = CommandMenuBuilder._menu_cache[key] = self._new_tree(plan.items, None, allow_options_with_selection)
        CommandMenuBuilder.watch_parent(parent)
        return tree.root

    def build_all_roots(self, selection_callback: Callable[[Any], None] | None = None, allow_options_with_selection: bool = False) -> QtWidgets.QMenu:
        return self.build(self._maker.all_roots(), selection_callback=selection_callback, allow_options_with_selection=allow_options_with_selection)

    def build_names(self, names: list[str], selection_callback: Callable[[Any], None] | None = None, allow_options_with_selection: bool = False) -> QtWidgets.QMenu:
        return self._new_tree(MenuMaker.items_from_names(list(names or [])), selection_callback, allow_options_with_selection).root

    def _popup(self, anchor: QtWidgets.QWidget, build_fn: Callable[[], QtWidgets.QMenu], context_provider: Callable[[], Any] | None, prepare: Callable[[QtWidgets.QMenu], None] | None) -> None:
        prev_seed = self._seed_ctx
        if callable(context_provider):
            try:
                v = context_provider()
                if isinstance(v, CommandContext):
                    self._seed_ctx = v
                elif isinstance(v, dict):
                    self._seed_ctx = CommandContext.create(None, "*", source="menu.popup", event=None, extras=dict(v))
            except Exception as e:
                AppLogger.warning("context_provider failed", exc=e)
        menu = build_fn()
        if callable(prepare):
            try:
                prepare(menu)
            except Exception as e:
                AppLogger.warning("prepare(menu) failed", exc=e)
        CommandMenuBuilder.exec_and_release(menu, anchor.mapToGlobal(QtCore.QPoint(0, anchor.height())))
        self._seed_ctx = prev_seed

    def popup_names(
        self,
        anchor: QtWidgets.QWidget,
        names: list[str],
        selection_callback: Callable[[Any], None],
        context_provider: Callable[[], Any] | None = None,
        prepare: Callable[[QtWidgets.QMenu], None] | None = None,
        allow_options_with_selection: bool = False,
    ) -> None:
        self._popup(anchor, lambda: self.build_names(names, selection_callback=selection_callback, allow_options_with_selection=allow_options_with_selection), context_provider, prepare)

    def popup_all_roots(
        self,
        anchor: QtWidgets.QWidget,
        selection_callback: Callable[[Any], None],
        context_provider: Callable[[], Any] | None = None,
        prepare: Callable[[QtWidgets.QMenu], None] | None = None,
        allow_options_with_selection: bool = False,
    ) -> None:
        self._popup(anchor, lambda: self.build_all_roots(selection_callback=selection_callback, allow_options_with_selection=allow_options_with_selection), context_provider, prepare)
