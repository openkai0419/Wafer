"""The settings panel of a collector that needs a file dropped on it, which no debug op can do. The page's `steps` runs in a
process of its own, as the profile debug-wiki: the panel of the extension is built there, never shown on the screen, its
collector answers it in the same process, and a file is given to it as its drop would."""

import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from debug import qt_inspect
from wafer.core.common.profile import PROFILE_ARG
from wafer.core.logs import AppLogger
from wafer.plugin.loader import load_plugins, shared_packages
from wafer.qt.common.image import load_image_plugins

from wikitools.shoot.app import PROFILE, REPO, SCALE_ENV, App, widgets
from wikitools.shoot.compose import SHOTS

SCALE = 2
PREVIEW_TIMEOUT = 600.0  # s for the model to load and to answer for one file
RUN_TIMEOUT = 900.0
DEPTH = 24
EVENTS_EVERY = 0.01  # s
ANCHOR_STEP = 3  # CSS px between the points a link is looked for at
OFFLINE = {"HF_HUB_OFFLINE": "1"}  # a model that is not there stops the shoot; it is never downloaded


def take(app: App, page: str, last: str) -> None:
    """Runs `steps` of the page, whose last shot is `last`, unless it ran in this shoot."""
    if last in app.taken:
        return
    path = os.pathsep.join([str(REPO), str(REPO / "_wiki" / "tools"), os.environ.get("PYTHONPATH", "")])
    env = {**os.environ, "PYTHONPATH": path, SCALE_ENV: str(SCALE), **OFFLINE}
    subprocess.run([sys.executable, "-c", f"from {__name__} import main; main()", page, PROFILE_ARG, PROFILE], cwd=REPO, env=env, check=True, timeout=RUN_TIMEOUT)
    app.taken.add(last)


class Panel:
    """The widget of a collector's settings panel, `size` CSS px large, with `collector` answering what it asks."""

    def __init__(self, widget_class: type, collector_class: type, size: tuple[int, int]):
        self.collector = collector = collector_class()

        class Answered(widget_class):
            def _request(self, action: str, payload: dict, timeout: float) -> dict:
                return collector.on_request(f"{collector.NAME}.{action}", payload, None) or {"error": "no answer"}

        self.window = QtWidgets.QMainWindow()  # the panel's own background is that of the window it stands in
        self.widget = Answered()
        self.window.setCentralWidget(self.widget)
        self.window.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
        self.window.resize(*size)
        self.window.show()
        self.rest()

    def rest(self, seconds: float = 0.4) -> None:
        """Lets the panel work for `seconds`. QTest.qWait would hold the GIL meanwhile, and the model would never load."""
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            QtWidgets.QApplication.processEvents()
            time.sleep(EVENTS_EVERY)

    def drop(self, path: Path) -> None:
        self.widget.set_preview_path(str(path))
        self.answered()

    def answered(self) -> None:
        deadline = time.monotonic() + PREVIEW_TIMEOUT
        while self.widget._requesting:
            if time.monotonic() > deadline:
                raise RuntimeError(f"{self.collector.NAME} did not answer within {PREVIEW_TIMEOUT:g}s")
            self.rest(0.1)
        self.rest(1)

    def link(self, label: QtWidgets.QLabel, href: str) -> list:
        """The rect [x, y, w, h] of the link `href` in the text of the label, CSS px of the window: the points where the
        label tells it is under the mouse."""
        under, found = [], []
        label.linkHovered.connect(under.append)
        try:
            for y in range(0, label.height(), ANCHOR_STEP):
                for x in range(0, label.width(), ANCHOR_STEP):
                    self.hover(label, x, y)
                    if under and under[-1] == href:
                        found.append((x, y))
        finally:
            label.linkHovered.disconnect(under.append)
        if not found:
            raise RuntimeError(f"the panel shows no link {href!r}")
        at = label.mapTo(self.window, QtCore.QPoint(0, 0))
        left, top = min(x for x, _ in found), min(y for _, y in found)
        return [at.x() + left, at.y() + top, max(x for x, _ in found) - left, max(y for _, y in found) - top]

    def hover(self, label: QtWidgets.QLabel, x: int, y: int) -> None:
        point = QtCore.QPointF(x, y)
        event = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, point, label.mapToGlobal(point), QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(label, event)

    def shot(self, name: str, **extra) -> None:
        """shots/<name>.png and its record, as App.shot writes them."""
        SHOTS.mkdir(parents=True, exist_ok=True)
        self.rest()
        self.window.grab().save(str(SHOTS / f"{name}.png"))
        found = widgets(qt_inspect._tree_node(self.window, DEPTH))
        (SHOTS / f"{name}.json").write_text(json.dumps({**found, "scale": self.window.devicePixelRatioF(), **extra}, ensure_ascii=False), "utf-8")
        AppLogger.info(f"[wiki] {name}")

    def box(self, widget: QtWidgets.QWidget) -> list:
        """The rect [x, y, w, h] of a widget of the panel, CSS px of the window."""
        at = widget.mapTo(self.window, QtCore.QPoint(0, 0))
        return [at.x(), at.y(), widget.width(), widget.height()]


def main() -> None:
    """The process take() starts: `steps` of the page named by its first argument."""
    AppLogger.set_role("wiki")
    app = QtWidgets.QApplication(sys.argv)
    load_image_plugins()
    load_plugins()  # the images to preview open through the image extensions, as in Wafer
    with shared_packages(str(REPO / "extensions")):
        importlib.import_module(f"wikitools.shoot.pages.{sys.argv[1]}").steps()
    app.processEvents()
    sys.stdout.flush()
    os._exit(0)  # the threads of the model's runtime would hold the process
