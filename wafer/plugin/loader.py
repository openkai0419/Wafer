import importlib
import importlib.util
import inspect
import os
import sys
from collections.abc import Callable

from ..core.common.paths import get_plugin_dir
from ..core.logs import AppLogger
from . import plugin_index
from .installer import _PACKAGES_DIR, has_been_installed, needs_setup
from .plugin_index import ExtensionRecord, PluginEntry
from .registry import RegistryBase, CommandGroupRegistry
from .kinds import (
    PLUGIN_KIND_COLLECTOR,
    PLUGIN_KIND_COMMAND,
    PLUGIN_KIND_FILTER,
    PLUGIN_KIND_GRID,
    PLUGIN_KIND_GRID_OVERLAY,
    PLUGIN_KIND_IMAGE_LOADER,
    PLUGIN_KIND_LAYOUT,
    PLUGIN_KIND_KEY_VALUE_PANEL,
    PLUGIN_KIND_PANEL,
    PLUGIN_KIND_PARSER,
    PLUGIN_KIND_RENAME_SOURCE,
    PLUGIN_KIND_SORT,
    PLUGIN_KIND_VIEWER,
)


def _build_registry_map():
    from ..qt.commands.command.menu import MenuGroup
    from .viewer.base import WidgetViewerPlugin
    from .grid.base import BaseGridPlugin
    from .grid_overlay.base import BaseOverlayPlugin
    from .collector.base import BaseCollector
    from .query.base import BaseFilterPlugin, BaseSortPlugin
    from .parser.base import BaseParser
    from .layout.base import BaseLayoutPlugin
    from .panel.base import BasePanelPlugin
    from .key_value_panel.base import BaseKeyValuePanelPlugin
    from .rename.base import BaseRenameSourcePlugin
    from .imageloader.base import BaseImageLoader

    return {
        WidgetViewerPlugin: PLUGIN_KIND_VIEWER,
        BaseGridPlugin: PLUGIN_KIND_GRID,
        BaseOverlayPlugin: PLUGIN_KIND_GRID_OVERLAY,
        BaseCollector: PLUGIN_KIND_COLLECTOR,
        BaseParser: PLUGIN_KIND_PARSER,
        BaseFilterPlugin: PLUGIN_KIND_FILTER,
        BaseSortPlugin: PLUGIN_KIND_SORT,
        BaseLayoutPlugin: PLUGIN_KIND_LAYOUT,
        BasePanelPlugin: PLUGIN_KIND_PANEL,
        BaseKeyValuePanelPlugin: PLUGIN_KIND_KEY_VALUE_PANEL,
        BaseRenameSourcePlugin: PLUGIN_KIND_RENAME_SOURCE,
        BaseImageLoader: PLUGIN_KIND_IMAGE_LOADER,
        MenuGroup: PLUGIN_KIND_COMMAND,
    }


_REGISTRY_MAP: dict | None = None


def _get_registry_map():
    global _REGISTRY_MAP
    if _REGISTRY_MAP is None:
        _REGISTRY_MAP = _build_registry_map()
    return _REGISTRY_MAP


def _discover_plugins(module) -> list[tuple[str, type]]:
    registry_map = _get_registry_map()
    found = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if not getattr(obj, "NAME", ""):
            continue
        for base_cls, registry_key in registry_map.items():
            if issubclass(obj, base_cls) and obj is not base_cls:
                found.append((registry_key, obj))
    return found


def qualify_plugin_name(registry_key: str, cls: type) -> str:
    return f"{registry_key}:{cls.__name__}"


def plugin_entries(extension: str, found: list[tuple[str, type]]) -> tuple[PluginEntry, ...] | None:
    prefix = f"_plugins_{extension}."
    entries = []
    for kind, cls in found:
        if not cls.__module__.startswith(prefix):
            return None
        entries.append(PluginEntry(kind, cls.__module__.removeprefix(prefix), cls.__name__, cls.NAME))
    return tuple(dict.fromkeys(entries))


def _fingerprint_or_none(name: str, folder: str) -> str | None:
    try:
        return plugin_index.extension_fingerprint(folder)
    except OSError as e:
        AppLogger.warning(f"[PluginLoader] Could not check the files of extension {name}, not using the plugin index for it ({e})", exc=e)
        return None


