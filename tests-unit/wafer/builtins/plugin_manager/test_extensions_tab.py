import re
import pytest
import shiboken6
from unittest.mock import MagicMock
from PySide6 import QtCore, QtGui, QtWidgets
from wafer.builtins.plugin_manager.extensions_tab import _ExtensionCard, _WikiButton
from wafer.plugin.registry import BasePlugin
from wafer.qt.common.dispatcher import Dispatcher
from wafer.qt.common.thread import SimpleThreadPool


@pytest.fixture()
def dispatcher():
    pool = SimpleThreadPool("test")
    yield Dispatcher(pool)
    pool.pool.waitForDone(5000)


def _drain(dispatcher, rounds=3):
    for _ in range(rounds):
        assert dispatcher._pool.pool.waitForDone(5000)
        QtCore.QCoreApplication.processEvents()


class TestExtensionCardLogView:
    def test_log_font_names_only_installed_families(self, qtbot, tmp_path, dispatcher):
        card = _ExtensionCard("ext_log", str(tmp_path), dispatcher, md_files=[])
        qtbot.addWidget(card)
        families = re.search(r"font-family:\s*([^;]+);", card._log_view.styleSheet()).group(1).split(",")
        assert all(QtGui.QFontDatabase.hasFamily(name.strip()) for name in families)


class TestExtensionCardMdFiles:
    def test_toggle_md_shows_and_hides(self, qtbot, tmp_path, dispatcher):
        folder = tmp_path / "ext_toggle"
        folder.mkdir()
        (folder / "README.md").write_text("# Test", encoding="utf-8")
        card = _ExtensionCard("ext_toggle", str(folder), dispatcher, md_files=["README.md"])
        qtbot.addWidget(card)
        card.show()

        toggle, browser, md_path, loaded = card._md_entries[0]
        assert browser.isHidden()

        card._toggle_md(md_path, toggle, browser)
        assert not browser.isHidden()
        assert "\u25bc" in toggle.text()

        card._toggle_md(md_path, toggle, browser)
        assert browser.isHidden()
        assert "\u25b6" in toggle.text()

    def test_async_md_load(self, qtbot, tmp_path, dispatcher):
        folder = tmp_path / "ext_async"
        folder.mkdir()
        (folder / "README.md").write_text("# Async Test\n\nContent", encoding="utf-8")
        card = _ExtensionCard("ext_async", str(folder), dispatcher, md_files=["README.md"])
        qtbot.addWidget(card)
        card.show()

        toggle, browser, md_path, loaded = card._md_entries[0]
        assert not loaded

        card._toggle_md(md_path, toggle, browser)
        _, _, _, loaded_after = card._md_entries[0]
        assert loaded_after

        qtbot.waitUntil(lambda: browser.rendered_html() != "", timeout=5000)
        assert "<h1>Async Test</h1>" in browser.rendered_html()
        assert "Content" in browser.rendered_html()

    def test_md_loaded_only_once(self, qtbot, tmp_path, dispatcher):
        folder = tmp_path / "ext_once"
        folder.mkdir()
        (folder / "README.md").write_text("# First", encoding="utf-8")
        card = _ExtensionCard("ext_once", str(folder), dispatcher, md_files=["README.md"])
        qtbot.addWidget(card)
        card.show()

        toggle, browser, md_path, _ = card._md_entries[0]

        card._toggle_md(md_path, toggle, browser)
        qtbot.waitUntil(lambda: browser.rendered_html() != "", timeout=5000)
        first_html = browser.rendered_html()

        (folder / "README.md").write_text("# Changed", encoding="utf-8")
        card._toggle_md(md_path, toggle, browser)
        card._toggle_md(md_path, toggle, browser)

        _drain(dispatcher)
        assert browser.rendered_html() == first_html

    def test_async_md_load_skips_deleted_browser(self, qtbot, tmp_path, dispatcher, monkeypatch):
        folder = tmp_path / "ext_deleted_browser"
        folder.mkdir()
        (folder / "README.md").write_text("# Deleted", encoding="utf-8")
        card = _ExtensionCard("ext_deleted_browser", str(folder), dispatcher, md_files=["README.md"])
        qtbot.addWidget(card)

        _, browser, md_path, _ = card._md_entries[0]
        apply_loaded = MagicMock()
        monkeypatch.setattr(browser, "apply_loaded", apply_loaded)

        browser.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        QtWidgets.QApplication.instance().processEvents(QtCore.QEventLoop.AllEvents, 50)

        assert not shiboken6.isValid(browser)

        card._load_md_async(md_path, browser)
        _drain(dispatcher)

        apply_loaded.assert_not_called()


class TestActiveFolderNames:
    def test_filters_folders_without_enabled_plugins(self):
        from types import SimpleNamespace
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        cards = {
            "on_ext": SimpleNamespace(folder_name="on_ext", get_enabled_names=lambda: {"viewer:A"}, _rows=[1]),
            "off_ext": SimpleNamespace(folder_name="off_ext", get_enabled_names=lambda: set(), _rows=[1]),
        }
        fake = SimpleNamespace(_cards=cards, is_ready=lambda: True)
        assert ExtensionsTab.active_folder_names(fake) == ["on_ext"]

    def test_sorted(self):
        from types import SimpleNamespace
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        cards = {
            "zeta": SimpleNamespace(folder_name="zeta", get_enabled_names=lambda: {"viewer:Z"}, _rows=[1]),
            "alpha": SimpleNamespace(folder_name="alpha", get_enabled_names=lambda: {"viewer:A"}, _rows=[1]),
        }
        fake = SimpleNamespace(_cards=cards, is_ready=lambda: True)
        assert ExtensionsTab.active_folder_names(fake) == ["alpha", "zeta"]


class TestExtensionCardWikiButtons:
    class Clip(BasePlugin):
        NAME = "clip"
        EXTENSIONS = (".clip",)

    def card(self, qtbot, tmp_path, dispatcher, name):
        card = _ExtensionCard(name, str(tmp_path), dispatcher, md_files=[])
        qtbot.addWidget(card)
        card.set_plugins([("viewer", self.Clip), ("grid", self.Clip)], {})
        return card

    def test_the_card_and_each_plugin_open_their_place_on_the_wiki(self, qtbot, tmp_path, dispatcher, monkeypatch):
        opened = []
        monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toString())))
        for button in self.card(qtbot, tmp_path, dispatcher, "video").findChildren(_WikiButton):
            button.click()
        page = "https://openkai0419.github.io/Wafer/extension-video.html"
        assert sorted(opened) == [page, f"{page}#grid-clip", f"{page}#viewer-clip"]

    def test_an_extension_without_a_page_shows_its_plugins_and_no_wiki_button(self, qtbot, tmp_path, dispatcher):
        card = self.card(qtbot, tmp_path, dispatcher, "my_extension")
        assert len(card._rows) == 2
        assert card.findChildren(_WikiButton) == []
