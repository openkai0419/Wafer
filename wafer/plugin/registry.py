from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Sequence

from ..core.common.virtual_paths import owner_extension
from ..core.logs import AppLogger
from ..core.profiling import profiler
from .kinds import DISPLAY_ORDER_PLUGIN_KIND_KEYS, PLUGIN_KIND_COMMAND

# Between the menus of a menu path on the screens (Widgets › Video), as the wiki writes menu paths; NAME keeps "/"
MENU_PATH_DISPLAY_SEPARATOR = " › "  # noqa: RUF001


class PluginBase:
    NAME: str = ""
    # The name the screens show (display_name); empty shows NAME
    DISPLAY_NAME: str = ""
    # What tells the plugin's Plugin Manager row from another of its kind in its extension under the same NAME (two menu groups
    # filling one menu, TITLE "Grid" and "Viewer"), shown in brackets after the name (plugin_title); only that row and the
    # wiki's frame of the plugin show it, and the wiki takes it off again to find the menu (wikitools.lists.plugin_menu)
    TITLE: str = ""
    PRIORITY: int = 0
    SCOPE: str = "viewer"
    DEFAULT_ENABLED: bool = False
    DEFAULT_ENABLED_PER_DB: bool | None = None
    POST_INSTALL_VERSION: str = ""

    @classmethod
    def post_install(cls, plugin_dir: str, on_progress=None, is_cancelled=None, on_log=None):
        pass

    @classmethod
    def configure(cls):
        pass

    @classmethod
    def display_name(cls) -> str:
        """The plugin's name on every screen."""
        return cls.DISPLAY_NAME or cls.NAME

    def shutdown(self):
        pass


def plugin_title(cls: type[PluginBase]) -> str:
    """The plugin's Plugin Manager row: its name, with TITLE in brackets to tell it from a row of the same name.

    A menu group (CommandPlugin) reads "Widgets › Video (Grid)": its NAME Widgets/Video with MENU_PATH_DISPLAY_SEPARATOR
    for "/", then " (TITLE)", so the brackets do not read as one more menu."""
    name = cls.display_name()
    return f"{name} ({cls.TITLE})" if cls.TITLE else name


class BasePlugin(PluginBase, ABC):
    EXTENSIONS: tuple[str, ...] = ()

    @classmethod
    def can_handle(cls, path: str) -> bool:
        return True


def order_plugins(classes: Iterable[type], order: Sequence[str], *, display_order: bool, is_builtin: Callable[[type], bool]) -> list[type]:
    positions: dict[str, int] = {}
    for index, name in enumerate(order):
        positions.setdefault(name, index)

    def display_key(cls: type) -> tuple[int, int]:
        if is_builtin(cls):
            return (0, 0)
        name = getattr(cls, "NAME", "")
        if name in positions:
            return (1, positions[name])
        return (2, 0)

    def priority_key(cls: type) -> tuple[int, int]:
        name = getattr(cls, "NAME", "")
        if name in positions:
            return (0, positions[name])
        return (1, -cls.PRIORITY)

    return sorted(classes, key=display_key if display_order else priority_key)


class RegistryBase(ABC):
    def __init__(self, kind: str = ""):
        self.kind = kind
        self._order: list[str] = []
        self._builtins: set[type] = set()

    @abstractmethod
    def register(self, cls: type[PluginBase]): ...

    @abstractmethod
    def list_all(self) -> list[type[PluginBase]]: ...

    def register_builtin(self, cls: type[PluginBase]) -> None:
        self.register(cls)
        self._builtins.add(cls)

    def is_builtin(self, cls: type) -> bool:
        return cls in self._builtins

    def set_order(self, order: list[str]):
        self._order = list(order)

    def sorted_by_order(self, classes) -> list[type[PluginBase]]:
        return order_plugins(classes, self._order, display_order=self.kind in DISPLAY_ORDER_PLUGIN_KIND_KEYS, is_builtin=self.is_builtin)

    def names(self) -> list[str]:
        return [p.NAME for p in self.list_all()]