_added_dll_directories: set[str] = set()


def _add_dll_directory_once(path: str) -> None:
    key = os.path.normcase(path)
    if key in _added_dll_directories:
        return
    os.add_dll_directory(path)
    _added_dll_directories.add(key)


def _setup_dll_directory(folder: str):
    lib_dir = os.path.join(folder, "lib")
    if not os.path.isdir(lib_dir):
        return
    if lib_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = lib_dir + os.pathsep + os.environ.get("PATH", "")
    if sys.platform == "win32":
        _add_dll_directory_once(lib_dir)


def _setup_packages_dll_directories(packages_dir: str):
    if sys.platform != "win32" or not os.path.isdir(packages_dir):
        return
    for entry in os.scandir(packages_dir):
        if entry.is_dir(follow_symlinks=False) and entry.name.endswith(".libs"):
            if entry.path not in os.environ.get("PATH", "").split(os.pathsep):
                os.environ["PATH"] = entry.path + os.pathsep + os.environ.get("PATH", "")
            _add_dll_directory_once(entry.path)


class PluginLoader:
    def __init__(
        self,
        plugin_dir: str,
        registries: dict[str, RegistryBase],
        *,
        enabled: dict[str, bool] | None = None,
        record_index: bool = False,
    ):
        self._plugin_dir = plugin_dir
        self._registries = registries
        self._enabled_overrides = dict(enabled) if enabled else {}
        self._record_index = record_index
        self.records: dict[str, ExtensionRecord] = {}

    def load_all(self, on_progress=None) -> list[str]:
        return self._load_extensions(self._import_and_register, on_progress)

    def load_selected(self, select: Callable[[str, str], bool], index: dict[str, ExtensionRecord]) -> list[str]:
        def load_extension(name: str, folder: str) -> int:
            found = self._import_recorded(name, folder, select, index.get(name))
            if found is None:
                found = [(kind, cls) for kind, cls in _import_extension(name, folder) if select(kind, cls.NAME)]
            return self._register_found(found)

        return self._load_extensions(load_extension)

    def _load_extensions(self, load_extension: Callable[[str, str], int], on_progress=None) -> list[str]:
        if not os.path.isdir(self._plugin_dir):
            return []
        packages_dir = os.path.join(self._plugin_dir, _PACKAGES_DIR)
        if os.path.isdir(packages_dir) and packages_dir not in sys.path:
            sys.path.insert(0, packages_dir)
        _setup_packages_dll_directories(packages_dir)
        loaded = []
        for name in sorted(os.listdir(self._plugin_dir)):
            folder = os.path.join(self._plugin_dir, name)
            if not os.path.isdir(folder) or name.startswith(".") or name == "__pycache__":
                continue
            try:
                count = self._load_one(name, folder, load_extension)
                if count > 0:
                    loaded.append(name)
                    AppLogger.debug(f"[PluginLoader] Loaded plugin: {name} ({count} classes)")
            except Exception as e:
                AppLogger.warning(f"[PluginLoader] Failed to load plugin: {name} ({e})", exc=e)
            if on_progress:
                on_progress()
        self._fire_configure()
        return loaded

    def _fire_configure(self):
        seen = set()
        for registry in self._registries.values():
            for plugin_cls in registry.list_all():
                if id(plugin_cls) not in seen:
                    seen.add(id(plugin_cls))
                    configure = getattr(plugin_cls, "configure", None)
                    if configure is None:
                        continue
                    try:
                        configure()
                    except Exception as e:
                        AppLogger.warning(f"[PluginLoader] configure failed: {plugin_cls.NAME} ({e})", exc=e)

    def _load_one(self, name: str, folder: str, load_extension: Callable[[str, str], int]) -> int:
        if needs_setup(folder):
            if has_been_installed(folder):
                AppLogger.warning(f"[PluginLoader] Extension {name} is not loaded: its dependencies changed since they were installed. Install it again in Plugin Manager.")
            return 0

        _setup_dll_directory(folder)

        return load_extension(name, folder)

    def _import_and_register(self, name: str, folder: str) -> int:
        fingerprint = _fingerprint_or_none(name, folder) if self._record_index else None
        failed: list[str] = []
        all_found = _import_extension(name, folder, failed)
        total = self._register_found(all_found)
        if fingerprint is not None and not failed:
            entries = plugin_entries(name, all_found)
            if entries is not None:
                self.records[name] = ExtensionRecord(fingerprint, entries)
        return total

    def _import_recorded(
        self,
        name: str,
        folder: str,
        select: Callable[[str, str], bool],
        record: ExtensionRecord | None,
    ) -> list[tuple[str, type]] | None:
        if record is None or _fingerprint_or_none(name, folder) != record.fingerprint:
            return None
        found = []
        try:
            for entry in record.plugins:
                if select(entry.kind, entry.name):
                    pkg_name = _ensure_extension_package(name, folder)
                    module = importlib.import_module(f"{pkg_name}.{entry.module}")
                    found.append((entry.kind, getattr(module, entry.class_name)))
        except Exception as e:
            AppLogger.warning(f"[PluginLoader] Plugin index entry of extension {name} could not be loaded, scanning the whole extension ({e})", exc=e)
            return None
        return found

    def _register_found(self, found: list[tuple[str, type]]) -> int:
        total = 0
        for registry_key, cls in found:
            qualified = qualify_plugin_name(registry_key, cls)
            if not self._is_enabled(qualified, cls):
                continue
            registry = self._registries.get(registry_key)
            if registry is not None:
                registry.register(cls)
            total += 1
        return total

    def _is_enabled(self, qualified: str, cls: type) -> bool:
        if qualified in self._enabled_overrides:
            return bool(self._enabled_overrides[qualified])
        return bool(getattr(cls, "DEFAULT_ENABLED", False))

    @staticmethod
    def discover_extension(folder: str, failed: list[str] | None = None) -> list[tuple[str, type]]:
        name = os.path.basename(folder)
        extensions_dir = os.path.dirname(folder)
        packages_dir = os.path.join(extensions_dir, _PACKAGES_DIR)
        added = False
        if os.path.isdir(packages_dir) and packages_dir not in sys.path:
            sys.path.insert(0, packages_dir)
            added = True
        _setup_packages_dll_directories(packages_dir)
        _setup_dll_directory(folder)
        try:
            return _import_extension(name, folder, failed)
        finally:
            if added and packages_dir in sys.path:
                sys.path.remove(packages_dir)


