from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from ..rename_sources import NameSource
from ...qt.theme import ThemeManager
from ...qt.common.icon_engine import themed_icon
from ...qt.transfer.paste import rename_files_with_ui
from ...qt.common.dispatcher import CancelSlot, Dispatcher
from ...qt.common.notifier import Notifier
from ...qt.common.rate_limit import qt_debounce, qt_throttle
from ...qt.common.thread import utility_pool
from ...qt.common.geometry import screen_geometry_for
from ...qt.widgets.dialogs import BaseDialog
from ...qt.widgets.popup import PopupBase
from ...core.common.formatting import natural_key
from ...qt.common.dpi import dpix
from ...core.logs import AppLogger
from ...core.common.paths import safe_is_file
from ...core.platform.file_operations import CANCELLED
from ...core.db.path_values import fetch_path_values
from .engine import ExtSource, PreviewCancelled, RenameColumn, RenameEngine, RenameResult, file_key
from .overlay import ThumbnailOverlay
from .layout import OrientedSplitter, DIRECTIONS, DIRECTION_ICONS
from .popup import ColumnSettingsPopup
from .table import PreviewModel, SegmentModel, PreviewDelegate, SyncedView, ColorSet
from ...plugin.grid.thumbnail_loader import ThumbnailLoader
from ...plugin.rename.handler import rename_source_registry
from ...plugin.panel.base import BasePanelPlugin
from ...core.lang.manager import t
from ...qt.commands.bridge import ActionKit, Context, Menu
from ...qt.commands.binding.instance_registry import InstanceRegistry

TIMESTAMP_KEYS = ("modified", "created")
UPDATE_RANK = {"apply": 0, "refresh": 1, "rebuild": 2}


def read_metadata(db_path, paths: list[Path]) -> dict[str, dict[str, str]]:
    keys = [file_key(p) for p in paths]
    metadata = {path: {key: value.text for key, value in entry.items()} for path, entry in fetch_path_values(db_path, keys).items()} if db_path else {}
    for path, key in zip(paths, keys):
        if all(k in metadata.get(key, {}) for k in TIMESTAMP_KEYS):
            continue
        try:
            st = os.stat(path)
        except OSError:
            continue
        entry = metadata.setdefault(key, {})
        entry.setdefault("modified", str(st.st_mtime))
        entry.setdefault("created", str(st.st_ctime))
    return metadata


