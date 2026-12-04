from PySide6 import QtCore, QtGui, QtWidgets

from ...command.core import CommandRegistry
from ...command.context import CommandContext
from .....core.logs import AppLogger
from ..manager import BindingManager
from .types import ClickType, MouseButton, ModifierKey, MouseActionKey
from .drag import CommandDragContext, ExternalDropDynamicContext


class MouseStateManager:
    _instance = None

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._suppress_buttons = set()
        self._drag_threshold = QtWidgets.QApplication.startDragDistance()
        self._processed_events = set()
        self._last_cleanup_time = QtCore.QTime.currentTime()

    def _cleanup_old_events(self):
        current = QtCore.QTime.currentTime()
        if self._last_cleanup_time.msecsTo(current) > 10000:
            self._processed_events.clear()
            self._last_cleanup_time = current

    def is_event_processed(self, event):
        self._cleanup_old_events()
        timestamp = getattr(event, "timestamp", None)
        if callable(timestamp):
            ts = timestamp()
        else:
            return False
        event_signature = (event.type(), ts)
        if event_signature in self._processed_events:
            return True
        self._processed_events.add(event_signature)
        return False

    def check_drag_threshold(self, start_pos, current_pos):
        return (current_pos - start_pos).manhattanLength() >= self._drag_threshold

    def should_suppress_single(self, button):
        if button in self._suppress_buttons:
            self._suppress_buttons.discard(button)
            return True
        return False

    def add_suppress_group(self, buttons):
        self._suppress_buttons.update(buttons)


def click_key(event, is_double: bool) -> MouseActionKey:
    button = MouseButton.from_qt(event.button())
    click_type = ClickType.DOUBLE if is_double else ClickType.SINGLE
    return MouseActionKey(button, click_type, MouseButton.held(event.buttons(), exclude=button), ModifierKey.from_qt(event.modifiers()))


def wheel_click_type(event) -> ClickType | None:
    delta = event.angleDelta().y() or event.pixelDelta().y()
    if not delta:
        return None
    return ClickType.WHEEL_UP if delta > 0 else ClickType.WHEEL_DOWN


def binding_widget_at(event):
    return BindingManager.instance().find_binding_widget_at(event.globalPosition().toPoint())


