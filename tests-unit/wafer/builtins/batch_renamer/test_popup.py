from PySide6 import QtWidgets

from wafer.qt.widgets.compact_controls import ToggleButton
from wafer.builtins.batch_renamer.popup import ColumnSettingsPopup
from wafer.builtins.batch_renamer.engine import ExtSource, RenameColumn
from wafer.builtins.rename_sources import NameSource, SequentialSource


class TestColumnSettingsPopup:
    def test_resize_and_clamp(self, qtbot):
        col = RenameColumn(NameSource())
        popup = ColumnSettingsPopup(col)
        qtbot.addWidget(popup)
        popup.move(0, 0)
        popup.adjustSize()
        popup._resize_and_clamp()
        geo = QtWidgets.QApplication.primaryScreen().availableGeometry()
        assert popup.x() >= geo.left()
        assert popup.y() >= geo.top()

    def test_ext_column_has_enabled_checkbox(self, qtbot):
        col = RenameColumn(ExtSource())
        popup = ColumnSettingsPopup(col, is_ext=True)
        qtbot.addWidget(popup)
        checkboxes = popup.findChildren(QtWidgets.QCheckBox)
        enabled_cb = [cb for cb in checkboxes if "Include" in cb.text()]
        assert len(enabled_cb) == 1
        assert enabled_cb[0].isChecked()
        enabled_cb[0].setChecked(False)
        assert not col.enabled

    def test_only_sources_that_follow_the_row_order_offer_resequence(self, qtbot):
        received = []
        for source in (SequentialSource(), NameSource()):
            popup = ColumnSettingsPopup(RenameColumn(source))
            qtbot.addWidget(popup)
            popup.resequence_requested.connect(lambda: received.append(True))
            for button in popup.findChildren(QtWidgets.QPushButton):
                if "Re-sequence" in button.text():
                    button.click()
        assert received == [True]


class TestPostProcessToggles:
    def _popup(self, qtbot):
        col = RenameColumn(NameSource())
        popup = ColumnSettingsPopup(col)
        qtbot.addWidget(popup)
        toggles = {b.text().split(" ", 1)[-1]: b for b in popup.findChildren(ToggleButton)}
        return col.post, popup, toggles

    def test_reenabling_replace_applies_the_shown_values(self, qtbot):
        post, popup, toggles = self._popup(qtbot)
        toggles["Replace"].setChecked(True)
        find_e, repl_e = [e for e in popup.findChildren(QtWidgets.QLineEdit) if e.placeholderText() in ("Find", "Replace")]
        find_e.setText("_")
        repl_e.setText("-")
        toggles["Replace"].setChecked(False)
        assert (post.find, post.replace) == ("", "")
        toggles["Replace"].setChecked(True)
        assert (post.find, post.replace) == ("_", "-")

    def test_reenabling_insert_applies_the_shown_values(self, qtbot):
        post, popup, toggles = self._popup(qtbot)
        toggles["Insert"].setChecked(True)
        prefix_e = next(e for e in popup.findChildren(QtWidgets.QLineEdit) if e.placeholderText() == "prefix")
        prefix_e.setText("x_")
        toggles["Insert"].setChecked(False)
        toggles["Insert"].setChecked(True)
        assert post.prefix == "x_"

    def test_trim_end_zero_keeps_the_whole_name(self, qtbot):
        post, popup, toggles = self._popup(qtbot)
        toggles["Trim"].setChecked(True)
        start_s, end_s = popup.findChildren(QtWidgets.QSpinBox)[:2]
        start_s.setValue(1)
        end_s.setValue(2)
        end_s.setValue(0)
        assert post.apply("abcdef") == "bcdef"
        toggles["Trim"].setChecked(False)
        toggles["Trim"].setChecked(True)
        assert (post.trim_start, post.trim_end) == (1, None)
