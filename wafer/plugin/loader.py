import contextlib
import importlib
import importlib.machinery
import importlib.util
import inspect
import os
import sys
from collections.abc import Callable, Iterator
from functools import cache

from ..core.common.paths import get_plugin_dir
from ..core.logs import AppLogger
from . import installer_queue, plugin_index
from .installer import PACKAGES_DIR, has_been_installed, needs_install, needs_setup, python_changed_since_install
from .plugin_index import ExtensionRecord, PluginEntry
from .registry import RegistryBase, CommandGroupRegistry
from .settings import PluginSettings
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


@cache
def plugin_base_kinds() -> dict[type, str]:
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


def discover_plugins(module, base_kinds: dict[type, str] | None = None) -> list[tuple[str, type]]:
    base_kinds = base_kinds or plugin_base_kinds()
    found = [
        (kind, obj)
        for obj in vars(module).values()
        if inspect.isclass(obj) and obj.__module__ == module.__name__ and getattr(obj, "NAME", "")
        for base, kind in base_kinds.items()
        if issubclass(obj, base) and obj is not base
    ]
    for cls in dict.fromkeys(cls for _, cls in found if inspect.isabstract(cls)):
        missing = ", ".join(sorted(cls.__abstractmethods__))
        AppLogger.warning(f"[PluginLoader] Skipped {cls.__module__}.{cls.__name__}: it does not implement {missing}. Update the plugin for this version of Wafer.")
    return [(kind, cls) for kind, cls in found if not inspect.isabstract(cls)]


def qualify_plugin_name(registry_key: str, cls: type) -> str:
    return f"{registry_key}:{cls.__name__}"


def plugin_entries(extension: str, found: list[tuple[str, type]]) -> tuple[PluginEntry, ...]:
    prefix = f"_plugins_{extension}."
    return tuple(PluginEntry(kind, cls.__module__.removeprefix(prefix), cls.__name__, cls.NAME) for kind, cls in found)


def _fingerprint_or_none(name: str, folder: str) -> str | None:
    try:
        return plugin_index.extension_fingerprint(folder)
    except OSError as e:
        AppLogger.warning(f"[PluginLoader] Could not check the files of extension {name}, not using the plugin index for it ({e})", exc=e)
        return None


def _outdated_setup_cause(folder: str) -> str:
    if python_changed_since_install(folder):
        return "Python was updated"
    if needs_install(folder):
        return "its dependencies changed"
    return "its setup is not complete"


_added_dll_directories: set[str] = set()


def _add_library_directory(path: str) -> None:
    if path not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
    if sys.platform != "win32":
        return
    key = os.path.normcase(path)
    if key not in _added_dll_directories:
        os.add_dll_directory(path)
        _added_dll_directories.add(key)


def _setup_dll_directory(folder: str):
    lib_dir = os.path.join(folder, "lib")
    if os.path.isdir(lib_dir):
        _add_library_directory(lib_dir)


def _setup_packages_dll_directories(packages_dir: str):
    if sys.platform != "win32" or not os.path.isdir(packages_dir):
        return
    for entry in os.scandir(packages_dir):
        if entry.is_dir(follow_symlinks=False) and entry.name.endswith(".libs"):
            _add_library_directory(entry.path)


def _add_packages_to_sys_path(packages_dir: str) -> bool:
    if os.path.isdir(packages_dir) and packages_dir not in sys.path:
        sys.path.insert(0, packages_dir)
        return True
    return False


