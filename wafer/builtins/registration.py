from importlib import import_module

BUILTIN_MODULES = (
    "image_viewer.viewer",
    "log_panel",
    "filters",
    "imageloader",
    "layouts",
    "rename_sources",
    "sorts",
    "key_filter.panel",
    "mark.panel",
    "mark.overlay",
    "mark.filter",
    "batch_renamer.widget",
    "commands.setting",
    "commands.cache_limits",
    "updater.commands",
    "commands.tools",
    "commands.debug",
    "commands.file",
    "commands.recollect",
    "mark.commands",
    "commands.query",
    "commands.panel",
    "commands.workspace",
    "commands.database",
    "commands.tray",
    "commands.window",
    "commands.menu",
    "commands.foldertree",
    "commands.grid",
    "commands.content_viewer",
    "image_viewer.commands",
    "commands.backend",
    "commands.tray_system",
    "folder_manager.commands",
    "database_manager.widget",
    "folder_manager.widget",
    "plugin_manager.widget",
    "updater.widget",
)


def import_builtin_modules():
    return [import_module(f".{name}", __package__) for name in BUILTIN_MODULES]


def register_all(registries):
    from ..plugin.loader import discover_plugins

    for module in import_builtin_modules():
        _register(discover_plugins(module), registries)


def register_image_loaders(registries) -> None:
    from . import imageloader
    from ..plugin.imageloader.base import BaseImageLoader
    from ..plugin.kinds import PLUGIN_KIND_IMAGE_LOADER
    from ..plugin.loader import discover_plugins

    _register(discover_plugins(imageloader, {BaseImageLoader: PLUGIN_KIND_IMAGE_LOADER}), registries)


def _register(found: list[tuple[str, type]], registries) -> None:
    for registry_key, cls in found:
        registry = registries.get(registry_key)
        if registry is not None:
            registry.register_builtin(cls)
