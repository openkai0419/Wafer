from __future__ import annotations
from typing import Any
from ....core.profiling import profiler
from ..command.context import CommandContext
from ..command.failure import report_command_failure
from ..command.payload import CommandPayload
from ....core.logs import AppLogger
from .mouse.types import MouseActionKey
from .mouse.manager import MouseEventDispatcher
from .key.shortcutmanager import KeyBindingTarget, ShortcutManager
from .manager import BindingManager


class CommandBindingMixin(KeyBindingTarget):
    def init_command_binding(self, name: str, enable_drops: bool = False, use_existing_events: bool = False):
        if not name:
            raise ValueError("name is required")
        self.name = name
        self.mouse_bindings: dict[MouseActionKey, CommandPayload] = {}
        self._mouse_dispatcher = MouseEventDispatcher(self, enable_drops=enable_drops, use_existing_events=use_existing_events)
        BindingManager.instance().register(self)

    def binding_scope(self) -> str:
        return self.name

    def set_mouse_bindings(self, bindings: dict[MouseActionKey, CommandPayload]):
        if not all(isinstance(cmd, CommandPayload) for cmd in bindings.values()):
            raise TypeError("Mouse binding payload must be CommandPayload")
        self.mouse_bindings = dict(bindings)

    def drop_accept(self, event) -> bool:
        from ..command.core import resolve_drop_accept, call_with_matching_args

        acceptors = resolve_drop_accept(self.binding_scope())
        if not acceptors:
            return False
        ctx = CommandContext.create(self, self.binding_scope(), source="drop.accept", event=event)
        values = {"ctx": ctx, "event": event, "widget": self, "scope": self.binding_scope()}
        for acceptor in acceptors:
            if not callable(acceptor):
                continue
            try:
                if bool(call_with_matching_args(acceptor, values)):
                    return True
            except Exception as e:
                AppLogger.warning(f"drop acceptor failed: {getattr(acceptor, '__name__', str(acceptor))}", exc=e)
        return False

    def set_shortcut_bindings(self, bindings: dict[Any, CommandPayload]):
        self.key_bindings = ShortcutManager.instance().normalize_bindings(bindings)

    def set_physical_shortcut_bindings(self, bindings: dict[Any, CommandPayload]):
        self.physical_key_bindings = ShortcutManager.instance().normalize_physical_bindings(bindings)

    def exec_command(self, cmd: Any, event=None, source: str | None = None, extra: dict[str, Any] | None = None):
        self._execute_payload(cmd, event=event, source=source, extra=extra)

    def extend_context(self, ctx: CommandContext, cmd: Any, event=None, key: MouseActionKey | None = None, source: str | None = None) -> dict[str, Any] | None:
        return None

    @profiler.profile
    def _execute_payload(self, cmd: CommandPayload, event=None, key: MouseActionKey | None = None, source: str | None = None, extra: dict[str, Any] | None = None):
        from ..bridge import Command

        if not isinstance(cmd, CommandPayload):
            raise TypeError("Command payload must be CommandPayload")
        ctx = self._build_execution_context(cmd, event, key, source, extra)
        try:
            Command.invoke(str(cmd.id), ctx=ctx, **(cmd.args or {}))
        except Exception as e:
            report_command_failure(str(cmd.id), e, source=self)

    def _build_execution_context(self, cmd: CommandPayload, event=None, key: MouseActionKey | None = None, source: str | None = None, extra: dict[str, Any] | None = None) -> CommandContext:
        ctx = CommandContext.create(self, self.binding_scope(), source=str(source or ""), event=event)
        try:
            more = self.extend_context(ctx, cmd, event=event, key=key, source=source)
            if isinstance(more, dict) and more:
                ctx.merge(more)
        except Exception as e:
            AppLogger.warning(f"extend_context failed: {type(self).__name__}", exc=e)
        if isinstance(extra, dict) and extra:
            ctx.merge(extra)
        return ctx
