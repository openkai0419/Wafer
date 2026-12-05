from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .binding.manager import BindingManager
from .command.core import CommandRegistry
from .command.menu_session import MenuSession
from .command.state import CommandOptionStore
from ...core.logs import AppLogger


class ActionKit:
    from .binding.mixins import CommandBindingMixin as UIMixin
    from .command.core import COMMAND_MENU_MARKER as MENU_MARKER, CommandMeta as Command, CommandParam as Param
    from .command.core import MenuAction as Action
    from .command.menu import MenuGroup as MenuBase
    from .command.menu import DragMenuGroup as DragMenuBase
    from .command.menu import MenuPath
    from .command.menu_builder import CommandMenuBuilder


class Settings:
    @classmethod
    def configure(cls, *, mouse_bindings: str | Path, key_bindings: str | Path, command_options: str | Path) -> None:
        BindingManager.configure(mouse_bindings, key_bindings)
        CommandOptionStore.configure(command_options)

    @classmethod
    def activate(cls) -> BindingManager:
        return BindingManager.activate()

    @classmethod
    def commit(cls) -> None:
        BindingManager.instance().save()
        CommandOptionStore.instance().commit()


class UI:
    @staticmethod
    def open_mouse_binding_editor(parent: QtWidgets.QWidget | None = None) -> None:
        scopes = BindingManager.instance().scopes()
        if not scopes:
            return
        from .binding.mouse.editors import MouseBindingEditor

        MouseBindingEditor(scopes, parent=parent).exec()

    @staticmethod
    def open_shortcut_binding_editor(parent: QtWidgets.QWidget | None = None) -> None:
        scopes = BindingManager.instance().scopes()
        if not scopes:
            return
        from .binding.key.editors import KeyBindingEditor

        KeyBindingEditor(scopes, parent=parent).exec()

    @staticmethod
    def set_block_parent(widget):
        from .binding.key.shortcutmanager import ShortcutManager

        widget.setProperty(ShortcutManager.BLOCK_PARENT_SHORTCUTS_PROP, True)
        return widget

    @staticmethod
    def register_instance(name: str, instance) -> object:
        if not name:
            raise ValueError("name is required")
        if instance is None:
            raise ValueError("instance is required")
        from .binding.instance_registry import InstanceRegistry

        InstanceRegistry.instance().register(str(name), instance)
        return instance


class Command:
    @staticmethod
    def _registry():
        return CommandRegistry.instance()

    @staticmethod
    def get_checked(command_id: str) -> bool:
        command = Command._registry().get_command(str(command_id))
        if command is None:
            return False
        return ActionKit.CommandMenuBuilder.instance()._get_checked(command.meta)

    @staticmethod
    def register_commands(defs) -> None:
        from .command.core import register_command_defs

        register_command_defs(defs)

    @staticmethod
    def run(command_id: str, args: dict | None = None, extras: dict | None = None):
        from .command.core import validate_command_args
        from ..common.notifier import Notifier

        reg = Command._registry()
        command = reg.get_command(str(command_id))
        if command is None:
            AppLogger.warning(f"Command not found: {command_id}")
            Notifier.warning(f"Command not found: {command_id}")
            return None
        validated = dict(args or {})
        validate_command_args(command.meta, validated, require_all=True)
        ctx = Context.create_context(None, "*", source="run", extras=extras)
        return reg.execute(str(command_id), ctx=ctx, **validated)

    @staticmethod
    def invoke(command_id: str, extras: dict | None = None, *, ctx=None, parent=None, **kwargs):
        from ..common.notifier import Notifier

        reg = Command._registry()
        command = reg.get_command(str(command_id))
        if command is None:
            AppLogger.warning(f"Command not found: {command_id}")
            Notifier.warning(f"Command not found: {command_id}")
            return None
        store = CommandOptionStore.instance()
        stored = store.get(str(command_id))
        saved = stored.args if isinstance(stored.args, dict) else {}
        args = {p.name: saved.get(p.name, p.default) for p in (command.meta.params or [])}
        args.update(kwargs)
        missing_required = [p for p in (command.meta.params or []) if p.required and not p.is_value_satisfied(args.get(p.name))]
        if missing_required:
            Command._show_options_for_required(str(command_id), command, extras, ctx=ctx, parent=parent)
            return None
        if ctx is None:
            ctx = Context.create_context(None, "*", source="invoke", extras=extras)
        return reg.execute(str(command_id), ctx=ctx, **args)

    @staticmethod
    def _show_options_for_required(command_id: str, command, extras: dict | None, *, ctx=None, parent=None):
        from PySide6 import QtWidgets
        from .command.option_dialog import CommandOptionsDialog

        if parent is None:
            parent = QtWidgets.QApplication.activeWindow()
        reg = Command._registry()
        store = CommandOptionStore.instance()
        saved = (store.get(str(command_id)).args or {}) if command.meta.params else {}
        stale = [p.name for p in (command.meta.params or []) if p.required and p.name in saved and not p.is_value_satisfied(saved.get(p.name))]
        if stale:
            AppLogger.debug(f"[{command_id}] stale stored values cleared: {stale}")
            store.set(str(command_id), {k: v for k, v in saved.items() if k not in stale})
            store.commit()

        def _exec(opts):
            Command.set_args(command_id, opts)
            exec_ctx = ctx if ctx is not None else Context.create_context(None, "*", source="invoke", extras=extras)
            reg.execute(command_id, ctx=exec_ctx, **opts)

        dialog = CommandOptionsDialog(command, parent, execute_callback=_exec, auto_required=True)
        dialog.exec()

    @staticmethod
    def get_args(command_id: str) -> dict:
        reg = Command._registry()
        command = reg.get_command(str(command_id))
        if command is None:
            raise ValueError(f"Command not found: {command_id}")
        stored = CommandOptionStore.instance().get(str(command_id))
        saved = stored.args if isinstance(stored.args, dict) else {}
        return {p.name: saved.get(p.name, p.default) for p in (command.meta.params or [])}

    @staticmethod
    def set_args(command_id: str, args: dict, *, commit: bool = True) -> None:
        from .command.core import persistent_args, validate_command_args

        reg = Command._registry()
        command = reg.get_command(str(command_id))
        if command is None:
            raise ValueError(f"Command not found: {command_id}")
        validate_command_args(command.meta, args)
        store = CommandOptionStore.instance()
        current = store.get(str(command_id))
        merged = persistent_args(command.meta, {**(current.args or {}), **args})
        store.set(str(command_id), merged)
        if commit:
            store.commit()


