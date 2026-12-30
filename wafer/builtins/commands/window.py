import webbrowser

import psutil

from ...qt.commands.bridge import ActionKit
from ...qt.commands.binding.instance_registry import InstanceRegistry
from ...app.webui.instance import WebUILock, activate_webui_window, replace_webui
from ...core.platform.process import AppProcess
from ...core.store.workspace import WorkspaceStore
from ...plugin import installer_queue
from ...core.common.paths import get_app_root_dir, get_plugin_dir
from ...core.common.profile import current_profile
from ...core.lang.manager import t
from ...core.logs import AppLogger
from ...qt.common.notifier import Notifier
from .workspace import open_viewer


def _win(ctx):
    return ctx.get_instance("MainWindow")


def _host(ctx):
    return _win(ctx) or ctx.get_instance("WebUIWindow")


def toggle_fullscreen(ctx):
    w = _win(ctx)
    if not w:
        return
    w.window_state.toggle_fullscreen()


def toggle_always_on_top(ctx):
    w = _win(ctx)
    if not w:
        return
    w.window_state.set_always_on_top(not w.window_state.is_always_on_top)


def _is_always_on_top():
    w = InstanceRegistry.instance().get_one("MainWindow")
    return w.window_state.is_always_on_top if w else False


def restart_tray(ctx):
    if installer_queue.has_pending_queue(get_plugin_dir()):
        restart_all(ctx)
        return
    tray = ctx.get_instance("Tray")
    if tray:
        tray.restart_self()
        return
    _terminate_tray()
    AppProcess.new_main("--tray")


def _terminate_tray():
    pid = AppProcess.tray_pid()
    if pid is None:
        AppProcess.terminate_cmd("--tray", wait=True)
        return
    try:
        AppProcess.terminate_and_wait([psutil.Process(pid)])
    except psutil.NoSuchProcess:
        AppLogger.debug(f"restart_tray: tray {pid} already exited")


def _tray_running():
    return AppProcess.tray_pid() is not None or bool(AppProcess.get_by_args_subset("--tray"))


def restart_viewer(ctx):
    w = _win(ctx)
    if w:
        w.close_by_restart()


def restart_all(ctx):
    from ...plugin.settings import PluginSettings

    PluginSettings().clear_restart_scope()

    if installer_queue.has_pending_queue(get_plugin_dir()):
        store = WorkspaceStore.instance()
        store.set_restore_slot_ids(store.open_slot_ids())
        AppLogger.info("Restarting to install extensions")
        _shutdown_all(ctx, then_restart=True)
        return

    w = _win(ctx)
    if w:
        w._perform_system_restart(include_self=True)
        if WebUILock.is_open() and not WebUILock.runs_headless():
            replace_webui()
        w.close_by_restart()
        return
    _shutdown_all(ctx, then_restart=True)


def close_all(ctx):
    _shutdown_all(ctx, then_restart=False)


def _shutdown_via_tray(ctx, *, then_restart):
    tray = ctx.get_instance("Tray")
    if tray:
        (tray.restart_all if then_restart else tray.close_all)()
        return True
    host = _host(ctx)
    node = getattr(host, "_node", None) if host else None
    if node and _tray_running():
        node.send("app.restart_all" if then_restart else "app.quit_all", dst="tray")
        return True
    return False


def _shutdown_all(ctx, *, then_restart):
    if _shutdown_via_tray(ctx, then_restart=then_restart):
        return

    w = _host(ctx)
    if not w:
        return

    AppLogger.info(f"shutdown_all(restart={then_restart}): tray unreachable, force-terminating all app processes")
    AppProcess.force_close_all()
    if hasattr(w, "release_workspace"):
        w.release_workspace()
    if then_restart:
        AppProcess.new_main()
    if hasattr(w, "_close_reason"):
        from ...app.lifecycle import CloseReason

        w._close_reason = CloseReason.SHUTDOWN
    w.close()


def start_webui(ctx=None):
    if WebUILock.is_open():
        if WebUILock.runs_headless():
            Notifier.info(t("WebUI is already running"))
        activate_webui_window()
        return
    AppProcess.new_main("--webui")
    Notifier.info(t("Starting WebUI"))


def open_webui_browser(ctx=None):
    from ...app.webui.state import read_url

    is_open = WebUILock.is_open()
    url = read_url() if is_open else ""
    if url:
        webbrowser.open(url)
        return
    starting = is_open or bool(AppProcess.get_by_args_subset("--webui"))
    Notifier.info(t("WebUI is starting") if starting else t("WebUI is not running"))


def _debug_tooling_available():
    return current_profile() is None and (get_app_root_dir() / "debug" / "profile_setup.py").is_file()


def open_debug(ctx=None):
    root = get_app_root_dir()
    cmd = [AppProcess.base_command()[0], "-m", "debug.profile_setup", "--profile", "debug-tools", "launch", "--checkout", str(root)]
    AppProcess.spawn(cmd, cwd=root)
    Notifier.info(t("Starting debug Wafer"))


class WindowPanelCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.WINDOW

    @classmethod
    def commands(cls):
        return [
            ":Window",
            ActionKit.Command(path="win.toggle_fullscreen", display="Full Screen", func=toggle_fullscreen),
            ActionKit.Command(path="win.toggle_always_on_top", display="Always on Top", func=toggle_always_on_top, checked=_is_always_on_top),
        ]


class WindowRestartCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.PROCESS
    SCOPE = "*"

    @classmethod
    def commands(cls):
        return [
            ":Process",
            ActionKit.Command(path="ws.open_viewer", display="Open Viewer", func=open_viewer),
            ActionKit.Command(path="webui.start", display="Start WebUI", func=start_webui),
            ActionKit.Command(path="webui.open_browser", display="Open WebUI Browser", func=open_webui_browser),
            ActionKit.Command(path="debug.open", display="Open Debug Wafer", func=open_debug, visibility=ActionKit.Visibility.NORMAL if _debug_tooling_available() else ActionKit.Visibility.PRIVATE),
            "-",
            ":Restart",
            ActionKit.Command(path="win.restart_all", display="Restart All", func=restart_all),
            ActionKit.Command(path="win.restart_tray", display="Restart Tray", func=restart_tray),
            ActionKit.Command(path="win.restart_viewer", display="Restart Viewer", func=restart_viewer),
            "-",
            ":Quit",
            ActionKit.Command(path="win.close_all", display="Quit All", func=close_all),
        ]
