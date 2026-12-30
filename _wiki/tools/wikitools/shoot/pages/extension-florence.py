"""The florence extension: a photo above what its collector told of it."""

from wikitools.shoot import apart, photos
from wikitools.shoot.app import App

SHOTS = ["ext_florence_collector"]
FOLDER = photos.ROOT / "Pictures"  # the source folder of this page alone: the model then reads one file
PHOTO = 1649  # two kittens asleep


def capture(app: App) -> None:
    if "florence" in app.taken:
        return
    file = apart.lone(FOLDER, photos.photo(PHOTO))
    with apart.only(app, FOLDER, ("collector:FlorenceCollector",), ("florence",)):
        apart.section_shot_by_clicks(app, "florence", file, "florence")


def compose() -> None:
    apart.collected_still("ext_florence_collector", "florence")
