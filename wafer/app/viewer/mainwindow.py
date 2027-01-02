import threading
from collections.abc import Callable
from dataclasses import replace

from PySide6 import QtCore, QtWidgets
from shiboken6 import isValid
from ...core.common.paths import data_db_path, setting_db_path, list_setting_db_names
from ...qt.common.dpi import dpix
from ...core.profiling import profiler
from ...core.logs import AppLogger
from ...qt.common.notifier import Notifier
from ...constants import APP_NAME, DEFAULT_DB_NAME
from ...core.db.setting_db import SettingDB
from ...core.db.path_scope import compile_ignore_patterns
from wafer.core.lang.manager import t

from ...qt.common.rate_limit import qt_debounce
from ...core.ipc.node import Node
from .ipc_bridge import ViewerIpcBridge
from .grid.grid_view import GridView
from .grid.viewer_follow import ViewerFollower
from .grid.items import GridItemModel
from .preview.file_model import FileViewModel
from .preview.file_viewer import FileViewerController
from .preview.file_list_provider import FileListProvider
from .preview.content_viewer import ContentViewerWidget
from .preview.meta_panel import MetaViewerWidget
from .path_reveal import PathRevealer
from ...core.store.settings import app_settings
from .widgets.button_bar import IconButtonBar, IconButtonConfig
from .widgets.foldertree import LazyFolderTreeView
from .widgets.database_update_overlay import DatabaseUpdateOverlay
from .widgets.loading_overlay import OverlayLoadingIndicator
from .widgets.overlay_stack import OverlayStack
from .widgets.progress_bar import ThinProgressBar
from .widgets.workspace_labels import window_title
from .widgets.search_container import SearchContainer
from .widgets.combo_with_buttons import ComboBoxWithButtons
from .widgets.callout_overlay import CalloutOverlay
from .widgets.workspace_toolbar import WorkspaceToolbarWidget

from ...builtins.commands.menu import AppMenuRegistrar
from ..lifecycle import CloseReason
from .search import SearchService
from ...plugin.query.composer import CONTAINED_SEPARATE
from ...core.store.workspace import WorkspaceStore, WindowSlot
from ...qt.commands.bridge import UI, Command, Menu
from ...qt.commands.command.menu import MenuPath
from ...qt.layout.manager import LayoutManager
from ...core.store.state import StateStore
from ...qt.common.window_state import WindowStateController, WinIdWatcher
from ...qt.common.dispatcher import Dispatcher, CancelToken, CancelSlot
from ...qt.common.thread import utility_pool
from ...core.platform.taskbar import apply_window_identity
from ...core.platform.workspace_lock import WorkspaceLock
from .workspace_launch import OpenRequest

AppMenuRegistrar.setup_menu()


