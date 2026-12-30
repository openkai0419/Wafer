import os
import sys
from functools import partial
from PySide6 import QtCore, QtGui
from ...qt.commands.bridge import ActionKit
from ...qt.common.dpi import dpix
from ...qt.common.notifier import Notifier
from ...qt.widgets.dialogs import BaseDialog
from ...core.common.paths import get_resource_path, get_app_root_dir
from ..._version import __version__
from ...core.lang.manager import t
from .panel import open_panel

WIKI_URL = "https://openkai0419.github.io/Wafer/"


def runtime_versions() -> list[tuple[str, str]]:
    from PySide6 import __version__ as qt_version

    return [("Python", sys.version.split()[0]), ("Qt", QtCore.qVersion()), ("PySide6", qt_version)]


class AboutDialog(BaseDialog):
    """The versions of Wafer and its runtime; Copy puts them on the clipboard and leaves the window open, OK closes it."""

    def __init__(self, parent=None):
        runtime = runtime_versions()
        html = "".join(
            [
                "<h2>Wafer</h2>",
                f"<p>Version: <b>{__version__}</b></p>",
                "<p>" + "<br>".join(f"{name}: {version}" for name, version in runtime) + "</p>",
            ]
        )
        self.text = "\n".join(["Wafer", f"Version: {__version__}", *(f"{name}: {version}" for name, version in runtime)])
        self.copy_label, ok_label = t("Copy"), t("OK")
        icon = QtGui.QIcon(str(get_resource_path() / "icon.ico"))
        super().__init__(html, t("About Wafer"), buttons=(self.copy_label, ok_label), icon_type=None if icon.isNull() else icon, parent=parent, icon_size=64)
        self.message_label.setTextFormat(QtCore.Qt.RichText)
        self.message_label.setWordWrap(False)
        self.buttons[ok_label].setDefault(True)

    def adjust_to_message(self):
        self.adjustSize()

    def _on_button(self, text):
        if text != self.copy_label:
            super()._on_button(text)
            return
        QtGui.QGuiApplication.clipboard().setText(self.text)
        Notifier.info(t("Copied"), source=self)


def show_about(ctx):
    w = ctx.get_instance("MainWindow")
    AboutDialog(w if w else None).exec()


def open_wiki(ctx):
    QtGui.QDesktopServices.openUrl(QtCore.QUrl(WIKI_URL))


def show_readme(ctx):
    from ...qt.widgets.markdown_browser import MarkdownBrowser
    from ...qt.layout.standalone import open_standalone

    readme_path = os.path.join(str(get_app_root_dir()), "README.md")
    if not os.path.isfile(readme_path):
        return

    def factory():
        browser = MarkdownBrowser()
        browser.load_file(readme_path)
        return browser

    open_standalone(factory, "README.md", "readme_viewer", size=(dpix(700), dpix(800)), parent=ctx.get_instance("MainWindow"))


class ToolCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.WIDGETS
    SCOPE = "*"

    @classmethod
    def commands(cls):
        return [
            ":Manager",
            ActionKit.Command(
                path="setting.plugin_manager",
                display="Plugin Manager",
                func=partial(open_panel, name="Plugin Manager"),
            ),
            ActionKit.Command(
                path="setting.database_manager",
                display="Database Manager",
                func=partial(open_panel, name="Database Manager"),
            ),
            ActionKit.Command(
                path="setting.metadata_filter",
                display="Metadata Filter",
                func=partial(open_panel, name="Metadata Filter"),
            ),
            ":Tools",
            ActionKit.Command(
                path="setting.batch_renamer",
                display="Batch Renamer",
                func=partial(open_panel, name="Batch Renamer"),
            ),
            ActionKit.Command(
                path="setting.folder_manager",
                display="Folder Manager",
                func=partial(open_panel, name="Folder Manager"),
            ),
        ]


class HelpCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.SETTING
    SCOPE = "*"

    @classmethod
    def commands(cls):
        return [
            ":Help",
            ActionKit.Command(
                path="help.wiki",
                display="Wiki",
                func=open_wiki,
            ),
            ActionKit.Command(
                path="help.readme",
                display="README.md",
                func=show_readme,
            ),
            ActionKit.Command(
                path="help.about",
                display="Version Info",
                func=show_about,
            ),
        ]
