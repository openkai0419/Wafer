import os
import threading
from pathlib import Path
from unittest.mock import patch

import pytest
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from wafer.builtins.batch_renamer.widget import BatchRenameWidget, read_metadata
from wafer.builtins.batch_renamer.engine import ExtSource, RenameColumn, RenameEngine, RenameResult, file_key
from wafer.builtins.rename_sources import MetaSource, NameSource, FixedSource, SequentialSource
from wafer.builtins.batch_renamer.widget import BatchRenamerPlugin
from wafer.core.db.file_db import FileDB
from wafer.qt.common.dpi import dpix
from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.layout.dock import FloatingWindow


@pytest.fixture
def tmp_files(tmp_path):
    files = []
    for name in ["a.jpg", "b.jpg", "c.jpg"]:
        f = tmp_path / name
        f.write_bytes(b"\x00" * 16)
        files.append(f)
    return files


class TestWidgetInit:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_data_ready_refreshes_preview(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._on_metadata_loaded({})
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg.close()


class TestFileExistenceCheck:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_refresh_flags_missing_file(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        tmp_files[1].unlink()
        dlg._results = []
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        assert [r.missing for r in dlg._results] == [False, True, False]
        assert "1 missing file(s)" in dlg._status.text()
        assert not dlg._rename_btn.isEnabled()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_refresh_flags_existing_file_outside_batch(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files[:1])
        dlg._columns[0].overrides[file_key(tmp_files[0])] = "b"
        dlg._results = []
        dlg._refresh()
        qtbot.waitUntil(lambda: len(dlg._results) == 1, timeout=5000)
        assert dlg._results[0].new_name == "b.jpg"
        assert dlg._results[0].conflict
        assert not dlg._rename_btn.isEnabled()
        dlg.close()


class TestExecuteChecksExistence:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_execute_skips_missing_without_touching_disk(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        results, _ = RenameEngine.preview(tmp_files, dlg._columns, dlg._ext_column, {})
        results[0].missing = True
        dlg._on_refresh_done(results, list(tmp_files), [])
        with patch.object(dlg, "_confirm_rename") as confirm, patch.object(Path, "exists", side_effect=AssertionError("main-thread exists()")):
            dlg._execute()
        confirm.assert_not_called()
        dlg.close()


class TestReadMetadata:
    def test_without_a_database_reads_timestamps_from_the_file(self, tmp_path):
        f = tmp_path / "a.txt"
        f.write_text("hello")
        st = os.stat(f)
        meta = read_metadata(None, [f])[file_key(f)]
        assert float(meta["modified"]) == pytest.approx(st.st_mtime, abs=1)
        assert float(meta["created"]) == pytest.approx(st.st_ctime, abs=1)

    def test_missing_file_and_database_give_nothing(self, tmp_path):
        assert read_metadata(tmp_path / "missing.db", [tmp_path / "gone.jpg"]) == {}

    def _db(self, tmp_path, sources, paths, meta=()):
        db_path = tmp_path / "rename.db"
        db = FileDB(db_path)
        db.start()
        db.initialize_database()
        db.upsert_sources(sources, paths, list(meta))
        return db, db_path

    def test_fetches_standard_and_custom_metadata(self, tmp_path):
        key = file_key(Path("Z:/a.jpg"))
        db, db_path = self._db(
            tmp_path,
            [(key, "hash-a", 2048, 1700000000.0, 1600000000.0, 1800000000.0)],
            [(key, key, "actual.jpg", 1.0, None)],
            [(key, "name", "stale-meta-name", None), (key, "exif.width", "100", 100.0)],
        )
        db.upsert_results([], [], [(key, "rating", "5", 5.0)], [])
        db.close()

        meta = read_metadata(db_path, [Path("Z:/a.jpg")])[key]

        assert meta["path"] == key
        assert meta["name"] == "actual.jpg"
        assert meta["size"] == "2048"
        assert meta["modified"] == "1700000000.0"
        assert meta["created"] == "1600000000.0"
        assert meta["collected"] == "1800000000.0"
        assert meta["exif.width"] == "100"
        assert meta["rating"] == "5"

    def test_fills_only_the_timestamps_the_database_lacks(self, tmp_path):
        f = tmp_path / "c.txt"
        f.write_text("hello")
        key = file_key(f)
        db, db_path = self._db(tmp_path, [(key, "hash-c", None, 1000.0, None, None)], [(key, key, "c.txt", 1.0, None)])
        db.close()

        meta = read_metadata(db_path, [f])[key]

        assert meta["modified"] == "1000.0"
        assert float(meta["created"]) == pytest.approx(os.stat(f).st_ctime, abs=1)


class TestSerialiseColumns:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_serialise_has_source_defaults(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        state = dlg.save_state()
        assert "source_defaults" in state
        assert "name" in state["source_defaults"]
        assert "ext" in state["source_defaults"]
        assert "columns" not in state
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_serialise_captures_source_settings(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._columns.append(RenameColumn(SequentialSource(start=5, padding=4)))
        state = dlg.save_state()
        assert state["source_defaults"]["seq"]["start"] == 5
        assert state["source_defaults"]["seq"]["padding"] == 4
        dlg.close()


class TestColumnRestore:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_always_starts_with_name_column(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        dlg.restore_state(
            {
                "source_defaults": {
                    "seq": {"type": "seq", "start": 10, "step": 2, "padding": 5},
                },
            }
        )
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        assert len(dlg._columns) == 1
        assert isinstance(dlg._columns[0].source, NameSource)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_post_process_always_clean(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        dlg.restore_state(
            {
                "source_defaults": {"name": {"type": "name"}},
            }
        )
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        assert dlg._columns[0].post.prefix == ""
        assert dlg._columns[0].post.suffix == ""
        assert dlg._columns[0].post.case_mode == ""
        assert dlg._ext_column.post.prefix == ""
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_source_defaults_applied_on_add_column(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        dlg.restore_state(
            {
                "source_defaults": {
                    "seq": {"type": "seq", "start": 10, "step": 2, "padding": 5},
                },
            }
        )
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._add_column(SequentialSource)
        seq_col = dlg._columns[-1]
        assert isinstance(seq_col.source, SequentialSource)
        assert seq_col.source.start == 10
        assert seq_col.source.step == 2
        assert seq_col.source.padding == 5
        assert seq_col.post.prefix == ""
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_add_column_without_defaults_uses_source_default(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._add_column(SequentialSource)
        seq_col = dlg._columns[-1]
        assert seq_col.source.start == 1
        assert seq_col.source.padding == 3
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_ext_column_always_reset(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        dlg.restore_state(
            {
                "source_defaults": {"ext": {"type": "ext", "mode": "custom", "custom": "webp"}},
            }
        )
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        assert dlg._ext_column.source.mode == "keep"
        assert dlg._ext_column.enabled is True
        dlg.close()


class TestPluginStateIntegration:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_plugin_save_state_delegates_to_widget(self, mock_init, qtbot, tmp_files):
        plugin = BatchRenamerPlugin()
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        widget.set_files(tmp_files)
        widget.show()
        widget.hide()
        state = plugin.save_ui_state()
        assert "source_defaults" in state
        widget.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_plugin_restore_then_create_widget(self, mock_init, qtbot, tmp_files):
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state(
            {
                "source_defaults": {
                    "seq": {"type": "seq", "start": 7, "step": 1, "padding": 4},
                },
            }
        )
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        widget.set_files(tmp_files)
        assert len(widget._columns) == 1
        assert isinstance(widget._columns[0].source, NameSource)
        widget._add_column(SequentialSource)
        assert widget._columns[-1].source.start == 7
        widget.close()

    def test_plugin_save_state_returns_cached_when_no_widget(self):
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state({"row_opacity": 50})
        assert plugin.save_ui_state() == {"row_opacity": 50}

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_plugin_restore_reapplies_to_live_widget(self, mock_init, qtbot):
        plugin = BatchRenamerPlugin()
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        assert widget._thumb_resolution == 512
        plugin.restore_ui_state({"thumb_resolution": 256, "row_opacity": 40, "outer_dir": "TB"})
        assert widget._thumb_resolution == 256
        assert widget._opacity_sliders["row"].value() == 40
        assert widget._split.direction == "TB"
        widget.close()

    def test_plugin_restore_separate_thumb_fit_modes(self, qtbot):
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state({"row_thumb_fit_mode": "contain", "sel_thumb_fit_mode": "cover"})
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        assert widget._overlays["row"].fit_mode == "contain"
        assert widget._overlays["sel"].fit_mode == "cover"
        widget.close()


from wafer.core.platform.file_operations import CANCELLED, OperationResult


def _ok_result(src="", dst=""):
    return OperationResult(action="move", src=str(src), dst=str(dst), status="ok")


def _err_result(src="", error="error"):
    return OperationResult(action="move", src=str(src), dst="", status="error", error=error)


RENAME = "wafer.builtins.batch_renamer.widget.rename_files_with_ui"
NOTIFIER = "wafer.builtins.batch_renamer.widget.Notifier"


class TestRenameExecution:
    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_rename_hands_every_pair_to_the_file_executor(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        renames = [(f, f.parent / f"{name}.jpg") for f, name in zip(tmp_files, "xyz")]
        mock_rename.return_value = [_ok_result(src, dst) for src, dst in renames]
        with patch.object(dlg, "_refresh"):
            dlg._do_rename(renames)
        mock_rename.assert_called_once_with(renames, parent=dlg)
        dlg.close()

    @pytest.mark.parametrize(
        ("results", "level", "text"),
        [
            ([OperationResult(action="skip", src="", dst="", status="skipped")], "info", "1 file(s) skipped"),
            ([_err_result("", "permission denied")], "warning", "1 file(s) failed"),
            ([_ok_result("", "")], "info", "1 file(s) renamed"),
        ],
    )
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_the_result_is_reported(self, mock_init, qtbot, tmp_files, results, level, text):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        with patch(RENAME, return_value=results), patch(NOTIFIER) as notifier, patch.object(dlg, "_rebuild"):
            dlg._do_rename([(tmp_files[0], tmp_files[0].parent / "x.jpg")])
        assert text in getattr(notifier, level).call_args[0][0]
        dlg.close()


    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_rename_says_so_when_no_name_changes(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(dlg._rename_btn.isEnabled, timeout=5000)
        with patch(NOTIFIER) as notifier, patch.object(dlg, "_confirm_rename") as confirm:
            dlg._rename_btn.click()
        notifier.info.assert_called_once()
        confirm.assert_not_called()
        dlg.close()


class TestRenameStaysOpen:
    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_dialog_stays_open_after_rename(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg.show()
        mock_rename.return_value = [_ok_result(tmp_files[0], tmp_files[0].parent / "x.jpg")]
        with patch.object(dlg, "_refresh"):
            dlg._do_rename([(tmp_files[0], tmp_files[0].parent / "x.jpg")])
        assert dlg.isVisible()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_renamed_files_keep_their_place_and_metadata(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._metadata = {file_key(tmp_files[0]): {"tag": "val"}}
        new_a = tmp_files[0].parent / "x.jpg"
        new_b = tmp_files[1].parent / "y.jpg"
        mock_rename.return_value = [_ok_result(tmp_files[0], new_a), _err_result(tmp_files[1], "fail")]
        with patch.object(dlg, "_refresh"):
            dlg._do_rename([(tmp_files[0], new_a), (tmp_files[1], new_b)])
        assert dlg._files == [new_a, tmp_files[1], tmp_files[2]]
        assert dlg._sequence == [new_a, tmp_files[1], tmp_files[2]]
        assert dlg._metadata == {file_key(new_a): {"tag": "val"}}
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_thumb_cache_cleared(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._thumbs.store("fake", None)
        dlg._thumb_visible.add(0)
        mock_rename.return_value = [_ok_result(tmp_files[0], tmp_files[0].parent / "x.jpg")]
        with patch.object(dlg, "_refresh"):
            dlg._do_rename([(tmp_files[0], tmp_files[0].parent / "x.jpg")])
        assert len(dlg._thumbs) == 0
        assert len(dlg._thumb_visible) == 0
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_columns_reset_after_rename(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._columns.append(RenameColumn(FixedSource()))
        mock_rename.return_value = [_ok_result(tmp_files[0], tmp_files[0].parent / "x.jpg")]
        with patch.object(dlg, "_rebuild"):
            dlg._do_rename([(tmp_files[0], tmp_files[0].parent / "x.jpg")])
        assert len(dlg._columns) == 1
        assert isinstance(dlg._columns[0].source, NameSource)
        assert isinstance(dlg._ext_column.source, ExtSource)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_order_preserved_after_rename(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        new_a = tmp_files[0].parent / "z.jpg"
        mock_rename.return_value = [_ok_result(tmp_files[0], new_a)]
        dlg._do_rename([(tmp_files[0], new_a)])
        qtbot.waitUntil(lambda: [r.segments[0] for r in dlg._results] == ["z", "b", "c"], timeout=5000)
        assert [p.name for p in dlg._row_paths] == ["z.jpg", "b.jpg", "c.jpg"]
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_the_selected_files_stay_selected_after_they_are_renamed(self, mock_rename, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._select_rows([0, 1], 0)
        pairs = [(old, old.parent / name) for old, name in zip(tmp_files[:2], ("z.jpg", "y.jpg"), strict=True)]
        mock_rename.return_value = [_ok_result(old, new) for old, new in pairs]

        dlg._do_rename(pairs)

        qtbot.waitUntil(lambda: [p.name for p in dlg._row_paths] == ["z.jpg", "y.jpg", "c.jpg"], timeout=5000)
        assert dlg._selected_rows(dlg._orig_view) == [0, 1]
        assert dlg._selected_row == 0
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    @patch(RENAME)
    def test_reset_preserves_source_defaults(self, mock_rename, mock_init, qtbot, tmp_files):
        from wafer.builtins.rename_sources import RandomSource

        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._columns.append(RenameColumn(RandomSource(chars="hex", length=12)))
        dlg._ext_column.source.mode = "lower"
        dlg._remember_source_settings()
        mock_rename.return_value = [_ok_result(tmp_files[0], tmp_files[0].parent / "x.jpg")]
        with patch.object(dlg, "_rebuild"):
            dlg._do_rename([(tmp_files[0], tmp_files[0].parent / "x.jpg")])
        assert dlg._source_settings["random"] == {"chars": "hex", "length": 12}
        assert dlg._ext_column.source.mode == "lower"
        dlg.close()


class TestProgressiveThumbnailLoading:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_thumbnail_loaded_updates_cache(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        key = file_key(tmp_files[0])
        dlg._thumbs.store(key, QtGui.QImage(10, 10, QtGui.QImage.Format_RGB32))
        assert not dlg._thumbs.get(key).isNull()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_thumbnail_null_image_stores_empty_pixmap(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        key = file_key(tmp_files[0])
        dlg._thumbs.store(key, None)
        assert dlg._thumbs.get(key).isNull()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_thumbnail_loaded_after_row_excluded(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        excluded_key = file_key(tmp_files[1])
        dlg.remove_files([tmp_files[1]])
        dlg._thumbs.store(excluded_key, QtGui.QImage(10, 10, QtGui.QImage.Format_RGB32))
        assert excluded_key in dlg._thumbs
        assert len(dlg._files) == 2
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_hide_keeps_loading(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.show()
        dlg.set_files(tmp_files)
        init_cancel = dlg._load_slot.renew()
        with patch.object(dlg._thumbs, "cancel_all") as spy:
            dlg.hide()
        spy.assert_not_called()
        assert not init_cancel.is_cancelled()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_destroy_cancels_loading(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        init_cancel = dlg._load_slot.renew()
        dlg.destroyed.emit()
        assert init_cancel.is_cancelled()
        dlg.close()


class TestSegTableSelectionSync:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_seg_click_updates_selected_row(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        index = dlg._seg_model.index(1, 0)
        dlg._seg_table.selectionModel().select(index, QtCore.QItemSelectionModel.ClearAndSelect)
        assert dlg._selected_row == 1
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_seg_selection_syncs_preview(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        index = dlg._seg_model.index(2, 0)
        dlg._seg_table.selectionModel().select(index, QtCore.QItemSelectionModel.ClearAndSelect)
        preview_rows = {item.row() for item in dlg._orig_view.selectionModel().selectedIndexes()}
        assert preview_rows == {2}
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_preview_selection_syncs_seg(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        index = dlg._preview_model.index(0, 1)
        dlg._result_view.selectionModel().select(index, QtCore.QItemSelectionModel.ClearAndSelect)
        seg_rows = {item.row() for item in dlg._seg_table.selectionModel().selectedIndexes()}
        assert seg_rows == {0}
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_changing_a_setting_keeps_the_selection(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._select_rows([1, 2], 2)
        dlg._columns[0].post.prefix = "x_"
        dlg._on_settings_changed()
        qtbot.waitUntil(lambda: dlg._results[0].new_name == "x_a.jpg", timeout=5000)
        for view in (dlg._seg_table, dlg._orig_view, dlg._result_view):
            assert {i.row() for i in view.selectionModel().selectedIndexes()} == {1, 2}
        assert dlg._selected_row == 2
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_selected_rows_are_filled_with_accent_in_every_table(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.resize(800, 500)
        dlg.show()
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._orig_view.selectionModel().select(dlg._preview_model.index(1, 0), QtCore.QItemSelectionModel.ClearAndSelect)
        accent = QtGui.QColor(dlg._p.accent)

        def color_at_cell_edge(view, row, column):
            rect = view.visualRect(view.model().index(row, column))
            image = view.viewport().grab().toImage()
            return image.pixelColor(image.width() * (rect.right() - 2) // view.viewport().width(), image.height() * rect.center().y() // view.viewport().height())

        for view, column in ((dlg._orig_view, 0), (dlg._result_view, 1), (dlg._seg_table, 0)):
            assert color_at_cell_edge(view, 1, column).rgb() == accent.rgb()
            assert color_at_cell_edge(view, 0, column).rgb() != accent.rgb()
        dlg.close()


class TestStatusClickNavigation:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_scroll_to_next_issue_no_issues(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        before = dlg._selected_row
        dlg._scroll_to_next_issue()
        assert dlg._selected_row == before
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_scroll_to_next_issue_finds_conflict(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        results = [
            RenameResult(original="a.jpg", segments=["a", ".jpg"], new_name="a.jpg"),
            RenameResult(original="b.jpg", segments=["b", ".jpg"], new_name="b.jpg", conflict=True),
            RenameResult(original="c.jpg", segments=["c", ".jpg"], new_name="c.jpg"),
        ]
        dlg._on_refresh_done(results, list(tmp_files), [])
        dlg._selected_row = -1
        dlg._scroll_to_next_issue()
        assert dlg._selected_row == 1
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_refresh_keeps_the_rows_still_listed_when_the_current_file_was_renamed(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)

        def refresh(paths):
            results = [RenameResult(original=Path(p).name, segments=[Path(p).stem, ".jpg"], new_name=Path(p).name) for p in paths]
            dlg._on_refresh_done(results, paths, [])

        refresh(list(tmp_files))
        dlg._select_rows([0, 1], 0)
        refresh([str(Path(tmp_files[0]).with_name("renamed.jpg")), *tmp_files[1:]])
        assert dlg._selected_rows(dlg._orig_view) == [1]
        assert dlg._selected_row == 1
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_scroll_wraps_around(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        results = [
            RenameResult(original="a.jpg", segments=["a", ".jpg"], new_name="a.jpg", conflict=True),
            RenameResult(original="b.jpg", segments=["b", ".jpg"], new_name="b.jpg"),
            RenameResult(original="c.jpg", segments=["c", ".jpg"], new_name="c.jpg"),
        ]
        dlg._on_refresh_done(results, list(tmp_files), [])
        dlg._selected_row = 2
        dlg._scroll_to_next_issue()
        assert dlg._selected_row == 0
        dlg.close()


class TestOpacitySlider:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_gear_button_opens_and_closes_popup(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg.show()
        assert dlg._thumb_settings_popup is None
        dlg._toggle_thumb_settings_popup()
        assert dlg._thumb_settings_popup is not None
        assert dlg._thumb_settings_popup.isVisible()
        assert dlg._thumb_settings_popup.content_widget() is dlg._thumb_settings_content
        dlg._toggle_thumb_settings_popup()
        assert not dlg._thumb_settings_popup.isVisible()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_row_slider_changes_row_opacity(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._opacity_sliders["row"].setValue(50)
        assert dlg._overlays["row"].opacity == pytest.approx(0.5)
        assert dlg._overlays["sel"].opacity == pytest.approx(0.2)
        dlg._opacity_sliders["row"].setValue(0)
        assert dlg._overlays["row"].opacity == 0.0
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_sel_slider_changes_sel_opacity(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._opacity_sliders["sel"].setValue(70)
        assert dlg._overlays["sel"].opacity == pytest.approx(0.7)
        assert dlg._overlays["row"].opacity == pytest.approx(0.2)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_row_thumb_fit_button_toggles_left_overlay_mode(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        assert dlg._overlays["row"].fit_mode == "cover"
        dlg._fit_buttons["row"].setChecked(True)
        assert dlg._overlays["row"].fit_mode == "contain"
        assert dlg._overlays["sel"].fit_mode == "cover"
        dlg._fit_buttons["row"].setChecked(False)
        assert dlg._overlays["row"].fit_mode == "cover"
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_sel_thumb_fit_button_toggles_right_overlay_mode(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._fit_buttons["sel"].setChecked(True)
        assert dlg._overlays["row"].fit_mode == "cover"
        assert dlg._overlays["sel"].fit_mode == "contain"
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_thumb_fit_mode_serialised(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._set_thumb_fit_mode("row", "contain")
        dlg._set_thumb_fit_mode("sel", "cover")
        state = dlg.save_state()
        assert state["row_thumb_fit_mode"] == "contain"
        assert state["sel_thumb_fit_mode"] == "cover"
        dlg.close()

    def test_preview_row_height_ratio_square_and_scaled(self, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg.resize(dpix(600), dpix(500))
        dlg.show()
        qtbot.waitExposed(dlg)
        w = dlg._orig_view.viewport().width()
        seg_h = dlg._seg_table.verticalHeader().defaultSectionSize()
        dlg._preview_row_height_slider.setValue(100)
        assert dlg._orig_view.verticalHeader().defaultSectionSize() == max(dpix(20), w)
        dlg._preview_row_height_slider.setValue(50)
        assert dlg._orig_view.verticalHeader().defaultSectionSize() == max(dpix(20), round(w * 0.5))
        dlg._preview_row_height_slider.setValue(200)
        assert dlg._orig_view.verticalHeader().defaultSectionSize() == max(dpix(20), round(w * 2.0))
        assert dlg._seg_table.verticalHeader().defaultSectionSize() == seg_h
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_preview_row_ratio_serialised(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._preview_row_height_slider.setValue(60)
        state = dlg.save_state()
        assert state["preview_row_ratio"] == 60
        dlg.close()

    def test_preview_row_ratio_restored(self, qtbot):
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state({"preview_row_ratio": 70})
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        assert widget._preview_row_height_slider.value() == 70
        widget.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_split_directions_serialised(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._set_split_direction("outer", "RL")
        dlg._set_split_direction("inner", "BT")
        state = dlg.save_state()
        assert state["outer_dir"] == "RL"
        assert state["inner_dir"] == "BT"
        assert isinstance(state["outer_sizes"], list)
        assert isinstance(state["inner_sizes"], list)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_set_split_direction_changes_orientation(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._set_split_direction("outer", "LR")
        assert dlg._split.orientation() == Qt.Horizontal
        dlg._set_split_direction("inner", "TB")
        assert dlg._inner_split.orientation() == Qt.Vertical
        dlg.close()

    def test_scroll_anchor_skips_when_visible(self, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: dlg._preview_model.rowCount() == 3, timeout=5000)
        dlg.resize(dpix(600), dpix(500))
        dlg.show()
        qtbot.waitExposed(dlg)
        before = dlg._orig_view.verticalScrollBar().value()
        dlg._scroll_anchor_into_view(0)
        assert dlg._orig_view.verticalScrollBar().value() == before
        dlg.close()

    def test_split_sizes_restored(self, qtbot):
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state({"outer_dir": "TB", "outer_sizes": [dpix(300), dpix(100)]})
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        widget._stack.setCurrentWidget(widget._rename_page)
        widget.resize(dpix(600), dpix(500))
        widget.show()
        qtbot.waitExposed(widget)
        assert widget._split.sizes()[0] > widget._split.sizes()[1]
        widget.close()

    def test_selection_anchor_prefers_current_index(self, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: dlg._preview_model.rowCount() == 3, timeout=5000)
        dlg._select_rows([0, 1, 2], 1)
        assert dlg._selection_anchor_row(dlg._orig_view) == 1
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_remove_files(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg.remove_files([tmp_files[0], tmp_files[2]])
        assert dlg._files == [tmp_files[1]]
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_remove_files_all_resets(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg.remove_files(tmp_files)
        assert dlg._files == []
        dlg.close()


class TestThumbnailFitMode:
    def test_cover_scales_outside_rect(self):
        from wafer.builtins.batch_renamer.overlay import ThumbnailOverlay

        pix = QtGui.QPixmap(100, 50)
        rect = QtCore.QRect(0, 0, 100, 100)
        target = ThumbnailOverlay._scaled_rect(pix, rect, "cover")
        assert target == QtCore.QRect(-50, 0, 200, 100)

    def test_contain_scales_inside_rect(self):
        from wafer.builtins.batch_renamer.overlay import ThumbnailOverlay

        pix = QtGui.QPixmap(100, 50)
        rect = QtCore.QRect(0, 0, 100, 100)
        target = ThumbnailOverlay._scaled_rect(pix, rect, "contain")
        assert target == QtCore.QRect(0, 25, 100, 50)


class TestAllColumnsEditable:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_name_and_ext_columns_editable(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        for section in (0, dlg._ext_section):
            idx = dlg._seg_model.index(0, section)
            assert dlg._seg_model.flags(idx) & Qt.ItemIsEditable
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_add_column_not_editable(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        add_sec = dlg._add_section
        idx = dlg._seg_model.index(0, add_sec)
        flags = dlg._seg_model.flags(idx)
        assert not (flags & Qt.ItemIsEditable)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_edit_name_column_stores_override(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        with patch.object(dlg, "_refresh"):
            idx = dlg._seg_model.index(0, 0)
            dlg._seg_model.setData(idx, "custom_name", Qt.EditRole)
            path_key = dlg._row_keys[0]
            assert path_key in dlg._columns[0].overrides
            assert dlg._columns[0].overrides[path_key] == "custom_name"
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_edit_ext_column_stores_override(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        ext_sec = dlg._ext_section
        with patch.object(dlg, "_refresh"):
            idx = dlg._seg_model.index(0, ext_sec)
            dlg._seg_model.setData(idx, ".png", Qt.EditRole)
            path_key = dlg._row_keys[0]
            assert path_key in dlg._ext_column.overrides
            assert dlg._ext_column.overrides[path_key] == ".png"
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_restore_name_column_clears_override_and_recomputes_result(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)

        idx = dlg._seg_model.index(0, 0)
        path_key = dlg._row_keys[0]
        original = dlg._results[0].segments[0]

        dlg._seg_model.setData(idx, "custom_name", Qt.EditRole)
        qtbot.waitUntil(
            lambda: dlg._results[0].segments[0] == "custom_name" and dlg._columns[0].overrides.get(path_key) == "custom_name",
            timeout=5000,
        )

        dlg._restore_cell_overrides([(0, 0)])

        qtbot.waitUntil(
            lambda: path_key not in dlg._columns[0].overrides and dlg._results[0].segments[0] == original,
            timeout=5000,
        )
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_restore_ext_column_clears_override_and_refreshes(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)

        ext_sec = dlg._ext_section
        idx = dlg._seg_model.index(0, ext_sec)
        path_key = dlg._row_keys[0]

        with patch.object(dlg, "_refresh") as refresh:
            dlg._seg_model.setData(idx, ".png", Qt.EditRole)
            assert dlg._ext_column.overrides[path_key] == ".png"
            refresh.reset_mock()

            dlg._restore_cell_overrides([(0, ext_sec)])

            assert path_key not in dlg._ext_column.overrides
            refresh.assert_called_once_with(auto_size=False)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_restore_selected_overrides_clears_only_selected_cells(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)

        ext_sec = dlg._ext_section
        name_idx_0 = dlg._seg_model.index(0, 0)
        ext_idx_0 = dlg._seg_model.index(0, ext_sec)
        name_idx_1 = dlg._seg_model.index(1, 0)
        path_key_0 = dlg._row_keys[0]
        path_key_1 = dlg._row_keys[1]

        with patch.object(dlg, "_refresh") as refresh:
            dlg._seg_model.setData(name_idx_0, "custom_name", Qt.EditRole)
            dlg._seg_model.setData(ext_idx_0, ".png", Qt.EditRole)
            dlg._seg_model.setData(name_idx_1, "other_name", Qt.EditRole)
            refresh.reset_mock()

            sel = dlg._seg_table.selectionModel()
            sel.select(name_idx_0, QtCore.QItemSelectionModel.ClearAndSelect)
            sel.select(name_idx_1, QtCore.QItemSelectionModel.Select)

            dlg._restore_cell_overrides(dlg._selected_segment_cells())

            assert path_key_0 not in dlg._columns[0].overrides
            assert path_key_1 not in dlg._columns[0].overrides
            assert dlg._ext_column.overrides[path_key_0] == ".png"
            refresh.assert_called_once_with(auto_size=False)
        dlg.close()


class TestSegmentEditingNavigation:
    def _prepare_dialog(self, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.resize(640, 480)
        dlg.set_files(tmp_files)
        dlg._columns.append(RenameColumn(FixedSource("fixed")))
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg.show()
        qtbot.waitExposed(dlg)
        return dlg

    def _open_editor(self, dlg, qtbot, row, column):
        index = dlg._seg_model.index(row, column)
        dlg._seg_table.setCurrentIndex(index)
        dlg._seg_table.setFocus()
        dlg._seg_table.edit(index)
        qtbot.waitUntil(dlg._seg_table.is_editing, timeout=3000)
        editor = dlg._seg_table.findChild(QtWidgets.QLineEdit)
        assert editor is not None
        return editor

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_enter_opens_current_editor(self, mock_init, qtbot, tmp_files):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            index = dlg._seg_model.index(0, 0)
            dlg._seg_table.setCurrentIndex(index)
            dlg._seg_table.setFocus()
            qtbot.keyClick(dlg._seg_table, Qt.Key_Return)
            qtbot.waitUntil(dlg._seg_table.is_editing, timeout=3000)
        finally:
            dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_f2_opens_current_editor(self, mock_init, qtbot, tmp_files):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            index = dlg._seg_model.index(0, 0)
            dlg._seg_table.setCurrentIndex(index)
            dlg._seg_table.setFocus()
            qtbot.keyClick(dlg._seg_table, Qt.Key_F2)
            qtbot.waitUntil(dlg._seg_table.is_editing, timeout=3000)
        finally:
            dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_enter_ignores_add_column(self, mock_init, qtbot, tmp_files):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            index = dlg._seg_model.index(0, dlg._add_section)
            dlg._seg_table.setCurrentIndex(index)
            dlg._seg_table.setFocus()
            qtbot.keyClick(dlg._seg_table, Qt.Key_Return)
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents)
            assert not dlg._seg_table.is_editing()
        finally:
            dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_tab_moves_to_next_row_same_column(self, mock_init, qtbot, tmp_files):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            fixed_col = 1
            editor = self._open_editor(dlg, qtbot, 0, fixed_col)
            editor.setFocus()
            qtbot.keyClick(editor, Qt.Key_Tab)

            qtbot.waitUntil(
                lambda: dlg._seg_table.currentIndex().row() == 1 and dlg._seg_table.currentIndex().column() == fixed_col and dlg._seg_table.is_editing(),
                timeout=3000,
            )
        finally:
            dlg.close()

    @pytest.mark.parametrize("key", [Qt.Key_Return, Qt.Key_Tab])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_leaving_a_cell_unchanged_does_not_pin_it(self, mock_init, qtbot, tmp_files, key):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            source = SequentialSource()
            dlg._columns[1] = RenameColumn(source)
            dlg._rebuild()
            qtbot.waitUntil(lambda: dlg._results[0].segments[1] == "001", timeout=5000)
            editor = self._open_editor(dlg, qtbot, 0, 1)
            qtbot.keyClick(editor, key)
            qtbot.waitUntil(lambda: dlg._seg_table.findChild(QtWidgets.QLineEdit) is not editor, timeout=3000)
            source.start = 5
            results, _ = RenameEngine.preview(tmp_files, dlg._columns, dlg._ext_column)
            assert [r.segments[1] for r in results] == ["005", "006", "007"]
        finally:
            dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_shift_tab_moves_to_previous_row_same_column(self, mock_init, qtbot, tmp_files):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            fixed_col = 1
            editor = self._open_editor(dlg, qtbot, 1, fixed_col)
            dlg._seg_table.closeEditor(editor, QtWidgets.QAbstractItemDelegate.EditPreviousItem)

            qtbot.waitUntil(
                lambda: dlg._seg_table.currentIndex().row() == 0 and dlg._seg_table.currentIndex().column() == fixed_col and dlg._seg_table.is_editing(),
                timeout=3000,
            )
        finally:
            dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_tab_at_last_row_does_not_wrap(self, mock_init, qtbot, tmp_files):
        dlg = self._prepare_dialog(qtbot, tmp_files)
        try:
            fixed_col = 1
            editor = self._open_editor(dlg, qtbot, 2, fixed_col)
            dlg._seg_table.closeEditor(editor, QtWidgets.QAbstractItemDelegate.EditNextItem)

            qtbot.waitUntil(lambda: not dlg._seg_table.is_editing(), timeout=3000)
            assert dlg._seg_table.currentIndex().row() == 2
            assert dlg._seg_table.currentIndex().column() == fixed_col
        finally:
            dlg.close()


class TestScrollSync:
    @pytest.mark.parametrize("scrolled", ["_orig_view", "_result_view", "_seg_table"])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_thumbnails_stay_over_their_rows_when_scrolled(self, mock_init, qtbot, tmp_path, scrolled):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.resize(900, 700)
        dlg.show()
        dlg.set_files([tmp_path / f"{i:03}.png" for i in range(200)])
        qtbot.waitUntil(lambda: dlg._orig_view.verticalScrollBar().maximum() > 0 and dlg._seg_table.verticalScrollBar().maximum() > 0, timeout=5000)
        getattr(dlg, scrolled).verticalScrollBar().setValue(30)
        assert dlg._orig_view.verticalScrollBar().value() > 0
        for view, overlay in ((dlg._orig_view, dlg._overlays["row"]), (dlg._result_view, dlg._overlays["sel"])):
            assert overlay.geometry() == view.viewport().rect()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_preview_wheel_offsets_without_moving_seg(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        row_h = dlg._orig_view.verticalHeader().defaultSectionSize() or 1
        for view in (dlg._orig_view, dlg._result_view):
            view.verticalScrollBar().setRange(0, 1000)
        seg_before = dlg._seg_table.verticalScrollBar().value()
        dlg._orig_view.verticalScrollBar().setValue(row_h * 2)
        assert dlg._seg_table.verticalScrollBar().value() == seg_before
        assert dlg._result_view.verticalScrollBar().value() == row_h * 2
        assert dlg._display_offset == row_h * 2 - seg_before * row_h
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_seg_scroll_applies_offset_when_enabled(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        row_h = dlg._orig_view.verticalHeader().defaultSectionSize() or 1
        for view in (dlg._orig_view, dlg._result_view):
            view.verticalScrollBar().setRange(0, 1000)
        dlg._display_offset = 5
        dlg._sync_from_seg(1)
        expected = min(1 * row_h + 5, dlg._orig_view.verticalScrollBar().maximum())
        assert dlg._orig_view.verticalScrollBar().value() == expected
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_sync_disabled_keeps_preview_independent(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._scroll_sync_check.setChecked(False)
        before = dlg._orig_view.verticalScrollBar().value()
        dlg._sync_from_seg(2)
        assert dlg._orig_view.verticalScrollBar().value() == before
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_sync_disabled_selection_does_not_scroll(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._orig_view.verticalScrollBar().setRange(0, 1000)
        dlg._scroll_sync_check.setChecked(False)
        before = dlg._orig_view.verticalScrollBar().value()
        dlg._scroll_anchor_into_view(2)
        assert dlg._orig_view.verticalScrollBar().value() == before
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_scroll_sync_serialised_and_restored(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._scroll_sync_check.setChecked(False)
        assert dlg.save_state()["scroll_sync_enabled"] is False
        dlg.close()
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state({"scroll_sync_enabled": False})
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        assert widget._scroll_sync_enabled is False
        widget.close()


class TestThumbnailResolution:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_resolution_change_keeps_cache(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._thumbs.store(file_key(tmp_files[0]), None)
        dlg._thumb_res_slider.setValue(BatchRenameWidget.THUMB_RESOLUTIONS.index(1024))
        assert dlg._thumb_resolution == 1024
        assert dlg._thumbs.size == 1024
        assert file_key(tmp_files[0]) in dlg._thumbs
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_higher_resolution_reloads_visible_low_resolution_thumbnails(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._thumbs.store(file_key(tmp_files[0]), QtGui.QImage(10, 10, QtGui.QImage.Format_RGB32), 10)
        dlg._results = [object()]
        dlg._row_keys = [file_key(tmp_files[0])]
        dlg._thumb_resolution = 1024
        dlg._thumbs.set_size(1024)
        dlg._thumb_visible.clear()
        with patch.object(dlg, "_visible_row_range", return_value=range(1)), patch.object(dlg._thumbs, "request") as request:
            BatchRenameWidget._update_visible_thumbnails.__wrapped__(dlg)
        assert [list(call.args[0]) for call in request.call_args_list] == [[file_key(tmp_files[0])]]
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_resolution_serialised_and_restored(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._thumb_res_slider.setValue(BatchRenameWidget.THUMB_RESOLUTIONS.index(2048))
        assert dlg.save_state()["thumb_resolution"] == 2048
        dlg.close()
        plugin = BatchRenamerPlugin()
        plugin.restore_ui_state({"thumb_resolution": 256})
        widget = plugin.create_widget()
        qtbot.addWidget(widget)
        assert widget._thumb_resolution == 256
        widget.close()


class TestSegmentEditingDeferredUpdate:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_cancel_all_pending_clears_deferred_updates(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: True)

        assert dlg._defer_while_editing("rebuild", lambda: None) is True
        assert dlg._defer_while_editing("refresh", lambda: None) is True
        assert dlg._defer_while_editing("apply", lambda: None) is True
        dlg._schedule_pending_update()

        dlg._cancel_all_pending()

        assert dlg._pending_update is None
        assert dlg._pending_update_scheduled is False
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_refresh_defers_while_segment_editor_is_active(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        editing = {"value": True}
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])

        with patch.object(dlg._dispatcher, "post") as post:
            dlg._refresh(auto_size=False)
            post.assert_not_called()

            editing["value"] = False
            dlg._schedule_pending_update()
            qtbot.waitUntil(lambda: post.called, timeout=3000)

        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_deferred_refresh_disables_rename_and_blocks_execute(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3 and dlg._rename_btn.isEnabled(), timeout=5000)
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: True)

        dlg._seg_model.setData(dlg._seg_model.index(0, 0), "custom_name", Qt.EditRole)

        assert not dlg._rename_btn.isEnabled()
        assert dlg._pending_update is not None
        with (
            patch.object(dlg, "_confirm_rename", return_value=True) as confirm,
            patch.object(dlg, "_do_rename") as do_rename,
        ):
            dlg._execute()
        confirm.assert_not_called()
        do_rename.assert_not_called()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_execute_while_editing_without_pending_queues_refresh(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3 and dlg._rename_btn.isEnabled(), timeout=5000)
        editing = {"value": True}
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])

        with patch.object(dlg._dispatcher, "post") as post:
            dlg._execute()
            assert not dlg._rename_btn.isEnabled()
            assert dlg._pending_update is not None
            post.assert_not_called()

            editing["value"] = False
            dlg._schedule_pending_update()
            qtbot.waitUntil(lambda: post.called, timeout=3000)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_pending_update_waits_for_editing_finished_without_reschedule_loop(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        editing = {"value": True}
        calls = []
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])

        assert dlg._defer_while_editing("refresh", lambda: calls.append("refresh")) is True
        dlg._schedule_pending_update()
        qtbot.waitUntil(lambda: not dlg._pending_update_scheduled, timeout=3000)

        assert calls == []
        assert dlg._pending_update is not None

        editing["value"] = False
        dlg._schedule_pending_update()
        qtbot.waitUntil(lambda: calls == ["refresh"], timeout=3000)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_refresh_done_defers_model_reset_while_segment_editor_is_active(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        results = [RenameResult(original=p.name, segments=[p.stem, p.suffix], new_name=p.name) for p in tmp_files]
        editing = {"value": True}
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])

        with patch.object(dlg._seg_model, "set_results", wraps=dlg._seg_model.set_results) as refresh:
            dlg._on_refresh_done(results, list(tmp_files), [], auto_size=False)
            refresh.assert_not_called()

            editing["value"] = False
            dlg._schedule_pending_update()
            qtbot.waitUntil(lambda: refresh.called, timeout=3000)

        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_deferred_refresh_takes_priority_over_stale_apply(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        editing = {"value": True}
        calls = []
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])

        assert dlg._defer_while_editing("apply", lambda: calls.append("apply")) is True
        assert dlg._defer_while_editing("refresh", lambda: calls.append("refresh")) is True

        editing["value"] = False
        dlg._schedule_pending_update()
        qtbot.waitUntil(lambda: calls == ["refresh"], timeout=3000)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_reset_discards_queued_deferred_apply(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files([tmp_files[0]])
        editing = {"value": True}
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])
        results = [RenameResult(original=tmp_files[0].name, segments=[tmp_files[0].stem, tmp_files[0].suffix], new_name=tmp_files[0].name)]

        dlg._on_refresh_done(results, [tmp_files[0]], [], auto_size=False)
        dlg._schedule_pending_update()

        calls = []
        with patch.object(dlg, "_apply_refresh_done", side_effect=lambda *args, **kwargs: calls.append((args, kwargs))):
            dlg.reset()
            editing["value"] = False
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents)

        assert calls == []
        assert dlg._files == []
        assert dlg._results == []
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_set_files_discards_queued_deferred_apply(self, mock_init, qtbot, tmp_files, monkeypatch):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files([tmp_files[0]])
        editing = {"value": True}
        monkeypatch.setattr(dlg._seg_table, "is_editing", lambda: editing["value"])
        results = [RenameResult(original=tmp_files[0].name, segments=[tmp_files[0].stem, tmp_files[0].suffix], new_name=tmp_files[0].name)]

        dlg._on_refresh_done(results, [tmp_files[0]], [], auto_size=False)
        dlg._schedule_pending_update()

        calls = []
        with (
            patch.object(dlg, "_apply_refresh_done", side_effect=lambda *args, **kwargs: calls.append((args, kwargs))),
            patch.object(dlg, "_refresh") as refresh,
        ):
            dlg.set_files([tmp_files[1]])
            editing["value"] = False
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents)

        refresh.assert_called_once_with()
        assert calls == []
        assert dlg._files == [tmp_files[1]]
        dlg.close()


class TestSort:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_set_files_preserves_input_order(self, mock_init, qtbot, tmp_path):
        files = []
        for name in ["b2.jpg", "a10.jpg", "a2.jpg"]:
            path = tmp_path / name
            path.write_bytes(b"x")
            files.append(path)
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(files)
        assert [p.name for p in dlg._files] == ["b2.jpg", "a10.jpg", "a2.jpg"]
        assert dlg._sequence == dlg._files
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_add_files_appends_at_end(self, mock_init, qtbot, tmp_path):
        initial = []
        for name in ["c.jpg", "a.jpg"]:
            path = tmp_path / name
            path.write_bytes(b"x")
            initial.append(path)
        added = tmp_path / "b.jpg"
        added.write_bytes(b"x")
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(initial)
        dlg.add_files([added])
        assert [p.name for p in dlg._files] == ["c.jpg", "a.jpg", "b.jpg"]
        assert dlg._sequence == dlg._files
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_apply_sort_preview_ascending(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(list(reversed(tmp_files)))
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._apply_sort(lambda r: r.original, True)
        qtbot.waitUntil(lambda: [p.name for p in dlg._row_paths] == ["a.jpg", "b.jpg", "c.jpg"], timeout=5000)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_refresh_preserves_manual_order(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._reorder_rows([2], 0)
        before = dlg._results
        dlg._refresh(auto_size=False)
        qtbot.waitUntil(lambda: dlg._results is not before, timeout=5000)
        assert [p.name for p in dlg._row_paths] == ["c.jpg", "a.jpg", "b.jpg"]
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_reorder_rows_multi_selection(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._reorder_rows([0, 1], 3)
        qtbot.waitUntil(lambda: [p.name for p in dlg._row_paths] == ["c.jpg", "a.jpg", "b.jpg"], timeout=5000)
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_reorder_rows_clears_thumb_requests(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._thumb_visible.add(0)
        with patch.object(dlg._thumbs, "cancel_all", wraps=dlg._thumbs.cancel_all) as spy:
            dlg._reorder_rows([0], 3)
            qtbot.waitUntil(lambda: [p.name for p in dlg._row_paths] == ["b.jpg", "c.jpg", "a.jpg"], timeout=5000)
        spy.assert_called()
        assert dlg._thumb_visible == set()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_apply_sort_clears_thumb_requests(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg._thumb_visible.add(0)
        with patch.object(dlg._thumbs, "cancel_all", wraps=dlg._thumbs.cancel_all) as spy:
            dlg._apply_sort(dlg._segment_text(0), False)
            qtbot.waitUntil(lambda: [r.segments[0] for r in dlg._results] == ["c", "b", "a"], timeout=5000)
        assert [p.name for p in dlg._row_paths] == ["c.jpg", "b.jpg", "a.jpg"]
        spy.assert_called()
        assert dlg._thumb_visible == set()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_sort_menu_items_skip_add_column(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        idx = dlg._seg_model.index(0, dlg._add_section)
        assert dlg._sort_menu_items(dlg._seg_table, idx) == []
        dlg.close()


class TestThumbCacheLRU:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_cache_evicts_beyond_limit(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._thumbs.cache_limit = 5
        img = QtGui.QImage(4, 4, QtGui.QImage.Format_RGB32)
        for i in range(10):
            dlg._thumbs.store(f"key_{i}", img)
        assert len(dlg._thumbs) == 5
        assert "key_0" not in dlg._thumbs and "key_9" in dlg._thumbs
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_thumb_for_row_refreshes_lru(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._thumbs.cache_limit = 3
        img = QtGui.QImage(4, 4, QtGui.QImage.Format_RGB32)
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        for p in tmp_files:
            dlg._thumbs.store(file_key(p), img)
        dlg.thumb_for_row(0)
        dlg._thumbs.store("extra", img)
        assert file_key(tmp_files[0]) in dlg._thumbs
        assert file_key(tmp_files[1]) not in dlg._thumbs
        dlg.close()


class TestColumnSettings:
    def _open(self, dlg, qtbot, section):
        dlg._on_seg_header_click(section)
        qtbot.waitUntil(lambda: dlg._popup is not None and dlg._popup.isVisible(), timeout=5000)
        return dlg._popup

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_the_key_a_new_meta_column_shows_is_in_the_name(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.show()
        dlg.set_files(tmp_files)
        dlg._on_metadata_loaded({file_key(p): {"camera": "X100"} for p in tmp_files})
        dlg._add_column(MetaSource)
        qtbot.waitUntil(lambda: bool(dlg._results) and len(dlg._results[0].segments) == 3, timeout=5000)
        popup = self._open(dlg, qtbot, 1)
        assert any("camera" in b.text() for b in popup.findChildren(QtWidgets.QPushButton))
        qtbot.waitUntil(lambda: dlg._results[0].new_name == "aX100.jpg", timeout=5000)
        assert dlg._popup is popup
        dlg.close()

    @pytest.mark.parametrize("column", ["name", "ext"])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_the_header_marks_an_excluded_column_at_once(self, mock_init, qtbot, tmp_files, column):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.show()
        dlg.set_files(tmp_files)
        section = 0 if column == "name" else dlg._ext_section
        shown = dlg._seg_model.headerData(section, Qt.Horizontal)
        popup = self._open(dlg, qtbot, section)
        include = next(cb for cb in popup.findChildren(QtWidgets.QCheckBox) if "Include" in cb.text())
        with qtbot.waitSignal(dlg._seg_model.headerDataChanged, timeout=1000):
            include.setChecked(False)
        assert dlg._seg_model.headerData(section, Qt.Horizontal) != shown
        include.setChecked(True)
        assert dlg._seg_model.headerData(section, Qt.Horizontal) == shown
        dlg.close()


class TestContextMenu:
    class _TopLevelShowTrace(QtCore.QObject):
        def __init__(self):
            super().__init__()
            self.shows = []

        def eventFilter(self, obj, event):
            if event.type() == QtCore.QEvent.Show and isinstance(obj, QtWidgets.QWidget) and obj.isWindow():
                self.shows.append((type(obj).__name__, obj.size()))
            return False

    def _assert_popup_anchored_to_header(self, popup, header, section):
        section_x = header.sectionPosition(section) - header.offset()
        header_top = header.mapToGlobal(QtCore.QPoint(section_x, 0))
        header_bottom = header.mapToGlobal(QtCore.QPoint(section_x, header.height()))
        popup_rect = QtCore.QRect(popup.pos(), popup.size())
        vertical_gap = min(
            abs(popup_rect.top() - header_bottom.y()),
            abs(popup_rect.bottom() - header_top.y()),
        )
        assert vertical_gap <= 4
        assert abs(popup_rect.left() - header_top.x()) <= max(header.sectionSize(section), popup_rect.width())

    @pytest.mark.parametrize("insert_attr", ["prefix", "suffix"])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_segment_header_popup_stays_open_when_insert_is_enabled(self, mock_init, qtbot, tmp_files, insert_attr):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        setattr(dlg._columns[0].post, insert_attr, "insert_")
        dlg._rebuild()
        qtbot.waitUntil(lambda: len(dlg._results) == 3, timeout=5000)
        dlg.resize(640, 480)
        dlg.show()
        qtbot.waitExposed(dlg)
        qtbot.waitUntil(dlg.isVisible, timeout=5000)

        header = dlg._seg_table.horizontalHeader()
        qtbot.waitUntil(lambda: header.viewport().isVisible() and header.sectionSize(0) > 0, timeout=5000)
        pos = header.sectionViewportPosition(0) + header.sectionSize(0) // 2
        click_pos = QtCore.QPoint(pos, header.height() // 2)
        trace = self._TopLevelShowTrace()
        QtWidgets.QApplication.instance().installEventFilter(trace)

        try:
            qtbot.mouseClick(header.viewport(), Qt.LeftButton, pos=click_pos)
            qtbot.waitUntil(lambda: dlg._popup is not None and dlg._popup.isVisible(), timeout=5000)
            first_popup = dlg._popup
            for _ in range(10):
                QtWidgets.QApplication.processEvents()
            assert dlg._popup is not None
            assert dlg._popup.isVisible()
            self._assert_popup_anchored_to_header(dlg._popup, header, 0)

            qtbot.mouseClick(header.viewport(), Qt.LeftButton, pos=click_pos)
            qtbot.waitUntil(lambda: dlg._popup is not None and dlg._popup.isVisible(), timeout=5000)
            for _ in range(10):
                QtWidgets.QApplication.processEvents()

            assert dlg._popup is not None
            assert dlg._popup.isVisible()
            assert dlg._popup is not first_popup
            self._assert_popup_anchored_to_header(dlg._popup, header, 0)

            insert_btn = next(btn for btn in dlg._popup.findChildren(QtWidgets.QPushButton) if "Insert" in btn.text())
            qtbot.mouseClick(insert_btn, Qt.LeftButton)
            qtbot.waitUntil(lambda: dlg._popup is not None and dlg._popup.isVisible(), timeout=5000)
            for _ in range(10):
                QtWidgets.QApplication.processEvents()
            assert dlg._popup is not None
            assert dlg._popup.isVisible()
            assert [name for name, _size in trace.shows] == ["ColumnSettingsPopup", "ColumnSettingsPopup"]
        finally:
            QtWidgets.QApplication.instance().removeEventFilter(trace)
            dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_context_menu_passes_selected_paths(self, mock_init, qtbot, tmp_files):
        from wafer.qt.commands.bridge import Menu

        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: dlg._preview_model.rowCount() == 3, timeout=5000)
        dlg._seg_table.selectionModel().select(
            dlg._seg_model.index(1, 0),
            QtCore.QItemSelectionModel.ClearAndSelect,
        )

        captured_seed = None

        class FakeSpec:
            def exec(self, *a, **kw):
                pass

        class FakeSession:
            def __init__(self, *a, **kw):
                nonlocal captured_seed
                captured_seed = kw.get("seed_ctx")

            def menu(self, items):
                return FakeSpec()

        with patch.object(Menu, "session", staticmethod(lambda *a, **kw: FakeSession(*a, **kw))):
            gpos = dlg._seg_table.viewport().mapToGlobal(QtCore.QPoint(10, 10))
            dlg._show_row_menu(dlg._seg_table, gpos)

        logical_path = file_key(tmp_files[1])
        assert captured_seed is not None
        assert captured_seed.extras["path"] == logical_path
        assert captured_seed.extras["paths"] == [logical_path]
        assert captured_seed.extras["source"] == str(tmp_files[1])
        assert captured_seed.extras["sources"] == [str(tmp_files[1])]
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_context_menu_multiple_selection(self, mock_init, qtbot, tmp_files):
        from wafer.qt.commands.bridge import Menu

        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.addWidget(dlg)
        dlg._rebuild()
        qtbot.waitUntil(lambda: dlg._preview_model.rowCount() == 3, timeout=5000)
        ext_sec = dlg._ext_section
        sel = dlg._seg_table.selectionModel()
        sel.select(
            dlg._seg_model.index(0, 0),
            QtCore.QItemSelectionModel.ClearAndSelect,
        )
        sel.select(
            dlg._seg_model.index(0, ext_sec),
            QtCore.QItemSelectionModel.Select,
        )
        sel.select(
            dlg._seg_model.index(2, 0),
            QtCore.QItemSelectionModel.Select,
        )

        captured_seed = None

        class FakeSpec:
            def exec(self, *a, **kw):
                pass

        class FakeSession:
            def __init__(self, *a, **kw):
                nonlocal captured_seed
                captured_seed = kw.get("seed_ctx")

            def menu(self, items):
                return FakeSpec()

        with patch.object(Menu, "session", staticmethod(lambda *a, **kw: FakeSession(*a, **kw))):
            gpos = dlg._seg_table.viewport().mapToGlobal(QtCore.QPoint(10, 10))
            dlg._show_row_menu(dlg._seg_table, gpos)

        logical_0 = file_key(tmp_files[0])
        logical_2 = file_key(tmp_files[2])
        assert captured_seed is not None
        assert len(captured_seed.extras["paths"]) == 2
        assert logical_0 in captured_seed.extras["paths"]
        assert logical_2 in captured_seed.extras["paths"]
        assert len(captured_seed.extras["sources"]) == 2
        assert str(tmp_files[0]) in captured_seed.extras["sources"]
        assert str(tmp_files[2]) in captured_seed.extras["sources"]
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_right_click_preserves_multi_selection(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._rebuild()
        qtbot.waitUntil(lambda: dlg._preview_model.rowCount() == 3, timeout=5000)
        sel = dlg._seg_table.selectionModel()
        for r in range(3):
            sel.select(
                dlg._seg_model.index(r, 0),
                QtCore.QItemSelectionModel.Select,
            )
        assert len(sel.selectedIndexes()) == 3

        pos = dlg._seg_table.visualRect(dlg._seg_model.index(1, 0)).center()
        event = QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseButtonPress,
            QtCore.QPointF(pos),
            QtCore.QPointF(pos),
            Qt.RightButton,
            Qt.RightButton,
            Qt.NoModifier,
        )
        dlg._seg_table.mousePressEvent(event)

        assert len(sel.selectedIndexes()) == 3

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_set_files_resets_selection_count_in_menu(self, mock_init, qtbot, tmp_path):
        from wafer.qt.commands.bridge import Menu

        files_4 = []
        for name in ["a.jpg", "b.jpg", "c.jpg", "d.jpg"]:
            f = tmp_path / name
            f.write_bytes(b"\x00" * 16)
            files_4.append(f)

        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(files_4)
        dlg._rebuild()
        qtbot.waitUntil(lambda: dlg._seg_model.rowCount() == 4, timeout=5000)

        sel = dlg._seg_table.selectionModel()
        for r in range(4):
            sel.select(
                dlg._seg_model.index(r, 0),
                QtCore.QItemSelectionModel.Select,
            )
        assert len(sel.selectedIndexes()) == 4

        files_1 = [tmp_path / "only.jpg"]
        files_1[0].write_bytes(b"\x00" * 16)
        dlg.set_files(files_1)
        dlg._rebuild()
        qtbot.waitUntil(lambda: dlg._seg_model.rowCount() == 1, timeout=5000)

        dlg._seg_table.selectionModel().select(
            dlg._seg_model.index(0, 0),
            QtCore.QItemSelectionModel.ClearAndSelect,
        )

        captured_seed = None

        class FakeSpec:
            def exec(self, *a, **kw):
                pass

        class FakeSession:
            def __init__(self, *a, **kw):
                nonlocal captured_seed
                captured_seed = kw.get("seed_ctx")

            def menu(self, items):
                return FakeSpec()

        with patch.object(Menu, "session", staticmethod(lambda *a, **kw: FakeSession(*a, **kw))):
            gpos = dlg._seg_table.viewport().mapToGlobal(QtCore.QPoint(10, 10))
            dlg._show_row_menu(dlg._seg_table, gpos)

        assert captured_seed is not None
        assert len(captured_seed.extras["paths"]) == 1
        assert captured_seed.extras["path"] == file_key(files_1[0])


def _make_mime(urls):
    mime = QtCore.QMimeData()
    mime.setUrls([QtCore.QUrl.fromLocalFile(str(u)) for u in urls])
    return mime


def _make_drop_event(mime, pos=None):
    if pos is None:
        pos = QtCore.QPointF(10, 10)
    ev = QtGui.QDropEvent(
        pos,
        Qt.CopyAction | Qt.MoveAction,
        mime,
        Qt.LeftButton,
        Qt.NoModifier,
    )
    return ev


def _make_drag_enter_event(mime, pos=None):
    if pos is None:
        pos = QtCore.QPoint(10, 10)
    return QtGui.QDragEnterEvent(
        pos,
        Qt.CopyAction | Qt.MoveAction,
        mime,
        Qt.LeftButton,
        Qt.NoModifier,
    )


class TestDropFiles:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_drag_enter_accepts_local_files(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        mime = _make_mime(tmp_files)
        event = _make_drag_enter_event(mime)
        dlg.dragEnterEvent(event)
        assert event.isAccepted()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_drag_enter_rejects_no_urls(self, mock_init, qtbot):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        mime = QtCore.QMimeData()
        mime.setText("hello")
        event = _make_drag_enter_event(mime)
        dlg.dragEnterEvent(event)
        assert not event.isAccepted()
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_drop_sets_files_when_empty(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        assert dlg._files == []
        mime = _make_mime(tmp_files)
        event = _make_drop_event(mime)
        dlg.dropEvent(event)
        assert len(dlg._files) == 3
        assert dlg._stack.currentWidget() == dlg._rename_page
        dlg.close()

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_drop_deduplicates(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files[:2])
        mime = _make_mime(tmp_files)
        event = _make_drop_event(mime)
        dlg.dropEvent(event)
        assert dlg._files == tmp_files
        dlg.close()

    @pytest.mark.parametrize(("host_db", "expected"), [("main.db", ["a.jpg", "b.jpg", "c.jpg"]), ("other.db", ["c.jpg"])])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_drop_on_floating_panel_adds_only_for_the_host_database(self, mock_init, qtbot, monkeypatch, tmp_files, host_db, expected):
        host = QtWidgets.QWidget()
        host.database_path = host_db
        qtbot.addWidget(host)
        registry = InstanceRegistry()
        registry.register("MainWindow", host)
        monkeypatch.setattr(InstanceRegistry, "_instance", registry)
        dlg = BatchRenameWidget()
        floating = FloatingWindow("Batch Renamer", dlg, host)
        qtbot.addWidget(floating)
        dlg.set_files(tmp_files[:2], db_path="main.db")
        mime = _make_mime(tmp_files[2:])
        dlg.dropEvent(_make_drop_event(mime))
        assert [p.name for p in dlg._files] == expected

    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_drop_ignores_directories(self, mock_init, qtbot, tmp_path):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        sub = tmp_path / "subdir"
        sub.mkdir()
        mime = _make_mime([sub])
        event = _make_drop_event(mime)
        dlg.dropEvent(event)
        assert dlg._files == []
        dlg.close()


@pytest.fixture
def held_preview(monkeypatch):
    real_check = RenameEngine.check_files
    gate = threading.Event()
    gate.set()
    entered = threading.Event()

    def check_files(paths, results, cancelled=lambda: False):
        entered.set()
        gate.wait(5)
        return real_check(paths, results, cancelled)

    monkeypatch.setattr(RenameEngine, "check_files", staticmethod(check_files))

    class Held:
        @staticmethod
        def hold():
            gate.clear()
            entered.clear()

        @staticmethod
        def wait_entered():
            assert entered.wait(5)

        @staticmethod
        def release():
            gate.set()

    yield Held
    gate.set()


def _drag_last_to_top(dlg):
    dlg._reorder_rows([2], 0)


def _sort_by_original_descending(dlg):
    dlg._apply_sort(lambda r: r.original, False)


def _names(paths):
    return [p.name for p in paths]


class TestReorderBeforePreviewLands:
    @pytest.mark.parametrize("reorder", [_drag_last_to_top, _sort_by_original_descending])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_reorder_right_after_remove_leaves_the_file_out(self, mock_init, qtbot, tmp_files, held_preview, reorder):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled(), timeout=5000)
        held_preview.hold()
        dlg.remove_files([tmp_files[1]])
        held_preview.wait_entered()
        reorder(dlg)
        assert "b.jpg" not in _names(dlg._row_paths)
        held_preview.release()
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled(), timeout=5000)
        assert _names(dlg._files) == ["c.jpg", "a.jpg"]
        assert _names(dlg._row_paths) == ["c.jpg", "a.jpg"]
        dlg.close()

    @pytest.mark.parametrize(("reorder", "expected"), [(_drag_last_to_top, ["xc.jpg", "xa.jpg", "xb.jpg"]), (_sort_by_original_descending, ["xc.jpg", "xb.jpg", "xa.jpg"])])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_reorder_right_after_rename_keeps_the_new_names(self, mock_init, qtbot, tmp_files, held_preview, reorder, expected):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled(), timeout=5000)
        renames = [(f, f.parent / f"x{f.name}") for f in tmp_files]
        for _, dst in renames:
            dst.write_bytes(b"x")
        held_preview.hold()
        with patch(RENAME, return_value=[_ok_result(src, dst) for src, dst in renames]), patch(NOTIFIER):
            dlg._do_rename(renames)
        held_preview.wait_entered()
        reorder(dlg)
        held_preview.release()
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled(), timeout=5000)
        assert _names(dlg._files) == expected
        assert _names(dlg._row_paths) == expected
        dlg.close()


class BrokenSource(NameSource):
    NAME = "broken"

    def evaluate(self, segment):
        raise RuntimeError("broken column")


class TestPreviewFailure:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_failed_preview_keeps_rename_disabled_and_says_so(self, mock_init, qtbot, tmp_files):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._columns[0].post.prefix = "old_"
        dlg._on_settings_changed()
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled() and dlg._results[0].new_name == "old_a.jpg", timeout=5000)
        dlg._columns.append(RenameColumn(BrokenSource()))
        dlg._rebuild()
        qtbot.waitUntil(lambda: "Preview failed" in dlg._status.text(), timeout=5000)
        assert not dlg._rename_btn.isEnabled()
        dlg.close()


class TestSettingsChange:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_a_preview_running_before_the_change_cannot_enable_rename(self, mock_init, qtbot, tmp_files, held_preview):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(tmp_files)
        dlg._columns[0].post.prefix = "A_"
        dlg._on_settings_changed()
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled() and dlg._results[0].new_name == "A_a.jpg", timeout=5000)
        held_preview.hold()
        dlg._refresh(auto_size=False)
        held_preview.wait_entered()
        dlg._columns[0].post.prefix = "B_"
        dlg._on_settings_changed()
        held_preview.release()
        qtbot.waitUntil(lambda: dlg._rename_btn.isEnabled(), timeout=5000)
        assert [dst.name for _, dst in dlg.planned_renames()] == ["B_a.jpg", "B_b.jpg", "B_c.jpg"]
        dlg.close()


@pytest.fixture
def logged(monkeypatch):
    from wafer.core.logs import AppLogger

    lines = []
    monkeypatch.setattr(AppLogger, "info", lambda msg, *a, **kw: lines.append(msg))
    monkeypatch.setattr(AppLogger, "warning", lambda msg, *a, **kw: lines.append(msg))
    return lines


@pytest.fixture
def text_files(tmp_path):
    files = [tmp_path / f"{name}.txt" for name in "abc"]
    for f in files:
        f.write_text("x")
    return files


class TestRenameOutcomeNotice:
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_a_failed_rename_names_the_file_in_the_log_once(self, mock_init, qtbot, text_files, logged):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(text_files)
        logged.clear()
        with patch("wafer.core.platform.file_operations._move_any", side_effect=PermissionError(13, "in use")):
            dlg._do_rename([(text_files[0], text_files[0].parent / "x.txt")])
        assert text_files[0].exists()
        assert [line for line in logged if "a.txt" in line] == [f"copy/move failed: {text_files[0]} -> {text_files[0].parent / 'x.txt'}"]
        assert [line for line in logged if "1 file(s) failed" in line] == ["1 file(s) failed"]
        dlg.close()

    @pytest.mark.parametrize("cancelled_item", [False, True])
    @patch.object(BatchRenameWidget, "_load_metadata")
    def test_a_cancelled_rename_leaves_the_notice_to_the_progress_dialog(self, mock_init, qtbot, text_files, logged, cancelled_item):
        dlg = BatchRenameWidget()
        qtbot.addWidget(dlg)
        dlg.set_files(text_files)
        renames = [(f, f.parent / f"x{f.name}") for f in text_files[:2]]
        results = [_ok_result(*renames[0])]
        if cancelled_item:
            results.append(OperationResult(action="move", src=str(renames[1][0]), dst=str(renames[1][1]), status="skipped", error=CANCELLED))
        logged.clear()
        with patch(RENAME, return_value=results):
            dlg._do_rename(renames)
        assert logged == []
        assert _names(dlg._files) == ["xa.txt", "b.txt", "c.txt"]
        dlg.close()
