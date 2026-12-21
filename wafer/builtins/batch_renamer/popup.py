from __future__ import annotations

from PySide6 import QtWidgets
from PySide6.QtCore import Signal

from ...qt.widgets.compact_controls import DropdownButton, ToggleButton, action_button, line_edit, spinbox
from ...qt.common.dpi import dpix
from ...qt.theme import ThemeManager
from ...core.lang.manager import t
from ...qt.widgets.popup import PopupBase
from .engine import RenameColumn


def _section_label(text, p):
    lbl = QtWidgets.QLabel(text)
    lbl.setStyleSheet(f"color: {p.text_accent}; font-size: {dpix(10)}px; padding: {dpix(2)}px 0 0 0;")
    return lbl


class ColumnSettingsPopup(PopupBase):
    changed = Signal()
    sort_requested = Signal(bool)
    move_requested = Signal(int)
    remove_requested = Signal()
    resequence_requested = Signal()

    def __init__(
        self,
        column: RenameColumn,
        *,
        is_ext=False,
        meta_keys=None,
        parent=None,
    ):
        super().__init__(parent)
        self._column = column
        p = ThemeManager.instance().palette
        self.setStyleSheet(f"ColumnSettingsPopup {{ background: {p.bg_elevated}; border: 1px solid {p.border_default}; border-radius: {dpix(6)}px; }}")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(dpix(10), dpix(8), dpix(10), dpix(8))
        lay.setSpacing(dpix(4))

        accent_bar = QtWidgets.QFrame()
        accent_bar.setFixedHeight(dpix(2))
        accent_bar.setStyleSheet(f"background: {p.accent};")
        lay.addWidget(accent_bar)

        title = QtWidgets.QLabel(column.source.display_name())
        title.setStyleSheet(f"color: {p.text_accent}; font-size: {dpix(13)}px; font-weight: bold;")
        lay.addWidget(title)

        lay.addWidget(_section_label("Source", p))
        config_w = column.source.create_config_widget(
            self,
            meta_keys=meta_keys,
        )
        if config_w is not None:
            config_w.changed.connect(self.changed)
            lay.addWidget(config_w)
        if column.source.FOLLOWS_ROW_ORDER:
            reseq = action_button(t("\u21bb Re-sequence (current order)"), self)
            reseq.clicked.connect(self.resequence_requested)
            lay.addWidget(reseq)

        if not is_ext:
            self._sep(lay, p)
            mr = QtWidgets.QHBoxLayout()
            mr.setSpacing(dpix(4))
            for text, d in [("◀ Move left", -1), ("Move right ▶", 1)]:
                btn = action_button(text)
                btn.clicked.connect(lambda _, dd=d: self.move_requested.emit(dd))
                mr.addWidget(btn)
            lay.addLayout(mr)

            lay.addWidget(_section_label("Sort by this column", p))
            sort_row = QtWidgets.QHBoxLayout()
            sort_row.setSpacing(dpix(4))
            for label, asc in [("▲ Ascending", True), ("▼ Descending", False)]:
                btn = action_button(label)
                btn.clicked.connect(lambda _, a=asc: self.sort_requested.emit(a))
                sort_row.addWidget(btn)
            lay.addLayout(sort_row)

        en_cb = QtWidgets.QCheckBox("Include in filename")
        en_cb.setChecked(column.enabled)
        en_cb.setStyleSheet(f"color: {p.text_primary}; font-size: {dpix(11)}px;")
        en_cb.toggled.connect(lambda v: self._set(column, enabled=v))
        lay.addWidget(en_cb)

        self._sep(lay, p)
        lay.addWidget(_section_label("Post-process", p))
        self._build_post(lay, p)

        if not is_ext:
            self._sep(lay, p)
            rm = QtWidgets.QPushButton(t("Remove column"))
            rm.setStyleSheet(
                f"QPushButton {{ color: {p.error}; background: transparent; "
                f"border: none; font-size: {dpix(11)}px; padding: {dpix(3)}px; }}"
                f"QPushButton:hover {{ background: {p.bg_hover}; "
                f"border-radius: {dpix(3)}px; }}"
            )
            rm.clicked.connect(self.remove_requested.emit)
            lay.addWidget(rm)

    def _sep(self, lay, p):
        s = QtWidgets.QFrame()
        s.setFrameShape(QtWidgets.QFrame.HLine)
        s.setFixedHeight(dpix(1))
        s.setStyleSheet(f"background: {p.border_subtle};")
        lay.addWidget(s)

    def _build_post(self, lay, p):
        post = self._column.post

        trim_start = spinbox("start:", post.trim_start or 0, -999, 999)
        trim_end = spinbox("end:", post.trim_end or 0, -999, 999)
        for box in (trim_start, trim_end):
            box.setMinimumWidth(dpix(80))
        trim_start.valueChanged.connect(lambda v: self._set(post, trim_start=v or None))
        trim_end.valueChanged.connect(lambda v: self._set(post, trim_end=v or None))
        self._optional_section(
            lay,
            "Trim",
            [trim_start, trim_end],
            QtWidgets.QHBoxLayout,
            active=post.trim_start is not None or post.trim_end is not None,
            on_toggle=lambda on: self._set(post, trim_start=(trim_start.value() or None) if on else None, trim_end=(trim_end.value() or None) if on else None),
        )

        find = line_edit(post.find, t("Find"))
        replace = line_edit(post.replace, t("Replace"))
        regex = QtWidgets.QCheckBox("Regex")
        regex.setChecked(post.find_regex)
        regex.setStyleSheet(f"color: {p.text_primary}; font-size: {dpix(11)}px;")
        find.textChanged.connect(lambda v: self._set(post, find=v))
        replace.textChanged.connect(lambda v: self._set(post, replace=v))
        regex.toggled.connect(lambda v: self._set(post, find_regex=v))
        self._optional_section(
            lay,
            "Replace",
            [find, replace, regex],
            QtWidgets.QVBoxLayout,
            active=bool(post.find),
            on_toggle=lambda on: self._set(post, find=find.text() if on else "", replace=replace.text() if on else ""),
        )

        case = DropdownButton("Case", ["none", "upper", "lower", "title"], post.case_mode or "none")
        case.value_changed.connect(lambda v: self._set(post, case_mode="" if v == "none" else v))
        lay.addWidget(case)

        prefix = line_edit(post.prefix, t("prefix"))
        suffix = line_edit(post.suffix, t("suffix"))
        prefix.textChanged.connect(lambda v: self._set(post, prefix=v))
        suffix.textChanged.connect(lambda v: self._set(post, suffix=v))
        self._optional_section(
            lay,
            "Insert",
            [prefix, suffix],
            QtWidgets.QHBoxLayout,
            active=bool(post.prefix or post.suffix),
            on_toggle=lambda on: self._set(post, prefix=prefix.text() if on else "", suffix=suffix.text() if on else ""),
        )

    def _set(self, target, **values):
        for name, value in values.items():
            setattr(target, name, value)
        self.changed.emit()

    def _optional_section(self, lay, label, widgets, layout_cls, *, active, on_toggle):
        toggle = ToggleButton(label, active)
        lay.addWidget(toggle)
        body = QtWidgets.QWidget(self)
        body.setVisible(active)
        body_lay = layout_cls(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(dpix(4) if layout_cls is QtWidgets.QHBoxLayout else dpix(2))
        for widget in widgets:
            body_lay.addWidget(widget)
        lay.addWidget(body)

        def toggled(checked):
            body.setVisible(checked)
            on_toggle(checked)
            self._resize_and_clamp()

        toggle.toggled.connect(toggled)

    def _resize_and_clamp(self):
        if not self.isVisible():
            return
        self.position_at(self.pos())
