from __future__ import annotations
from typing import Any
from collections.abc import Callable, Sequence, Mapping
import inspect
from dataclasses import dataclass, field
from enum import Enum
from ....core.profiling import profiler
from ....core.logs import AppLogger

COMMAND_MENU_MARKER = "__CommandMenuBuilder_Menu__"


class CommandParam:
    __slots__ = ("choices", "choices_fn", "default", "description", "max_value", "min_value", "name", "persist", "required", "type", "widget_type")

    def __init__(
        self,
        *,
        name: str,
        value: Any,
        description: str = "",
        default: Any = inspect._empty,
        required: bool = False,
        persist: bool = True,
        min_value: Any | None = None,
        max_value: Any | None = None,
        widget_type: str = "auto",
    ):
        if not name:
            raise ValueError("name is required")
        if callable(value) and not isinstance(value, type):
            self.choices_fn = value
            self.choices = None
            self.default = default if default is not inspect._empty else ""
            self.type = type(self.default) if self.default is not None else str
        elif isinstance(value, (list, tuple)):
            xs = list(value)
            if not xs:
                raise ValueError("value choices must not be empty")
            self.choices_fn = None
            self.choices = xs
            self.default = xs[0] if default is inspect._empty else default
            self.type = type(self.default) if self.default is not None else type(xs[0])
        else:
            self.choices_fn = None
            self.choices = None
            self.default = value if default is inspect._empty else default
            self.type = type(self.default) if self.default is not None else (type(value) if value is not None else str)
        self.name = name
        self.description = description
        self.required = required
        self.persist = persist
        self.min_value = min_value
        self.max_value = max_value
        self.widget_type = widget_type

    def choice_items(self) -> list[tuple[Any, str]] | None:
        if self.choices_fn is None:
            return None if self.choices is None else [(c, str(c)) for c in self.choices]
        return [c if isinstance(c, tuple) and len(c) == 2 else (c, str(c)) for c in self.choices_fn()]

    def resolve_choices(self) -> list | None:
        items = self.choice_items()
        return None if items is None else [value for value, _ in items]

    def is_value_satisfied(self, value: Any) -> bool:
        if value is None or value == "":
            return False
        if self.choices_fn is not None:
            try:
                return value in self.resolve_choices()
            except Exception as e:
                AppLogger.warning(f"choices_fn failed for param '{self.name}'", exc=e)
                return True
        return True


class CommandVisibility(Enum):
    NORMAL = "normal"
    HIDDEN = "hidden"
    PRIVATE = "private"


@dataclass
class CommandMeta:
    path: str = ""
    id: str = ""
    display: str = ""
    visibility: CommandVisibility = CommandVisibility.NORMAL
    params: list[CommandParam] = field(default_factory=list)
    icon: str = ""
    checked: Callable[[], bool] | None = None
    action_group: str = ""
    category: str = ""
    target_widgets: list[str] = field(default_factory=list)
    func: Callable[..., Any] | None = None
    drag_callbacks: dict[str, Callable[..., Any]] | None = None
    drop_callbacks: dict[str, Callable[..., Any]] | None = None
    drop_acceptor: Callable[..., bool] | None = None
    checkable: bool = field(init=False, default=False)

    def __post_init__(self):
        if self.checked is not None and not callable(self.checked):
            raise ValueError("checked must be a callable returning bool")
        self.checkable = self.checked is not None

    @property
    def has_options(self) -> bool:
        return bool(self.params)


@dataclass
class MenuAction:
    path: str = ""
    display: str = ""
    icon: str = ""
    checked: Callable[[], bool] | None = None
    func: Callable[..., Any] | None = None
    translate: bool = True
    checkable: bool = field(init=False, default=False)

    def __post_init__(self):
        if self.checked is not None and not callable(self.checked):
            raise ValueError("checked must be a callable returning bool")
        self.checkable = self.checked is not None


def matching_call(fn: Callable[..., Any]) -> Callable[[Mapping[str, Any]], Any]:
    params = inspect.signature(fn).parameters.values()
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params):
        return lambda values: fn(**values)
    names = frozenset(p.name for p in params if p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY))
    return lambda values: fn(**{k: v for k, v in values.items() if k in names})


def call_with_matching_args(fn: Callable[..., Any], values: Mapping[str, Any] | None = None) -> Any:
    return matching_call(fn)(values or {})


def phase_call(callbacks: Mapping[str, Callable[..., Any]]) -> Callable[[Mapping[str, Any]], Any]:
    calls = {phase: matching_call(cb) for phase, cb in callbacks.items() if callable(cb)}

    def call(values: Mapping[str, Any]) -> Any:
        phase = values["ctx"].get("phase")
        run = calls.get(str(phase)) if phase else None
        return run(values) if run else None

    return call


def missing_call(command_id: str) -> Callable[[Mapping[str, Any]], Any]:
    def call(values: Mapping[str, Any]) -> Any:
        raise NotImplementedError(f"Command '{command_id}' has no func or callbacks")

    return call


@dataclass(frozen=True, slots=True)
class RegisteredCommand:
    meta: CommandMeta
    call: Callable[[Mapping[str, Any]], Any]

    @classmethod
    def from_meta(cls, meta: CommandMeta) -> RegisteredCommand:
        if callable(meta.func):
            return cls(meta, matching_call(meta.func))
        callbacks = meta.drag_callbacks or meta.drop_callbacks
        if callbacks:
            return cls(meta, phase_call(callbacks))
        return cls(meta, missing_call(meta.id))

    def run(self, ctx, kwargs: Mapping[str, Any]) -> Any:
        values = {p.name: kwargs.get(p.name, p.default) for p in self.meta.params}
        values["ctx"] = ctx
        return self.call(values)