class MouseEventDispatcher(QtCore.QObject):
    def __init__(self, target_widget, enable_drops: bool, use_existing_events: bool):
        super().__init__(target_widget)
        self._target = target_widget
        self._state = MouseStateManager.instance()
        self._consumes_events = not use_existing_events
        self.press_position = None
        self.double_click_button = None
        self.drag = None
        self.external_drag = None
        self._dragging_button = None
        self._press_moved = False
        watched = [target_widget]
        if isinstance(target_widget, QtWidgets.QAbstractScrollArea):
            watched.append(target_widget.viewport())
        for widget in watched:
            if enable_drops:
                widget.setAcceptDrops(True)
            widget.installEventFilter(self)

    def end_drag(self):
        self.drag = None

    def run_click(self, key: MouseActionKey, event):
        if key.click_type == ClickType.SINGLE and not key.held_buttons and self._state.should_suppress_single(key.button):
            return
        bindings = self._target.mouse_bindings
        payload = bindings.get(key)
        run_key, source = key, "mouse"
        if payload is None and key.click_type == ClickType.DOUBLE:
            run_key, source = MouseActionKey(key.button, ClickType.SINGLE, key.held_buttons, key.modifiers), "mouseFallback"
            payload = bindings.get(run_key)
        if payload is None:
            return
        self._target._execute_payload(payload, event=event, key=run_key, source=source)
        if key.held_buttons:
            self._state.add_suppress_group(key.held_buttons)
        event.accept()

    def _event_pos_in_target(self, event):
        return self._target.mapFromGlobal(event.globalPosition().toPoint())

    def _handle_mouse_press(self, event):
        if self._state.is_event_processed(event):
            return
        self.press_position = self._event_pos_in_target(event)
        self._dragging_button = MouseButton.from_qt(event.button())
        self._press_moved = False

    def _handle_mouse_move(self, event):
        if self._state.is_event_processed(event):
            return
        if self.drag is not None:
            if not self.drag.cancelled:
                self.drag.on_move(event)
            return
        if self.press_position is None or self._dragging_button is None:
            return
        if not self._state.check_drag_threshold(self.press_position, self._event_pos_in_target(event)):
            return
        self._press_moved = True
        key = MouseActionKey(self._dragging_button, ClickType.DRAG_START, MouseButton.held(event.buttons(), exclude=self._dragging_button), ModifierKey.from_qt(event.modifiers()))
        ctx = self._start_drag(key, event)
        if ctx is not None:
            self.drag = ctx
            if not ctx.cancelled:
                ctx.on_move(event)
        self.press_position = None

    def _start_drag(self, key, event):
        payload = self._target.mouse_bindings.get(key)
        if payload is None:
            return None
        registry = CommandRegistry.instance()
        cmd_class = registry.get_command(payload.id)
        if cmd_class is None:
            from ....common.notifier import Notifier

            AppLogger.warning(f"Command not found: {payload.id}")
            Notifier.warning(f"Command not found: {payload.id}")
            return None
        args = payload.args or {}
        meta = cmd_class.meta
        if meta and "start" in (meta.drag_callbacks or {}):
            cctx = CommandContext.create(self._target, None, source="drag", event=event)
            cctx.put("phase", "start")
            registry.execute(payload.id, ctx=cctx, **args)
        return CommandDragContext(payload.id, registry, self._target, args)

    def _handle_double_click(self, event):
        if self._state.is_event_processed(event):
            return
        if binding_widget_at(event) == self._target:
            self.double_click_button = event.button()

    def _handle_mouse_release(self, event):
        if self._state.is_event_processed(event):
            return
        if self.drag is not None:
            if not self.drag.cancelled:
                held = MouseButton.held(event.buttons(), exclude=MouseButton.from_qt(event.button()))
                if held:
                    self._state.add_suppress_group(held)
                self.drag.on_end(event)
            self.drag = None
            self.press_position = None
            self._dragging_button = None
            return
        target = binding_widget_at(event)
        if self._press_moved or target is None:
            self._state.should_suppress_single(MouseButton.from_qt(event.button()))
            self.press_position = None
            self.double_click_button = None
            self._dragging_button = None
            self._press_moved = False
            return
        target_dispatcher = target._mouse_dispatcher
        is_double = target_dispatcher.double_click_button == event.button()
        if is_double:
            target_dispatcher.double_click_button = None
        if target is self._target:
            self.run_click(click_key(event, is_double), event)
        else:
            local = QtCore.QPointF(target.mapFromGlobal(event.globalPosition().toPoint()))
            moved = QtGui.QMouseEvent(event.type(), local, event.globalPosition(), event.button(), event.buttons(), event.modifiers())
            target_dispatcher.run_click(click_key(moved, is_double), moved)
        self.press_position = None
        self._dragging_button = None

    def _handle_wheel(self, event):
        if self._state.is_event_processed(event):
            return
        click_type = wheel_click_type(event)
        if click_type is None:
            return
        self.run_click(MouseActionKey(MouseButton.NONE, click_type, MouseButton.held(event.buttons()), ModifierKey.from_qt(event.modifiers())), event)

    def _handle_drop(self, event):
        if self._state.is_event_processed(event):
            return
        if not self._target.drop_accept(event):
            event.ignore()
            return
        ctx = self.external_drag
        if ctx:
            executed = bool(ctx.on_drop(event))
            self.external_drag = None
            if executed:
                event.setDropAction(QtCore.Qt.DropAction.IgnoreAction)
                event.accept()
            else:
                event.ignore()
            return
        payload, key = self._resolve_drop_payload(event)
        if payload:
            registry = CommandRegistry.instance()
            cmd_class = registry.get_command(payload.id)
            if cmd_class is None:
                from ....common.notifier import Notifier

                AppLogger.warning(f"Command not found: {payload.id}")
                Notifier.warning(f"Command not found: {payload.id}")
                event.ignore()
                return
            meta = cmd_class.meta
            if meta and "drop" in (meta.drop_callbacks or {}):
                ctx = CommandContext.create(self._target, None, source="drop", event=event)
                ctx.put("phase", "drop")
                registry.execute(payload.id, ctx=ctx, **(payload.args or {}))
                event.accept()
                return
            self._target._execute_payload(payload, event=event, key=key, source="mouse")
        event.ignore()

    def _resolve_drop_payload(self, event):
        key = MouseActionKey(MouseButton.NONE, ClickType.DROP, (), ModifierKey.from_qt(event.modifiers()))
        return self._target.mouse_bindings.get(key), key

    def _handle_drag_enter(self, event):
        if self._state.is_event_processed(event):
            return
        if not self._target.drop_accept(event):
            event.ignore()
            return
        payload, _ = self._resolve_drop_payload(event)
        if payload is None:
            event.ignore()
            return
        cmd_class = CommandRegistry.instance().get_command(payload.id) if payload.id else None
        meta = cmd_class.meta if cmd_class else None
        callbacks = (meta.drop_callbacks or {}) if meta else {}
        if "drop" not in callbacks:
            event.ignore()
            return
        try:
            ctx = ExternalDropDynamicContext(self._target, CommandRegistry.instance(), self._resolve_drop_payload)
            executed = bool(ctx.on_enter(event))
        except Exception as e:
            AppLogger.warning("ExternalDropDynamicContext.on_enter failed", exc=e)
            event.ignore()
            return
        self.external_drag = ctx
        event.accept() if executed else event.ignore()

    def _handle_drag_move(self, event):
        if self._state.is_event_processed(event):
            return
        ctx = self.external_drag
        if not self._target.drop_accept(event):
            if ctx:
                try:
                    ctx.on_leave(event)
                except Exception as e:
                    AppLogger.warning("ctx.on_leave failed during drag_move", exc=e)
                self.external_drag = None
            event.ignore()
            return
        if ctx:
            executed = bool(ctx.on_move(event))
            event.accept() if executed else event.ignore()
        else:
            event.ignore()

    def _handle_drag_leave(self, event):
        if self._state.is_event_processed(event):
            return
        ctx = self.external_drag
        if ctx:
            ctx.on_leave(event)
            self.external_drag = None

    def eventFilter(self, watched, event):
        handler = EVENT_HANDLERS.get(event.type())
        if handler is None:
            return False
        handler(self, event)
        return self._consumes_events


EVENT_HANDLERS = {
    QtCore.QEvent.Type.MouseButtonPress: MouseEventDispatcher._handle_mouse_press,
    QtCore.QEvent.Type.MouseMove: MouseEventDispatcher._handle_mouse_move,
    QtCore.QEvent.Type.MouseButtonDblClick: MouseEventDispatcher._handle_double_click,
    QtCore.QEvent.Type.MouseButtonRelease: MouseEventDispatcher._handle_mouse_release,
    QtCore.QEvent.Type.Wheel: MouseEventDispatcher._handle_wheel,
    QtCore.QEvent.Type.DragEnter: MouseEventDispatcher._handle_drag_enter,
    QtCore.QEvent.Type.DragMove: MouseEventDispatcher._handle_drag_move,
    QtCore.QEvent.Type.DragLeave: MouseEventDispatcher._handle_drag_leave,
    QtCore.QEvent.Type.Drop: MouseEventDispatcher._handle_drop,
}
