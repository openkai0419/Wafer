"""The exiftool extension: the section exiftool of the MetaViewer for a photo with a camera's data, the other sections folded
away. The photo stands in a source folder of its own (sources.camera_photo), taken off again."""

from wikitools.shoot import scenes
from wikitools.shoot.app import App
from wikitools.shoot.compose import crop, load, record
from wikitools.shoot.photos import ROOT
from wikitools.shoot.sources import META_LAYOUT, camera_photo, helper, section_box, section_shot, source_folder

SHOTS = ["ext_exiftool"]
FOLDER = ROOT / "Camera roll"
PHOTO = FOLDER / "2025 May" / "bird.jpg"
SHOWN = 387  # CSS px of the section's height in the picture: its first 12 items, as many as it shows whole


def capture(app: App) -> None:
    if "exif_meta" in app.taken:
        return
    camera_photo(PHOTO, 1970)
    app.at_scale(2.0)
    with source_folder(app, FOLDER), helper(app):
        app.size(*scenes.OUTER)
        app.layout(META_LAYOUT, "justified", 90)
        app.clear_query()
        section_shot(app, "exif_meta", PHOTO, "exiftool")


def compose() -> None:
    x, y, w, h = section_box(record("exif_meta"))
    crop(load("exif_meta"), "ext_exiftool", (x, y, w, min(h, SHOWN)))
