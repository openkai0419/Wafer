import pytest
from PySide6 import QtWidgets

from wafer.builtins.log_panel import LogPanel, LogPanelPlugin
from wafer.core.logs import AppLogger
from wafer.plugin.registry import PluginBase


@pytest.fixture
def panel(qtbot):
    p = LogPanel()
    qtbot.addWidget(p)
    yield p
    LogPanel._instance = None


def test_level_choices_hide_debug_when_disabled(qtbot, monkeypatch):
    monkeypatch.setattr(AppLogger, "debug_enabled", False)
    panel = LogPanel()
    qtbot.addWidget(panel)
    items = [panel._level_combo.itemText(i) for i in range(panel._level_combo.count())]
    assert items == ["ALL", "INFO", "WARNING", "ERROR"]
    assert panel._level_combo.currentText() == "INFO"
    LogPanel._instance = None


class TestLogPanel:
    def test_append_log_adds_entry(self, panel):
        panel.append_log("info", "test message", src="viewer-123")
        assert len(panel._entries) == 1
        assert panel._entries[0]["text"] == "test message"
        assert panel._entries[0]["level"] == "info"
        assert panel._entries[0]["src"] == "viewer-123"

    def test_all_tab_receives_entries(self, panel):
        panel.append_log("info", "hello", src="viewer-1")
        text = panel._all_tab.toPlainText()
        assert "hello" in text

    def test_src_tab_created(self, panel):
        panel.append_log("info", "from viewer", src="viewer-100")
        panel.append_log("info", "from indexer", src="indexer-200")
        assert "viewer-100" in panel._src_tabs
        assert "indexer-200" in panel._src_tabs
        assert panel._tab_widget.count() == 3  # All + 2 src tabs

    def test_src_tab_isolation(self, panel):
        panel.append_log("info", "from viewer", src="viewer-100")
        panel.append_log("info", "from indexer", src="indexer-200")
        viewer_text = panel._src_tabs["viewer-100"].toPlainText()
        indexer_text = panel._src_tabs["indexer-200"].toPlainText()
        assert "from viewer" in viewer_text
        assert "from indexer" not in viewer_text
        assert "from indexer" in indexer_text
        assert "from viewer" not in indexer_text

    def test_level_filter(self, panel):
        panel.append_log("debug", "debug msg", src="v-1")
        panel.append_log("info", "info msg", src="v-1")
        panel.append_log("warning", "warn msg", src="v-1")
        panel.append_log("error", "error msg", src="v-1")
        assert len(panel._entries) == 4
        panel._level_combo.setCurrentText("WARNING")
        text = panel._all_tab.toPlainText()
        assert "debug msg" not in text
        assert "info msg" not in text
        assert "warn msg" in text
        assert "error msg" in text

    def test_db_filter(self, panel):
        panel.append_log("info", "db1 msg", src="v-1", db="mydb")
        panel.append_log("info", "db2 msg", src="v-1", db="otherdb")
        assert panel._db_combo.count() == 3
        panel._db_combo.setCurrentText("mydb")
        text = panel._all_tab.toPlainText()
        assert "db1 msg" in text
        assert "db2 msg" not in text

    def test_clear(self, panel):
        panel.append_log("info", "msg", src="v-1")
        panel._clear()
        assert len(panel._entries) == 0
        assert panel._all_tab.toPlainText() == ""


def test_line_shows_db(panel):
    panel.append_log("info", "scan", src="indexer-1", db="nai", process_db="nai")
    assert "[indexer-1] [nai] scan" in panel._all_tab.toPlainText()


def test_line_without_db_omits_db_tag(panel):
    panel.append_log("info", "scan", src="indexer-1")
    assert "[indexer-1] scan" in panel._all_tab.toPlainText()


def test_tab_label_uses_process_db(panel):
    panel.append_log("info", "x", src="indexer-1234", db="nai", process_db="nai")
    panel.append_log("info", "y", src="collector-wd14-55", db="nai", process_db="")
    labels = [panel._tab_widget.tabText(i) for i in range(panel._tab_widget.count())]
    assert "indexer:nai" in labels and "collector-wd14:55" in labels


def test_db_filter_includes_singleton_rows(panel):
    panel.append_log("info", "from wd14", src="collector-wd14-55", db="nai", process_db="")
    panel._db_combo.setCurrentText("nai")
    assert "from wd14" in panel._all_tab.toPlainText()


class TestLogPanelPlugin:
    def test_registered_in_panel_registry(self):
        from wafer.plugin.panel.handler import panel_registry

        cls = panel_registry.get("log")
        assert cls is LogPanelPlugin