@contextlib.contextmanager
def shared_packages(extensions_dir: str) -> Iterator[None]:
    packages_dir = os.path.join(extensions_dir, PACKAGES_DIR)
    added = _add_packages_to_sys_path(packages_dir)
    _setup_packages_dll_directories(packages_dir)
    try:
        yield
    finally:
        if added and packages_dir in sys.path:
            sys.path.remove(packages_dir)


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
        return self._load_extensions(self._load_whole_extension, on_progress)

    def load_selected(self, select: Callable[[str, str], bool], index: dict[str, ExtensionRecord]) -> list[str]:
        def load_extension(name: str, folder: str) -> int:
            record = index.get(name)
            if record is None or _fingerprint_or_none(name, folder) != record.fingerprint:
                if not self._prepare(name, folder):
                    return 0
                return self._register_found([(kind, cls) for kind, cls in import_extension(name, folder) if select(kind, cls.NAME)])
            entries = [entry for entry in record.plugins if select(entry.kind, entry.name)]
            if not entries or not self._prepare(name, folder):
                return 0
            found = _import_recorded(name, folder, entries)
            if found is None:
                found = [(kind, cls) for kind, cls in import_extension(name, folder) if select(kind, cls.NAME)]
            return self._register_found(found)

        return self._load_extensions(load_extension)

    def _load_extensions(self, load_extension: Callable[[str, str], int], on_progress=None) -> list[str]:
        if not os.path.isdir(self._plugin_dir):
            return []
        packages_dir = os.path.join(self._plugin_dir, PACKAGES_DIR)
        _add_packages_to_sys_path(packages_dir)
        _setup_packages_dll_directories(packages_dir)
        loaded = []
        for name in sorted(os.listdir(self._plugin_dir)):
            folder = os.path.join(self._plugin_dir, name)
            if not os.path.isdir(folder) or name.startswith(".") or name == "__pycache__":
                continue
            try:
                count = load_extension(name, folder)
                if count > 0:
                    loaded.append(name)
                    AppLogger.debug(f"[PluginLoader] Loaded plugin: {name} ({count} classes)")
            except Exception as e:
                AppLogger.warning(f"[PluginLoader] Failed to load plugin: {name} ({e})", exc=e)
            if on_progress:
                on_progress()
        if loaded:
            AppLogger.info(f"[PluginLoader] Loaded extensions: {', '.join(loaded)}")
        self._fire_configure()
        return loaded

    def _fire_configure(self):
        classes = dict.fromkeys(cls for registry in self._registries.values() for cls in registry.list_all())
        for plugin_cls in classes:
            try:
                plugin_cls.configure()
            except Exception as e:
                AppLogger.warning(f"[PluginLoader] configure failed: {plugin_cls.NAME} ({e})", exc=e)

    def _prepare(self, name: str, folder: str) -> bool:
        if needs_setup(folder):
            if has_been_installed(folder):
                self._report_outdated_setup(name, folder)
            return False
        _setup_dll_directory(folder)
        return True

    def _report_outdated_setup(self, name: str, folder: str) -> None:
        if not self._record_index:
            AppLogger.debug(f"[PluginLoader] Skipped {name}: it needs to be installed again")
        elif name in installer_queue.queued_names(self._plugin_dir):
            AppLogger.debug(f"[PluginLoader] Skipped {name}: it is waiting to be installed on the next start")
        else:
            AppLogger.warning(f"[PluginLoader] Extension {name} is not loaded: {_outdated_setup_cause(folder)}. Install it again in Plugin Manager.")

    def _load_whole_extension(self, name: str, folder: str) -> int:
        if not self._prepare(name, folder):
            return 0
        fingerprint = _fingerprint_or_none(name, folder) if self._record_index else None
        failed: list[str] = []
        found = import_extension(name, folder, failed)
        if fingerprint is not None and not failed:
            self.records[name] = ExtensionRecord(fingerprint, plugin_entries(name, found))
        return self._register_found(found)

    def _register_found(self, found: list[tuple[str, type]]) -> int:
        total = 0
        for registry_key, cls in found:
            if not PluginSettings.resolve_enabled(qualify_plugin_name(registry_key, cls), cls, self._enabled_overrides):
                continue
            registry = self._registries.get(registry_key)
            if registry is not None:
                registry.register(cls)
            total += 1
        return total

    @staticmethod
    def discover_extension(folder: str, failed: list[str] | None = None) -> list[tuple[str, type]]:
        with shared_packages(os.path.dirname(folder)):
            _setup_dll_directory(folder)
            return import_extension(os.path.basename(folder), folder, failed)


def _import_recorded(name: str, folder: str, entries: list[PluginEntry]) -> list[tuple[str, type]] | None:
    try:
        package = _ensure_extension_package(name, folder)
        return [(entry.kind, getattr(importlib.import_module(f"{package}.{entry.module}"), entry.class_name)) for entry in entries]
    except Exception as e:
        AppLogger.warning(f"[PluginLoader] Plugin index entry of extension {name} could not be loaded, scanning the whole extension ({e})", exc=e)
        return None


