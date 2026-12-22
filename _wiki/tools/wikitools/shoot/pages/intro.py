"""Getting started: the film of the window changing its arrangement, and the pictures of what Wafer can do."""

import time

from PIL import Image

from wikitools.shoot import scenes
from wikitools.shoot.app import ORDER, App, split
from wikitools.shoot.compose import MARGIN, THEMES, crop, load, mat, poster, record, scene, small, video
from wikitools.shoot.frame import framed, phone, viewer, web
from wikitools.shoot.photos import photo

SHOTS = ["arrange", "f_ext", "f_info", "f_layout", "f_list", "f_search", "f_web"]
LOOKS = ("wide_standard", "wide_gallery", "wide_review", "wide_split", "wide_wall")
H, V = scenes.H, scenes.V
GREEN = "#4E7A35"
COLOR_TOLERANCE = 0.1
FPS, HOLD, FADE = 30, 1.7, 0.5  # the film shows each arrangement HOLD s and crosses to the next in FADE s
PICTURE = (420, 240)  # each picture of what Wafer can do, CSS px without the mat: as large as f_web
PLUGIN_LIST = 28  # CSS px: the Plugin Manager's list of extensions below its title, in the window reduced to 430
FEATURE = (PICTURE[0] - 2 * MARGIN, PICTURE[1] - 2 * MARGIN)  # the part of one widget it shows, with its margin round it


def capture(app: App) -> None:
    scenes.windows(app, *LOOKS, "big_standard")
    features(app)
    scenes.plugin_manager(app)
    scenes.web(app, "web_feat", "web_feat_sp")


def features(app: App) -> None:
    """Filters put together, the layout being edited, and the details of a file."""
    if "feat_info" in app.taken:
        return
    app.at_scale(2.0)
    app.size(*scenes.OUTER)
    app.layout(split(H, (190, 420, 370), split(V, (54, 566), "Toolbar", "Folder Tree"), split(V, (84, 536), "Search", "GridViewer"), "FileViewer"), dormant=False)
    app.open(photo(26), show_viewer=False, wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    app.go("grid.layout_justified")
    app.go("grid.set_scale", height=105)
    time.sleep(1)
    color = {"filter": "color", "op": "AND", "params": {"colors": [{"hex": GREEN, "tolerance": COLOR_TOLERANCE}], "mode": "OR"}}
    app.query([{"filter": "text", "params": {"keywords": "2025"}}, color, {"filter": "text", "op": "NOT", "params": {"keywords": "City"}}])
    app.shot("feat_filters")
    app.query([{"filter": "text", "params": {}}])
    app.layout(split(H, (190, 480, 310), split(V, (54, 566), "Toolbar", "Folder Tree"), split(V, (24, 596), "Search", "GridViewer"), split(V, (300, 320), "FileViewer", "MetaViewer")), dormant=False)
    app.open(photo(74))
    app.go(f"qry.sort_{ORDER}")
    app.go("qry.search", force=True)
    time.sleep(3)
    app.go("win.toggle_layout_mode")
    time.sleep(2)
    app.shot("feat_edit")
    app.go("win.toggle_layout_mode")
    time.sleep(1)
    app.layout(split(H, (190, 420, 370), split(V, (54, 566), "Toolbar", "Folder Tree"), split(V, (24, 104, 492), "Search", "GridViewer", "MetaViewer"), "FileViewer"), dormant=False)
    app.open(photo(18), wait=2.5)
    app.go("ft.parent_folder", trigger_search=True, collapse=False)
    time.sleep(2)
    app.go("grid.set_scale", height=92)
    app.query([{"filter": "text", "params": {"keywords": photo(18).parent.name.split()[1]}}])
    app.shot("feat_info")


def compose() -> None:
    crop(load("feat_info"), "f_info", (204, 296, *FEATURE), PICTURE)
    crop(small(load("big_standard"), 780), "f_list", (134, 25, *FEATURE), PICTURE)
    search = record("feat_filters")["SearchContainer"][0][:2]
    crop(load("feat_filters"), "f_search", (*search, *PICTURE), margin=False)  # the Search and the GridViewer below it
    crop(load("feat_edit"), "f_layout", (0, 0, *PICTURE), margin=False)  # the panels being arranged
    crop(small(load("plugin_manager"), 430), "f_ext", (0, PLUGIN_LIST, *PICTURE), margin=False)  # its own window
    pc, sp = web("web_feat"), web("web_feat_sp")
    scene("f_web", 532, 352, [(framed(pc[0], "browser", pc[1], 400, 264), 40, 40), (phone(*sp, 124, 256), 356, 56, 34)])
    for theme in THEMES:
        film(theme)


def film(theme: str) -> None:
    """The window changes its arrangement: HOLD s each, FADE s to cross."""
    frames = [mat(viewer(name, 880, 570), theme) for name in LOOKS]
    with video(f"arrange{theme}", frames[0].size, crf=27, fps=FPS) as write:
        for k, a in enumerate(frames):
            b = frames[(k + 1) % len(frames)]
            for _ in range(int(HOLD * FPS)):
                write(a)
            for i in range(int(FADE * FPS)):
                t = (i + 1) / (FADE * FPS)
                write(Image.blend(a, b, t * t * (3 - 2 * t)))
    poster(frames[0], f"arrange{theme}")
