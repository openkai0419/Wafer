"""The AI Tagger Settings Panel with the tags of a photo: its parts, a photo dropped on it and the Threshold of General raised,
and a tag of Raw put in the Tag Blacklist. The panel runs in a process of its own (collector_panel)."""

from PIL import Image

from wikitools.shoot import collector_panel
from wikitools.shoot.app import App
from wikitools.shoot.compose import Cut, Move, Script, annotate, load, mat, mouse_film, record, small
from wikitools.shoot.photos import photo

SHOTS = ["ai_tagger_screen", "ai_tagger_try", "ai_tagger_blacklist"]
WIDTH, IMAGE = 678, 250  # CSS px of the panel: the text column less its mat; of the preview, left of the tags
STILL, TRY, BAN = (770, 400), (600, 300), (600, 400)  # CSS px: the panel's height, and that of its upper half
PHOTO = 1649  # two kittens asleep
THRESHOLD = "0.3"  # typed over the Threshold of General
BANNED = "photorealistic"  # a tag of every photo
FPS, FIRST, MOVE, RING, PER_KEY, OPENED, STEP, LAST = 30, 1.0, 0.7, 0.18, 0.2, 0.5, 1.6, 2.4  # s
DRAGGED = 90  # CSS px of the photo carried under the arrow


def capture(app: App) -> None:
    collector_panel.take(app, "panel-ai-tagger-settings", "ai_banned")


def steps() -> None:
    """The panel with the tags (shots/ai_screen.png); empty (ai_empty), with the tags (ai_tags), the Threshold selected
    (ai_selected) and THRESHOLD typed over it (ai_typed<k>); its Raw and its Tag Blacklist in sight (ai_raw) and BANNED
    clicked in Raw (ai_banned)."""
    from extensions.wd14.collector import WD14TaggerCollector
    from extensions.wd14.panel import WD14SettingsWidget

    panel = collector_panel.Panel(WD14SettingsWidget, WD14TaggerCollector, (WIDTH, TRY[0]))
    widget = panel.widget

    def arrange(size: tuple[int, int]) -> None:
        panel.window.resize(WIDTH, size[0])
        panel.rest()
        widget._vsplitter.setSizes([size[1], size[0] - size[1]])
        widget._hsplitter.setSizes([IMAGE, WIDTH - IMAGE])

    arrange(TRY)
    panel.shot("ai_empty")
    panel.drop(photo(PHOTO))
    widget.request_preview()  # once more: the time beside Output is then that of the tags alone, not of the model's load
    panel.answered()
    spin = widget._general_spin
    first = spin.value()
    panel.shot("ai_tags", threshold=panel.box(spin), preview=panel.box(widget.thumb_label))
    spin.selectAll()
    panel.shot("ai_selected")
    for k in range(1, len(THRESHOLD) + 1):
        spin.lineEdit().setText(THRESHOLD[:k])
        panel.shot(f"ai_typed{k}")
    spin.setValue(float(THRESHOLD))
    panel.shot("ai_entered")
    spin.setValue(first)
    arrange(STILL)
    panel.shot("ai_screen", parts=[panel.box(part) for part in (widget.thumb_label, widget._output_group, widget._raw_label.parentWidget(), widget._vsplitter.widget(1))])
    arrange(BAN)
    scroll = widget._vsplitter.widget(1)
    panel.rest()
    scroll.verticalScrollBar().setValue(widget._bl_group.mapTo(scroll.widget(), widget._bl_group.rect().topLeft()).y() - 12)
    link = panel.link(widget._raw_label, f"bl:{BANNED}")
    panel.shot("ai_raw", link=link)
    widget._raw_label.linkActivated.emit(f"bl:{BANNED}")
    panel.shot("ai_banned", link=panel.link(widget._raw_label, f"bl:{BANNED}"))


def compose() -> None:
    screen()
    trying()
    banning()


def screen() -> None:
    parts = record("ai_screen")["parts"]

    def draw(note, box, brace):
        for n, (part, x) in enumerate(zip(parts, (-34, WIDTH + 34, WIDTH + 34, -34), strict=True), 1):
            note(n, x, part[1] + min(part[3] / 2, 60), part)

    annotate(load("ai_screen"), "ai_tagger_screen", 640, draw)


class Pictures(Cut):
    """The whole panel in each of its shots, on the mat."""

    def __init__(self, first: str):
        w, h = (v / 2 for v in load(first).size)
        super().__init__(first, (0, 0, w, h), None)
        self.names: list[str] = []

    def add(self, shot: str) -> int:
        self.names.append(shot)
        return len(self.names) - 1

    def frames(self, theme: str) -> list[Image.Image]:
        return [mat(load(name), theme) for name in self.names]


def carried(file, moved: tuple[int, int]) -> callable:
    """Draws the photo that the mouse carries, below its arrow, while a move is lit."""
    picture = small(Image.open(file).convert("RGB"), DRAGGED)

    def under(frame: Image.Image, theme: str, move: Move, j: int, m: int) -> None:
        if move.lit:
            t = (j + 1) / m
            e = t * t * (3 - 2 * t)
            x, y = (a + (b - a) * e for a, b in zip(move.start, move.end, strict=True))
            frame.paste(Image.blend(picture, Image.new("RGB", picture.size, "#808080"), 0.15), (int(x) + moved[0], int(y) + moved[1]))

    return under


def dropping(film: Pictures, s: Script, empty: int, shown: int, at: tuple[int, int]) -> None:
    """The photo carried from the right edge onto the panel and let go: the panel shows it."""
    s.plan.append(Move(empty, s.here, s.here, FIRST, lit=True))
    s.plan.append(Move(empty, s.here, at, MOVE + 0.3, lit=True))
    s.here = at
    s.hold(shown, STEP)


def trying() -> None:
    film = Pictures("ai_empty")
    empty, tags, selected = (film.add(f"ai_{name}") for name in ("empty", "tags", "selected"))
    start = film.spot(WIDTH - 60, 60)
    s = Script(start, MOVE, RING)
    data = record("ai_tags")
    dropping(film, s, empty, tags, film.middle(data["preview"]))
    x, y, _, h = data["threshold"]
    s.click(tags, film.spot(x + 24, y + h / 2), times=2)
    s.hold(selected, OPENED)
    for k in range(1, len(THRESHOLD) + 1):
        s.hold(film.add(f"ai_typed{k}"), PER_KEY)
    s.hold(film.add("ai_entered"), LAST)
    mouse_film("ai_tagger_try", film.frames, s.plan, FPS, carried(photo(PHOTO), (20, 20)))


def banning() -> None:
    film = Pictures("ai_raw")
    raw, banned = film.add("ai_raw"), film.add("ai_banned")
    s = Script(film.spot(WIDTH * 0.7, 470), MOVE, RING)
    s.hold(raw, FIRST)
    s.click(raw, film.middle(record("ai_raw")["link"]))
    s.hold(banned, LAST)
    s.click(banned, film.middle(record("ai_banned")["link"]))
    s.hold(raw, OPENED)
    s.go(raw, film.spot(WIDTH * 0.7, 470))
    mouse_film("ai_tagger_blacklist", film.frames, s.plan, FPS)