def _ensure_extension_package(name: str, folder: str) -> str:
    pkg_name = f"_plugins_{name}"
    if pkg_name in sys.modules:
        return pkg_name
    init_py = os.path.join(folder, "__init__.py")
    spec = importlib.util.spec_from_file_location(
        pkg_name,
        init_py if os.path.isfile(init_py) else folder,
        submodule_search_locations=[folder],
    )
    if spec is None:
        spec = importlib.machinery.ModuleSpec(pkg_name, None, is_package=True)
        spec.submodule_search_locations = [folder]
    mod = importlib.util.module_from_spec(spec)
    mod.__path__ = [folder]
    sys.modules[pkg_name] = mod
    if spec.loader is not None:
        try:
            spec.loader.exec_module(mod)
        except Exception:
            del sys.modules[pkg_name]
            raise
    return pkg_name


_failed_modules: set[str] = set()


def _import_extension(name: str, folder: str, failed: list[str] | None = None) -> list[tuple[str, type]]:
    pkg_name = _ensure_extension_package(name, folder)

    found: list[tuple[str, type]] = []
    for filename in sorted(os.listdir(folder)):
        if not filename.endswith(".py") or filename.startswith("_"):
            continue
        module_name = f"{pkg_name}.{filename[:-3]}"
        if module_name in sys.modules:
            sub_mod = sys.modules[module_name]
            if failed is not None and module_name in _failed_modules:
                failed.append(module_name)
        else:
            filepath = os.path.join(folder, filename)
            try:
                sub_spec = importlib.util.spec_from_file_location(module_name, filepath)
                sub_mod = importlib.util.module_from_spec(sub_spec)
                sys.modules[module_name] = sub_mod
                sub_spec.loader.exec_module(sub_mod)
            except Exception as e:
                _failed_modules.add(module_name)
                AppLogger.warning(f"[PluginLoader] Failed to import: {module_name} ({e})", exc=e)
                if failed is not None:
                    failed.append(module_name)
                continue
        found.extend(_discover_plugins(sub_mod))
    return found