class Menu:
    @staticmethod
    def _normalize_menu_items(items) -> list[str]:
        from .command.maker import MenuMaker

        return MenuMaker._normalize_menu_items(items)

    @staticmethod
    def session(
        parent: QtWidgets.QWidget | None = None,
        *,
        seed_ctx=None,
        pos=None,
    ) -> MenuSession:
        return MenuSession(parent, seed_ctx=seed_ctx, pos=pos)

    @staticmethod
    def from_context(ctx=None) -> MenuSession | None:
        target, pos = Context.prepare_context_menu(ctx)
        if not target:
            return None
        seed = ctx if ctx is not None and hasattr(ctx, "get") else None
        return Menu.session(target, seed_ctx=seed, pos=pos)

    @staticmethod
    def exec_built(menu: QtWidgets.QMenu, pos: QtCore.QPoint) -> QtGui.QAction | None:
        from .command.menu_builder import CommandMenuBuilder

        return CommandMenuBuilder.exec_and_release(menu, pos)

    @staticmethod
    def exec_menu(folder: str | list[str], ctx) -> None:
        s = Menu.from_context(ctx)
        if s is None:
            return
        spec = s.from_folder(folder)
        if spec is None:
            return
        spec.exec()

    @staticmethod
    def exec_all_roots(ctx) -> None:
        s = Menu.from_context(ctx)
        if s is None:
            return
        spec = s.all_roots()
        if spec is None:
            return
        spec.exec()


class Context:
    @staticmethod
    def prepare_context_menu(ctx=None):
        active_popup = QtWidgets.QApplication.activePopupWidget()
        if active_popup and active_popup.property(ActionKit.MENU_MARKER):
            active_popup.close()

        seed = ctx if ctx is not None and hasattr(ctx, "get") else None
        pos = seed.get("global_pos") if seed is not None else None
        if pos is None:
            pos = QtGui.QCursor.pos()

        target = (seed._widget if hasattr(seed, "_widget") else None) if seed is not None else None
        if target is None:
            target = QtWidgets.QApplication.widgetAt(pos)
        if target is None:
            return None, None

        while target and not hasattr(target, "binding_scope"):
            target = target.parentWidget()
        if not target:
            if seed is not None:
                w = seed._widget if hasattr(seed, "_widget") else None
                if w is not None:
                    AppLogger.warning(f"context menu target has no binding_scope: {type(w).__name__}")
            return None, None
        return target, pos

    @staticmethod
    def create_context(
        widget=None,
        scope: str | None = None,
        *,
        source: str = "",
        event=None,
        start_pos=None,
        start_global_pos=None,
        extras: dict | None = None,
        seed=None,
    ):
        from .command.context import CommandContext

        return CommandContext.create(
            widget,
            scope,
            source=source,
            event=event,
            start_pos=start_pos,
            start_global_pos=start_global_pos,
            extras=extras,
            seed=seed,
        )

    @staticmethod
    def create_menu_context(widget=None, scope: str | None = None, *, pos=None, global_pos=None, extras: dict | None = None, seed=None):
        ctx = Context.create_context(widget, scope, source="menu", extras=extras, seed=seed)
        if pos is not None:
            ctx.pos = pos
        if global_pos is not None:
            ctx.global_pos = global_pos
        if widget is not None:
            ctx._widget = widget
        return ctx