class MainWindow(QtWidgets.QMainWindow):
    DATABASE_UPDATE_RECHECK_MS = 5000

    def __init__(self, icon=None, parent=None, *, workspace_lock: WorkspaceLock, open_request: OpenRequest | None = None):
        super().__init__(parent=parent)
        self._workspace_lock = workspace_lock
        self._workspace_store = WorkspaceStore.instance()
        self.slot_id = workspace_lock.slot_id
        self.first_window = workspace_lock.first_window
        self._slot_entry: WindowSlot | None = None
        self._slot_version = 0
        self._slot_write_lock = threading.Lock()
        self._close_reason = CloseReason.NORMAL
        self._slot_ready = False
        self._slot_restored = False
        self._open_request = open_request
        self._folder_callout: CalloutOverlay | None = None
        if icon:
            self.setWindowIcon(icon)
        self.setWindowTitle(window_title("", [], ""))
        self.resize(dpix(1000), dpix(700))
        self.database_name = None
        self.database_path = None
        self.setting_db = None
        self.window_state = WindowStateController(self)
        self._last_paths = None
        self._last_aspects = None
        self._folder_changed = False
        self._dispatcher = Dispatcher(utility_pool)
        self._node: Node | None = None
        self._progress_query = CancelSlot()
        self._db_reload_cancel: CancelToken | None = None
        self._db_reload_callbacks: list[Callable[[], None]] = []
        self.search_service = SearchService(lambda: self.database_path, parent=self)
        self.search_service.search_started.connect(self._on_search_started)
        self.search_service.search_finished.connect(self._end_database_update)
        self.search_service.search_finished.connect(self._on_search_finished)
        self.search_service.search_failed.connect(self._on_search_failed)
        self.search_service.database_updating.connect(self._on_database_updating)
        self._database_update_recheck = QtCore.QTimer(self)
        self._database_update_recheck.setSingleShot(True)
        self._database_update_recheck.setInterval(self.DATABASE_UPDATE_RECHECK_MS)
        self._database_update_recheck.timeout.connect(lambda: self.search(db_updated=True))
        UI.register_instance("SearchService", self.search_service)
        t.set_locale(app_settings.get("window/language", "en"))
        UI.register_instance("MainWindow", self)
        from .grid.overlay_host import GridOverlayHost

        self.grid_overlay_host = GridOverlayHost(lambda: self.database_path, lambda: self.database_name, parent=self)
        UI.register_instance("GridOverlayHost", self.grid_overlay_host)
        self._closed = False
        self.setup_ui()
        self._show_loading()
        self._load_slot_async()
        apply_window_identity(self.winId())
        WinIdWatcher(self, self._workspace_lock.set_window)

    def _load_slot_async(self):
        store, slot_id = self._workspace_store, self.slot_id

        def task():
            entry = store.get_slot(slot_id) or WindowSlot(slot_id=slot_id)
            self._dispatcher.invoke(lambda: self._on_slot_loaded(entry))

        self._dispatcher.post(task, priority=9)

    def _on_slot_loaded(self, entry):
        self._slot_entry = entry
        self._slot_ready = True
        AppLogger.info(f"New Window Running : {APP_NAME} (slot={self.slot_id})")
        self.start_ipc_listener()
        self._update_title()
        self.workspace_toolbar_widget.refresh()
        from ..startup import StartupTasks

        StartupTasks().run(on_ready=lambda prompt: self._restore_from_slot(entry, on_complete=lambda: self._finish_slot_restore(prompt)))
        self._run_panel_plugin_startups()

    def _finish_slot_restore(self, prompt):
        self._slot_restored = True
        request, self._open_request = self._open_request, None
        if request is not None:
            self.open_path_request(request.path, request.database_name)
        prompt()

    @property
    def layout_manager(self) -> LayoutManager:
        return self._layout_manager

    def open_path_request(self, path: str, database_name: str) -> None:
        if not self._slot_restored:
            self._open_request = OpenRequest(path, database_name)
            return

        def open_path():
            Command.invoke("file.open_path", path=path)

        def search_then_open_path():
            self.refresh_search()
            open_path()

        if database_name and database_name != self.database_name:
            self.reload_database(database_name, on_complete=search_then_open_path)
        else:
            open_path()

    @profiler.profile
    def get_last_used_db_name(self):
        names = list_setting_db_names()
        if not names:
            return DEFAULT_DB_NAME
        prevname = self._workspace_store.get_last_used_database_name()
        if prevname and prevname in names:
            return prevname
        return names[0]

    @QtCore.Slot(str)
    def reload_database(self, name, on_complete=None):
        self.database_name = name
        self.database_path = data_db_path(name)
        self.search_service.reset_state()
        self._last_paths = None
        self.search_row_widget.invalidate_key_cache()
        self.progress_bar.setProgress(0, 0)
        self.query_progress()
        self.refresh_db_selector()
        self._update_title()
        AppLogger.info(f"reload_database: {name}")
        self._reload_db_async(name, on_complete)

    def _reload_db_async(self, name, on_complete=None):
        if self._db_reload_cancel:
            self._db_reload_cancel.cancel()
        if on_complete:
            self._db_reload_callbacks.append(on_complete)
        refresh = on_complete is None
        cancel = CancelToken()
        self._db_reload_cancel = cancel
        db_path = setting_db_path(name)

        def task():
            try:
                sdb = SettingDB(db_path)
                roots, excluded, ignore_patterns = sdb.get_all_folder_settings()
                ignore_pattern_re = compile_ignore_patterns(ignore_patterns)
                if cancel.is_cancelled():
                    return
                self._dispatcher.invoke(lambda: self._apply_db_reload(sdb, roots, excluded, ignore_pattern_re, cancel, refresh))
            except Exception as e:
                AppLogger.error(f"Failed to load database: {name}", exc=e)
                self._dispatcher.invoke(lambda _e=e: self._on_db_reload_failed(name, _e, cancel))

        self._dispatcher.post(task, priority=8, cancel=cancel)

    def _apply_db_reload(self, sdb, roots, excluded, ignore_pattern_re, cancel, refresh=True):
        if cancel.is_cancelled():
            return
        self._db_reload_cancel = None
        self.setting_db = sdb
        self.folder_view.set_folders(roots, excluded, ignore_pattern_re)
        self._run_db_reload_callbacks()
        if refresh:
            self.refresh_search()
        self._check_folder_callout(roots)

    def _run_db_reload_callbacks(self):
        callbacks, self._db_reload_callbacks = self._db_reload_callbacks, []
        for callback in callbacks:
            callback()

    def refresh_search(self):
        self.search_row_widget.run_folder_worker(
            self.database_path,
            self.folder_view.get_selected_paths(),
            self.search_service.get("include_subfolders", True),
            self.search_service.get("include_contained_files", True),
        )
        QtCore.QTimer.singleShot(0, lambda: self.search(force=True))

    def _on_db_reload_failed(self, name, exc, cancel):
        if cancel.is_cancelled():
            return
        self._db_reload_cancel = None
        self._hide_loading()
        Notifier.error(f'Failed to load database "{name}"', source=self)
        self._run_db_reload_callbacks()

    def _check_folder_callout(self, roots):
        if roots:
            self._dismiss_folder_callout()
            return
        if self._folder_callout is not None:
            return
        add_btn = getattr(self, "_add_folder_btn", None)
        if add_btn is None or not isValid(add_btn):
            return
        callout = CalloutOverlay(add_btn, t("add folders from here"))
        callout.dismissed.connect(lambda: self._forget_folder_callout(callout))
        callout.destroyed.connect(lambda: self._on_folder_callout_destroyed(callout))
        add_btn.pressed.connect(callout.dismiss)
        self._folder_callout = callout
        QtCore.QTimer.singleShot(300, self._show_folder_callout)

    def _show_folder_callout(self):
        if self._folder_callout is None:
            return
        if self.setting_db and self.setting_db.get_all_source_folders():
            self._dismiss_folder_callout()
            return
        self._folder_callout.show()

    def _dismiss_folder_callout(self):
        if self._folder_callout is not None:
            self._folder_callout.dismiss()

    def _forget_folder_callout(self, callout: CalloutOverlay):
        if self._folder_callout is callout:
            self._folder_callout = None

    def _on_folder_callout_destroyed(self, callout: CalloutOverlay):
        if self._folder_callout is not callout:
            return
        self._folder_callout = None
        QtCore.QTimer.singleShot(0, self, self._recheck_folder_callout)

    def _recheck_folder_callout(self):
        if not self._closed:
            self._check_folder_callout(self.folder_view.roots)

    def _update_title(self):
        name = self._slot_entry.name if self._slot_entry else ""
        self.setWindowTitle(window_title(name, self.folder_view.get_selected_paths(), self.database_name or ""))

    def set_slot_name(self, name: str) -> None:
        if self._slot_entry is not None:
            self._slot_entry = replace(self._slot_entry, name=name)
        self._update_title()

    def send(self, topic: str, payload=None, *, dst: str) -> None:
        if self._node is not None:
            self._node.send(topic, payload, dst=dst)

    @qt_debounce(200)
    def refresh_db_selector(self):
        if not hasattr(self, "database_combo"):
            return
        names = list_setting_db_names()
        if not names:
            names = ["default"]
        self.database_combo.setItems(names)
        self.database_combo.setCurrentText(self.database_name)
        AppLogger.debug("refresh_db_selector")

    def _is_my_db(self, db: str) -> bool:
        return not db or db == self.database_name

    @QtCore.Slot(str)
    def _on_db_created(self, name: str):
        if self.database_combo.combo.findText(name) < 0:
            self.database_combo.addItem(name)

    @QtCore.Slot(str)
    def _on_db_deleted(self, name: str):
        self.database_combo.removeItem(name)
        if self.database_name == name:
            self.reload_database(self.database_combo.currentText())

    @QtCore.Slot(str, int, int)
    def update_progress(self, db, done, total):
        if self._is_my_db(db):
            self.progress_bar.setProgress(int(done), int(total))

    def query_progress(self):
        node, db = self._node, self.database_name
        if node is None or not db:
            return
        cancel = self._progress_query.renew()

        def task():
            if node.wait_registered(5.0) and not cancel.is_cancelled():
                node.send("progress.query", dst="indexer", db=db)

        self._dispatcher.post(task, cancel=cancel)

    def start_ipc_listener(self):
        node = Node("viewer")
        node.session_id = self.slot_id
        self._bridge = ViewerIpcBridge(node, parent=self)
        self._node = node

        b = self._bridge
        b.files_updated.connect(self._on_files_updated)
        b.meta_updated.connect(self._on_meta_updated)
        b.folder_changed.connect(self._on_folder_changed_ipc)
        b.progress_changed.connect(self.update_progress)
        b.show_toggled.connect(self.toggle_show)
        b.slot_restarted.connect(self._on_slot_restarted)
        b.slot_shutdown.connect(self._on_slot_shutdown)
        b.slot_renamed.connect(self._on_slot_renamed)
        b.open_path_requested.connect(self.open_path_request)
        b.app_shutdown.connect(self._on_app_shutdown)
        b.db_created.connect(self._on_db_created)
        b.db_deleted.connect(self._on_db_deleted)
        b.db_migrated.connect(self._on_db_migrated)
        b.remote_log_received.connect(self._on_dev_log)

        b.tags_updated.connect(self._on_tags_updated_overlay)
        b.files_changed.connect(self._on_files_changed)

        b.settings_received.connect(app_settings.apply_remote)
        app_settings.committed.connect(b.broadcast_settings)

        b.start()
        UI.register_instance("ViewerIpcBridge", b)
        self.query_progress()

    @profiler.profile
    def setup_ui(self):
        self._layout_manager = LayoutManager(self)
        self._layout_manager.set_margin(dpix(5))

        self.folder_view = LazyFolderTreeView()
        self.folder_view.folder_selected.connect(self.on_folder_selected)

        self.progress_bar = ThinProgressBar()
        self.workspace_toolbar_widget = WorkspaceToolbarWidget()
        UI.register_instance("WorkspaceToolbarWidget", self.workspace_toolbar_widget)
        self.iconbar = IconButtonBar(
            left_buttons=[
                IconButtonConfig("menu", "All Menu", lambda: Menu.session(self).all_roots().exec()),
                IconButtonConfig("gear", "Settings", lambda: Menu.session(self).from_folder(MenuPath.SETTING).exec()),
                IconButtonConfig("window", "Process", lambda: Menu.session(self).from_folder(MenuPath.PROCESS).exec()),
                IconButtonConfig(
                    "layout_edit",
                    "Edit Layout",
                    lambda: Menu.session(self).from_folder(MenuPath.PANEL).exec(),
                ),
                IconButtonConfig("help", "Open Wiki", lambda: Command.invoke("help.wiki")),
            ],
            right_buttons=[
                IconButtonConfig("folder_plus", "Add Folder", lambda: Command.invoke("ft.add_folder")),
                IconButtonConfig("query", "Query", self._show_query_menu),
            ],
        )
        self._add_folder_btn = self.iconbar.find_button("folder_plus", side="right")
        self._layout_edit_btn = self.iconbar.find_button("layout_edit", side="left")
        self._layout_manager.mode_changed.connect(self._on_layout_mode_changed)
        self.database_combo = ComboBoxWithButtons()
        self.database_combo.textChanged.connect(self.reload_database)
        self.database_combo.addClicked.connect(lambda: Command.invoke("db.add_database"))
        self.database_combo.removeClicked.connect(lambda: Command.invoke("db.remove_database"))

        self.search_row_widget = SearchContainer()
        UI.register_instance("SearchContainer", self.search_row_widget)
        self.search_row_widget.filter_changed.connect(self._on_search_setting_changed)

        from .state_coordinator import PathStateCoordinator, QueryStateCoordinator, UIStateCoordinator

        self.ui_coord = UIStateCoordinator(self)
        self.path_coord = PathStateCoordinator(self)
        self.query_coord = QueryStateCoordinator(self)

        self.grid_items = GridItemModel(self)
        self.grid_view = GridView(self, self.grid_items)
        self.grid_view.verticalScrollBar().setSingleStep(25)
        self.grid_view.horizontalScrollBar().setSingleStep(25)
        self.grid_view.base_height_changed.connect(self._on_zoom_changed)
        self.grid_overlay_host.changed.connect(lambda: self.grid_view.viewport().update())

        self.file_model = FileViewModel(dbpath_getter=lambda: self.database_path, parent=self)
        self.content_viewer = ContentViewerWidget()
        self.meta_viewer_widget = MetaViewerWidget()
        self.file_list_provider = FileListProvider(self.file_model, self.grid_items, self, contained_order=lambda: self.search_service.get("contained_order", CONTAINED_SEPARATE))
        self.file_viewer = FileViewerController(self.file_model, self.content_viewer, self.meta_viewer_widget, self.file_list_provider, self)
        self.viewer_follower = ViewerFollower(self.grid_view, self.file_model, self)
        self.path_revealer = PathRevealer(self)
        self.meta_viewer_widget.reload_requested.connect(self.file_viewer.reload_meta)
        UI.register_instance("FileViewerController", self.file_viewer)
        UI.register_instance("FileListProvider", self.file_list_provider)
        UI.register_instance("ContentViewerWidget", self.content_viewer)
        UI.register_instance("FileViewModel", self.file_model)
        UI.register_instance("GridItemModel", self.grid_items)
        UI.register_instance("ViewerFollower", self.viewer_follower)

        self._layout_manager.register("Toolbar", self._create_toolbar_panel, closable=False, shows_notices=False)
        self._layout_manager.register("Folder Tree", self._create_folder_panel)
        self._layout_manager.register("Search", lambda: self.search_row_widget, shows_notices=False)
        self._layout_manager.register("GridViewer", lambda: self.grid_view, command_id="panel.toggle_grid_view")
        self._layout_manager.register("FileViewer", lambda: self.content_viewer, command_id="panel.toggle_content_viewer")
        self._layout_manager.register("MetaViewer", lambda: self.meta_viewer_widget, command_id="panel.toggle_meta_viewer")
        self._register_panel_plugins()

        default_layout = self._load_default_layout()
        self._layout_manager.restore_state(default_layout)

        self.overlay_stack = OverlayStack(self.grid_view)
        UI.register_instance("OverlayStack", self.overlay_stack)
        self.database_update_overlay = DatabaseUpdateOverlay()
        self.overlay_stack.push_persistent(self.database_update_overlay, key="database_updating")
        self.loading_indicator = OverlayLoadingIndicator()
        self.overlay_stack.push_persistent(self.loading_indicator, key="loading")
        self.grid_view.layout_started.connect(self._on_layout_started)
        self.grid_view.layout_ready.connect(self._hide_loading)
        self._register_component_states()
        self.sync_service_from_ui()

    def _create_toolbar_panel(self):
        panel = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.workspace_toolbar_widget)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.iconbar)
        panel.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Maximum)
        return panel

    def _create_folder_panel(self):
        panel = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.folder_view)
        layout.addSpacing(dpix(3))
        layout.addWidget(self.database_combo)
        return panel

    def _load_default_layout(self):
        import json
        from ...core.common.paths import get_resource_path

        layout_path = get_resource_path() / "panel_layout" / "default.json"
        if layout_path.exists():
            with open(layout_path, encoding="utf-8") as f:
                return json.load(f)
        return {"mode": "locked", "tree": {"root": None, "floating": {}}}

    def reset_panel_layout_to_default(self):
        default_layout = self._load_default_layout()
        self._layout_manager.reset_to_default(default_layout)
        self.save_slot()

    def reset_floating_positions(self):
        count = self._layout_manager.reset_floating_positions()
        if count:
            self.save_slot()
        return count

    def _on_layout_mode_changed(self, mode):
        from ...qt.layout.manager import MODE_EDIT

        is_edit = mode == MODE_EDIT
        self._layout_edit_btn.blockSignals(True)
        self._layout_edit_btn.setChecked(is_edit)
        self._layout_edit_btn.blockSignals(False)

    def _register_component_states(self):
        store = StateStore.instance()
        store.register("layout", self._save_layout, self._restore_layout)
        store.register("grid", self._save_grid, self._restore_grid)
        self._register_grid_plugin_states(store)
        self._register_panel_plugin_states(store)

    def _register_grid_plugin_states(self, store):
        from ...plugin.grid.base import WidgetGridPlugin as _WGP
        from .grid.grid_view import grid_resolver

        for name in grid_resolver.registry.names():
            inst = grid_resolver.registry.instance(name)
            if inst is not None and isinstance(inst, _WGP):
                p = inst
                store.register(
                    f"grid_plugin.{name}",
                    lambda p=p: p.save_ui_state(),
                    lambda s, p=p: p.restore_ui_state(s),
                )

    def _save_layout(self):
        return self._layout_manager.save_state()

    def _restore_layout(self, state):
        self._layout_manager.restore_state(state)

    def _save_grid(self):
        return {
            "zoom_ratio": self.grid_view.zoom_ratio,
            "orientation": self.grid_view.orientation,
            "layout_mode": self.grid_view.layout_mode,
            "scroll_index": self.grid_view.get_center_image_index(),
            "scroll_anchor": self.grid_view.scroll_anchor,
            "keep_mode": self.grid_view.keep_mode,
            "follow_viewer": self.viewer_follower.enabled,
        }

    def _restore_grid(self, state):
        if "orientation" in state:
            self.grid_view.set_orientation(state["orientation"])
        if state.get("zoom_ratio") is not None:
            self.grid_view.zoom_ratio = state["zoom_ratio"]
        if "layout_mode" in state:
            self.grid_view.set_layout_mode(state["layout_mode"])
        if state.get("scroll_index") is not None:
            self.grid_view.set_pending_scroll_index(state["scroll_index"])
        anchor = state.get("scroll_anchor")
        if isinstance(anchor, str):
            if anchor in ("top", "center"):
                self.grid_view.set_scroll_anchor(anchor)
            elif anchor == "grid.scroll_anchor_top":
                self.grid_view.set_scroll_anchor("top")
            elif anchor == "grid.scroll_anchor_center":
                self.grid_view.set_scroll_anchor("center")
        if "keep_mode" in state:
            self.grid_view.set_keep_mode(state["keep_mode"])
        if "follow_viewer" in state:
            self.viewer_follower.set_enabled(bool(state["follow_viewer"]))

    def sync_service_from_ui(self):
        dirs = self.folder_view.get_selected_paths()
        self.search_service.set_entries_builder(
            lambda: self.search_row_widget.build_filter_entries(
                self.folder_view.get_selected_paths(),
                self.search_service.get("include_subfolders", True),
                self.search_service.get("include_contained_files", True),
            )
        )
        self.search_service.set_directories(dirs)
        sort_by, ascending = self.search_row_widget.get_sort()
        self.search_service.set_params(
            {
                "sort_by": sort_by,
                "ascending": ascending,
            }
        )
        values = self.search_row_widget.get_values()
        self.search_service.set_params(
            {
                "keywords": values.get("keywords", ""),
                "query_mode": values.get("query_mode", "GLOB"),
                "keyword_mode": values.get("keyword_mode", "AND"),
                "keyword_separator": values.get("keyword_separator", ","),
                "trim_keywords": values.get("trim_keywords", True),
            }
        )

    def _on_search_setting_changed(self):
        self.sync_service_from_ui()
        self.search_service.execute_if_auto()

    @QtCore.Slot()
    def _reload_folderlist_now(self):
        AppLogger.debug("[RUNNING] reload_folderlist")
        setting_db = self.setting_db
        if not setting_db:
            self.folder_view.reload_tree()
            return

        def load_settings():
            roots, excluded, ignore_patterns = setting_db.get_all_folder_settings()
            return roots, excluded, compile_ignore_patterns(ignore_patterns)

        self.folder_view.reload_folders_async(load_settings, on_complete=self._on_folderlist_reloaded)

    def _on_folderlist_reloaded(self, roots):
        if roots:
            self._dismiss_folder_callout()

    @QtCore.Slot()
    @qt_debounce(1000)
    def reload_folderlist(self):
        self._reload_folderlist_now()

    def moveEvent(self, event):
        super().moveEvent(event)
        self.search_row_widget.on_move_event()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.search_row_widget.on_move_event()

    def _on_zoom_changed(self):
        if self.grid_view.is_scrolling():
            speed = self.grid_view.get_adjusted_scroll_speed(self.grid_view._autoscroll_base_speed)
            self.grid_view._scroll_speed = speed

    @profiler.profile
    def on_folder_selected(self):
        self._folder_changed = True
        dirs = self.folder_view.get_selected_paths()
        AppLogger.debug(f"folder selected: {dirs}")
        self.search_service.set_directories(dirs)
        self._update_title()
        self.search_service.execute_if_auto()

    @QtCore.Slot(str, bool)
    def toggle_show(self, db, show):
        if not self._is_my_db(db):
            return
        if show:
            self.window_state.restore_or_activate()
        else:
            self.window_state.minimize()

    def _perform_system_restart(self, include_self=False):
        from ...core.platform.process import AppProcess

        others = []
        if self._node:
            store = self._workspace_store
            open_ids = store.open_slot_ids()
            restore_ids = open_ids if include_self else [sid for sid in open_ids if sid != self.slot_id]
            if restore_ids:
                store.set_restore_slot_ids(restore_ids)
            others = AppProcess.list_viewers()
            self._restart_other_viewers(open_ids)

        AppProcess.terminate_cmd("--tray", wait=True)
        AppProcess.wait_procs_then_kill(others)
        AppProcess.new_main("--tray")

    def _restart_other_viewers(self, open_ids: list[str] | None = None):
        if open_ids is None:
            open_ids = self._workspace_store.open_slot_ids()
        for sid in open_ids:
            if sid != self.slot_id:
                self.send("slot.restart", sid, dst="viewer")

    @QtCore.Slot()
    def close_by_restart(self):
        self._close_reason = CloseReason.RESTART
        self.save_slot(wait=True)
        self.release_workspace()
        from ...core.platform.process import AppProcess

        args = ["--viewer"]
        if self.slot_id:
            args += ["--slot", self.slot_id]
        AppProcess.new_main(*args)
        self.close()

    @QtCore.Slot()
    def raise_window(self):
        self.window_state.restore_or_activate()

    @QtCore.Slot(bool)
    def search(self, force=False, db_updated=False):
        self.sync_service_from_ui()
        self.search_service.execute(force=force, db_updated=db_updated)

    @QtCore.Slot(str)
    def _on_files_updated(self, db: str):
        self._search_after_update(db, "auto_execute_on_file_update")

    @QtCore.Slot(str)
    def _on_meta_updated(self, db: str):
        self._search_after_update(db, "auto_execute_on_meta_update")

    @QtCore.Slot(str)
    def _on_db_migrated(self, db: str):
        if self._is_my_db(db):
            self.search(db_updated=True)

    def _search_after_update(self, db: str, setting: str):
        if not self._is_my_db(db):
            return
        self.search_row_widget.invalidate_key_cache()
        if self.search_service.get(setting, True):
            self.search(db_updated=True)

    @QtCore.Slot(str, dict)
    def _on_files_changed(self, db: str, changes: dict):
        if not self._is_my_db(db):
            return
        modified = changes.get("modified") or []
        removed = changes.get("removed") or []
        dropped = self.grid_view.image_cache.discard_paths([*modified, *removed])
        reloaded = self.grid_view.reload_paths(modified)
        viewer_reloaded = self.file_viewer.reload_paths(modified)
        AppLogger.debug(f"[files.changed] db={db} modified={len(modified)} removed={len(removed)} dropped={dropped} grid={reloaded} viewer={viewer_reloaded}")

    @QtCore.Slot(dict)
    def _on_tags_updated_overlay(self, payload: dict):
        if not self._is_my_db(payload.get("db", "")):
            return
        from ...qt.meta.tag_edit_service import TagEditService

        TagEditService.instance().handle_ack(payload)
        self.grid_overlay_host.reload()

    @QtCore.Slot(str, list)
    def _on_folder_changed_ipc(self, db: str, _paths: list):
        if not self._is_my_db(db):
            return
        self.reload_folderlist()

    @QtCore.Slot(str)
    def _on_slot_restarted(self, slot_id: str):
        if slot_id == self.slot_id:
            self.close_by_restart()

    @QtCore.Slot(str)
    def _on_slot_shutdown(self, slot_id: str):
        if slot_id == self.slot_id:
            self._close_reason = CloseReason.SHUTDOWN
            self.close()

    @QtCore.Slot(str, str)
    def _on_slot_renamed(self, slot_id: str, name: str):
        if slot_id == self.slot_id:
            self.set_slot_name(name)

    @QtCore.Slot()
    def _on_app_shutdown(self):
        self._close_reason = CloseReason.SHUTDOWN
        self.close()

    def _show_query_menu(self):
        Menu.session(self).from_folder(MenuPath.QUERY).exec()

    def _show_loading(self):
        self.loading_indicator.start()
        self.overlay_stack.show_persistent("loading")

    def _hide_loading(self):
        self.loading_indicator.stop()
        self.overlay_stack.hide_persistent("loading")

    def _on_layout_started(self):
        self._show_loading()

    def _on_search_started(self):
        if self.database_update_overlay.isHidden():
            self._show_loading()

    def _on_search_failed(self):
        self._hide_loading()
        self._end_database_update()

    def _on_database_updating(self):
        self._hide_loading()
        self.database_update_overlay.start()
        self.overlay_stack.show_persistent("database_updating")
        self._database_update_recheck.start()

    def _end_database_update(self, *_):
        self._database_update_recheck.stop()
        if not self.database_update_overlay.isHidden():
            self.database_update_overlay.stop()
            self.overlay_stack.hide_persistent("database_updating")

    @QtCore.Slot(object, object, object, object)
    @profiler.profile
    def _on_search_finished(self, paths, sources, aspects, path_index=None):
        keep_scroll = not self._folder_changed
        self._folder_changed = False
        self.search_row_widget.run_folder_worker(
            self.database_path,
            self.folder_view.get_selected_paths(),
            self.search_service.get("include_subfolders", True),
            self.search_service.get("include_contained_files", True),
        )
        self.grid_overlay_host.reload()
        paths_changed = paths != self._last_paths
        if not paths_changed and aspects == self._last_aspects:
            self.grid_view.layout_ready.emit()
            return
        self._last_paths = paths
        self._last_aspects = aspects
        self.grid_view.set_paths(paths, sources, aspects, keep_scroll=keep_scroll, path_index=path_index)
        if paths_changed:
            self.file_list_provider.on_search_results(paths, sources, path_index)

    def _restore_from_slot(self, entry: WindowSlot, skip_window_state=False, on_complete=None):
        def after_path():
            self.query_coord.restore(entry.query)
            self.ui_coord.restore(entry.ui, skip_window_state=skip_window_state)
            if on_complete:
                on_complete()

        self.path_coord.restore(entry.path, on_complete=after_path)

    def save_slot(self, then: Callable[[], None] | None = None, *, wait: bool = False) -> None:
        """Capture the window now and write it in the background (here with `wait`); `then` runs after the write."""
        entry = None
        if self._slot_ready:
            entry = replace(self._slot_entry, ui=self.ui_coord.capture(), path=self.path_coord.capture(), query=self.query_coord.capture())
            self._slot_entry = entry
            self._slot_version += 1
        version = self._slot_version

        def write():
            with self._slot_write_lock:
                if entry is not None and version == self._slot_version:
                    self._workspace_store.save_slot(entry)
            if then is not None:
                then()

        if wait:
            write()
        else:
            self._dispatcher.post(write)

    def closeEvent(self, event):
        self.on_close()
        super().closeEvent(event)

    def on_close(self):
        if self._closed:
            return
        self._closed = True
        if self._folder_callout:
            self._folder_callout.close()
            self._folder_callout = None
        try:
            self.save_slot(wait=True)
            app_settings.commit()
            t.dump_missing_keys()
        except Exception as e:
            AppLogger.warning(f"on_close failed: {e}", exc=e)
        self._layout_manager.close_floating_windows()
        try:
            from ...plugin.settings import PluginSettings
            from ...plugin.installer import RestartScope
            from ...core.common.paths import get_plugin_dir

            if self._close_reason == CloseReason.NORMAL:
                ps = PluginSettings()
                scope = ps.needs_restart(get_plugin_dir())
                if scope != RestartScope.NONE:
                    ps.clear_restart_scope()
                    if RestartScope.TRAY in scope:
                        AppLogger.info("Closing restarts Tray (plugins changed)")
                        self._perform_system_restart()
                    elif RestartScope.VIEWER in scope:
                        AppLogger.info("Closing restarts the other Viewers (plugins changed)")
                        self._restart_other_viewers()
        except Exception as e:
            AppLogger.warning(f"on_close restart failed: {e}", exc=e)
        try:
            if hasattr(self, "_bridge"):
                self._bridge.stop()
        except Exception as e:
            AppLogger.warning(f"on_close bridge.stop failed, the IPC thread may stay alive: {e}", exc=e)
        AppLogger.info(f"Window closed (slot={self.slot_id})")
        self.release_workspace()

    def release_workspace(self):
        self._workspace_lock.release()

    def _register_panel_plugin_states(self, store):
        from ...plugin.panel.base import BasePanelPlugin
        from ...plugin.panel.handler import panel_registry

        for cls in panel_registry.list_all():
            inst = panel_registry.instance(cls.NAME)
            if inst is not None and isinstance(inst, BasePanelPlugin):
                p = inst
                store.register(
                    f"panel_plugin.{cls.NAME}",
                    lambda p=p: p.save_ui_state(),
                    lambda s, p=p: p.restore_ui_state(s),
                )

    def _register_panel_plugins(self):
        from ...plugin.panel.handler import panel_registry

        for cls in panel_registry.list_all():
            plugin = panel_registry.instance(cls.NAME)
            if plugin is None:
                continue
            name = plugin.display_name()
            self._layout_manager.register(
                name,
                plugin.create_widget,
                closable=plugin.CLOSABLE,
                shows_notices=plugin.SHOWS_NOTICES,
            )

    def _run_panel_plugin_startups(self):
        from ...plugin.panel.base import BasePanelPlugin
        from ...plugin.panel.handler import panel_registry

        for cls in panel_registry.list_all():
            plugin = panel_registry.instance(cls.NAME)
            if plugin is None or not isinstance(plugin, BasePanelPlugin):
                continue
            try:
                plugin.startup()
            except Exception as e:
                AppLogger.warning(f"Failed to start panel plugin: {cls.NAME}", exc=e)

    @QtCore.Slot(str, str, str, str, str)
    def _on_dev_log(self, level: str, text: str, src: str, db: str, process_db: str):
        from ...builtins.log_panel import LogPanel

        panel = LogPanel.instance()
        if panel is not None:
            panel.append_log(level, text, src=src, db=db, process_db=process_db)
