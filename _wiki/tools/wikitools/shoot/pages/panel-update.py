"""The Update panel, taken without a Viewer: this file, run as a program of its own, shows the panel of the app with an update
that is newer than the version it says it is, and steps it through a download that never touches the network or a file. The
running Wafer can not show it: a checkout updates by git, and a real download would replace the app."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SIZE = (540, 560)  # CSS px of the panel
CURRENT, LATEST, PUBLISHED = "0.9.0", "0.10.0", "2026-12-06T00:00:00Z"
NOTES_TIMEOUT, REDRAWN = 60, 0.8  # s for the release notes to load (the web view starts slowly from a cold disk), and to be drawn
PERCENTS = tuple(range(0, 100, 4))  # the steps of the download the film shows


def show(folder: Path) -> None:
    """shots/up_*.png of the panel: the update found (up_0), each step of its download (up_p<n>), its files unpacked (up_1)
    and ready (up_2); up.json holds the buttons."""
    from types import SimpleNamespace

    from PySide6 import QtCore, QtTest, QtWidgets

    from wafer.builtins.updater import service, stage, widget
    from wafer.qt.theme import ThemeManager

    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_ShareOpenGLContexts)  # as main.py, for the web view of the notes
    app = QtWidgets.QApplication(sys.argv)
    ThemeManager.instance().set_dark()
    ready = {"version": ""}
    stage.update_mode = lambda: "portable"
    stage.staged_version = lambda app_root=None: ready["version"]
    panel = widget.UpdateNotifierWidget()
    panel._dispatcher = SimpleNamespace(post=lambda *_, **__: None, invoke=lambda f: f())  # nothing runs behind: no check, no download
    notes = service.read_local_release_notes()
    info = service.UpdateInfo(CURRENT, LATEST, f"v{LATEST}", "", "", PUBLISHED, notes, is_newer=True)
    loaded = []
    panel._browser._view.loadFinished.connect(loaded.append)
    panel.set_update_info(info, record_state=False)
    panel.resize(*SIZE)
    panel.show()
    boxes = {}

    def shot(name: str, wait: float) -> None:
        QtTest.QTest.qWait(round(wait * 1000))
        panel.grab().save(str(folder / f"{name}.png"))
        buttons = [b for b in panel.findChildren(QtWidgets.QAbstractButton) if b.isVisible()]
        boxes[name] = {b.text() or "refresh": [*b.mapTo(panel, b.rect().topLeft()).toTuple(), b.width(), b.height()] for b in buttons}

    deadline = time.monotonic() + NOTES_TIMEOUT
    while not loaded:
        if time.monotonic() > deadline:
            raise RuntimeError("the release notes did not load")
        QtTest.QTest.qWait(100)
    shot("up_0", REDRAWN)
    panel._on_primary_action_clicked()
    for percent in PERCENTS:
        panel._on_download_progress(percent, 100)
        shot(f"up_p{percent}", 0.05 if percent else REDRAWN)
    panel._on_stage_phase("extract")
    panel._progress.setRange(0, 100)  # a bar without an end is animated: held full, it looks the same in every shoot
    panel._progress.setValue(100)
    shot("up_1", REDRAWN)
    ready["version"] = LATEST
    panel._on_stage_finished(LATEST, "")
    shot("up_2", REDRAWN)
    app.quit()
    (folder / "up.json").write_text(json.dumps(boxes), "utf-8")


if __name__ == "__main__":  # started by capture()
    sys.path.insert(0, str(ROOT))
    show(Path(sys.argv[1]))
    sys.exit()

from wafer.core.common.profile import PROFILE_ARG  # noqa: E402
from wikitools.shoot.app import PROFILE, SCALE_ENV, App  # noqa: E402
from wikitools.shoot.compose import SHOTS as SHOT_DIR, Dialogs, Script, annotate, load, mouse_film, restarting  # noqa: E402

SHOTS = ["update_screen", "update_run"]
FPS, FIRST, MOVE, RING, TICK, STEP = 30, 1.6, 0.7, 0.18, 0.1, 1.0  # s: the first picture, a move of the mouse, a click's ring, a step of the download, the unpacking


def capture(app: App) -> None:
    env = {**os.environ, SCALE_ENV: "2"}
    subprocess.run([sys.executable, __file__, str(SHOT_DIR), PROFILE_ARG, PROFILE], check=True, cwd=ROOT, env=env, timeout=120)


def boxes() -> dict[str, dict[str, list]]:
    return json.loads((SHOT_DIR / "up.json").read_text("utf-8"))


def compose() -> None:
    im, found = load("up_0"), boxes()["up_0"]

    def draw(note, box, brace):
        for n, part in enumerate(("refresh", "Download Update", "Skip until next version", "Remind Me Later"), 1):
            x, _, w, _ = found[part]
            brace(n, "bottom", im.height / 2, x + 2, x + w - 2)

    annotate(im, "update_screen", 910, draw)
    film_run()


def film_run() -> None:
    """Download Update clicked, the download and the unpacking, and Restart to Update clicked: the panel
    goes as Wafer restarts."""
    film = Dialogs("up_0", (0, 0, *SIZE), SIZE)
    found = boxes()

    def at(shot: str, button: str) -> tuple[int, int]:
        x, y, w, h = found[shot][button]
        return film.spot(x + w / 2, y + h / 2)

    s = Script(film.spot(SIZE[0] * 0.6, SIZE[1] * 0.6), MOVE, RING)
    before = film.add("up_0")
    s.hold(before, FIRST)
    s.click(before, at("up_0", "Download Update"))
    for percent in PERCENTS:
        s.hold(film.add(f"up_p{percent}"), TICK)
    s.hold(film.add("up_1"), STEP)
    ready = film.add("up_2")
    s.hold(ready, STEP)
    s.click(ready, at("up_2", "Restart to Update"))
    restarting(film, s, "up_2", FPS)
    mouse_film("update_run", film.frames, s.plan, FPS)
