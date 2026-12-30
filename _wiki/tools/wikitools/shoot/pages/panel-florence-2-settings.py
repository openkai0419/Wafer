"""The Florence-2 Settings Panel with the captions of a photo: its parts, and a photo dropped on it, its longest caption turned
off and the photo read again. The panel runs in a process of its own (collector_panel)."""

import importlib

from wikitools.shoot import collector_panel
from wikitools.shoot.app import App
from wikitools.shoot.compose import Script, annotate, load, mouse_film, record
from wikitools.shoot.photos import photo

tagger = importlib.import_module("wikitools.shoot.pages.panel-ai-tagger-settings")

SHOTS = ["florence_screen", "florence_try"]
SIZE = (620, 800)  # CSS px of the panel
PHOTO = 1649  # two kittens asleep
FPS, FIRST, MOVE, RING, OPENED, STEP, WAIT, LAST = 30, 1.0, 0.7, 0.18, 0.5, 2.4, 1.0, 2.6  # s


def capture(app: App) -> None:
    collector_panel.take(app, "panel-florence-2-settings", "fl_short")


def steps() -> None:
    """The panel empty (shots/fl_empty.png), with the three captions of the photo (fl_all), the check of the longest taken out
    (fl_off), reading the photo again (fl_wait) and with the two captions left (fl_short)."""
    from extensions.florence.collector import FlorenceCollector
    from extensions.florence.panel import FlorenceSettingsWidget

    panel = collector_panel.Panel(FlorenceSettingsWidget, FlorenceCollector, SIZE)
    widget = panel.widget
    form = widget._variant_combo.parentWidget()

    def shot(name: str) -> None:
        boxes = {"preview": widget.thumb_label, "captions": widget._result_label, "settings": form, "again": widget.preview_btn, "longest": widget._more_detailed_cb}
        panel.shot(name, parts={key: panel.box(part) for key, part in boxes.items()})

    shot("fl_empty")
    panel.drop(photo(PHOTO))
    shot("fl_all")
    widget._more_detailed_cb.setChecked(False)
    shot("fl_off")
    widget.preview_btn.click()
    panel.window.grab().save(str(collector_panel.shots() / "fl_wait.png"))
    panel.answered()
    shot("fl_short")


def shown(name: str) -> dict:
    return record(name)["parts"]


def compose() -> None:
    screen()
    trying()


def cut(im):
    """The panel without what stands below its settings."""
    return im.crop((0, 0, im.width, bottom() * 2))


def bottom() -> int:
    _, y, _, h = shown("fl_all")["settings"]
    return y + h + 8


def screen() -> None:
    parts = shown("fl_all")

    def draw(note, box, brace):
        for n, (key, x) in enumerate((("preview", -34), ("captions", SIZE[0] + 34), ("settings", -34)), 1):
            note(n, x, parts[key][1] + parts[key][3] / 3, parts[key])

    annotate(cut(load("fl_all")), "florence_screen", 660, draw)


class Pictures(tagger.Pictures):
    def frames(self, theme: str) -> list:
        return [tagger.mat(cut(load(name)), theme) for name in self.names]


def trying() -> None:
    film = Pictures("fl_empty")
    empty, every, off, wait, short = (film.add(f"fl_{name}") for name in ("empty", "all", "off", "wait", "short"))
    s = Script(film.spot(SIZE[0] - 60, 40), MOVE, RING)
    parts = shown("fl_all")
    tagger.dropping(film, s, empty, every, film.middle(parts["preview"]))
    x, y, _, h = parts["longest"]
    s.click(every, film.spot(x + 8, y + h / 2))
    s.hold(off, OPENED)
    s.click(off, film.middle(shown("fl_off")["again"]))
    s.hold(wait, WAIT)
    s.hold(short, LAST)
    mouse_film("florence_try", film.frames, s.plan, FPS, tagger.carried(photo(PHOTO), (20, 20)))
