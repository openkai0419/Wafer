from __future__ import annotations

from PySide6 import QtWidgets

from ...qt.commands.bridge import ActionKit


def quit_app(ctx=None):
    QtWidgets.QApplication.quit()


class TraySystemCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.PROCESS
    SCOPE = "tray"
    PRIORITY = 100

    @classmethod
    def commands(cls):
        return [
            ActionKit.Command(path="tray.quit", display="Quit Tray", func=quit_app),
        ]