def _apply_priority_order(registries: dict[str, RegistryBase], settings) -> None:
    for key, registry in registries.items():
        order = settings.priority_order(key)
        if order:
            registry.set_order(order)


def _load_scoped_plugins(select: Callable[[str, str], bool], *, with_builtin_image_loaders: bool = False) -> list[str]:
    from .collector.handler import collector_resolver
    from .parser.handler import parser_resolver
    from .imageloader.handler import image_loader_resolver
    from .settings import PluginSettings

    registries = {
        PLUGIN_KIND_COLLECTOR: collector_resolver.registry,
        PLUGIN_KIND_PARSER: parser_resolver.registry,
        PLUGIN_KIND_IMAGE_LOADER: image_loader_resolver.registry,
    }
    if with_builtin_image_loaders:
        from ..builtins.registration import register_image_loaders

        register_image_loaders(registries)

    ps = PluginSettings()
    loader = PluginLoader(get_plugin_dir(), registries, enabled=ps.enabled_overrides())
    result = loader.load_selected(select, plugin_index.read_index())
    _apply_priority_order(registries, ps)
    return result


def load_indexer_plugins() -> list[str]:
    return _load_scoped_plugins(lambda kind, name: kind in (PLUGIN_KIND_COLLECTOR, PLUGIN_KIND_PARSER))


def load_worker_plugins(kind: str, name: str) -> list[str]:
    def select(entry_kind: str, entry_name: str) -> bool:
        return (entry_kind == kind and entry_name == name) or entry_kind == PLUGIN_KIND_IMAGE_LOADER

    return _load_scoped_plugins(select, with_builtin_image_loaders=True)


def load_plugins(*, on_progress=None, write_index=False) -> list[str]:
    global _command_registry_ref
    from .viewer.handler import viewer_resolver
    from .grid.handler import grid_resolver
    from .grid_overlay.handler import grid_overlay_registry
    from .collector.handler import collector_resolver
    from .parser.handler import parser_resolver
    from .query.handler import filter_registry, sort_registry
    from .layout.handler import layout_registry
    from .panel.handler import panel_registry
    from .key_value_panel.handler import key_value_panel_registry
    from .rename.handler import rename_source_registry
    from .imageloader.handler import image_loader_resolver

    command_registry = CommandGroupRegistry()
    registries = {
        PLUGIN_KIND_VIEWER: viewer_resolver.registry,
        PLUGIN_KIND_GRID: grid_resolver.registry,
        PLUGIN_KIND_GRID_OVERLAY: grid_overlay_registry,
        PLUGIN_KIND_COLLECTOR: collector_resolver.registry,
        PLUGIN_KIND_PARSER: parser_resolver.registry,
        PLUGIN_KIND_FILTER: filter_registry,
        PLUGIN_KIND_SORT: sort_registry,
        PLUGIN_KIND_LAYOUT: layout_registry,
        PLUGIN_KIND_PANEL: panel_registry,
        PLUGIN_KIND_KEY_VALUE_PANEL: key_value_panel_registry,
        PLUGIN_KIND_RENAME_SOURCE: rename_source_registry,
        PLUGIN_KIND_IMAGE_LOADER: image_loader_resolver.registry,
        PLUGIN_KIND_COMMAND: command_registry,
    }
    from ..builtins.registration import register_all

    register_all(registries)

    from .settings import PluginSettings

    ps = PluginSettings()
    loader = PluginLoader(get_plugin_dir(), registries, enabled=ps.enabled_overrides(), record_index=write_index)
    result = loader.load_all(on_progress=on_progress)

    if write_index:
        try:
            plugin_index.write_index(loader.records)
        except OSError as e:
            AppLogger.warning(f"[PluginLoader] Could not save the plugin index, background processes will load slower ({e})", exc=e)

    _apply_priority_order(registries, ps)

    _command_registry_ref = command_registry
    return result


_command_registry_ref: CommandGroupRegistry | None = None


def get_command_registry() -> CommandGroupRegistry:
    if _command_registry_ref is None:
        raise RuntimeError("load_plugins() must be called before get_command_registry()")
    return _command_registry_ref
