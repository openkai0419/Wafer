import sys

from PySide6 import QtWidgets

from ...qt.commands.bridge import ActionKit, UI
from ...plugin.grid.handler import grid_resolver, VIEWER_THUMBNAIL_DEFAULT_SIZE
from ...core.common.paths import resolve_data_path
from ...core.platform import explorer_menu
from ...core.platform.folders import show_in_explorer
from ...core.store.settings import app_settings
from ...qt.common.notifier import Notifier
from ...core.lang.manager import t
from .cache_limits import cache_limits_command

_SETTING_KEY = "viewer/thumbnail_default_size"

_PRESET_SIZES = [256, 512, 1024, 2048, 4096]


def _restore_thumbnail_size():
    size = app_settings.get(_SETTING_KEY, VIEWER_THUMBNAIL_DEFAULT_SIZE, value_type=int)
    grid_resolver.thumbnail_size = size


def set_viewer_thumbnail_default_size(ctx):
    widget = ctx.get("widget") or None
    current = grid_resolver.thumbnail_size
    items = [str(s) for s in _PRESET_SIZES]
    current_text = str(current)
    current_index = items.index(current_text) if current_text in items else 0
    value, ok = QtWidgets.QInputDialog.getItem(
        widget,
        "Default Size of the Windows thumbnail in FileViewer",
        f"Select thumbnail size (current: {current}px):",
        items,
        current_index,
        editable=True,
    )
    if not ok or not value:
        return
    try:
        size = int(value)
    except ValueError:
        return
    size = max(64, min(size, 16384))
    grid_resolver.thumbnail_size = size
    app_settings.save_immediate(_SETTING_KEY, size)


def toggle_language(ctx):
    w = ctx.get_instance("MainWindow")
    if not w:
        return
    new_locale = "ja" if app_settings.get("window/language", t.current_locale) == "en" else "en"
    app_settings.save_immediate("window/language", new_locale)
    Notifier.info(f"Language set to '{new_locale}'. Restart to apply.")


def toggle_explorer_menu(ctx):
    if sys.platform != "win32":
        return
    if explorer_menu.is_enabled():
        explorer_menu.disable()
    else:
        explorer_menu.enable(explorer_menu.launch_command())


class SettingCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.SETTING

    @classmethod
    def commands(cls):
        return [
            ":Setting",
            ActionKit.Command(
                path="setting.viewer_thumbnail_default_size",
                display="Viewer Thumbnail Default Size",
                func=set_viewer_thumbnail_default_size,
            ),
            cache_limits_command(),
            ActionKit.Command(path="setting.toggle_language", display="Toggle Language", func=toggle_language),
            ActionKit.Command(
                path="setting.explorer_menu",
                display="Explorer Menu",
                func=toggle_explorer_menu,
                checked=explorer_menu.is_enabled,
                visibility=ActionKit.Visibility.NORMAL if sys.platform == "win32" else ActionKit.Visibility.PRIVATE,
            ),
            "-",
            ":Binding",
            ActionKit.Command(
                path="setting.keybind",
                display="Key Binding Window",
                func=lambda ctx: UI.open_shortcut_binding_editor(parent=ctx.get("widget") or None),
            ),
            ActionKit.Command(
                path="setting.mousebind",
                display="Mouse Binding Window",
                func=lambda ctx: UI.open_mouse_binding_editor(parent=ctx.get("widget") or None),
            ),
            ActionKit.Command(
                path="setting.openbindingfolder",
                display="Open Binding Files in Explorer",
                func=lambda ctx: show_in_explorer(str(resolve_data_path("binding/")), show_first_if_folder=True),
            ),
        ]
