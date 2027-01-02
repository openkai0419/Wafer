from PySide6 import QtCore, QtWidgets
from ...core.profiling import profiler
from ...core.logs import AppLogger
from ...constants import APP_NAME
from ...core.common.profile import current_profile, profile_label
from ...qt.commands.bridge import Command, Context, Menu, UI
from ...qt.commands.command.menu import MenuPath

from ...qt.common.rate_limit import qt_debounce
from ...core.ipc.broker import Broker
from ...core.ipc.node import Node
from ...core.ipc.outbox import DeadOutboxCleaner
from ...core.platform.process import AppProcess
from ..viewer.ipc_bridge import ViewerIpcBridge
from ...core.store.settings import app_settings
import threading


def _disarm_child_reaper():
    app = QtWidgets.QApplication.instance()
    if app is None:
        return
    try:
        app.aboutToQuit.disconnect(AppProcess.stop_background_children)
        AppLogger.debug("restart: disarmed stop_background_children so the replacement ROOT survives tray exit")
    except (RuntimeError, TypeError) as e:
        AppLogger.warning(f"restart: could not disarm stop_background_children; replacement ROOT may be reaped on tray exit: {e}")


class TrayApp(QtWidgets.QSystemTrayIcon):
    HIDDEN_MENUS = (MenuPath.FILE, MenuPath.SELECTION, MenuPath.FOLDER_TREE)  # the Tray has no selection for them to act on
    _close_all_ready = QtCore.Signal()

    @profiler.profile
    def __init__(self, icon, parent=None):
        super().__init__(icon, parent)
        self.setToolTip(f"{profile_label(current_profile())}{APP_NAME}")
        self.show_state = False
        self.shutting_down = False
        self.restart_requested = False
        self.activated.connect(self.on_activated)
        self.broker = Broker()
        self.broker.start()
        self._node = Node("tray")
        self._node.subscribe("app.quit_all", lambda msg: self._request_shutdown_all(then_restart=False) or True)
        self._node.subscribe("app.restart_all", lambda msg: self._request_shutdown_all(then_restart=True) or True)
        self.update_bridge = ViewerIpcBridge.for_updates(self._node, parent=self)
        self._node.start(self.broker.port)
        self._outbox_cleaner = DeadOutboxCleaner()
        self._outbox_cleaner.start()
        app_settings.committed.connect(self._broadcast_settings)
        AppLogger.set_node(self._node, role="tray")
        UI.register_instance("Tray", self)
        self._close_all_ready.connect(QtWidgets.QApplication.quit)
        self.setContextMenu(self._build_menu())
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.on_quit)

    def _broadcast_settings(self, updates):
        self._node.send("settings.changed", dict(updates), dst="viewer")

    def _build_menu(self):
        session = Menu.session(None, seed_ctx=self._ctx())
        spec = session.all_roots()
        if spec is None:
            return QtWidgets.QMenu()
        return spec.hide(self.HIDDEN_MENUS).build()

    def _ctx(self):
        return Context.create_context(None, "Tray", source="tray", extras={"tray": self})

    @profiler.profile
    def on_activated(self, reason):
        if reason == QtWidgets.QSystemTrayIcon.Trigger:
            self._on_trigger()

    @qt_debounce(10)
    def _on_trigger(self):
        if self.shutting_down:
            return
        Command.run("tray.show_window")

    def _request_shutdown_all(self, *, then_restart):
        slot = "restart_all" if then_restart else "close_all"
        QtCore.QMetaObject.invokeMethod(self, slot, QtCore.Qt.QueuedConnection)

    @QtCore.Slot()
    def close_all(self):
        self._shutdown_all(then_restart=False)

    @QtCore.Slot()
    def restart_all(self):
        self._shutdown_all(then_restart=True)

    def restart_self(self):
        AppLogger.info("Restart Tray requested")
        self.restart_requested = True
        QtWidgets.QApplication.quit()

    def _shutdown_all(self, *, then_restart):
        AppLogger.info(f"{'Restart All' if then_restart else 'Quit All'}: closing all windows, then the tray")
        from ...plugin.settings import PluginSettings

        PluginSettings().clear_restart_scope()
        self.shutting_down = True
        if then_restart:
            _disarm_child_reaper()
        viewers = AppProcess.list_viewers()
        webuis = AppProcess.get_by_args_subset("--webui")
        self.broker.keep_restore_webui()
        self._node.send("app.shutdown", dst="viewer")
        if webuis:
            self._node.send("app.shutdown", dst="webui")

        def finish():
            AppProcess.wait_procs_then_kill(viewers + webuis)
            AppProcess.force_close_all()
            if then_restart:
                AppProcess.new_main(extra_env={"WAFER_REPLACE_TRAY": "1"})
            self._close_all_ready.emit()

        threading.Thread(target=finish, daemon=True).start()

    def on_quit(self):
        AppLogger.info("tray shutting down")
        self.update_bridge.stop_updates()
        self._outbox_cleaner.stop()
        try:
            self._node.stop()
        except Exception as e:
            AppLogger.warning("[Tray] Node stop failed", exc=e)
        try:
            self.broker.stop()
        except Exception as e:
            AppLogger.warning("[Tray] Broker stop failed", exc=e)