class PluginRegistry(RegistryBase):
    def __init__(self, kind: str = ""):
        super().__init__(kind)
        self._plugins: dict[str, type[PluginBase]] = {}
        self._instances: dict[str, PluginBase] = {}

    def register(self, plugin_cls: type[PluginBase]):
        existing = self._plugins.get(plugin_cls.NAME)
        if existing is plugin_cls:
            return
        if existing is not None and plugin_cls.PRIORITY < existing.PRIORITY:
            return
        self._plugins.pop(plugin_cls.NAME, None)
        self._plugins[plugin_cls.NAME] = plugin_cls
        self._instances.pop(plugin_cls.NAME, None)

    def get(self, name: str) -> type[PluginBase] | None:
        return self._plugins.get(name)

    def list_all(self) -> list[type[PluginBase]]:
        return self.sorted_by_order(self._plugins.values())

    def instance(self, name: str) -> PluginBase | None:
        inst = self._instances.get(name)
        if inst is None:
            cls = self.get(name)
            if cls is not None:
                inst = cls()
                self._instances[name] = inst
        return inst

    def discard_instance(self, name: str):
        """Drop the cached instance after shutdown() so the next caller gets a usable one."""
        self._instances.pop(name, None)


class FilePluginRegistry(PluginRegistry):
    def __init__(self):
        super().__init__()
        self._chain_cache: dict[str, list[type[BasePlugin]]] = {}

    def register(self, plugin_cls: type[BasePlugin]):
        super().register(plugin_cls)
        self._chain_cache.clear()

    def set_order(self, order: list[str]):
        super().set_order(order)
        self._chain_cache.clear()

    @profiler.profile
    def resolve_chain(self, path: str) -> list[type[BasePlugin]]:
        ext = owner_extension(path)
        chain = self._chain_cache.get(ext)
        if chain is None:
            chain = [p for p in self.list_all() if not p.EXTENSIONS or ext in p.EXTENSIONS]
            self._chain_cache[ext] = chain
        return chain

    def resolve(self, path: str) -> type[BasePlugin] | None:
        return next((p for p in self.resolve_chain(path) if p.can_handle(path)), None)

    def summary(self) -> list[tuple[str, tuple[str, ...]]]:
        return [(p.NAME, p.EXTENSIONS) for p in self.list_all()]


class BatchPluginResolver:
    SINGLETON_BASE: type
    DEFAULT_CLASS: type

    def __init__(self, registry: PluginRegistry):
        self.registry = registry

    def names(self) -> list[str]:
        return self.registry.names()

    def singleton_names(self) -> list[str]:
        return [p.NAME for p in self.registry.list_all() if issubclass(p, self.SINGLETON_BASE)]

    def plugin_class(self, name: str) -> type:
        return self.registry.get(name) or self.DEFAULT_CLASS

    def batch_size(self, name: str) -> int:
        return self.plugin_class(name).BATCH_SIZE

    def max_workers(self, name: str) -> int:
        return max(1, int(self.plugin_class(name).MAX_WORKERS))

    def batch_timeout(self, name: str) -> float:
        return float(self.plugin_class(name).MAX_TIMEOUT)


class CommandGroupRegistry(RegistryBase):
    def __init__(self):
        super().__init__(PLUGIN_KIND_COMMAND)
        self._groups: list[type[PluginBase]] = []
        self._activated: set[type] = set()

    def register(self, cls: type[PluginBase]):
        if cls not in self._groups:
            self._groups.append(cls)

    def set_order(self, order: list[str]):
        super().set_order(order)
        from ..qt.commands.command.menu import MenuHub

        MenuHub.instance().set_block_order(self.sorted_by_order)

    def activate(self, scope: str):
        for cls in self._groups:
            if cls in self._activated or cls.SCOPE not in ("*", scope):
                continue
            try:
                cls.register()
                self._activated.add(cls)
            except Exception as e:
                AppLogger.warning(f"[CommandGroupRegistry] Failed to register: {cls.__name__} ({e})", exc=e)

    def list_all(self) -> list[type[PluginBase]]:
        return self.sorted_by_order(self._groups)

    def names(self) -> list[str]:
        return list(dict.fromkeys(p.NAME for p in self.list_all() if p.NAME))