class BatchRenameWidget(QtWidgets.QWidget):
    THUMB_CACHE_LIMIT = 200
    THUMB_RESOLUTIONS = (256, 512, 1024, 2048, 4096)
    REFRESH_DELAY_MS = 120

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dispatcher = Dispatcher(pool=utility_pool)
        self._load_slot = CancelSlot()
        self._refresh_slot = CancelSlot()
        self._thumb_visible: set[int] = set()

        self._files: list[Path] = []
        self._sequence: list[Path] = []
        self._row_paths: list[Path] = []
        self._row_keys: list[str] = []
        self._renames_not_yet_shown: dict[str, str] = {}
        self._results: list[RenameResult] = []
        self._regex_errors: list[str] = []
        self._db_path: Any = None
        self._metadata: dict[str, dict[str, str]] = {}

        self._columns: list[RenameColumn] = [RenameColumn(NameSource())]
        self._ext_column = RenameColumn(ExtSource())
        self._source_settings: dict[str, dict] = {}
        self._popup: ColumnSettingsPopup | None = None
        self._popup_request_id = 0
        self._syncing_scroll = False
        self._syncing_selection = False
        self._applying = False
        self._pending_update: tuple[str, Any] | None = None
        self._pending_update_scheduled = False
        self._selected_row = -1
        self._pending_select_rows: list[int] | None = None
        self._thumb_resolution = 512
        self._thumbs = ThumbnailLoader(lambda _path: self._refresh_overlays(), size=self._thumb_resolution, cache_limit=self.THUMB_CACHE_LIMIT, dispatcher=self._dispatcher)
        self._scroll_sync_enabled = True
        self._display_offset = 0
        self._thumb_settings_popup: PopupBase | None = None
        p = ThemeManager.instance().palette
        self._p = p

        self._mono = QtGui.QFont("Consolas")
        self._mono.setStyleHint(QtGui.QFont.Monospace)
        self._mono.setPixelSize(dpix(12))

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._stack = QtWidgets.QStackedWidget()
        root.addWidget(self._stack)

        self._empty_page = self._build_empty_page(p)
        self._stack.addWidget(self._empty_page)

        self._rename_page = QtWidgets.QWidget()
        self._rename_page.setStyleSheet(f"background: {p.bg_primary};")
        rename_lay = QtWidgets.QVBoxLayout(self._rename_page)
        rename_lay.setContentsMargins(dpix(8), dpix(8), dpix(8), dpix(8))
        rename_lay.setSpacing(dpix(6))

        self._title = QtWidgets.QLabel(self._title_text())
        self._title.setStyleSheet(f"color: {p.text_primary}; font-size: {dpix(13)}px; font-weight: bold;")
        rename_lay.addWidget(self._title)

        self._init_segment_table()
        self._init_preview_table()

        self._split = OrientedSplitter(self._inner_split, self._seg_frame, "TB", parent=self._rename_page)
        self._split.setStretchFactor(0, 1)
        self._split.setStretchFactor(1, 1)
        self._splitters = {"outer": self._split, "inner": self._inner_split}
        rename_lay.addWidget(self._split, stretch=1)

        self._connect_view_sync()
        self._init_bottom_bar(rename_lay)

        self._stack.addWidget(self._rename_page)
        self._stack.setCurrentWidget(self._empty_page)

        self.setAcceptDrops(True)
        self.destroyed.connect(lambda: self._cancel_all_pending())

    def dragEnterEvent(self, event: QtGui.QDragEnterEvent):
        mime = event.mimeData()
        if mime and mime.hasUrls() and any(url.isLocalFile() for url in mime.urls()):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QtGui.QDragMoveEvent):
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def dropEvent(self, event: QtGui.QDropEvent):
        mime = event.mimeData()
        if not mime or not mime.hasUrls():
            return
        paths = [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile()]
        paths = [p for p in paths if safe_is_file(p)]
        if not paths:
            return
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        self.add_files(paths, db_path=getattr(InstanceRegistry.instance().get_host_window(), "database_path", None))

    def _build_empty_page(self, p):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setAlignment(Qt.AlignCenter)
        msg = QtWidgets.QLabel(t("Select files and run Batch Renamer\nor drop files here"))
        msg.setStyleSheet(f"color: {p.text_muted}; font-size: {dpix(13)}px;")
        msg.setAlignment(Qt.AlignCenter)
        lay.addWidget(msg)
        return page

    def set_files(self, paths: list[Path], db_path: Any = None):
        self._cancel_all_pending()
        self._db_path = db_path
        self._files = list(paths)
        self._sequence = list(self._files)
        self._metadata = {}
        self._thumbs.clear()
        self._thumb_visible.clear()
        self._reset_columns()
        self._title.setText(self._title_text())
        self._stack.setCurrentWidget(self._rename_page)
        self._rebuild()
        self._load_metadata()

    def add_files(self, paths: list[Path], db_path: Any = None):
        if not self._files or db_path != self._db_path:
            self.set_files(paths, db_path)
            return
        existing = {file_key(p) for p in self._files}
        new_paths = [p for p in paths if file_key(p) not in existing]
        if not new_paths:
            return
        self._files.extend(new_paths)
        self._sequence = list(self._files)
        self._title.setText(self._title_text())
        self._rebuild()
        self._load_metadata()

    def remove_files(self, paths: list[Path]):
        self._exclude({file_key(p) for p in paths})

    def reset(self):
        self._cancel_all_pending()
        self._files.clear()
        self._sequence.clear()
        self._row_paths.clear()
        self._row_keys.clear()
        self._db_path = None
        self._metadata.clear()
        self._results.clear()
        self._regex_errors.clear()
        self._thumbs.clear()
        self._thumb_visible.clear()
        self._reset_columns()
        self._close_popup()
        self._stack.setCurrentWidget(self._empty_page)

    def _cancel_all_pending(self):
        self._load_slot.cancel()
        self._refresh_slot.cancel()
        self._thumbs.cancel_all()
        self._pending_update = None
        self._pending_update_scheduled = False

    def save_state(self) -> dict[str, Any]:
        self._remember_source_settings()
        return {
            "source_defaults": dict(self._source_settings),
            "row_opacity": self._opacity_sliders["row"].value(),
            "sel_opacity": self._opacity_sliders["sel"].value(),
            "row_thumb_fit_mode": self._overlays["row"].fit_mode,
            "sel_thumb_fit_mode": self._overlays["sel"].fit_mode,
            "preview_row_ratio": self._preview_row_height_slider.value(),
            "scroll_sync_enabled": self._scroll_sync_enabled,
            "thumb_resolution": self._thumb_resolution,
            "outer_dir": self._split.direction,
            "outer_sizes": self._split.ordered_sizes(),
            "inner_dir": self._inner_split.direction,
            "inner_sizes": self._inner_split.ordered_sizes(),
        }

    def restore_state(self, state: dict[str, Any]):
        self._source_settings = dict(state.get("source_defaults", {}))
        for side in ("row", "sel"):
            if f"{side}_opacity" in state:
                self._opacity_sliders[side].setValue(state[f"{side}_opacity"])
            if f"{side}_thumb_fit_mode" in state:
                self._set_thumb_fit_mode(side, state[f"{side}_thumb_fit_mode"])
        if "preview_row_ratio" in state:
            self._preview_row_height_slider.setValue(state["preview_row_ratio"])
        if "scroll_sync_enabled" in state:
            self._scroll_sync_check.setChecked(bool(state["scroll_sync_enabled"]))
        if state.get("thumb_resolution") in self.THUMB_RESOLUTIONS:
            self._thumb_res_slider.setValue(self.THUMB_RESOLUTIONS.index(state["thumb_resolution"]))
        for scope, splitter in self._splitters.items():
            if state.get(f"{scope}_dir"):
                self._set_split_direction(scope, state[f"{scope}_dir"])
            if state.get(f"{scope}_sizes"):
                splitter.apply_ordered_sizes(state[f"{scope}_sizes"])
        self._apply_preview_row_height()

    def _frame_stylesheet(self):
        p = self._p
        return f"QFrame {{ background: {p.bg_primary}; border: 1px solid {p.border_default}; border-radius: {dpix(4)}px; }}"

    def _selected_item_stylesheet(self):
        p = self._p
        return f"QTableView::item:selected {{ background: {p.accent}; color: {p.accent_text}; }}"

    def _header_stylesheet(self, bg, fg, *, bold=False, border_right=False):
        p = self._p
        borders = f"border-bottom: 1px solid {p.border_default}; "
        if border_right:
            borders = f"border-right: 1px solid {p.border_subtle}; " + borders
        weight = "font-weight: bold; " if bold else ""
        return (
            f"QHeaderView::section {{ background: {bg}; "
            f"color: {fg}; border: none; {borders}"
            f"font-size: {dpix(11)}px; {weight}"
            f"padding: 0 {dpix(4)}px; }}"
            f"QHeaderView::section:hover {{ background: {p.bg_hover}; }}"
        )

    def _init_preview_table(self):
        p = self._p
        self._preview_model = PreviewModel(self)
        colors = ColorSet(p, self._mono)
        self._preview_model.set_colors(colors)
        self._seg_model.set_colors(colors)

        self._orig_view = self._build_preview_view(visible_column=0)
        self._result_view = self._build_preview_view(visible_column=1)
        self._preview_views = (self._orig_view, self._result_view)
        self._view_column = {self._orig_view: 0, self._result_view: 1, self._seg_table: 0}
        for view in self._preview_views:
            view.verticalHeader().setDefaultSectionSize(dpix(20))

        self._inner_split = OrientedSplitter(self._wrap_in_frame(self._orig_view), self._wrap_in_frame(self._result_view), "LR", parent=self._rename_page)

        self._overlays = {
            "row": ThumbnailOverlay(self, self._orig_view, ThumbnailOverlay.ROLE_ROW, 0, parent=self._orig_view.viewport()),
            "sel": ThumbnailOverlay(self, self._result_view, ThumbnailOverlay.ROLE_SEL, 1, parent=self._result_view.viewport()),
        }
        self._overlay_for_viewport = {self._orig_view.viewport(): self._overlays["row"], self._result_view.viewport(): self._overlays["sel"]}
        for viewport, overlay in self._overlay_for_viewport.items():
            overlay.raise_()
            viewport.installEventFilter(self)

    def _wrap_in_frame(self, view):
        frame = QtWidgets.QFrame()
        frame.setStyleSheet(self._frame_stylesheet())
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(view)
        return frame

    def _build_preview_view(self, visible_column):
        p = self._p
        view = SyncedView(row_wheel=True, parent=self)
        view.setModel(self._preview_model)
        view.setColumnHidden(1 - visible_column, True)
        view.setFont(self._mono)
        view.setShowGrid(False)
        view.verticalHeader().setVisible(False)
        view.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        view.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        view.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        view.setFocusPolicy(Qt.StrongFocus)
        view.setAutoScroll(False)
        view.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        header = view.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        header.setFixedHeight(dpix(22))
        header.setSectionsClickable(True)
        header.setHighlightSections(False)
        header.setStyleSheet(self._header_stylesheet(p.bg_secondary, p.text_muted))
        view.setStyleSheet(
            f"QTableView {{ background: {p.bg_primary}; border: none; color: {p.text_primary}; }}QTableView::item {{ padding: 0 {dpix(4)}px; border: none; }}" + self._selected_item_stylesheet()
        )
        view.setItemDelegate(PreviewDelegate(p.border_subtle, view))
        return view

    def _init_segment_table(self):
        p = self._p
        self._seg_table = SyncedView(parent=self, vertical_tab_navigation=True)
        self._seg_model = SegmentModel(self)
        self._seg_table.setModel(self._seg_model)

        self._seg_table.setFont(self._mono)
        self._seg_table.setShowGrid(True)
        self._seg_table.verticalHeader().setVisible(False)
        self._seg_table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self._seg_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectItems)
        self._seg_table.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked | QtWidgets.QAbstractItemView.EditKeyPressed)
        self._seg_table.setFocusPolicy(Qt.ClickFocus)
        self._seg_table.setAutoScroll(False)
        self._seg_table.verticalHeader().setDefaultSectionSize(dpix(20))
        self._seg_table.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerItem)
        self._seg_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._seg_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        sh = self._seg_table.horizontalHeader()
        sh.setFixedHeight(dpix(24))
        sh.setSectionsClickable(True)
        sh.setHighlightSections(False)
        sh.setMinimumSectionSize(dpix(16))
        sh.sectionClicked.connect(self._on_seg_header_click)
        sh.setStyleSheet(self._header_stylesheet(p.bg_elevated, p.text_primary, bold=True, border_right=True))
        self._seg_table.setStyleSheet(
            f"QTableView {{ background: {p.bg_primary}; "
            f"gridline-color: {p.border_subtle}; border: none; "
            f"color: {p.text_primary}; }}"
            f"QTableView::item {{ padding: 0 {dpix(2)}px; }}" + self._selected_item_stylesheet()
        )
        self._seg_frame = self._wrap_in_frame(self._seg_table)

    def _connect_view_sync(self):
        for view in (*self._preview_views, self._seg_table):
            view.selectionModel().selectionChanged.connect(lambda _s, _d, src=view: self._on_selection(src))
            view.setContextMenuPolicy(Qt.CustomContextMenu)
            view.customContextMenuRequested.connect(lambda pos, src=view: self._on_row_context(src, pos))
            view.rows_reordered.connect(self._reorder_rows)
        for view in self._preview_views:
            view.verticalScrollBar().valueChanged.connect(lambda _v, src=view: self._sync_preview_scroll(src))
        self._seg_table.verticalScrollBar().valueChanged.connect(self._sync_from_seg)
        self._seg_model.dataChanged.connect(self._on_seg_data_changed)
        self._seg_table.doubleClicked.connect(self._on_seg_dblclick)
        self._seg_table.editing_finished.connect(self._schedule_pending_update)

    def _init_bottom_bar(self, root):
        p = self._p
        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(0, dpix(2), 0, 0)

        self._thumb_settings_content = self._build_thumb_settings_content()

        gear_btn = QtWidgets.QToolButton()
        gear_btn.setIcon(themed_icon("gear_small"))
        gear_btn.setIconSize(QtCore.QSize(dpix(16), dpix(16)))
        gear_btn.setCursor(Qt.PointingHandCursor)
        gear_btn.setToolTip(t("Thumbnail settings"))
        gear_btn.setStyleSheet(self._tool_button_stylesheet())
        gear_btn.clicked.connect(self._toggle_thumb_settings_popup)
        self._thumb_settings_btn = gear_btn
        bar.addWidget(gear_btn)
        bar.addSpacing(dpix(4))

        self._status = QtWidgets.QLabel()
        self._status.setStyleSheet(f"color: {p.text_muted}; font-size: {dpix(11)}px;")
        self._status.installEventFilter(self)
        bar.addWidget(self._status)

        bar.addSpacing(dpix(8))
        reorder_hint = QtWidgets.QLabel(t("Middle-drag to reorder"))
        reorder_hint.setStyleSheet(f"color: {p.text_muted}; font-size: {dpix(10)}px;")
        bar.addWidget(reorder_hint)
        bar.addStretch(1)

        self._rename_btn = QtWidgets.QPushButton(t("Rename"))
        self._rename_btn.setStyleSheet(
            f"QPushButton {{ background: {p.accent}; color: {p.accent_text}; "
            f"border: none; border-radius: {dpix(4)}px; "
            f"padding: {dpix(5)}px {dpix(16)}px; font-size: {dpix(12)}px; }}"
            f"QPushButton:hover {{ background: {p.accent}cc; }}"
            f"QPushButton:disabled {{ background: {p.bg_hover}; color: {p.text_muted}; }}"
        )
        self._rename_btn.clicked.connect(self._execute)
        bar.addWidget(self._rename_btn)

        root.addLayout(bar)

    def _tool_button_stylesheet(self, *, checkable=False, padded=True):
        p = self._p
        checked = f"QToolButton:checked {{ background: {p.bg_hover}; border-color: {p.text_accent}; }}" if checkable else ""
        padding = f"padding: {dpix(3)}px; " if padded else ""
        return (
            f"QToolButton {{ background: {p.bg_secondary}; color: {p.text_primary}; "
            f"border: 1px solid {p.border_default}; border-radius: {dpix(2)}px; "
            f"{padding}}}"
            f"QToolButton:hover {{ background: {p.bg_hover}; }}{checked}"
        )

    def _build_thumb_settings_content(self):
        p = self._p
        slider_ss = (
            f"QSlider::groove:horizontal {{ background: {p.bg_hover}; "
            f"height: {dpix(4)}px; border-radius: {dpix(2)}px; }}"
            f"QSlider::handle:horizontal {{ background: {p.text_muted}; "
            f"width: {dpix(10)}px; margin: -{dpix(3)}px 0; "
            f"border-radius: {dpix(5)}px; }}"
        )

        def make_slider(tooltip, on_changed, value=20, minimum=0, maximum=100):
            slider = QtWidgets.QSlider(Qt.Horizontal)
            slider.setRange(minimum, maximum)
            slider.setValue(value)
            slider.setMinimumWidth(dpix(120))
            slider.setToolTip(t(tooltip))
            slider.setStyleSheet(slider_ss)
            slider.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            slider.valueChanged.connect(on_changed)
            return slider

        def label(text):
            lbl = QtWidgets.QLabel(t(text))
            lbl.setStyleSheet(f"color: {p.text_muted}; font-size: {dpix(11)}px;")
            return lbl

        content = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(content)
        grid.setContentsMargins(dpix(8), dpix(6), dpix(8), dpix(6))
        grid.setHorizontalSpacing(dpix(6))
        grid.setVerticalSpacing(dpix(6))

        self._fit_buttons: dict[str, QtWidgets.QToolButton] = {}
        self._opacity_sliders: dict[str, QtWidgets.QSlider] = {}
        for row, (side, text, tooltip) in enumerate([("row", "Original", "Row thumbnail opacity"), ("sel", "Result", "Selected thumbnail opacity")]):
            self._fit_buttons[side] = self._create_thumb_fit_button(side)
            self._apply_thumb_fit_button(side)
            self._opacity_sliders[side] = make_slider(tooltip, lambda v, s=side: self._overlays[s].set_opacity(v / 100.0))
            grid.addWidget(label(text), row, 0)
            grid.addWidget(self._fit_buttons[side], row, 1)
            grid.addWidget(self._opacity_sliders[side], row, 2)

        self._preview_row_height_slider = make_slider("Preview row height", lambda _v: self._apply_preview_row_height(), value=0, minimum=0, maximum=200)
        grid.addWidget(label("Preview row height"), 2, 0)
        grid.addWidget(self._preview_row_height_slider, 2, 2)

        self._direction_buttons: dict[str, dict[str, QtWidgets.QToolButton]] = {}
        grid.addWidget(label("Panel layout"), 3, 0)
        grid.addWidget(self._create_direction_selector("outer"), 3, 2)
        grid.addWidget(label("Preview layout"), 4, 0)
        grid.addWidget(self._create_direction_selector("inner"), 4, 2)

        self._scroll_sync_check = QtWidgets.QCheckBox()
        self._scroll_sync_check.setChecked(self._scroll_sync_enabled)
        self._scroll_sync_check.setCursor(Qt.PointingHandCursor)
        self._scroll_sync_check.setStyleSheet(f"QCheckBox {{ color: {p.text_muted}; font-size: {dpix(11)}px; }}")
        self._scroll_sync_check.toggled.connect(self._on_scroll_sync_toggled)
        grid.addWidget(label("Sync scroll with editor"), 5, 0)
        grid.addWidget(self._scroll_sync_check, 5, 2)

        self._thumb_res_slider = make_slider(
            "Thumbnail load resolution",
            self._on_thumb_resolution_changed,
            value=self.THUMB_RESOLUTIONS.index(self._thumb_resolution),
            minimum=0,
            maximum=len(self.THUMB_RESOLUTIONS) - 1,
        )
        self._thumb_res_slider.setSingleStep(1)
        self._thumb_res_slider.setPageStep(1)
        self._thumb_res_value = label(f"{self._thumb_resolution}px")
        res_holder = QtWidgets.QWidget()
        res_row = QtWidgets.QHBoxLayout(res_holder)
        res_row.setContentsMargins(0, 0, 0, 0)
        res_row.setSpacing(dpix(6))
        res_row.addWidget(self._thumb_res_slider, 1)
        res_row.addWidget(self._thumb_res_value)
        grid.addWidget(label("Thumbnail resolution"), 6, 0)
        grid.addWidget(res_holder, 6, 2)
        return content

    def _create_direction_selector(self, scope: str):
        holder = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(dpix(4))
        group = QtWidgets.QButtonGroup(holder)
        group.setExclusive(True)
        current = "TB" if scope == "outer" else "LR"
        buttons = {}
        for token in DIRECTIONS:
            button = QtWidgets.QToolButton()
            button.setCheckable(True)
            button.setIconSize(QtCore.QSize(dpix(16), dpix(16)))
            button.setIcon(themed_icon(DIRECTION_ICONS[token], margin=0.0))
            button.setCursor(Qt.PointingHandCursor)
            button.setChecked(token == current)
            button.setStyleSheet(self._tool_button_stylesheet(checkable=True))
            button.clicked.connect(lambda _c, s=scope, tk=token: self._set_split_direction(s, tk))
            group.addButton(button)
            row.addWidget(button)
            buttons[token] = button
        row.addStretch(1)
        self._direction_buttons[scope] = buttons
        return holder

    def _set_split_direction(self, scope: str, token: str):
        splitter = self._splitters[scope]
        splitter.set_direction(token)
        for tk, button in self._direction_buttons[scope].items():
            old = button.blockSignals(True)
            button.setChecked(tk == splitter.direction)
            button.blockSignals(old)
        self._refresh_overlays()

    def _toggle_thumb_settings_popup(self):
        popup = self._thumb_settings_popup
        if popup is not None and popup.isVisible():
            popup.close()
            return
        if popup is None:
            popup = PopupBase(self)
            p = self._p
            popup.setStyleSheet(f"PopupBase {{ background: {p.bg_elevated}; border: 1px solid {p.border_default}; border-radius: {dpix(6)}px; }}")
            QtWidgets.QVBoxLayout(popup).setContentsMargins(0, 0, 0, 0)
            popup.set_content_widget(self._thumb_settings_content)
            self._thumb_settings_popup = popup
        popup.show_below(self._thumb_settings_btn, align=Qt.AlignRight)

    def _create_thumb_fit_button(self, side: str):
        button = QtWidgets.QToolButton()
        button.setCheckable(True)
        button.setIconSize(QtCore.QSize(dpix(14), dpix(14)))
        button.setCursor(Qt.PointingHandCursor)
        button.setStyleSheet(self._tool_button_stylesheet(checkable=True, padded=False))
        button.toggled.connect(lambda checked, s=side: self._set_thumb_fit_mode(s, ThumbnailOverlay.FIT_CONTAIN if checked else ThumbnailOverlay.FIT_COVER))
        return button

    def _set_thumb_fit_mode(self, side, fit_mode):
        self._overlays[side].set_fit_mode(fit_mode)
        self._apply_thumb_fit_button(side)

    def _apply_thumb_fit_button(self, side):
        button = self._fit_buttons[side]
        contain = self._overlays[side].fit_mode == ThumbnailOverlay.FIT_CONTAIN
        prefix = t("Left thumbnail fit") if side == "row" else t("Right thumbnail fit")
        old = button.blockSignals(True)
        button.setChecked(contain)
        button.setIcon(themed_icon("fit_contain" if contain else "fit_cover", margin=0.04))
        button.setToolTip(f"{prefix}: {t('Contain') if contain else t('Cover')}")
        button.blockSignals(old)

    def _new_source(self, src_cls):
        source = src_cls()
        settings = self._source_settings.get(source.NAME)
        if settings:
            source.load_settings(settings)
        return source

    def _remember_source_settings(self):
        for col in (*self._columns, self._ext_column):
            self._source_settings[col.source.NAME] = col.source.settings()

    def _reset_columns(self, keep_ext=False):
        self._columns = [RenameColumn(self._new_source(NameSource))]
        self._ext_column = RenameColumn(self._new_source(ExtSource) if keep_ext else ExtSource())

    def _load_metadata(self):
        cancel = self._load_slot.renew()
        paths = list(self._files)
        db_path = self._db_path

        def task():
            metadata = read_metadata(db_path, paths)
            if not cancel.is_cancelled():
                self._dispatcher.invoke(lambda: cancel.is_cancelled() or self._on_metadata_loaded(metadata))

        self._dispatcher.post(task, cancel=cancel)

    def _on_metadata_loaded(self, metadata):
        self._metadata = metadata
        self._refresh()

    def _visible_row_range(self):
        vp = self._orig_view.viewport()
        first = max(0, self._orig_view.indexAt(vp.rect().topLeft()).row())
        total = len(self._row_paths)
        last = self._orig_view.indexAt(vp.rect().bottomLeft()).row()
        if last < 0:
            last = total - 1
        buffer = max(last - first + 1, 10)
        return range(max(0, first - buffer), min(total, last + buffer + 1))

    @qt_throttle(50, 150)
    def _update_visible_thumbnails(self):
        if not self._results:
            return
        new_visible = set(self._visible_row_range())
        self._thumbs.cancel(self._row_keys[r] for r in self._thumb_visible - new_visible if r < len(self._row_keys))
        entering = [r for r in new_visible - self._thumb_visible if not self._thumbs.sufficient(self._row_keys[r])]
        self._thumb_visible = new_visible
        if not entering:
            return
        visible = self._visible_row_range()
        center = (visible.start + visible.stop) // 2
        entering.sort(key=lambda r: abs(r - center))
        self._thumbs.request(self._row_keys[r] for r in entering)

    def _reset_thumb_requests(self):
        self._thumbs.cancel_all()
        self._thumb_visible = set()

    def _refresh_overlays(self):
        for viewport, overlay in self._overlay_for_viewport.items():
            overlay.setGeometry(viewport.rect())
            overlay.update()

    def _title_text(self):
        return f"Batch Renamer — {len(self._files)} files"

    @property
    def selected_row(self) -> int:
        return self._selected_row

    def thumb_for_row(self, row):
        if not 0 <= row < len(self._row_keys):
            return None
        key = self._row_keys[row]
        pix = self._thumbs.get(key)
        if pix is None:
            self._thumbs.request([key])
        return pix

    def _selected_rows(self, table):
        selection_model = table.selectionModel()
        if selection_model is None:
            return []
        return sorted({index.row() for index in selection_model.selectedIndexes() if 0 <= index.row() < len(self._row_paths)})

    def _selected_segment_cells(self):
        selection_model = self._seg_table.selectionModel()
        if selection_model is None:
            return []
        return sorted({(i.row(), i.column()) for i in selection_model.selectedIndexes() if 0 <= i.row() < len(self._row_paths) and i.column() != self._add_section})

    def _selection_anchor_row(self, table):
        current = table.currentIndex()
        if current.isValid() and 0 <= current.row() < len(self._row_paths):
            return current.row()
        rows = self._selected_rows(table)
        return rows[-1] if rows else -1

    def _select_rows_in(self, view, rows, anchor):
        selection_model = view.selectionModel()
        if selection_model is None:
            return
        if not rows:
            selection_model.clearSelection()
            return
        model = view.model()
        column = self._view_column[view]
        selection = QtCore.QItemSelection()
        start = prev = rows[0]
        for row in [*rows[1:], None]:
            if row is not None and row == prev + 1:
                prev = row
                continue
            selection.select(model.index(start, column), model.index(prev, column))
            start = prev = row
        selection_model.select(selection, QtCore.QItemSelectionModel.ClearAndSelect)
        selection_model.setCurrentIndex(model.index(anchor if anchor >= 0 else rows[-1], column), QtCore.QItemSelectionModel.NoUpdate)

    def _select_rows(self, rows, anchor=-1, exclude=None):
        self._syncing_selection = True
        try:
            self._selected_row = (anchor if anchor >= 0 else rows[-1]) if rows else -1
            for view in (*self._preview_views, self._seg_table):
                if view is not exclude:
                    self._select_rows_in(view, rows, self._selected_row)
        finally:
            self._syncing_selection = False
        self._refresh_overlays()

    def _on_selection(self, source):
        if self._syncing_selection:
            return
        rows = self._selected_rows(source)
        self._select_rows(rows, self._selection_anchor_row(source) if rows else -1, exclude=source)
        self._scroll_anchor_into_view(self._selected_row)

    def _scroll_anchor_into_view(self, anchor):
        if not self._scroll_sync_enabled or not 0 <= anchor < len(self._row_paths):
            return
        bar = self._orig_view.verticalScrollBar()
        row_h = self._orig_view.verticalHeader().defaultSectionSize() or 1
        vp_h = self._orig_view.viewport().height()
        top = anchor * row_h
        bottom = top + row_h
        view_top = bar.value()
        if top >= view_top and bottom <= view_top + vp_h:
            return
        target = top if top < view_top else bottom - vp_h
        bar.setValue(max(0, min(target, bar.maximum())))

    @staticmethod
    def _ensure_index_selected(table, index):
        selection_model = table.selectionModel()
        if not selection_model.isSelected(index):
            selection_model.select(index, QtCore.QItemSelectionModel.ClearAndSelect)
        selection_model.setCurrentIndex(index, QtCore.QItemSelectionModel.NoUpdate)

    def eventFilter(self, obj, event):
        if obj in self._overlay_for_viewport and event.type() == QtCore.QEvent.Resize:
            self._apply_preview_row_height()
        elif obj is self._status and event.type() == QtCore.QEvent.MouseButtonPress:
            self._scroll_to_next_issue()
            return True
        return super().eventFilter(obj, event)

    def _sync_preview_scroll(self, source):
        if self._syncing_scroll:
            return
        self._syncing_scroll = True
        try:
            val = source.verticalScrollBar().value()
            for view in self._preview_views:
                if view is not source:
                    view.verticalScrollBar().setValue(val)
            row_h = source.verticalHeader().defaultSectionSize() or 1
            self._display_offset = val - self._seg_table.verticalScrollBar().value() * row_h
        finally:
            self._syncing_scroll = False
        self._refresh_overlays()
        self._update_visible_thumbnails()

    def _sync_from_seg(self, val):
        if self._syncing_scroll or not self._scroll_sync_enabled:
            return
        self._syncing_scroll = True
        try:
            row_h = self._orig_view.verticalHeader().defaultSectionSize() or 1
            target = val * row_h + self._display_offset
            for view in self._preview_views:
                bar = view.verticalScrollBar()
                bar.setValue(max(bar.minimum(), min(target, bar.maximum())))
        finally:
            self._syncing_scroll = False
        self._refresh_overlays()
        self._update_visible_thumbnails()

    def _scroll_to_next_issue(self):
        issue_rows = [i for i, r in enumerate(self._results) if r.has_issue]
        if not issue_rows:
            return
        target = next((r for r in issue_rows if r > self._selected_row), issue_rows[0])
        self._select_rows([target], target)
        for view in (*self._preview_views, self._seg_table):
            view.scrollTo(view.model().index(target, self._view_column[view]), QtWidgets.QAbstractItemView.EnsureVisible)

    def _on_scroll_sync_toggled(self, checked):
        self._scroll_sync_enabled = checked
        if checked:
            row_h = self._orig_view.verticalHeader().defaultSectionSize() or 1
            val = self._orig_view.verticalScrollBar().value()
            self._display_offset = val - self._seg_table.verticalScrollBar().value() * row_h

    def _on_thumb_resolution_changed(self, index):
        res = self.THUMB_RESOLUTIONS[max(0, min(index, len(self.THUMB_RESOLUTIONS) - 1))]
        if res == self._thumb_resolution:
            return
        self._thumb_resolution = res
        self._thumb_res_value.setText(f"{res}px")
        self._thumbs.set_size(res)
        self._thumb_visible.clear()
        self._update_visible_thumbnails()
        self._refresh_overlays()

    def _apply_preview_row_height(self):
        ratio = self._preview_row_height_slider.value() / 100.0
        height = max(dpix(20), round(self._orig_view.viewport().width() * ratio))
        for view in self._preview_views:
            view.verticalHeader().setDefaultSectionSize(height)
            view.updateGeometries()
        self._refresh_overlays()
        self._update_visible_thumbnails()

    def _on_seg_data_changed(self, top_left, _bottom_right, _roles):
        if self._applying:
            return
        row, col = top_left.row(), top_left.column()
        if row >= len(self._row_keys):
            return
        value = self._seg_model.data(top_left, Qt.DisplayRole)
        column = self._column_at(col)
        if value is None or column is None:
            return
        column.overrides[self._row_keys[row]] = value
        self._refresh(auto_size=False)

    def _column_at(self, section) -> RenameColumn | None:
        if 0 <= section < len(self._columns):
            return self._columns[section]
        if section == self._ext_section:
            return self._ext_column
        return None

    def _on_seg_dblclick(self, index):
        if index.column() == self._add_section:
            self._show_add_menu(index.column())

    @property
    def _add_section(self):
        return len(self._columns)

    @property
    def _ext_section(self):
        return len(self._columns) + 1

    def _is_segment_editing(self):
        try:
            return self._seg_table.is_editing()
        except RuntimeError:
            return False

    def _defer_while_editing(self, kind, callback) -> bool:
        if not self._is_segment_editing():
            return False
        self._rename_btn.setEnabled(False)
        if self._pending_update is None or UPDATE_RANK[kind] >= UPDATE_RANK[self._pending_update[0]]:
            self._pending_update = (kind, callback)
        return True

    def _schedule_pending_update(self):
        if self._pending_update is None or self._pending_update_scheduled:
            return
        self._pending_update_scheduled = True
        QtCore.QTimer.singleShot(0, self._flush_pending_update)

    def _flush_pending_update(self):
        self._pending_update_scheduled = False
        if self._pending_update is None or self._is_segment_editing():
            return
        _, callback = self._pending_update
        self._pending_update = None
        callback()

    def _rebuild(self):
        if self._defer_while_editing("rebuild", self._rebuild):
            return
        self._close_popup()
        self._seg_model.configure(self._columns, self._ext_column)
        self._refresh()

    def _on_settings_changed(self):
        self._remember_source_settings()
        self._seg_model.refresh_headers()
        self._refresh_slot.cancel()
        self._rename_btn.setEnabled(False)
        self._refresh_soon()

    @qt_debounce(REFRESH_DELAY_MS)
    def _refresh_soon(self):
        self._refresh(auto_size=True)

    def _refresh(self, auto_size=True):
        if self._defer_while_editing("refresh", lambda: self._refresh(auto_size=auto_size)):
            return
        cancel = self._refresh_slot.renew()
        self._rename_btn.setEnabled(False)
        paths = list(self._files)
        columns = list(self._columns)
        ext_column = self._ext_column
        metadata = self._metadata
        sequence = list(self._sequence)

        def task():
            try:
                results, regex_errors = RenameEngine.preview(paths, columns, ext_column, metadata, sequence, cancel.is_cancelled)
                RenameEngine.check_files(paths, results, cancel.is_cancelled)
            except PreviewCancelled:
                return
            except Exception as e:
                AppLogger.warning(f"Rename preview failed: {e}", exc=e)
                self._dispatcher.invoke(lambda: cancel.is_cancelled() or self._show_preview_failed())
                return
            self._dispatcher.invoke(lambda: cancel.is_cancelled() or self._on_refresh_done(results, paths, regex_errors, auto_size))

        self._dispatcher.post(task, cancel=cancel)

    def _on_refresh_done(self, results, paths, regex_errors, auto_size=True):
        if self._defer_while_editing("apply", lambda: self._apply_refresh_done(results, paths, regex_errors, auto_size)):
            return
        self._apply_refresh_done(results, paths, regex_errors, auto_size)

    def _current_keys_of_shown_rows(self) -> list[str]:
        return [self._renames_not_yet_shown.get(key, key) for key in self._row_keys]

    def _apply_refresh_done(self, results, paths, regex_errors, auto_size=True):
        keys = [file_key(p) for p in paths]
        same_rows = keys == self._row_keys
        current_keys = self._current_keys_of_shown_rows()
        selected = {current_keys[r] for r in self._selected_rows(self._orig_view)}
        anchor = current_keys[self._selected_row] if 0 <= self._selected_row < len(current_keys) else None
        self._applying = True
        try:
            self._renames_not_yet_shown = {}
            self._row_paths = list(paths)
            self._row_keys = keys
            self._results = results
            self._regex_errors = regex_errors
            self._preview_model.set_results(results, reset=not same_rows)
            self._seg_model.set_results(results, keys, reset=not same_rows)
            if auto_size:
                self._auto_size_segments()
            self._apply_status()
            self._update_visible_thumbnails()
        finally:
            self._applying = False
        for view in self._preview_views:
            view.updateGeometries()
        if self._pending_select_rows is not None:
            rows = [r for r in self._pending_select_rows if r < len(keys)]
            self._pending_select_rows = None
            self._select_rows(rows)
        elif not same_rows:
            rows = [i for i, key in enumerate(keys) if key in selected]
            self._select_rows(rows, keys.index(anchor) if anchor in selected and anchor in keys else -1)

    def _auto_size_segments(self):
        fm = QtGui.QFontMetrics(self._mono)
        hfm = QtGui.QFontMetrics(self._seg_table.horizontalHeader().font())
        sample_rows = min(len(self._results), 200)
        for col in range(self._seg_model.columnCount()):
            if col == self._add_section:
                self._seg_table.setColumnWidth(col, dpix(24))
                continue
            header_text = self._seg_model.headerData(col, Qt.Horizontal)
            max_w = hfm.horizontalAdvance(header_text) if header_text else 0
            for row in range(sample_rows):
                text = self._seg_model.data(self._seg_model.index(row, col), Qt.DisplayRole)
                if text:
                    max_w = max(max_w, fm.horizontalAdvance(text))
            self._seg_table.setColumnWidth(col, max(max_w + dpix(14), dpix(28)))

    def _set_status(self, text, color, cursor=Qt.ArrowCursor):
        self._status.setText(text)
        self._status.setStyleSheet(f"color: {color}; font-size: {dpix(11)}px;")
        self._status.setCursor(cursor)

    def _show_preview_failed(self):
        self._set_status(f"⚠ {t('Preview failed')}", self._p.warning)
        self._rename_btn.setEnabled(False)

    def _apply_status(self):
        p = self._p
        counts = [
            (sum(1 for r in self._results if r.conflict), "{n} conflict(s)"),
            (sum(1 for r in self._results if r.errors), "{n} invalid name(s)"),
            (sum(1 for r in self._results if r.missing), "{n} missing file(s)"),
            (len(self._regex_errors), "{n} regex error(s)"),
        ]
        parts = [text.format(n=n) for n, text in counts if n]
        if parts:
            self._set_status(f"⚠ {' / '.join(parts)}", p.warning, Qt.PointingHandCursor)
        else:
            self._set_status(f"✓ {len(self._results)} files ready", p.success)
        self._rename_btn.setEnabled(not parts and bool(self._results))

    def _show_reordered(self, old_rows: list[int], select_rows: list[int] | None = None):
        """Shows the rows in the order `old_rows` (their numbers now); `select_rows` are places in it."""
        files = {file_key(p): p for p in self._files}
        current_keys = self._current_keys_of_shown_rows()
        remaining_old_rows = [i for i in old_rows if current_keys[i] in files]
        placed = {current_keys[i] for i in remaining_old_rows}
        paths = [files[current_keys[i]] for i in remaining_old_rows]
        self._files = paths + [p for p in self._files if file_key(p) not in placed]
        new_row_of = {old_row: new_row for new_row, old_row in enumerate(remaining_old_rows)}
        self._pending_select_rows = None if select_rows is None else [new_row_of[old_rows[r]] for r in select_rows if old_rows[r] in new_row_of]
        self._reset_thumb_requests()
        self._apply_refresh_done([self._results[i] for i in remaining_old_rows], paths, self._regex_errors, auto_size=False)
        self._refresh(auto_size=False)

    def _reorder_rows(self, source_rows, target):
        if self._is_segment_editing():
            return
        moving = sorted({r for r in source_rows if 0 <= r < len(self._row_paths)})
        if not moving:
            return
        moving_set = set(moving)
        rest = [i for i in range(len(self._row_paths)) if i not in moving_set]
        insert_at = target - sum(1 for r in moving if r < target)
        order = rest[:insert_at] + moving + rest[insert_at:]
        if order == list(range(len(self._row_paths))):
            return
        self._show_reordered(order, list(range(insert_at, insert_at + len(moving))))

    def _apply_sort(self, section_text, ascending):
        if not self._results or self._is_segment_editing():
            return
        order = sorted(range(len(self._results)), key=lambda i: natural_key(section_text(self._results[i])), reverse=not ascending)
        self._show_reordered(order)

    def _on_seg_header_click(self, section):
        self._close_popup()
        if section == self._add_section:
            self._show_add_menu(section)
            return
        popup = self._create_column_popup(section)
        if popup is None:
            return
        request_id = self._popup_request_id
        self._popup = popup
        QtCore.QTimer.singleShot(1, lambda r=request_id, p=popup, s=section: self._show_popup_if_current(r, p, s))

    def _create_column_popup(self, section):
        column = self._column_at(section)
        if column is None:
            return None
        is_ext = column is self._ext_column
        meta_keys = sorted({key for m in self._metadata.values() for key in m})
        settings = column.source.settings()
        popup = ColumnSettingsPopup(column, is_ext=is_ext, meta_keys=meta_keys, parent=self)
        if column.source.settings() != settings:
            self._on_settings_changed()
        popup.changed.connect(self._on_settings_changed)
        popup.resequence_requested.connect(lambda: (self._close_popup(), self._resequence()))
        if not is_ext:
            popup.move_requested.connect(lambda d, s=section: QtCore.QTimer.singleShot(0, lambda: self._move_column(s, d)))
            popup.remove_requested.connect(lambda s=section: QtCore.QTimer.singleShot(0, lambda: self._remove_column(s)))
            popup.sort_requested.connect(lambda asc, s=section: (self._close_popup(), self._apply_sort(self._segment_text(s), asc)))
        return popup

    @staticmethod
    def _segment_text(section):
        return lambda r: r.segments[section] if section < len(r.segments) else ""

    def _show_popup_if_current(self, request_id, popup, section):
        if request_id != self._popup_request_id or self._popup is not popup:
            return
        header = self._seg_table.horizontalHeader()
        popup.show_at(self._column_popup_pos(header, section, popup.popup_size_hint()))
        popup.closed.connect(lambda p=popup: self._on_popup_closed(p))

    def _column_popup_pos(self, header, section, size):
        sec_x = header.sectionPosition(section) - header.offset()
        below = header.mapToGlobal(QtCore.QPoint(sec_x, header.height()))
        geo = screen_geometry_for(below, header)
        if geo is None:
            return below
        below_space = geo.bottom() + 1 - below.y()
        header_top = header.mapToGlobal(QtCore.QPoint(sec_x, 0))
        above_space = header_top.y() - geo.top()
        if below_space < size.height() + dpix(48) and above_space > below_space:
            return QtCore.QPoint(below.x(), max(geo.top(), header_top.y() - size.height()))
        return below

    def _on_popup_closed(self, popup):
        if self._popup is popup:
            self._popup = None

    def _close_popup(self):
        self._popup_request_id += 1
        popup = self._popup
        self._popup = None
        if popup:
            popup.close()

    def _show_add_menu(self, section):
        header = self._seg_table.horizontalHeader()
        sec_x = header.sectionPosition(section) - header.offset()
        gp = header.mapToGlobal(QtCore.QPoint(sec_x, header.height()))
        uid = f"{id(self):x}"
        items = [":Add Column"]
        items.extend(
            ActionKit.Action(path=f"inline.renamer.{uid}.add_column.{src_cls.NAME}", display=src_cls.display_name(), func=lambda ctx, c=src_cls: self._add_column(c))
            for src_cls in rename_source_registry.list_all()
        )
        spec = Menu.session(self).menu(items)
        if spec is not None:
            spec.exec(gp)

    def _add_column(self, src_cls):
        self._columns.append(RenameColumn(self._new_source(src_cls)))
        self._rebuild()

    def _remove_column(self, idx):
        if len(self._columns) <= 1 or not (0 <= idx < len(self._columns)):
            return
        self._columns.pop(idx)
        self._rebuild()

    def _move_column(self, idx, direction):
        new_idx = idx + direction
        if 0 <= new_idx < len(self._columns):
            self._columns[idx], self._columns[new_idx] = self._columns[new_idx], self._columns[idx]
            self._rebuild()

    def _resequence(self):
        self._sequence = list(self._files)
        self._refresh(auto_size=False)

    def _exclude(self, keys: set[str]):
        files = [p for p in self._files if file_key(p) not in keys]
        if len(files) == len(self._files):
            return
        if not files:
            self.reset()
            return
        self._files = files
        self._sequence = [p for p in self._sequence if file_key(p) not in keys]
        self._title.setText(self._title_text())
        self._rebuild()

    def _restore_cell_overrides(self, cells):
        restored = 0
        for row, section in cells:
            column = self._column_at(section)
            if column is not None and column.overrides.pop(self._row_keys[row], None) is not None:
                restored += 1
        if restored:
            self._refresh(auto_size=False)
        return restored

    def _on_row_context(self, table, pos):
        index = table.indexAt(pos)
        if not index.isValid():
            return
        self._ensure_index_selected(table, index)
        self._show_row_menu(table, table.viewport().mapToGlobal(pos), clicked_index=index)

    def _show_row_menu(self, table, gpos, clicked_index=None):
        rows = self._selected_rows(table)
        if not rows:
            return
        paths = [self._row_keys[r] for r in rows]
        sources = [str(self._row_paths[r]) for r in rows]
        seed = Context.create_context(self, "*", source="menu", extras={"path": paths[0], "paths": paths, "source": sources[0], "sources": sources})
        if len(rows) == 1:
            remove_display = t('Remove "{filename}"', filename=self._row_paths[rows[0]].name)
        else:
            remove_display = t("Remove {count} file(s)", count=len(rows))
        keys = set(paths)
        items = [
            ":BatchRenamer",
            ActionKit.Action(path="inline.renamer.remove", display=remove_display, translate=False, func=lambda ctx: self._exclude(keys)),
        ]
        if table is self._seg_table and clicked_index is not None and clicked_index.isValid():
            items.append(
                ActionKit.Action(
                    path="inline.renamer.restore_cell",
                    display=t("Restore selected override(s)"),
                    translate=False,
                    func=lambda ctx: self._restore_cell_overrides(self._selected_segment_cells()),
                )
            )
        items.extend(self._sort_menu_items(table, clicked_index))
        items.extend(["-", ":Path", "file.open", "file.show_explorer", "file.shell_context_menu", "-", "file.show_file", "file.select_path", "file.scroll_to_file"])
        Menu.session(self, seed_ctx=seed, pos=gpos).menu(items).exec()

    def _sort_target(self, table, clicked_index):
        if clicked_index is None or not clicked_index.isValid():
            return None
        if table is self._orig_view:
            return (lambda r: r.original), PreviewModel.HEADERS[0]
        if table is self._result_view:
            return (lambda r: r.new_name), PreviewModel.HEADERS[1]
        if table is self._seg_table and clicked_index.column() < len(self._columns):
            col = clicked_index.column()
            return self._segment_text(col), self._columns[col].source.display_name()
        return None

    def _sort_menu_items(self, table, clicked_index):
        target = self._sort_target(table, clicked_index)
        if target is None or not self._results:
            return []
        text, label = target
        return [
            "-",
            ActionKit.Action(path="inline.renamer.sort_asc", display=t('Sort by "{column}" ascending', column=label), translate=False, func=lambda ctx: self._apply_sort(text, True)),
            ActionKit.Action(path="inline.renamer.sort_desc", display=t('Sort by "{column}" descending', column=label), translate=False, func=lambda ctx: self._apply_sort(text, False)),
        ]

    def _execute(self):
        if self._is_segment_editing():
            self._defer_while_editing("refresh", lambda: self._refresh(auto_size=False))
            self._schedule_pending_update()
            return
        if self._pending_update is not None:
            self._rename_btn.setEnabled(False)
            self._schedule_pending_update()
            return
        if self._regex_errors or any(r.has_issue for r in self._results):
            return
        renames = self.planned_renames()
        if not renames:
            Notifier.info(t("No names to change"), source=self)
            return
        if not self._confirm_rename(renames):
            return
        self._do_rename(renames)

    def planned_renames(self) -> list[tuple[Path, Path]]:
        return [(p, p.parent / r.new_name) for p, r in zip(self._row_paths, self._results) if p.name != r.new_name]

    def _confirm_rename(self, renames: list[tuple[Path, Path]]) -> bool:
        dlg = BaseDialog(t("Rename {count} file(s)?", count=len(renames)), title=t("Confirm Rename"), icon_type=None, parent=self)
        model = PreviewModel(dlg)
        changed = {src for src, _ in renames}
        model.set_results([r for p, r in zip(self._row_paths, self._results) if p in changed], reset=True)
        table = QtWidgets.QTableView(dlg)
        table.setModel(model)
        table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        table.verticalHeader().setVisible(False)
        dlg.content_layout.addWidget(table)
        dlg.setMinimumWidth(dpix(500))
        return dlg.exec() == QtWidgets.QDialog.Accepted and dlg.result_text == "OK"

    def _do_rename(self, renames: list[tuple[Path, Path]]):
        results = rename_files_with_ui(renames, parent=self)
        renamed: dict[str, Path] = {}
        failed = 0
        skipped = 0
        for (src, dst), result in zip(renames, results):
            if result.status == "ok":
                renamed[file_key(src)] = Path(result.dst or dst)
            elif result.status == "skipped":
                skipped += 1
            else:
                failed += 1
        self._apply_renamed(renamed)
        if len(results) < len(renames) or any(r.error == CANCELLED for r in results):
            return
        counts = [(len(renamed), "renamed"), (failed, "failed"), (skipped, "skipped")]
        text = ", ".join(t(f"{{count}} file(s) {label}", count=n) for n, label in counts if n)
        if not text:
            return
        if failed:
            Notifier.warning(text, source=self)
        else:
            Notifier.info(text, source=self)

    def _apply_renamed(self, renamed: dict[str, Path]):
        if not renamed:
            return

        def moved(p: Path) -> Path:
            return renamed.get(file_key(p), p)

        self._files = [moved(p) for p in self._files]
        self._sequence = [moved(p) for p in self._sequence]
        new_keys = {old: file_key(new) for old, new in renamed.items()}
        self._renames_not_yet_shown = new_keys
        self._metadata = {new_keys.get(key, key): meta for key, meta in self._metadata.items()}
        self._thumbs.clear()
        self._thumb_visible.clear()
        self._title.setText(self._title_text())
        self._reset_columns(keep_ext=True)
        self._rebuild()


class BatchRenamerPlugin(BasePanelPlugin):
    NAME = "batch_renamer"
    DISPLAY_NAME = "Batch Renamer"
    PRIORITY = 0
    SOURCE = "Builtin"
    STANDALONE_AVAILABLE = True
    STANDALONE_SIZE = (600, 800)

    def create_widget(self):
        return self.keep_ui_state(BatchRenameWidget())
