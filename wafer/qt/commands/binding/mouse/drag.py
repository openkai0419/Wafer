from ...command.context import CommandContext
from ...command.failure import execute_or_report


class DragContext:
    def __init__(self):
        self.cancelled = False

    def on_move(self, event):
        pass

    def on_end(self, event):
        pass

    def on_enter(self, event):
        pass

    def on_leave(self, event):
        pass

    def on_drop(self, event):
        pass


class ExternalDropDynamicContext(DragContext):
    def __init__(self, widget, registry, resolver):
        super().__init__()
        self.widget = widget
        self.registry = registry
        self.resolver = resolver
        self._active_payload = None
        self._active_key = None
        self._moves_stopped = False

    def _exec(self, payload, suffix: str, event):
        if not payload or not payload.id:
            return False
        command = self.registry.get_command(payload.id)
        if not command:
            return False
        meta = command.meta
        callbacks = meta.drop_callbacks or {} if meta else {}
        if "drop" not in callbacks:
            return False
        ctx = CommandContext.create(self.widget, None, source="drop", event=event, extras={"context": self, "phase": str(suffix)})
        ok = execute_or_report(payload.id, ctx, payload.args, source=self.widget)
        self._moves_stopped = self._moves_stopped or not ok
        return ok

    def _switch_if_needed(self, payload, key, event, allow_enter: bool):
        if self._active_payload is payload and self._active_key == key:
            return
        if self._active_payload is not None and self._active_key is not None:
            self._exec(self._active_payload, "leave", event)
        self._active_payload = payload
        self._active_key = key
        self._moves_stopped = False
        if allow_enter and self._active_payload is not None and self._active_key is not None:
            self._exec(self._active_payload, "enter", event)

    def on_enter(self, event):
        payload, key = self.resolver(event)
        self._active_payload = payload
        self._active_key = key
        return self._exec(payload, "enter", event)

    def on_move(self, event):
        payload, key = self.resolver(event)
        self._switch_if_needed(payload, key, event, allow_enter=True)
        return not self._moves_stopped and self._exec(self._active_payload, "move", event)

    def on_leave(self, event):
        if self._active_payload is None or self._active_key is None:
            return False
        ok = self._exec(self._active_payload, "leave", event)
        self._active_payload = None
        self._active_key = None
        return ok

    def on_drop(self, event):
        payload, key = self.resolver(event)
        if payload is not self._active_payload or key != self._active_key:
            if self._active_payload is not None and self._active_key is not None:
                self._exec(self._active_payload, "leave", event)
            self._active_payload = payload
            self._active_key = key
        ok = self._exec(self._active_payload, "drop", event)
        self._active_payload = None
        self._active_key = None
        return ok


class CommandDragContext(DragContext):
    def __init__(self, base_id, registry, widget, args=None):
        super().__init__()
        self.base_id = base_id
        self.registry = registry
        self.widget = widget
        self.args = args or {}
        self._moves_stopped = False

    def _dispatch(self, phase: str, source: str, callback_attr: str, event):
        command = self.registry.get_command(self.base_id)
        meta = command.meta if command else None
        if meta and phase in (getattr(meta, callback_attr, None) or {}):
            ctx = CommandContext.create(self.widget, None, source=source, event=event, extras={"context": self, "phase": phase})
            if not execute_or_report(self.base_id, ctx, self.args, source=self.widget):
                self._moves_stopped = True

    def on_move(self, event):
        if not self._moves_stopped:
            self._dispatch("move", "drag", "drag_callbacks", event)

    def on_end(self, event):
        self._dispatch("end", "drag", "drag_callbacks", event)

    def on_enter(self, event):
        self._dispatch("enter", "drop", "drop_callbacks", event)

    def on_leave(self, event):
        self._dispatch("leave", "drop", "drop_callbacks", event)

    def on_drop(self, event):
        self._dispatch("drop", "drop", "drop_callbacks", event)
