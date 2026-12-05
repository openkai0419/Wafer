from abc import ABC, abstractmethod

from ..core.common.virtual_paths import owner_extension
from ..core.logs import AppLogger
from ..core.profiling import profiler


class PluginBase:
    NAME: str = ""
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

    def shutdown(self):
        pass


class BasePlugin(PluginBase, ABC):
    EXTENSIONS: tuple[str, ...] = ()

    @classmethod
    def can_handle(cls, path: str) -> bool:
        return True


class RegistryBase(ABC):
    def __init__(self):
        self._order: dict[str, int] = {}

    @abstractmethod
    def register(self, cls: type[PluginBase]): ...

    @abstractmethod
    def list_all(self) -> list[type[PluginBase]]: ...

    def set_order(self, order: list[str]):
        self._order = {}
        for index, name in enumerate(order):
            self._order.setdefault(name, index)

    def sorted_by_order(self, classes) -> list[type[PluginBase]]:
        return sorted(classes, key=lambda cls: (0, self._order[cls.NAME]) if cls.NAME in self._order else (1, -cls.PRIORITY))

    def names(self) -> list[str]:
        return [p.NAME for p in self.list_all()]


class PluginRegistry(RegistryBase):
    def __init__(self):
        super().__init__()
        self._plugins: dict[str, type[PluginBase]] = {}
        self._instances: dict[str, PluginBase] = {}

    def register(self, plugin_cls: type[PluginBase]):
        existing = self._plugins.get(plugin_cls.NAME)
        if existing is not None and plugin_cls.PRIORITY < existing.PRIORITY:
            return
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
        super().__init__()
        self._groups: list[type[PluginBase]] = []
        self._activated: set[type] = set()

    def register(self, cls: type[PluginBase]):
        if cls not in self._groups:
            self._groups.append(cls)

    def set_order(self, order: list[str]):
        super().set_order(order)
        from ..qt.commands.command.menu import MenuHub

        MenuHub.instance().set_menu_order(order)

    def activate(self, scope: str):
        for cls in sorted(self._groups, key=lambda c: c.PRIORITY):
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
