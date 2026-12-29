import os

from PySide6 import QtWidgets, QtCore, QtGui
from ...qt.common.dpi import dpix
from ...core.logs import AppLogger
from ...qt.common.notifier import Notifier
from ...core.common.paths import (
    list_setting_db_names,
    setting_db_path,
    data_db_path,
    normalize_path,
)
from ...qt.theme import ThemeManager
from ...core.lang.manager import t
from ...core.db.setting_db import SettingDB, read_folder_settings
from ...core.db.db_utils import delete_database_files
from ..commands.database import create_database, database_name_problem, delete_database
from ...qt.widgets.dialogs import ConfirmDialog, InputDialog
from ...qt.common.dispatcher import CancelSlot, Dispatcher
from ...qt.common.icon_engine import themed_icon
from ...qt.common.thread import utility_pool
from ...plugin.panel.base import BasePanelPlugin
from ...qt.commands.binding.instance_registry import InstanceRegistry


def _scrollable(widget: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    scroll.setWidget(widget)
    return scroll


def _build_stylesheet() -> str:
    p = ThemeManager.instance().palette
    r = dpix(4)
    return f"""
        QPushButton#add_btn {{
            background: {p.accent};
            color: {p.accent_text};
            border: none;
            border-radius: {r}px;
            padding: {dpix(2)}px {dpix(8)}px;
            font-weight: bold;
        }}
        QPushButton#add_btn:hover {{
            background: {p.bg_hover};
        }}
        QPushButton#remove_btn, QPushButton#folder_add_btn {{
            background: {p.bg_secondary};
            border: 1px solid {p.border_default};
            border-radius: {r}px;
            padding: {dpix(2)}px {dpix(8)}px;
        }}
        QPushButton#remove_btn:hover, QPushButton#folder_add_btn:hover {{
            background: {p.bg_hover};
        }}
        QPushButton#save_btn {{
            background: {p.accent};
            color: {p.accent_text};
            border: none;
            border-radius: {r}px;
            padding: {dpix(5)}px {dpix(20)}px;
            font-weight: bold;
        }}
        QPushButton#save_btn:hover {{
            background: {p.bg_hover};
        }}
        QPushButton#cancel_btn {{
            background: {p.bg_secondary};
            border: 1px solid {p.border_default};
            border-radius: {r}px;
            padding: {dpix(5)}px {dpix(20)}px;
        }}
        QPushButton#cancel_btn:hover {{
            background: {p.bg_hover};
        }}
        QPushButton#delete_db_btn {{
            color: {p.error};
            background: {p.bg_secondary};
            border: 1px solid {p.error};
            border-radius: {r}px;
            padding: {dpix(2)}px {dpix(8)}px;
            font-weight: bold;
        }}
        QPushButton#delete_db_btn:hover {{
            background: {p.error};
            color: {p.accent_text};
        }}
        QListWidget {{
            background: {p.bg_primary};
            border: 1px solid {p.border_default};
            border-radius: {r}px;
        }}
        QListWidget::item:selected {{
            background: {p.bg_pressed};
        }}
        QGroupBox {{
            font-weight: bold;
            border: 1px solid {p.border_default};
            border-radius: {dpix(6)}px;
            margin-top: {dpix(12)}px;
            padding-top: {dpix(12)}px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: {dpix(10)}px;
            padding: 0 {dpix(5)}px;
        }}
    """


class DatabaseManagerWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(_build_stylesheet())

        self._dispatcher = Dispatcher(utility_pool, parent=self)
        self._reread_slot = CancelSlot()
        self._initial_paths: dict[str, tuple[list[str], list[str], list[str]]] = {}
        self._did_auto_select_current_db = False
        self._deleted_db_names: set[str] = set()

        self._db_list = QtWidgets.QListWidget()
        self._db_list.setMinimumHeight(dpix(60))
        self._db_list.currentTextChanged.connect(self._on_db_selected)

        add_db_btn = QtWidgets.QPushButton()
        add_db_btn.setIcon(themed_icon("plus"))
        add_db_btn.setObjectName("add_btn")
        add_db_btn.setToolTip(t("Add Database"))
        add_db_btn.clicked.connect(self._add_database)

        del_db_btn = QtWidgets.QPushButton()
        del_db_btn.setIcon(themed_icon("minus"))
        del_db_btn.setObjectName("delete_db_btn")
        del_db_btn.setToolTip(t("Delete Database"))
        del_db_btn.clicked.connect(self._delete_database)

        db_btn_layout = QtWidgets.QHBoxLayout()
        db_btn_layout.addStretch()
        db_btn_layout.addWidget(add_db_btn)
        db_btn_layout.addWidget(del_db_btn)

        db_group = QtWidgets.QGroupBox(t("Databases"))
        db_group_layout = QtWidgets.QVBoxLayout(db_group)
        db_group_layout.addWidget(self._db_list)
        db_group_layout.addLayout(db_btn_layout)

        self._detail_stack = QtWidgets.QStackedWidget()
        self._empty_label = QtWidgets.QLabel(t("Select a database"))
        self._empty_label.setAlignment(QtCore.Qt.AlignCenter)
        self._detail_stack.addWidget(self._empty_label)

        self._detail_widget = _DatabaseDetailWidget()
        self._detail_stack.addWidget(self._detail_widget)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        splitter.addWidget(db_group)
        splitter.addWidget(self._detail_stack)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        splitter.setChildrenCollapsible(False)
        db_group.setMinimumHeight(dpix(130))
        self._detail_stack.setMinimumHeight(dpix(260))
        self._paths_splitter = splitter

        save_btn = QtWidgets.QPushButton(t("Save"))
        save_btn.setObjectName("save_btn")
        revert_btn = QtWidgets.QPushButton(t("Revert"))
        revert_btn.setObjectName("cancel_btn")
        save_btn.clicked.connect(self._on_save)
        revert_btn.clicked.connect(self._on_revert)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(revert_btn)

        paths_container = QtWidgets.QWidget()
        paths_layout = QtWidgets.QVBoxLayout(paths_container)
        paths_layout.setContentsMargins(0, 0, 0, 0)
        paths_layout.setSpacing(dpix(6))
        paths_layout.addWidget(self._paths_splitter, 1)
        paths_layout.addLayout(btn_layout)

        from .data_tab import DataTab

        self._data_tab = DataTab(self._dispatcher)
        self._data_tab.apply_requested.connect(self._apply_data_actions)

        self._tabs = QtWidgets.QTabWidget()
        self._tabs.addTab(_scrollable(paths_container), t("Paths"))
        self._tabs.addTab(_scrollable(self._data_tab), t("Data"))

        layout = QtWidgets.QVBoxLayout(self)
        p = dpix(6)
        layout.setContentsMargins(p, p, p, p)
        layout.setSpacing(p)
        layout.addWidget(self._tabs, 1)

        self._refresh_db_list()
        self._snapshot_all()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._did_auto_select_current_db:
            self._did_auto_select_current_db = True
            self._select_current_db()
        self._reread()  # hidden, the panel lives on: the Folder Tree may have added or ignored folders since

    def _reread(self):
        """Reads the databases in the background, then shows what changed; edits not saved stay as they are."""
        cancel = self._reread_slot.renew()

        def task():
            paths = {name: read_folder_settings(setting_db_path(name)) for name in list_setting_db_names()}
            self._dispatcher.invoke(lambda: cancel.is_cancelled() or self._show_reread(paths))

        self._dispatcher.post(task, cancel=cancel)

    def _show_reread(self, paths: dict[str, tuple[list[str], list[str], list[str]]]):
        paths = {name: lists for name, lists in paths.items() if name not in self._deleted_db_names}
        if self.has_changes() or paths == self._initial_paths:
            return
        self._initial_paths = paths
        self._detail_widget.reset(paths)
        self._fill_db_list(list(paths))

    def _select_current_db(self):
        name = getattr(InstanceRegistry.instance().get_host_window(), "database_name", None)
        if not name:
            return
        items = self._db_list.findItems(name, QtCore.Qt.MatchExactly)
        if items:
            self._db_list.setCurrentItem(items[0])

    def save_state(self) -> dict:
        state = {}
        for key, splitter in [
            ("paths_splitter", self._paths_splitter),
            ("detail_splitter", self._detail_widget.splitter),
            ("data_splitter", self._data_tab.splitter),
        ]:
            sizes = splitter.sizes()
            if any(sizes):
                state[key] = sizes
        return state

    def restore_state(self, state: dict):
        if "paths_splitter" in state:
            self._paths_splitter.setSizes(state["paths_splitter"])
        if "detail_splitter" in state:
            self._detail_widget.splitter.setSizes(state["detail_splitter"])
        if "data_splitter" in state:
            self._data_tab.splitter.setSizes(state["data_splitter"])

    def _snapshot_all(self):
        self._initial_paths.clear()
        for i in range(self._db_list.count()):
            name = self._db_list.item(i).text()
            self._initial_paths[name] = SettingDB(setting_db_path(name)).get_all_folder_settings()

    def _refresh_db_list(self):
        self._fill_db_list([name for name in list_setting_db_names() if name not in self._deleted_db_names])

    def _fill_db_list(self, names: list[str]):
        current = self._db_list.currentItem()
        current_name = current.text() if current else None
        self._db_list.clear()
        for name in names:
            self._db_list.addItem(name)
        if current_name and current_name in names:
            items = self._db_list.findItems(current_name, QtCore.Qt.MatchExactly)
            if items:
                self._db_list.setCurrentItem(items[0])
        elif names:
            self._db_list.setCurrentRow(0)

    def _on_db_selected(self, name: str):
        if not name:
            self._detail_stack.setCurrentWidget(self._empty_label)
            return
        first_read = self._detail_widget.load(name)
        if first_read:
            self._initial_paths[name] = first_read
        self._detail_stack.setCurrentWidget(self._detail_widget)

    def _add_database(self):
        text = InputDialog.get_text(
            t("Enter a name for the new database:"),
            title=t("Create Database"),
            buttons=(t("Create"), t("Cancel")),
            parent=self,
        )
        if text is None:
            return
        text = text.strip()
        if problem := database_name_problem(text):
            Notifier.warning(problem)
            return

        def _seed_and_start():
            create_database(text)

            def _on_done():
                self._deleted_db_names.discard(text)
                self._refresh_db_list()
                self._initial_paths[text] = ([], [], [])
                items = self._db_list.findItems(text, QtCore.Qt.MatchExactly)
                if items:
                    self._db_list.setCurrentItem(items[0])
                self._reread()  # one begun before the database was made does not know it

            self._dispatcher.invoke(_on_done)

        self._dispatcher.post(_seed_and_start)

    def _delete_database(self):
        current = self._db_list.currentItem()
        if not current:
            return
        db_name = current.text()
        if self._db_list.count() <= 1:
            return
        ret = ConfirmDialog.ask(
            f'Delete database "{db_name}"?\nThis cannot be undone.',
            title=t("Delete Database"),
            buttons=(t("Delete"), t("Cancel")),
            parent=self,
        )
        if ret != "Delete":
            return
        from ...qt.commands.binding.instance_registry import InstanceRegistry

        node = InstanceRegistry.instance().resolve_node()
        if node:
            delete_database(node, db_name)
            self._forget_database(db_name)
            return

        def _remove_db_files():
            deleted = all([delete_database_files(data_db_path(db_name)), delete_database_files(setting_db_path(db_name))])
            self._dispatcher.invoke(lambda: self._on_files_deleted(db_name, deleted))

        self._dispatcher.post(_remove_db_files)

    def _on_files_deleted(self, db_name: str, deleted: bool):
        if deleted:
            AppLogger.info(f"[Database] Deleted {db_name}")
            self._forget_database(db_name)
            return
        Notifier.warning(t("Could not delete database {name}", name=db_name), source=self, detail="Close the apps using it and try again.")
        self._refresh_db_list()

    def _forget_database(self, db_name: str):
        self._deleted_db_names.add(db_name)
        self._initial_paths.pop(db_name, None)
        self._detail_widget.forget(db_name)
        self._refresh_db_list()

    def has_changes(self) -> bool:
        return self._detail_widget.has_changes(self._initial_paths)

    def _on_save(self):
        if not self.has_changes():
            Notifier.info(t("No changes to save"))
            return
        changed = self._detail_widget.commit(self._initial_paths)
        self._initial_paths.update(changed)
        from ...qt.commands.binding.instance_registry import InstanceRegistry

        node = InstanceRegistry.instance().resolve_node()
        if node and changed:
            node.send("rescan", coalesce=True)
        self._reread()
        Notifier.info(f"Database settings saved ({len(changed)} changed)", source=self, detail=", ".join(sorted(changed)))

    def _on_revert(self):
        if not self.has_changes():
            return
        self._detail_widget.reset(self._initial_paths)
        current = self._db_list.currentItem()
        if current:
            self._detail_widget.load(current.text())

    def _apply_data_actions(self, actions: list[tuple[str, str, bool, bool]]):
        from ...core.db.recollect import Recollect

        sent = 0
        for db, collector, delete, re_collect in actions:
            sent += Recollect.reset(db_scope=[db], collector=collector, delete=delete, re_collect=re_collect)
        if not sent:
            return
        self._data_tab.clear_checks()
        AppLogger.info(f"[DatabaseManager] Sent data changes for {len(actions)} pairs")


class _DatabaseDetailWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._db_name = None
        self._buffers: dict[str, tuple[list[str], list[str], list[str]]] = {}

        self._source_list = QtWidgets.QListWidget()
        self._source_list.setMinimumHeight(dpix(50))
        self._source_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self._source_list.installEventFilter(self)
        self._source_list.itemDoubleClicked.connect(self._edit_source)
        add_src_btn = QtWidgets.QPushButton()
        add_src_btn.setIcon(themed_icon("plus"))
        add_src_btn.setObjectName("folder_add_btn")
        add_src_btn.setToolTip(t("Add Source Folder"))
        add_src_btn.clicked.connect(self._add_source)
        rm_src_btn = QtWidgets.QPushButton()
        rm_src_btn.setIcon(themed_icon("minus"))
        rm_src_btn.setObjectName("remove_btn")
        rm_src_btn.setToolTip(t("Remove Selected"))
        rm_src_btn.clicked.connect(self._remove_source)

        src_btn_layout = QtWidgets.QHBoxLayout()
        src_btn_layout.addStretch()
        src_btn_layout.addWidget(add_src_btn)
        src_btn_layout.addWidget(rm_src_btn)

        src_group = QtWidgets.QGroupBox(t("Source Folders"))
        src_layout = QtWidgets.QVBoxLayout(src_group)
        src_layout.addWidget(self._source_list)
        src_layout.addLayout(src_btn_layout)

        self._ignore_list = QtWidgets.QListWidget()
        self._ignore_list.setMinimumHeight(dpix(50))
        self._ignore_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self._ignore_list.installEventFilter(self)
        self._ignore_list.itemDoubleClicked.connect(self._edit_ignore)
        add_ign_btn = QtWidgets.QPushButton()
        add_ign_btn.setIcon(themed_icon("plus"))
        add_ign_btn.setObjectName("folder_add_btn")
        add_ign_btn.setToolTip(t("Add Ignore Folder"))
        add_ign_btn.clicked.connect(self._add_ignore)
        rm_ign_btn = QtWidgets.QPushButton()
        rm_ign_btn.setIcon(themed_icon("minus"))
        rm_ign_btn.setObjectName("remove_btn")
        rm_ign_btn.setToolTip(t("Remove Selected"))
        rm_ign_btn.clicked.connect(self._remove_ignore)

        ign_btn_layout = QtWidgets.QHBoxLayout()
        ign_btn_layout.addStretch()
        ign_btn_layout.addWidget(add_ign_btn)
        ign_btn_layout.addWidget(rm_ign_btn)

        ign_group = QtWidgets.QGroupBox(t("Ignored Folders"))
        ign_layout = QtWidgets.QVBoxLayout(ign_group)
        ign_layout.addWidget(self._ignore_list)
        ign_layout.addLayout(ign_btn_layout)

        self._ignore_pattern_list = QtWidgets.QListWidget()
        self._ignore_pattern_list.setMinimumHeight(dpix(50))
        self._ignore_pattern_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self._ignore_pattern_list.installEventFilter(self)
        self._ignore_pattern_list.itemDoubleClicked.connect(self._edit_ignore_pattern)
        add_ign_pattern_btn = QtWidgets.QPushButton()
        add_ign_pattern_btn.setIcon(themed_icon("plus"))
        add_ign_pattern_btn.setObjectName("folder_add_btn")
        add_ign_pattern_btn.setToolTip(t("Add Ignore Pattern"))
        add_ign_pattern_btn.clicked.connect(self._add_ignore_pattern)
        rm_ign_pattern_btn = QtWidgets.QPushButton()
        rm_ign_pattern_btn.setIcon(themed_icon("minus"))
        rm_ign_pattern_btn.setObjectName("remove_btn")
        rm_ign_pattern_btn.setToolTip(t("Remove Selected"))
        rm_ign_pattern_btn.clicked.connect(self._remove_ignore_pattern)

        ign_pattern_btn_layout = QtWidgets.QHBoxLayout()
        ign_pattern_btn_layout.addStretch()
        ign_pattern_btn_layout.addWidget(add_ign_pattern_btn)
        ign_pattern_btn_layout.addWidget(rm_ign_pattern_btn)

        ign_pattern_group = QtWidgets.QGroupBox(t("Ignore Patterns"))
        ign_pattern_layout = QtWidgets.QVBoxLayout(ign_pattern_group)
        ign_pattern_layout.addWidget(self._ignore_pattern_list)
        ign_pattern_layout.addLayout(ign_pattern_btn_layout)

        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        self.splitter.addWidget(src_group)
        self.splitter.addWidget(ign_group)
        self.splitter.addWidget(ign_pattern_group)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 1)
        self.splitter.setChildrenCollapsible(False)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(_scrollable(self.splitter))

    def _save_current_to_buffer(self):
        if self._db_name:
            sources = [self._source_list.item(i).text() for i in range(self._source_list.count())]
            ignores = [self._ignore_list.item(i).text() for i in range(self._ignore_list.count())]
            ignore_patterns = [self._ignore_pattern_list.item(i).text() for i in range(self._ignore_pattern_list.count())]
            self._buffers[self._db_name] = (sources, ignores, ignore_patterns)

    def load(self, db_name: str) -> tuple[list[str], list[str], list[str]] | None:
        """Shows the lists of the database; returns them when they were read from it now, for the first time."""
        self._save_current_to_buffer()
        self._db_name = db_name
        first_read = None
        if db_name not in self._buffers:
            first_read = self._buffers[db_name] = SettingDB(setting_db_path(db_name)).get_all_folder_settings()
        sources, ignores, ignore_patterns = self._buffers[db_name]
        self._source_list.clear()
        for path in sources:
            self._source_list.addItem(path)
        self._ignore_list.clear()
        for path in ignores:
            self._ignore_list.addItem(path)
        self._ignore_pattern_list.clear()
        for pattern in ignore_patterns:
            self._ignore_pattern_list.addItem(pattern)
        return first_read

    def forget(self, db_name: str):
        self._buffers.pop(db_name, None)
        if self._db_name == db_name:
            self._db_name = None

    def has_changes(self, initial_paths: dict[str, tuple[list[str], list[str], list[str]]]) -> bool:
        self._save_current_to_buffer()
        for name, (buf_src, buf_ign, buf_ign_patterns) in self._buffers.items():
            initial = initial_paths.get(name, ([], [], []))
            if buf_src != initial[0] or buf_ign != initial[1] or buf_ign_patterns != initial[2]:
                return True
        return False

    def commit(self, initial_paths: dict[str, tuple[list[str], list[str], list[str]]]) -> dict[str, tuple[list[str], list[str], list[str]]]:
        """Writes what was changed since `initial_paths`; returns the lists of each database written."""
        self._save_current_to_buffer()
        existing = set(list_setting_db_names())
        changed = {}
        for name, (buf_src, buf_ign, buf_ign_patterns) in self._buffers.items():
            initial = initial_paths.get(name, ([], [], []))
            if name not in existing:
                AppLogger.warning(f"[DatabaseManager] Skipped saving paths for {name}: the database no longer exists")
                continue
            if buf_src == initial[0] and buf_ign == initial[1] and buf_ign_patterns == initial[2]:
                continue
            sdb = SettingDB(setting_db_path(name))
            if buf_src != initial[0]:
                sdb.apply_parent_folder_changes(initial[0], buf_src)
            if buf_ign != initial[1]:
                sdb.apply_ignore_folder_changes(initial[1], buf_ign)
            if buf_ign_patterns != initial[2]:
                sdb.apply_ignore_pattern_changes(initial[2], buf_ign_patterns)
            changed[name] = (list(buf_src), list(buf_ign), list(buf_ign_patterns))
        return changed

    def reset(self, initial_paths: dict[str, tuple[list[str], list[str], list[str]]]):
        self._db_name = None
        self._buffers = {name: (list(sources), list(ignores), list(ignore_patterns)) for name, (sources, ignores, ignore_patterns) in initial_paths.items()}

    @staticmethod
    def _add_unique_item(list_widget: QtWidgets.QListWidget, value: str):
        existing = {list_widget.item(i).text() for i in range(list_widget.count())}
        if value not in existing:
            list_widget.addItem(value)

    @staticmethod
    def _set_unique_item_text(list_widget: QtWidgets.QListWidget, item: QtWidgets.QListWidgetItem, value: str):
        existing = {list_widget.item(i).text() for i in range(list_widget.count()) if list_widget.item(i) is not item}
        if value not in existing:
            item.setText(value)

    def _pick_folder_for_list(self, list_widget: QtWidgets.QListWidget, kind: str, item: QtWidgets.QListWidgetItem | None = None):
        if not self._db_name:
            return
        current = item.text() if item else ""
        verb, preposition = ("Edit", "in") if item else ("Add", "to")
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self,
            f'{verb} {kind} Folder {preposition} "{self._db_name}"',
            current,
        )
        if not folder or folder == current:
            return
        if item:
            self._set_unique_item_text(list_widget, item, folder)
        else:
            self._add_unique_item(list_widget, folder)

    def _pick_pattern_for_list(self, item: QtWidgets.QListWidgetItem | None = None):
        if not self._db_name:
            return
        current = item.text() if item else ""
        prompt = t("Edit ignore pattern (e.g. *cache*, *.tmp):") if item else t("Add a pattern to ignore (e.g. *cache*, *.tmp):")
        title_verb = t("Edit Ignore Pattern") if item else t("Add Ignore Pattern")
        pattern = InputDialog.get_text(
            prompt,
            title=f'{title_verb} - "{self._db_name}"',
            parent=self,
            default=current,
        )
        if pattern is None:
            return
        pattern = pattern.strip()
        if not pattern or pattern == current:
            return
        if item:
            self._set_unique_item_text(self._ignore_pattern_list, item, pattern)
        else:
            self._add_unique_item(self._ignore_pattern_list, pattern)

    def _add_source(self):
        self._pick_folder_for_list(self._source_list, "Source")

    def _remove_source(self):
        for item in self._source_list.selectedItems():
            self._source_list.takeItem(self._source_list.row(item))

    def _edit_source(self, item: QtWidgets.QListWidgetItem):
        self._pick_folder_for_list(self._source_list, "Source", item)

    def _add_ignore(self):
        self._pick_folder_for_list(self._ignore_list, "Ignore")

    def _remove_ignore(self):
        for item in self._ignore_list.selectedItems():
            self._ignore_list.takeItem(self._ignore_list.row(item))

    def _edit_ignore(self, item: QtWidgets.QListWidgetItem):
        self._pick_folder_for_list(self._ignore_list, "Ignore", item)

    def _add_ignore_pattern(self):
        self._pick_pattern_for_list()

    def _remove_ignore_pattern(self):
        for item in self._ignore_pattern_list.selectedItems():
            self._ignore_pattern_list.takeItem(self._ignore_pattern_list.row(item))

    def _edit_ignore_pattern(self, item: QtWidgets.QListWidgetItem):
        self._pick_pattern_for_list(item)

    def eventFilter(self, obj, event):
        if event.type() != QtCore.QEvent.KeyPress:
            return super().eventFilter(obj, event)
        if obj not in (self._source_list, self._ignore_list, self._ignore_pattern_list):
            return super().eventFilter(obj, event)
        if event.matches(QtGui.QKeySequence.Paste):
            self._paste_paths(obj, require_dir=obj is not self._ignore_pattern_list)
            return True
        if event.matches(QtGui.QKeySequence.Copy):
            self._copy_paths(obj)
            return True
        return super().eventFilter(obj, event)

    def _paste_paths(self, list_widget: QtWidgets.QListWidget, require_dir: bool = True):
        clipboard = QtWidgets.QApplication.clipboard()
        text = clipboard.text()
        if not text:
            return
        existing = {list_widget.item(i).text() for i in range(list_widget.count())}
        for line in text.replace(";", "\n").splitlines():
            path = line.strip()
            if not path:
                continue
            if require_dir:
                if not os.path.isdir(path):
                    continue
                path = normalize_path(path)
            if path in existing:
                continue
            list_widget.addItem(path)
            existing.add(path)

    def _copy_paths(self, list_widget: QtWidgets.QListWidget):
        selected = [item.text() for item in list_widget.selectedItems()]
        if selected:
            QtWidgets.QApplication.clipboard().setText("\n".join(selected))


class DatabaseManagerPlugin(BasePanelPlugin):
    NAME = "database_manager"
    DISPLAY_NAME = "Database Manager"
    CLOSABLE = True
    PRIORITY = 0
    SOURCE = "Builtin"
    STANDALONE_AVAILABLE = True
    STANDALONE_SIZE = (500, 700)

    def create_widget(self):
        return self.keep_ui_state(DatabaseManagerWidget())
