import os
import pytest
from unittest.mock import MagicMock, patch

from PySide6 import QtWidgets
from wafer.core.common.paths import normalize_path
from wafer.core.db.setting_db import SettingDB, read_folder_settings


@pytest.fixture(autouse=True)
def _isolate_widget(monkeypatch):
    monkeypatch.setattr(
        "wafer.builtins.database_manager.data_tab.list_setting_db_names",
        lambda: [],
    )


def _load(detail_widget, db_name):
    from wafer.builtins.database_manager.widget import setting_db_path

    detail_widget.load(db_name, SettingDB(setting_db_path(db_name)).get_all_folder_settings())


class TestDatabaseManagerWidget:
    def test_db_list_populated(self, qtbot, tmp_path, monkeypatch):
        names = ["alpha", "beta", "gamma"]
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: list(names),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        items = [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())]
        assert items == names

    def test_floating_panel_selects_the_host_window_database(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["alpha", "beta", "gamma"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry
        from wafer.qt.layout.dock import FloatingWindow

        host = QtWidgets.QWidget()
        host.database_name = "beta"
        qtbot.addWidget(host)
        registry = InstanceRegistry()
        registry.register("MainWindow", host)
        monkeypatch.setattr(InstanceRegistry, "_instance", registry)
        floating = FloatingWindow("Database Manager", DatabaseManagerWidget(), host)
        qtbot.addWidget(floating)
        dlg = floating.findChild(DatabaseManagerWidget)
        floating.show()
        try:
            assert dlg._db_list.currentItem().text() == "beta"
        finally:
            floating.close()

    def test_select_db_loads_detail(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "mydb.db")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder("/src/photos")
        sdb.add_ignore_folder("/src/photos/.cache")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["mydb"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)

        detail = dlg._detail_widget
        assert detail._source_list.count() == 1
        assert detail._ignore_list.count() == 1

    @pytest.mark.parametrize(
        "text, expected",
        [
            ("   ", "Enter a database name"),
            ("existing", "Database already exists: existing"),
            ("a/b:c*?", "Invalid database name: invalid_chars"),
            (None, None),
        ],
    )
    def test_add_database_refuses_a_bad_name_with_a_notice(self, qtbot, tmp_path, monkeypatch, text, expected):
        monkeypatch.setattr("wafer.builtins.commands.database.list_setting_db_names", lambda: ["existing"])
        monkeypatch.setattr("wafer.builtins.database_manager.widget.list_setting_db_names", lambda: ["existing"])
        monkeypatch.setattr("wafer.builtins.database_manager.widget.setting_db_path", lambda name: str(tmp_path / f"{name}.db"))
        monkeypatch.setattr("wafer.builtins.database_manager.widget.InputDialog.get_text", staticmethod(lambda *a, **kw: text))
        mock_create = MagicMock()
        monkeypatch.setattr("wafer.builtins.database_manager.widget.create_database", mock_create)
        warnings = []
        monkeypatch.setattr("wafer.builtins.database_manager.widget.Notifier.warning", warnings.append)
        monkeypatch.setattr("wafer.qt.common.dispatcher.Dispatcher.post", lambda self, fn, **kw: fn())
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._add_database()

        mock_create.assert_not_called()
        assert warnings == ([] if expected is None else [expected])

    def test_add_database(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["existing"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.InputDialog.get_text",
            staticmethod(lambda *a, **kw: "new_db"),
        )
        mock_create = MagicMock()
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.create_database",
            mock_create,
        )
        monkeypatch.setattr(
            "wafer.qt.common.dispatcher.Dispatcher.post",
            lambda self, fn, **kw: fn(),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)

        dlg._add_database()

        mock_create.assert_called_once_with("new_db")

    def test_delete_database_with_node(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["keep", "del_me"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.ConfirmDialog.ask",
            staticmethod(lambda *a, **kw: "Delete"),
        )
        mock_node = MagicMock()
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: mock_node)
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(1)
        dlg._delete_database()

        mock_node.send_reliable.assert_called_once_with(
            "db.delete",
            "del_me",
            dst="indexer",
            db="del_me",
        )

    def test_delete_database_no_node_removes_files(self, qtbot, tmp_path, monkeypatch):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        dirs_dir = tmp_path / "dirs"
        dirs_dir.mkdir()
        db_file = data_dir / "del_me.db"
        db_file.write_text("")
        setting_file = dirs_dir / "del_me.db"
        setting_file.write_text("")

        deleted = [False]

        def fake_names():
            if deleted[0]:
                return ["keep"]
            return ["keep", "del_me"]

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            fake_names,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.data_db_path",
            lambda name: str(data_dir / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(dirs_dir / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.ConfirmDialog.ask",
            staticmethod(lambda *a, **kw: "Delete"),
        )
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: None)
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(1)
        deleted[0] = True
        dlg._delete_database()

        qtbot.waitUntil(lambda: not db_file.exists() and not setting_file.exists(), timeout=3000)

    def _deletable_widget(self, qtbot, tmp_path, monkeypatch, node, row=1):
        names = ["keep", "del_me"]
        monkeypatch.setattr("wafer.builtins.database_manager.widget.list_setting_db_names", lambda: [n for n in names if (tmp_path / f"{n}.db").exists()])
        monkeypatch.setattr("wafer.builtins.database_manager.widget.setting_db_path", lambda name: str(tmp_path / f"{name}.db"))
        monkeypatch.setattr("wafer.builtins.database_manager.widget.data_db_path", lambda name: str(tmp_path / f"data_{name}.db"))
        monkeypatch.setattr("wafer.builtins.database_manager.widget.ConfirmDialog.ask", staticmethod(lambda *a, **kw: "Delete"))
        monkeypatch.setattr("wafer.qt.common.dispatcher.Dispatcher.post", lambda self, fn, **kw: fn())
        monkeypatch.setattr("wafer.qt.common.dispatcher.Dispatcher.invoke", lambda self, fn: fn())
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: node)
        for name in names:
            SettingDB(str(tmp_path / f"{name}.db")).add_source_folder(f"/src/{name}")
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(row)
        return dlg

    def test_deleted_database_is_not_recreated_on_save(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        assert dlg._detail_widget._db_name == "del_me"

        dlg._delete_database()
        items = [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())]
        assert items == ["keep"]
        (tmp_path / "del_me.db").unlink()

        assert not dlg.has_changes()
        dlg._on_save()
        assert not (tmp_path / "del_me.db").exists()

    def test_save_shows_its_notice_on_the_manager(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        notices = []
        monkeypatch.setattr("wafer.builtins.database_manager.widget.Notifier.info", lambda text, source=None, **kw: notices.append((text, source)))
        dlg._detail_widget._add_unique_item(dlg._detail_widget._source_list, "/src/more")

        dlg._on_save()

        assert notices == [("Database settings saved (1 changed)", dlg)]

    @pytest.mark.parametrize("keep_changed", [False, True])
    def test_save_drops_a_database_deleted_elsewhere_and_saves_the_others(self, qtbot, tmp_path, monkeypatch, keep_changed):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock(), row=0)
        notices = []
        for level in ("info", "warning"):
            monkeypatch.setattr(f"wafer.builtins.database_manager.widget.Notifier.{level}", lambda text, level=level, detail="", **kw: notices.append((level, detail)))
        detail = dlg._detail_widget
        if keep_changed:
            detail._add_unique_item(detail._source_list, "/src/more")
        dlg._db_list.setCurrentRow(1)
        detail._add_unique_item(detail._source_list, "/src/lost")
        (tmp_path / "del_me.db").unlink()

        dlg._on_save()

        assert [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())] == ["keep"]
        assert not (tmp_path / "del_me.db").exists()
        assert not dlg.has_changes()
        kept_folders = SettingDB(str(tmp_path / "keep.db")).get_all_source_folders()
        assert (normalize_path("/src/more") in kept_folders) == keep_changed
        assert notices == [("warning", "del_me")] + ([("info", "keep")] if keep_changed else [])

    def test_a_database_made_again_after_save_dropped_it_is_listed(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg._detail_widget._add_unique_item(dlg._detail_widget._source_list, "/src/lost")
        (tmp_path / "del_me.db").unlink()
        dlg._on_save()
        SettingDB(str(tmp_path / "del_me.db")).add_source_folder("/src/again")

        dlg.show()

        assert [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())] == ["keep", "del_me"]

    def test_a_database_deleted_here_and_made_again_elsewhere_is_listed(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg.show()
        dlg._delete_database()
        dlg.hide()
        dlg.show()
        assert [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())] == ["keep"]  # its file is still being deleted

        (tmp_path / "del_me.db").unlink()
        SettingDB(str(tmp_path / "del_me.db")).add_source_folder("/src/again")
        dlg.hide()
        dlg.show()

        assert [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())] == ["keep", "del_me"]

    def test_a_reread_begun_before_a_delete_does_not_list_the_database_again(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, None)
        read_before = {name: read_folder_settings(str(tmp_path / f"{name}.db")) for name in ("keep", "del_me")}
        dlg._delete_database()
        assert not (tmp_path / "del_me.db").exists()

        dlg._show_reread(read_before)

        assert [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())] == ["keep"]

    def test_selecting_a_database_deleted_elsewhere_drops_it(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock(), row=0)
        dlg.show()
        warnings = []
        monkeypatch.setattr("wafer.builtins.database_manager.widget.Notifier.warning", lambda text, detail="", **kw: warnings.append((text, detail)))
        sources = dlg._detail_widget._source_list
        dlg._detail_widget._add_unique_item(sources, "/src/more")
        (tmp_path / "del_me.db").unlink()

        dlg._db_list.setCurrentRow(1)
        qtbot.waitUntil(lambda: dlg._db_list.count() == 1)

        assert not (tmp_path / "del_me.db").exists()
        assert warnings == [("Database no longer exists", "del_me")]
        assert dlg._db_list.currentItem().text() == "keep"
        assert dlg._detail_stack.currentWidget() is dlg._detail_widget
        assert "/src/more" in [sources.item(i).text() for i in range(sources.count())]
        assert dlg.has_changes()

    def test_shown_again_it_reads_what_changed_elsewhere(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg.show()
        dlg.hide()
        SettingDB(str(tmp_path / "del_me.db")).add_ignore_folder("/src/del_me/skip")

        dlg.show()

        ignored = dlg._detail_widget._ignore_list
        assert [ignored.item(i).text() for i in range(ignored.count())] == [normalize_path("/src/del_me/skip")]
        assert not dlg.has_changes()

    def test_shown_again_it_keeps_what_is_not_saved(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg.show()
        dlg._detail_widget._add_unique_item(dlg._detail_widget._source_list, "/src/more")
        dlg.hide()

        dlg.show()

        sources = dlg._detail_widget._source_list
        assert "/src/more" in [sources.item(i).text() for i in range(sources.count())]

    def test_first_shown_it_reads_what_changed_since_it_was_made(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        SettingDB(str(tmp_path / "del_me.db")).add_ignore_folder("/src/del_me/skip")

        dlg.show()

        ignored = dlg._detail_widget._ignore_list
        assert [ignored.item(i).text() for i in range(ignored.count())] == [normalize_path("/src/del_me/skip")]

    def test_save_keeps_a_folder_added_elsewhere_while_the_panel_is_open(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg.show()
        db = SettingDB(str(tmp_path / "del_me.db"))
        before = db.get_all_source_folders()
        db.add_source_folder("/src/there")
        dlg._detail_widget._add_unique_item(dlg._detail_widget._source_list, "/src/here")

        dlg._on_save()

        saved = {*before, normalize_path("/src/there"), normalize_path("/src/here")}
        sources = dlg._detail_widget._source_list
        assert set(db.get_all_source_folders()) == saved
        assert {sources.item(i).text() for i in range(sources.count())} == saved
        assert not dlg.has_changes()

    @pytest.mark.parametrize("added", [[], ["/src/here"]])
    def test_save_removes_a_folder_added_elsewhere_before_its_database_was_first_selected(self, qtbot, tmp_path, monkeypatch, added):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock(), row=0)
        dlg.show()
        db = SettingDB(str(tmp_path / "del_me.db"))
        before = db.get_all_source_folders()
        db.add_source_folder("/src/there")

        dlg._db_list.setCurrentRow(1)
        assert not dlg.has_changes()
        sources = dlg._detail_widget._source_list
        shown = [sources.item(i).text() for i in range(sources.count())]
        sources.takeItem(shown.index(normalize_path("/src/there")))
        for path in added:
            dlg._detail_widget._add_unique_item(sources, path)
        dlg._on_save()

        assert set(db.get_all_source_folders()) == {*before, *map(normalize_path, added)}

    def test_what_is_edited_while_it_reads_again_is_kept(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg.show()
        dlg.hide()
        SettingDB(str(tmp_path / "del_me.db")).add_ignore_folder("/src/del_me/skip")
        landing = []
        monkeypatch.setattr("wafer.builtins.database_manager.widget.Dispatcher.invoke", lambda self, fn: landing.append(fn))
        dlg.show()
        dlg._detail_widget._add_unique_item(dlg._detail_widget._source_list, "/src/more")

        for fn in landing:
            fn()

        sources = dlg._detail_widget._source_list
        assert landing and "/src/more" in [sources.item(i).text() for i in range(sources.count())]

    def test_shown_again_it_reads_the_databases_off_the_main_thread(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, MagicMock())
        dlg.show()
        dlg.hide()
        SettingDB(str(tmp_path / "del_me.db")).add_ignore_folder("/src/del_me/skip")
        waiting = []
        monkeypatch.setattr("wafer.builtins.database_manager.widget.Dispatcher.post", lambda self, fn, **kw: waiting.append(fn))

        dlg.show()

        ignored = dlg._detail_widget._ignore_list
        assert ignored.count() == 0
        for fn in waiting:
            fn()
        assert ignored.count() == 1

    def test_delete_failure_is_reported(self, qtbot, tmp_path, monkeypatch):
        dlg = self._deletable_widget(qtbot, tmp_path, monkeypatch, None)
        warnings = []
        monkeypatch.setattr("wafer.builtins.database_manager.widget.delete_database_files", lambda path: False)
        monkeypatch.setattr("wafer.builtins.database_manager.widget.Notifier.warning", lambda text, source=None, **kw: warnings.append(text))

        dlg._delete_database()

        assert len(warnings) == 1
        items = [dlg._db_list.item(i).text() for i in range(dlg._db_list.count())]
        assert items == ["keep", "del_me"]


class TestDatabaseDetailWidget:
    def test_add_source_folder(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: str(tmp_path / "photos")),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        widget._add_source()
        assert widget._source_list.count() == 1
        assert widget._buffers["test"][0] == []

    def test_add_source_no_duplicate(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        folder = str(tmp_path / "photos")
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: folder),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        widget._add_source()
        widget._add_source()
        assert widget._source_list.count() == 1

    def test_remove_source_folder(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        folder = str(tmp_path / "my_folder")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder(folder)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        assert widget._source_list.count() == 1
        widget._source_list.setCurrentRow(0)
        widget._remove_source()
        assert widget._source_list.count() == 0
        assert sdb.get_all_source_folders() == [folder.replace("\\", "/")]

    def test_edit_source_folder(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        old_folder = str(tmp_path / "old")
        new_folder = str(tmp_path / "new")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder(old_folder)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: new_folder),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        item = widget._source_list.item(0)
        widget._edit_source(item)
        assert widget._source_list.count() == 1
        assert widget._source_list.item(0).text() == new_folder

    def test_edit_source_folder_no_duplicate(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        folder_a = str(tmp_path / "a")
        folder_b = str(tmp_path / "b")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder(folder_a)
        sdb.add_source_folder(folder_b)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: folder_b.replace("\\", "/")),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        item = widget._source_list.item(0)
        widget._edit_source(item)
        assert widget._source_list.item(0).text() == folder_a.replace("\\", "/")

    def test_add_ignore_folder(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: str(tmp_path / "cache")),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        widget._add_ignore()
        assert widget._ignore_list.count() == 1
        assert widget._buffers["test"][1] == []

    def test_remove_ignore_folder(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        folder = str(tmp_path / "my_cache")
        sdb = SettingDB(sdb_path)
        sdb.add_ignore_folder(folder)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        assert widget._ignore_list.count() == 1
        widget._ignore_list.setCurrentRow(0)
        widget._remove_ignore()
        assert widget._ignore_list.count() == 0
        assert sdb.get_all_ignore_folders() == [folder.replace("\\", "/")]

    def test_edit_ignore_folder(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        old_folder = str(tmp_path / "old_cache")
        new_folder = str(tmp_path / "new_cache")
        sdb = SettingDB(sdb_path)
        sdb.add_ignore_folder(old_folder)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: new_folder),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        item = widget._ignore_list.item(0)
        widget._edit_ignore(item)
        assert widget._ignore_list.count() == 1
        assert widget._ignore_list.item(0).text() == new_folder

    def test_add_ignore_pattern(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.InputDialog.get_text",
            staticmethod(lambda *a, **kw: "*cache*"),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        widget._add_ignore_pattern()
        assert widget._ignore_pattern_list.count() == 1
        assert widget._buffers["test"][2] == []

    def test_edit_ignore_pattern(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        sdb = SettingDB(sdb_path)
        sdb.add_ignore_pattern("*cache*")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.InputDialog.get_text",
            staticmethod(lambda *a, **kw: "*.tmp"),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        item = widget._ignore_pattern_list.item(0)
        widget._edit_ignore_pattern(item)
        assert widget._ignore_pattern_list.count() == 1
        assert widget._ignore_pattern_list.item(0).text() == "*.tmp"

    def test_edit_ignore_pattern_cancel_keeps_value(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        sdb = SettingDB(sdb_path)
        sdb.add_ignore_pattern("*cache*")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.InputDialog.get_text",
            staticmethod(lambda *a, **kw: None),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        item = widget._ignore_pattern_list.item(0)
        widget._edit_ignore_pattern(item)
        assert widget._ignore_pattern_list.item(0).text() == "*cache*"

    def test_remove_ignore_pattern(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        sdb = SettingDB(sdb_path)
        sdb.add_ignore_pattern("*cache*")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        assert widget._ignore_pattern_list.count() == 1
        widget._ignore_pattern_list.setCurrentRow(0)
        widget._remove_ignore_pattern()
        assert widget._ignore_pattern_list.count() == 0
        assert sdb.get_all_ignore_patterns() == ["*cache*"]

    def test_has_changes_no_change(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        src = str(tmp_path / "src_a").replace("\\", "/")
        ign = str(tmp_path / "ign_b").replace("\\", "/")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder(src)
        sdb.add_ignore_folder(ign)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        initial = {"test": ([src], [ign], [])}
        assert not widget.has_changes(initial)

    def test_has_changes_with_change(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        src = str(tmp_path / "src_a").replace("\\", "/")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder(src)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: "/src/b"),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")
        widget._add_source()

        initial = {"test": ([src], [], [])}
        assert widget.has_changes(initial)

    def test_commit_writes_to_db(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        sdb = SettingDB(sdb_path)
        new_folder = str(tmp_path / "new_folder")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr("wafer.builtins.database_manager.widget.list_setting_db_names", lambda: ["test"])
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: new_folder),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")
        widget._add_source()

        changed = widget.commit({})
        assert list(changed) == ["test"]
        assert len(sdb.get_all_source_folders()) == 1

    def test_commit_skips_unchanged(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        src = str(tmp_path / "src_a").replace("\\", "/")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder(src)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")

        initial = {"test": ([src], [], [])}
        changed = widget.commit(initial)
        assert changed == {}

    def test_buffer_preserved_across_db_switch(self, qtbot, tmp_path, monkeypatch):
        sdb_path_a = str(tmp_path / "db_a.db")
        sdb_path_b = str(tmp_path / "db_b.db")
        SettingDB(sdb_path_a)
        SettingDB(sdb_path_b)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: "/added/path"),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)

        _load(widget, "db_a")
        widget._add_source()
        assert widget._source_list.count() == 1

        _load(widget, "db_b")
        assert widget._source_list.count() == 0

        _load(widget, "db_a")
        assert widget._source_list.count() == 1

    def test_reset_restores_buffers(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        SettingDB(sdb_path)

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: "/added"),
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")
        widget._add_source()

        initial = {"test": ([], [], [])}
        widget.reset(initial)
        assert widget._buffers["test"] == ([], [], [])


class TestDatabaseManagerCommands:
    def test_open_standalone_reuses_existing(self, qtbot, monkeypatch):
        from PySide6 import QtCore
        from wafer.qt.layout import standalone
        from wafer.qt.layout.standalone import open_standalone, _standalone_dialogs

        class _FakeStore:
            def __init__(self, *a, **kw):
                pass

            def save(self, *a, **kw):
                pass

            def restore(self, *a, **kw):
                pass

        monkeypatch.setattr(standalone, "DialogLayoutStore", _FakeStore)
        _standalone_dialogs.clear()
        w1 = QtWidgets.QWidget()
        open_standalone(lambda: w1, "Title", "reuse_key")
        dlg1 = _standalone_dialogs.get("reuse_key")
        assert dlg1 is not None
        dlg1.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
        qtbot.addWidget(dlg1)

        open_standalone(lambda: QtWidgets.QWidget(), "Title", "reuse_key")
        assert _standalone_dialogs["reuse_key"] is dlg1


class TestDatabaseManagerSaveCancel:
    def test_has_changes_false_when_no_edit(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test_db.db")
        sdb = SettingDB(sdb_path)
        sdb.add_source_folder("/src/a")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)

        assert not dlg.has_changes()

    def test_on_save_commits_without_closing(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test_db.db")
        SettingDB(sdb_path)
        save_folder = str(tmp_path / "save_folder")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: save_folder),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)
        dlg._detail_widget._add_source()

        dlg._on_save()

        sdb = SettingDB(sdb_path)
        assert len(sdb.get_all_source_folders()) == 1
        assert not dlg.has_changes()

    def test_on_revert_restores_state(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test_db.db")
        SettingDB(sdb_path)
        revert_folder = str(tmp_path / "revert_folder")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: revert_folder),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)
        dlg._detail_widget._add_source()
        assert dlg.has_changes()

        dlg._on_revert()
        assert not dlg.has_changes()

        sdb = SettingDB(sdb_path)
        assert sdb.get_all_source_folders() == []

    def test_close_does_not_write(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test_db.db")
        SettingDB(sdb_path)
        cancel_folder = str(tmp_path / "cancel_folder")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: cancel_folder),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)
        dlg._detail_widget._add_source()

        dlg.close()

        sdb = SettingDB(sdb_path)
        assert sdb.get_all_source_folders() == []


class TestDatabaseDetailBulkOperations:
    def _make_widget(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test.db")
        SettingDB(sdb_path)
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        from wafer.builtins.database_manager.widget import _DatabaseDetailWidget

        widget = _DatabaseDetailWidget()
        qtbot.addWidget(widget)
        _load(widget, "test")
        return widget

    def test_multi_select_remove_source(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        widget._source_list.addItem("/a")
        widget._source_list.addItem("/b")
        widget._source_list.addItem("/c")
        widget._source_list.item(0).setSelected(True)
        widget._source_list.item(2).setSelected(True)
        widget._remove_source()
        assert widget._source_list.count() == 1
        assert widget._source_list.item(0).text() == "/b"

    def test_multi_select_remove_ignore(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        widget._ignore_list.addItem("/x")
        widget._ignore_list.addItem("/y")
        widget._ignore_list.addItem("/z")
        widget._ignore_list.item(0).setSelected(True)
        widget._ignore_list.item(1).setSelected(True)
        widget._remove_ignore()
        assert widget._ignore_list.count() == 1
        assert widget._ignore_list.item(0).text() == "/z"

    def test_paste_paths_into_ignore(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        dir_a = tmp_path / "dir_a"
        dir_b = tmp_path / "dir_b"
        dir_a.mkdir()
        dir_b.mkdir()
        monkeypatch.setattr(
            QtWidgets.QApplication.clipboard().__class__,
            "text",
            lambda self: f"{dir_a}\n{dir_b}\n/nonexistent/path",
        )
        widget._paste_paths(widget._ignore_list)
        assert widget._ignore_list.count() == 2
        texts = {widget._ignore_list.item(i).text() for i in range(widget._ignore_list.count())}
        assert normalize_path(str(dir_a)) in texts
        assert normalize_path(str(dir_b)) in texts

    def test_paste_paths_no_duplicates(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        dir_a = tmp_path / "dir_a"
        dir_a.mkdir()
        widget._ignore_list.addItem(normalize_path(str(dir_a)))
        monkeypatch.setattr(
            QtWidgets.QApplication.clipboard().__class__,
            "text",
            lambda self: str(dir_a),
        )
        widget._paste_paths(widget._ignore_list)
        assert widget._ignore_list.count() == 1

    def test_paste_paths_shows_folders_normalized(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        dir_a = tmp_path / "dir_a"
        dir_a.mkdir()
        monkeypatch.setattr(QtWidgets.QApplication.clipboard().__class__, "text", lambda self: str(dir_a))
        widget._paste_paths(widget._ignore_list)
        assert [widget._ignore_list.item(i).text() for i in range(widget._ignore_list.count())] == [normalize_path(str(dir_a))]

    def test_paste_semicolon_separated(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        dir_a = tmp_path / "dir_a"
        dir_b = tmp_path / "dir_b"
        dir_a.mkdir()
        dir_b.mkdir()
        monkeypatch.setattr(
            QtWidgets.QApplication.clipboard().__class__,
            "text",
            lambda self: f"{dir_a};{dir_b}",
        )
        widget._paste_paths(widget._ignore_list)
        assert widget._ignore_list.count() == 2

    def test_copy_paths(self, qtbot, tmp_path, monkeypatch):
        widget = self._make_widget(qtbot, tmp_path, monkeypatch)
        widget._source_list.addItem("/path/a")
        widget._source_list.addItem("/path/b")
        widget._source_list.addItem("/path/c")
        widget._source_list.item(0).setSelected(True)
        widget._source_list.item(2).setSelected(True)
        copied = []
        monkeypatch.setattr(
            QtWidgets.QApplication.clipboard().__class__,
            "setText",
            lambda self, text: copied.append(text),
        )
        widget._copy_paths(widget._source_list)
        assert len(copied) == 1
        assert "/path/a" in copied[0]
        assert "/path/c" in copied[0]
        assert "/path/b" not in copied[0]

    def test_save_sends_rescan(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test_db.db")
        SettingDB(sdb_path)
        folder = str(tmp_path / "rescan_folder")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: folder),
        )
        mock_node = MagicMock()
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: mock_node)
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)
        dlg._detail_widget._add_source()

        dlg._on_save()

        mock_node.send.assert_called_once_with("rescan", coalesce=True)

    def test_save_no_rescan_without_node(self, qtbot, tmp_path, monkeypatch):
        sdb_path = str(tmp_path / "test_db.db")
        SettingDB(sdb_path)
        folder = str(tmp_path / "no_node_folder")

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: sdb_path,
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.QtWidgets.QFileDialog.getExistingDirectory",
            staticmethod(lambda *a, **kw: folder),
        )
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: None)
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._db_list.setCurrentRow(0)
        dlg._detail_widget._add_source()

        dlg._on_save()

        sdb = SettingDB(sdb_path)
        assert len(sdb.get_all_source_folders()) == 1


class TestDatabaseManagerTabs:
    def test_apply_data_actions(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["db1"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        mock_node = MagicMock()
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: mock_node)
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)

        dlg._apply_data_actions([("db1", "exif", True, False), ("db1", "nai", False, True)])
        assert mock_node.send_reliable.call_count == 2
        mock_node.send_reliable.assert_any_call(
            "recollect",
            {"mode": "reset", "collector": "exif", "sources": None, "prefixes": None, "keys": None, "delete": True, "re_collect": False},
            dst="indexer",
            db="db1",
        )
        mock_node.send_reliable.assert_any_call(
            "recollect",
            {"mode": "reset", "collector": "nai", "sources": None, "prefixes": None, "keys": None, "delete": False, "re_collect": True},
            dst="indexer",
            db="db1",
        )

    def test_apply_data_actions_clears_on_success(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["db1"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: MagicMock())
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._data_tab.clear_checks = MagicMock()

        dlg._apply_data_actions([("db1", "exif", True, False)])
        dlg._data_tab.clear_checks.assert_called_once()

    def test_apply_data_actions_no_node_keeps_checks(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["db1"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: None)
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg._data_tab.clear_checks = MagicMock()

        dlg._apply_data_actions([("db1", "exif", True, False)])
        dlg._data_tab.clear_checks.assert_not_called()

    def test_scroll_area_shows_scrollbar_when_small(self, qtbot, tmp_path, monkeypatch):
        from PySide6 import QtWidgets, QtCore

        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg.resize(200, 150)
        dlg.show()
        qtbot.waitUntil(lambda: dlg.isVisible(), timeout=1000)
        app = QtWidgets.QApplication.instance()
        app.processEvents()

        scroll = dlg._tabs.widget(0)
        assert isinstance(scroll, QtWidgets.QScrollArea)
        inner = scroll.widget()
        viewport_h = scroll.viewport().height()
        min_h = inner.minimumSizeHint().height()
        assert inner.height() >= min_h
        assert viewport_h < min_h
        assert scroll.verticalScrollBar().maximum() > 0


class TestDialogLayoutStore:
    def test_save_and_restore_splitter(self, qtbot, tmp_path, monkeypatch):
        from PySide6 import QtWidgets, QtCore

        monkeypatch.setattr(
            "wafer.core.common.paths.resolve_data_path",
            lambda name: tmp_path / name,
        )
        from wafer.qt.common.window_state import DialogLayoutStore

        store = DialogLayoutStore("test_splitter")

        dlg = QtWidgets.QDialog()
        qtbot.addWidget(dlg)
        splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        w1 = QtWidgets.QWidget()
        w2 = QtWidgets.QWidget()
        splitter.addWidget(w1)
        splitter.addWidget(w2)
        layout = QtWidgets.QVBoxLayout(dlg)
        layout.addWidget(splitter)

        dlg.resize(400, 600)
        dlg.show()
        splitter.setSizes([200, 400])

        store.save(dlg, main=splitter)

        dlg2 = QtWidgets.QDialog()
        qtbot.addWidget(dlg2)
        splitter2 = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        splitter2.addWidget(QtWidgets.QWidget())
        splitter2.addWidget(QtWidgets.QWidget())
        layout2 = QtWidgets.QVBoxLayout(dlg2)
        layout2.addWidget(splitter2)
        dlg2.resize(400, 600)
        dlg2.show()

        store.restore(dlg2, main=splitter2)
        sizes = splitter2.sizes()
        assert sizes[0] > 0
        assert sizes[1] > sizes[0]
        dlg.close()
        dlg2.close()


class TestSplitters:
    def test_save_ui_state(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg.show()
        dlg.resize(400, 800)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()

        state = dlg.save_state()
        assert "paths_splitter" in state
        assert "detail_splitter" in state
        assert isinstance(state["paths_splitter"], list)
        assert len(state["paths_splitter"]) == 2
        assert len(state["detail_splitter"]) == 3

        dlg._tabs.setCurrentIndex(1)
        QApplication.processEvents()
        state = dlg.save_state()
        assert "data_splitter" in state
        assert len(state["data_splitter"]) == 2

    def test_restore_ui_state(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg.show()
        dlg.resize(400, 800)
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()

        saved_paths = dlg.save_state()
        dlg._tabs.setCurrentIndex(1)
        QApplication.processEvents()
        saved_data = dlg.save_state()

        dlg._tabs.setCurrentIndex(0)
        dlg._paths_splitter.setSizes([300, 500])
        QApplication.processEvents()
        dlg.restore_state({**saved_paths, **saved_data})
        assert dlg._paths_splitter.sizes() == saved_paths["paths_splitter"]
        assert dlg._detail_widget.splitter.sizes() == saved_paths["detail_splitter"]
        assert dlg._data_tab.splitter.sizes() == saved_data["data_splitter"]

    def test_restore_partial_state(self, qtbot, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.list_setting_db_names",
            lambda: ["test_db"],
        )
        monkeypatch.setattr(
            "wafer.builtins.database_manager.widget.setting_db_path",
            lambda name: str(tmp_path / f"{name}.db"),
        )
        from wafer.builtins.database_manager.widget import DatabaseManagerWidget

        dlg = DatabaseManagerWidget()
        qtbot.addWidget(dlg)
        dlg.restore_state({"paths_splitter": [200, 400]})
