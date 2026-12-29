"""The ffmpeg extension: the section ffmpeg of the MetaViewer for a video, the other sections folded away."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import crop, load, record
from wikitools.shoot.photos import PHOTOS
from wikitools.shoot.sources import META_LAYOUT, helper, section_box, section_shot

SHOTS = ["ext_ffmpeg"]
CLIP = "clip_2.mp4"


def capture(app: App) -> None:
    if "ff_meta" in app.taken:
        return
    app.at_scale(2.0)
    with helper(app):
        app.size(*scenes.OUTER)
        app.layout(META_LAYOUT, "justified", 90)
        app.clear_query()
        section_shot(app, "ff_meta", next(PHOTOS.rglob(CLIP)), "ffmpeg")


def compose() -> None:
    crop(load("ff_meta"), "ext_ffmpeg", section_box(record("ff_meta")))