def _ensure_extension_package(name: str, folder: str) -> str:
    package = f"_plugins_{name}"
    if package in sys.modules:
        return package
    init_py = os.path.join(folder, "__init__.py")
    if os.path.isfile(init_py):
        spec = importlib.util.spec_from_file_location(package, init_py, submodule_search_locations=[folder])
    else:
        spec = importlib.machinery.ModuleSpec(package, None, is_package=True)
        spec.submodule_search_locations = [folder]
    module = importlib.util.module_from_spec(spec)
    sys.modules[package] = module
    if spec.loader is not None:
        try:
            spec.loader.exec_module(module)
        except Exception:
            del sys.modules[package]
            raise
    return package


def import_extension(name: str, folder: str, failed: list[str] | None = None) -> list[tuple[str, type]]:
    package = _ensure_extension_package(name, folder)
    found: list[tuple[str, type]] = []
    for filename in sorted(os.listdir(folder)):
        if not filename.endswith(".py") or filename.startswith("_"):
            continue
        module_name = f"{package}.{filename[:-3]}"
        try:
            module = importlib.import_module(module_name)
        except Exception as e:
            AppLogger.warning(f"[PluginLoader] Failed to import: {module_name} ({e})", exc=e)
            if failed is not None:
                failed.append(module_name)
            continue
        found.extend(discover_plugins(module))
    return found


def _apply_priority_order(registries: dict[str, RegistryBase], settings: PluginSettings) -> None:
    for key, registry in registries.items():
        order = settings.priority_order(key)
        if order:
            registry.set_order(order)


def _load_scoped_plugins(select: Callable[[str, str], bool], *, with_builtin_image_loaders: bool = False) -> list[str]:
    from .collector.handler import collector_resolver
    from .parser.handler import parser_resolver
    from .imageloader.handler import image_loader_resolver

    registries = {
        PLUGIN_KIND_COLLECTOR: collector_resolver.registry,
        PLUGIN_KIND_PARSER: parser_resolver.registry,
        PLUGIN_KIND_IMAGE_LOADER: image_loader_resolver.registry,
    }
    if with_builtin_image_loaders:
        from ..builtins.registration import register_image_loaders

        register_image_loaders(registries)

    settings = PluginSettings.snapshot()
    loader = PluginLoader(get_plugin_dir(), registries, enabled=settings.enabled_overrides())
    result = loader.load_selected(select, plugin_index.read_index())
    _apply_priority_order(registries, settings)
    return result


def load_indexer_plugins() -> list[str]:
    return _load_scoped_plugins(lambda kind, name: kind in (PLUGIN_KIND_COLLECTOR, PLUGIN_KIND_PARSER))


def load_worker_plugins(kind: str, name: str) -> list[str]:
    def select(entry_kind: str, entry_name: str) -> bool:
        return (entry_kind == kind and entry_name == name) or entry_kind == PLUGIN_KIND_IMAGE_LOADER

    return _load_scoped_plugins(select, with_builtin_image_loaders=True)


def plugin_registries() -> dict[str, RegistryBase]:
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

    return {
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
        PLUGIN_KIND_COMMAND: CommandGroupRegistry(),
    }


def load_plugins(*, on_progress=None, write_index=False) -> list[str]:
    global _command_registry_ref
    from ..builtins.registration import register_all

    registries = plugin_registries()
    register_all(registries)

    settings = PluginSettings.snapshot()
    loader = PluginLoader(get_plugin_dir(), registries, enabled=settings.enabled_overrides(), record_index=write_index)
    result = loader.load_all(on_progress=on_progress)

    if write_index:
        try:
            plugin_index.write_index(loader.records)
        except OSError as e:
            AppLogger.warning(f"[PluginLoader] Could not save the plugin index, background processes will load slower ({e})", exc=e)

    _apply_priority_order(registries, settings)

    _command_registry_ref = registries[PLUGIN_KIND_COMMAND]
    return result


_command_registry_ref: CommandGroupRegistry | None = None


def get_command_registry() -> CommandGroupRegistry:
    if _command_registry_ref is None:
        raise RuntimeError("load_plugins() must be called before get_command_registry()")
    return _command_registry_ref