class CommandRegistry:
    _instance: CommandRegistry | None = None

    @classmethod
    def instance(cls) -> CommandRegistry:
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance._commands = {}
        return cls._instance

    def register(self, meta: CommandMeta) -> None:
        if not meta.id:
            raise ValueError("Command id is required")
        if meta.id in self._commands:
            AppLogger.info(f"Command '{meta.id}' overridden")
        self._commands[meta.id] = RegisteredCommand.from_meta(meta)

    @profiler.profile
    def execute(self, command_name: str, ctx=None, **kwargs) -> Any:
        command = self._commands.get(command_name)
        if command is None:
            AppLogger.warning(f"Command not found: {command_name}")
            return None
        if ctx is None:
            raise ValueError("ctx is required")
        category = command.meta.category
        if category in ("drag", "drop") and ctx.event is None:
            raise ValueError(f"Command '{command_name}' (category={category}) requires event")
        return command.run(ctx, kwargs)

    def has_command(self, name: str) -> bool:
        return name in self._commands

    def get_command(self, name: str) -> RegisteredCommand | None:
        return self._commands.get(name)

    def get_all_commands(self) -> dict[str, RegisteredCommand]:
        return self._commands.copy()

    def get_commands_by_category(self, category: str, widget_scope: str | None = None) -> dict[str, RegisteredCommand]:
        result = {}
        for cid, command in self._commands.items():
            meta = command.meta
            if meta.category == category and meta.visibility is not CommandVisibility.PRIVATE:
                if not meta.target_widgets or (widget_scope and widget_scope in meta.target_widgets):
                    result[cid] = command
        return result


class DropAcceptRegistry:
    _instance: DropAcceptRegistry | None = None

    @classmethod
    def instance(cls) -> DropAcceptRegistry:
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance._acceptors = {}
        return cls._instance

    def register(self, widget_scope: str, acceptor: Callable[..., bool]) -> None:
        if not widget_scope:
            raise ValueError("widget_scope is required")
        if not callable(acceptor):
            raise ValueError("acceptor must be callable")
        items = self._acceptors.get(widget_scope)
        if items is None:
            self._acceptors[widget_scope] = [acceptor]
            return
        if any(a is acceptor for a in items):
            return
        items.append(acceptor)

    def resolve(self, widget_scope: str | None) -> Sequence[Callable[..., bool]]:
        out: list[Callable[..., bool]] = []
        for a in (*self._acceptors.get(widget_scope or "*", ()), *self._acceptors.get("*", ())):
            if not any(x is a for x in out):
                out.append(a)
        return tuple(out)


def resolve_drop_accept(widget_scope: str | None) -> Sequence[Callable[..., bool]]:
    return DropAcceptRegistry.instance().resolve(widget_scope)


def validate_command_args(meta: CommandMeta, args: dict[str, Any], *, require_all: bool = False) -> None:
    param_map = {p.name: p for p in (meta.params or [])}
    extra = set(args.keys()) - set(param_map.keys())
    if extra:
        raise ValueError(f"Unknown args for '{meta.id}': {sorted(extra)}")
    if require_all:
        missing = set(param_map.keys()) - set(args.keys())
        if missing:
            raise ValueError(f"Missing args for '{meta.id}': {sorted(missing)}")
    for name, value in args.items():
        p = param_map[name]
        if value is None:
            continue
        expected = p.type
        if expected is not None and not isinstance(value, expected):
            if expected is float and isinstance(value, int):
                continue
            raise TypeError(f"Arg '{name}' for '{meta.id}': expected {expected.__name__}, got {type(value).__name__}")
        if p.choices is not None and value not in p.choices:
            if p.choices_fn is None:
                raise ValueError(f"Arg '{name}' for '{meta.id}': {value!r} not in {p.choices}")
        if p.min_value is not None and value < p.min_value:
            raise ValueError(f"Arg '{name}' for '{meta.id}': {value} < min {p.min_value}")
        if p.max_value is not None and value > p.max_value:
            raise ValueError(f"Arg '{name}' for '{meta.id}': {value} > max {p.max_value}")


def persistent_args(meta: CommandMeta, args: Mapping[str, Any]) -> dict[str, Any]:
    persisted = {p.name for p in (meta.params or []) if p.persist}
    return {k: v for k, v in args.items() if k in persisted}


def register_command_defs(defs: list[CommandMeta]):
    r = CommandRegistry.instance()
    for meta in defs:
        acceptor = getattr(meta, "drop_acceptor", None)
        if callable(acceptor):
            scopes = getattr(meta, "target_widgets", None) or ["*"]
            for scope in scopes:
                DropAcceptRegistry.instance().register(scope, acceptor)

        if meta.category == "drag" and not meta.drag_callbacks:
            raise ValueError(f"Command '{meta.id}' has category='drag' but missing drag_callbacks. Use drag_callbacks instead of func.")
        if meta.category == "drop" and not meta.drop_callbacks:
            raise ValueError(f"Command '{meta.id}' has category='drop' but missing drop_callbacks. Use drop_callbacks instead of func.")
        if meta.category == "drag" and meta.func:
            raise ValueError(f"Command '{meta.id}' has category='drag' but uses func. Use drag_callbacks instead.")
        if meta.category == "drop" and meta.func:
            raise ValueError(f"Command '{meta.id}' has category='drop' but uses func. Use drop_callbacks instead.")

        r.register(meta)
