from PySide6 import QtWidgets, QtCore, QtGui
from ...qt.common.dpi import dpix
from ...core.common.paths import list_setting_db_names, setting_db_path
from ...core.db.setting_db import SettingDB
from ...core.lang.manager import t
from ...qt.theme import ThemeManager
from ...qt.common.color_utils import mix_colors
from ...qt.common.icon_engine import themed_icon
from ...plugin.badges import ExtensionBadge
from .badge_texts import badge_tooltip_text, heavy_multi_warning_text, heavy_warning_title, parser_requirement_question_text, parser_requirement_text, parser_requirement_title


class _ClickableLabel(QtWidgets.QLabel):
    clicked = QtCore.Signal()

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class CollectorsTab(QtWidgets.QWidget):
    delete_requested = QtCore.Signal(list, bool)

    def __init__(
        self,
        collector_names: list[str] | None = None,
        parser_names: list[str] | None = None,
        heavy_collectors: dict[str, str] | None = None,
        titles: dict[str, str] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        if collector_names is None:
            from ...plugin.collector.handler import collector_resolver

            collector_names = list(collector_resolver.names())
        if parser_names is None:
            from ...plugin.parser.handler import parser_resolver

            parser_names = list(parser_resolver.names())
        self._collector_names: list[str] = list(collector_names)
        self._parser_names: list[str] = list(parser_names)
        self._heavy_collectors: dict[str, str] = heavy_collectors or {}
        self._titles: dict[str, str] = titles or {}
        self._required_by_pending_parsers: dict[str, dict[str, list[str]]] = {}
        self._db_names: list[str] = []
        self._default_checks: dict[str, QtWidgets.QCheckBox] = {}
        self._matrix: dict[tuple[str, str], QtWidgets.QCheckBox] = {}
        self._initial_defaults: set[str] = set()
        self._initial_state: dict[str, set[str]] = {}
        self._dbs_following_defaults: set[str] = set()
        self._load_initial_state()

        outer = QtWidgets.QVBoxLayout(self)
        outer.setSpacing(dpix(8))
        self._content = QtWidgets.QWidget()
        self._main_layout = QtWidgets.QVBoxLayout(self._content)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(dpix(8))
        outer.addWidget(self._content, 1)

        self._build_ui()

    def _load_initial_state(self):
        self._initial_defaults = self._load_defaults() & set(self._all_names)
        self._db_names = list_setting_db_names()
        live = set(self._db_names)
        for gone in set(self._initial_state) - live:
            del self._initial_state[gone]
        self._dbs_following_defaults &= live
        for db in self._db_names:
            if db not in self._initial_state:
                enabled = SettingDB(setting_db_path(db)).get_enabled_collectors()
                if enabled is not None:
                    self._initial_state[db] = set(enabled)
                    continue
                self._dbs_following_defaults.add(db)
            if db in self._dbs_following_defaults:
                self._initial_state[db] = set(self._initial_defaults)

    def _load_defaults(self) -> set[str]:
        from ...plugin.settings import PluginSettings

        return set(PluginSettings().resolve_default_collectors())

    @property
    def _all_names(self) -> list[str]:
        return self._collector_names + self._parser_names

    def _build_ui(self):
        self._clear_ui()

        if not self._all_names:
            self._main_layout.addWidget(QtWidgets.QLabel(t("No collector or parser plugins loaded.")))
            self._main_layout.addStretch()
            return

        self._main_layout.addWidget(self._build_defaults_section())

        if self._db_names:
            header = QtWidgets.QLabel(t("Per-Database Assignment"))
            header.setObjectName("section_header")
            self._main_layout.addWidget(header)
            if self._collector_names:
                self._main_layout.addWidget(self._build_db_group("Collectors", self._collector_names))
            if self._parser_names:
                self._main_layout.addWidget(self._build_db_group("Parsers", self._parser_names))
        else:
            self._main_layout.addWidget(QtWidgets.QLabel(t("No databases found.")))

        self._main_layout.addStretch()

    def _build_defaults_section(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox(t("Default for New Databases"))
        layout = QtWidgets.QVBoxLayout(group)
        layout.setSpacing(dpix(4))
        if self._collector_names:
            layout.addLayout(self._build_defaults_row("Collectors", self._collector_names))
        if self._parser_names:
            layout.addLayout(self._build_defaults_row("Parsers", self._parser_names))
        return group

    def _build_defaults_row(self, label: str, names: list[str]) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(dpix(8))
        lbl = QtWidgets.QLabel(f"{label}:")
        lbl.setStyleSheet("font-weight: bold;")
        row.addWidget(lbl)
        for name in names:
            cb = QtWidgets.QCheckBox(self._titles.get(name, name))
            cb.setChecked(name in self._initial_defaults)
            self._default_checks[name] = cb
            row.addWidget(cb)
        row.addStretch()
        return row

    def _build_db_group(self, title: str, names: list[str]) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox(title)
        grid = QtWidgets.QGridLayout(group)
        grid.setSpacing(dpix(4))

        for col_idx, db in enumerate(self._db_names):
            lbl = QtWidgets.QLabel(db)
            lbl.setAlignment(QtCore.Qt.AlignCenter)
            grid.addWidget(lbl, 0, col_idx + 2)

        def _vsep():
            sep = QtWidgets.QFrame()
            sep.setFrameShape(QtWidgets.QFrame.VLine)
            sep.setFrameShadow(QtWidgets.QFrame.Sunken)
            return sep

        total_rows = len(names) + 1
        for r in range(total_rows):
            grid.addWidget(_vsep(), r, 1)

        for row_idx, name in enumerate(names):
            lbl = _ClickableLabel(self._titles.get(name, name))
            lbl.setToolTip(t("Click to toggle all databases"))
            lbl.clicked.connect(lambda n=name: self._toggle_all(n))

            row_layout = QtWidgets.QHBoxLayout()
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(dpix(2))
            if name in self._heavy_collectors:
                icon_lbl = QtWidgets.QLabel()
                icon_size = dpix(13)
                icon_lbl.setPixmap(themed_icon("warning_triangle", color=self._heavy_badge_color()).pixmap(icon_size, icon_size))
                icon_lbl.setToolTip(badge_tooltip_text(ExtensionBadge.HEAVY))
                icon_lbl.setFixedSize(icon_size, icon_size)
                icon_lbl.setAlignment(QtCore.Qt.AlignCenter)
                row_layout.addWidget(icon_lbl)
            row_layout.addWidget(lbl)
            row_widget = QtWidgets.QWidget()
            row_widget.setLayout(row_layout)
            grid.addWidget(row_widget, row_idx + 1, 0)

            for col_idx, db in enumerate(self._db_names):
                cb = QtWidgets.QCheckBox()
                cb.setChecked(name in self._initial_state.get(db, set()))
                if name in self._heavy_collectors:
                    cb.stateChanged.connect(lambda state, n=name: self._on_heavy_toggled(state, n))
                if name in self._parser_names:
                    cb.stateChanged.connect(lambda state, n=name, d=db: self._on_parser_toggled(state, n, d))
                self._matrix[(name, db)] = cb
                grid.addWidget(cb, row_idx + 1, col_idx + 2, QtCore.Qt.AlignCenter)

        return group

    def _toggle_all(self, name: str):
        boxes = {db: cb for db in self._db_names if (cb := self._matrix.get((name, db)))}
        checked = any(not cb.isChecked() for cb in boxes.values())
        changed = [db for db, cb in boxes.items() if cb.isChecked() != checked]
        for db in changed:
            self._set_checked_silently(boxes[db], checked)
        if not checked or not changed:
            return
        if name in self._heavy_collectors:
            self._on_heavy_toggled(QtCore.Qt.Checked.value, name)
        if name in self._parser_names:
            for db in changed:
                self._on_parser_toggled(QtCore.Qt.Checked.value, name, db)

    @staticmethod
    def _set_checked_silently(cb: QtWidgets.QCheckBox, checked: bool):
        cb.blockSignals(True)
        cb.setChecked(checked)
        cb.blockSignals(False)

    def _on_heavy_toggled(self, state: int, name: str):
        if state != QtCore.Qt.Checked.value:
            return
        current_folder = self._heavy_collectors.get(name)
        other_folders = sorted(
            {
                self._heavy_collectors[collector]
                for collector in self._heavy_collectors
                if collector != name
                for db in self._db_names
                if (collector, db) in self._matrix and self._matrix[(collector, db)].isChecked()
            }
        )
        other_folders = [folder for folder in other_folders if folder != current_folder]
        if other_folders:
            QtWidgets.QMessageBox.warning(
                self,
                heavy_warning_title(),
                heavy_multi_warning_text([current_folder, *other_folders]),
            )

    def _on_parser_toggled(self, state: int, name: str, db: str):
        if state != QtCore.Qt.Checked.value:
            return
        from ...plugin.parser.handler import parser_resolver

        required = self._required_by_pending_parsers.get(name) or parser_resolver.required_collectors(name)
        if not required:
            return
        if any((collector, db) in self._matrix and self._matrix[(collector, db)].isChecked() for collector in required):
            return
        present = [collector for collector in required if (collector, db) in self._matrix]
        missing = [collector for collector in required if (collector, db) not in self._matrix]
        if not present:
            QtWidgets.QMessageBox.warning(
                self,
                parser_requirement_title(False),
                parser_requirement_text(name, db, required, missing),
            )
            return
        available_required = {collector: required[collector] for collector in present}
        answer = QtWidgets.QMessageBox.question(
            self,
            parser_requirement_title(True),
            parser_requirement_question_text(name, db, available_required),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.Yes,
        )
        if answer == QtWidgets.QMessageBox.Yes:
            for collector in present:
                self._matrix[(collector, db)].setChecked(True)

    @staticmethod
    def _heavy_badge_color() -> QtGui.QColor:
        palette = ThemeManager.instance().palette
        return mix_colors(palette.text_primary, palette.warning, 0.4)

    def _clear_ui(self):
        self._default_checks.clear()
        self._matrix.clear()
        while self._main_layout.count():
            item = self._main_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def refresh(
        self,
        collector_names: list[str],
        parser_names: list[str],
        heavy_collectors: dict[str, str] | None = None,
        titles: dict[str, str] | None = None,
        required_by_pending_parsers: dict[str, dict[str, list[str]]] | None = None,
    ):
        shown = set(self._all_names)
        ui_state = self.get_per_db_collectors()
        ui_defaults = set(self.get_default_collectors())

        self._collector_names = list(collector_names)
        self._parser_names = list(parser_names)
        if heavy_collectors is not None:
            self._heavy_collectors = heavy_collectors
        if titles is not None:
            self._titles = titles
        self._required_by_pending_parsers = required_by_pending_parsers or {}
        self._load_initial_state()
        self._build_ui()

        for name, cb in self._default_checks.items():
            if name in shown:
                self._set_checked_silently(cb, name in ui_defaults)
        for (name, db), cb in self._matrix.items():
            if name in shown and db in ui_state:
                self._set_checked_silently(cb, name in ui_state[db])

    def get_per_db_collectors(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for db in self._db_names:
            enabled = []
            for name in self._all_names:
                cb = self._matrix.get((name, db))
                if cb and cb.isChecked():
                    enabled.append(name)
            result[db] = enabled
        return result

    def get_default_collectors(self) -> list[str]:
        return [name for name in self._all_names if (cb := self._default_checks.get(name)) and cb.isChecked()]

    def save_to_dbs(self):
        existing = set(list_setting_db_names())  # SettingDB would make a deleted database again, empty
        for db, collectors in self.get_per_db_collectors().items():
            if db in existing:
                SettingDB(setting_db_path(db)).set_enabled_collectors(collectors)

    def save_defaults(self):
        from ...plugin.settings import PluginSettings

        PluginSettings().set_default_enabled_collectors(self.get_default_collectors())

    def has_changes(self) -> bool:
        per_db = self.get_per_db_collectors()
        if any(set(per_db.get(db, [])) != self._initial_state.get(db, set()) for db in self._db_names):
            return True
        return set(self.get_default_collectors()) != self._initial_defaults

    def revert(self):
        for name, cb in self._default_checks.items():
            self._set_checked_silently(cb, name in self._initial_defaults)
        for (name, db), cb in self._matrix.items():
            self._set_checked_silently(cb, name in self._initial_state.get(db, set()))

    def get_newly_disabled(self) -> list[tuple[str, str]]:
        disabled = []
        per_db = self.get_per_db_collectors()
        for db in self._db_names:
            prev = self._initial_state.get(db, set())
            curr = set(per_db.get(db, []))
            for name in prev - curr:
                disabled.append((db, name))
        return disabled

    def confirm_and_save(self) -> bool:
        disabled = self.get_newly_disabled()
        if not disabled:
            self._save()
            return True

        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(t("Confirm Disable"))
        layout = QtWidgets.QVBoxLayout(dlg)
        layout.addWidget(QtWidgets.QLabel(t("The following plugins will be disabled:")))

        delete_checks: list[tuple[QtWidgets.QCheckBox, str, str]] = []
        for db, name in disabled:
            cb = QtWidgets.QCheckBox(f"Delete data: {name} on {db}")
            delete_checks.append((cb, db, name))
            layout.addWidget(cb)

        layout.addWidget(QtWidgets.QLabel(t("Unchecked items keep their data.\n(re-enable later to use again without re-collecting)")))

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.addStretch()
        confirm_btn = QtWidgets.QPushButton(t("Confirm"))
        cancel_btn = QtWidgets.QPushButton(t("Cancel"))
        confirm_btn.clicked.connect(dlg.accept)
        cancel_btn.clicked.connect(dlg.reject)
        btn_layout.addWidget(confirm_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return False

        to_delete = [(db, name) for cb, db, name in delete_checks if cb.isChecked()]
        self._save()
        if to_delete:
            self.delete_requested.emit(to_delete, False)
        return True

    def _save(self):
        self.save_to_dbs()
        self.save_defaults()
        self._initial_state = {db: set(names) for db, names in self.get_per_db_collectors().items()}
        self._initial_defaults = set(self.get_default_collectors())
        self._dbs_following_defaults.clear()
