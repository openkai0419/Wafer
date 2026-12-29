"""What a page's shots need beside the photos, put in the shooting profile for them alone: a second source folder, animated
pictures and an archive made from the photos, a plugin turned off, a plugin of the shoot's own that drops a file on a panel,
folds the sections of the MetaViewer and marks files, and the icon that Windows itself gives a ZIP file. For a plugin that is off at first and collects, see apart."""

import json
import math
import shutil
import time
import zipfile
from collections.abc import Callable, Iterator
from configparser import ConfigParser
from contextlib import contextmanager
from pathlib import Path

from PIL import Image
from PIL.ExifTags import IFD, Base

from wafer.core.common.paths import get_plugin_dir, profile_data_root
from wikitools.shoot import scenes
from wikitools.shoot.app import PROFILE, App, split
from wikitools.shoot.pages.folders import settings
from wikitools.shoot.photos import photo

FRAMES, FRAME_MS, ZOOM = 40, 60, 1.35  # a loop of 2.4 s; how near the pictures are drawn, so that they have room to move
LOOP = FRAMES * FRAME_MS / 1000  # s
# where the middle of the picture goes in a loop: from -1 to 1 of the room it has, and how near it is drawn
MOTIONS: dict[str, Callable[[float], tuple[float, float, float]]] = {
    "sway": lambda a: (0.9 * math.sin(a), 0.0, ZOOM),
    "bob": lambda a: (0.0, 0.9 * math.sin(a), ZOOM),
    "circle": lambda a: (0.9 * math.cos(a), 0.9 * math.sin(a), ZOOM),
    "near": lambda a: (0.0, 0.0, 1 + (ZOOM - 1) * (1 - math.cos(a))),
}

# a tall MetaViewer, for one section of it
META_LAYOUT = split(scenes.H, (150, 380, 400), "Folder Tree", split(scenes.V, (24, 576), "Search", "GridViewer"), split(scenes.V, (60, 540), "FileViewer", "MetaViewer"))
FOLDED = 40  # CSS px: a section of the MetaViewer lower than this shows its title only
HELPER = "wiki_shoot_helper"  # the extension folder of the plugin below, there only while it is used
HELPER_CODE = '''
from PySide6 import QtCore, QtGui, QtWidgets

from wafer.builtins.mark.registry import MarkRegistry
from wafer.plugin import CommandMeta, CommandParam, MenuGroup, MenuPath
from wafer.qt.meta.tag_edit_service import TagEditService


def shown(name):
    return [w for w in QtWidgets.QApplication.allWidgets() if type(w).__name__ == name and w.isVisible()]


def drop(ctx, path="", target=""):
    """A file dropped on the middle of the panel, as Explorer hands it over."""
    widget = shown(target)[0]
    data = QtCore.QMimeData()
    data.setUrls([QtCore.QUrl.fromLocalFile(path)])
    at = QtCore.QPointF(widget.rect().center())
    copy, left, none = QtCore.Qt.DropAction.CopyAction, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier
    widget.dropEvent(QtGui.QDropEvent(at, copy, data, left, none))  # sent as an event, Qt would want a drag under way


def only_section(ctx, title=""):
    """The section `title` of the MetaViewer alone unfolded; without a title every one, as before."""
    for card in shown("CollapsibleCard"):
        card.set_expanded(not title or card.title().split("  (")[0] == title)


def edit_marks(files, on):
    window = shown("MainWindow")[0]
    for path, name in files:
        mark_id = next(m.id for m in MarkRegistry.instance().marks() if m.name == name)
        key = MarkRegistry.key(mark_id)
        TagEditService.instance().submit([path], [(key, "1", False)] if on else [], [] if on else [key], db=window.database_name, scope="meta_info" if on else "*")


def mark(ctx, kinds=(), files=()):
    """The marks `kinds` ([name, color, shape]) made and put on `files` ([path, name of the mark])."""
    for name, color, shape in kinds:
        MarkRegistry.instance().add(name, color, shape_key=shape)
    edit_marks(files, True)


def unmark(ctx, kinds=(), files=()):
    """What mark did undone."""
    edit_marks(files, False)
    names = [name for name, _, _ in kinds]
    for m in [m for m in MarkRegistry.instance().marks() if m.name in names]:
        MarkRegistry.instance().remove(m.id)


class ShootHelper(MenuGroup):
    NAME = MenuPath.FILE
    DEFAULT_ENABLED = True

    @classmethod
    def commands(cls):
        def meta(name, func, *params):  # only the declared params reach func
            return CommandMeta(path=f"Shoot/shoot.{name}", display=name, func=func, params=[CommandParam(name=n, value="") for n in params])

        return [
            meta("drop", drop, "path", "target"),
            meta("only_section", only_section, "title"),
            meta("mark", mark, "kinds", "files"),
            meta("unmark", unmark, "kinds", "files"),
        ]
'''

# a ZIP file gets the icon of a Windows with no other archiver, in the Viewer and in the Indexer (which takes the shape of the cell
# from it): with one installed, Windows gives the icon or the thumbnail of that program
ZIP_ICON_CODE = '''
import ctypes
from ctypes import wintypes

import win32gui
import win32ui
from PIL import Image

from wafer.core.platform import thumbnails
from wafer.plugin import BaseSingletonCollector

SIID_ZIPFILE, SHGSI_ICONLOCATION = 105, 0


class StockIcon(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("icon", wintypes.HANDLE), ("image", ctypes.c_int), ("index", ctypes.c_int), ("path", ctypes.c_wchar * 260)]


def zip_icon(size):
    stock = StockIcon()
    stock.size = ctypes.sizeof(stock)
    if ctypes.windll.shell32.SHGetStockIconInfo(SIID_ZIPFILE, SHGSI_ICONLOCATION, ctypes.byref(stock)):
        raise OSError("Windows has no icon for a ZIP file")
    icon = wintypes.HICON()
    if ctypes.windll.user32.PrivateExtractIconsW(stock.path, stock.index, size, size, ctypes.byref(icon), None, 1, 0) != 1:
        raise OSError(f"no icon {stock.index} in {stock.path}")
    _, _, _, mask, color = win32gui.GetIconInfo(icon.value)
    data = win32ui.CreateBitmapFromHandle(color).GetBitmapBits(True)
    win32gui.DeleteObject(mask)
    win32gui.DestroyIcon(icon.value)
    return Image.frombuffer("RGBA", (size, size), data, "raw", "BGRA", 0, 1).copy()


def is_zip(path):
    return str(path).lower().endswith(".zip")


thumbnail, aspect = thumbnails.FileThumbnailer.get_thumbnail, thumbnails._get_thumbnail_aspect_ratio
thumbnails.FileThumbnailer.get_thumbnail = staticmethod(lambda path, size=256: zip_icon(size) if is_zip(path) else thumbnail(path, size))
thumbnails._get_thumbnail_aspect_ratio = lambda path, size=96: 1.0 if is_zip(path) else aspect(path, size)


class ShootZipIcon(BaseSingletonCollector):
    """Collects nothing: the Indexer imports only the modules that hold a collector."""

    NAME = "wiki_shoot_zip_icon"
    EXTENSIONS = (".wiki_shoot",)
    DEFAULT_ENABLED = True

    def process(self, path, file_info):
        return None
'''


def helper_folder() -> Path:
    return Path(get_plugin_dir()) / HELPER


def remove_leftover_helper() -> None:
    """Deletes the helper a killed shoot left: every Wafer of this checkout would load it, and helper() could not make it."""
    if helper_folder().exists():
        shutil.rmtree(helper_folder())


def use_every_exiftool_item() -> None:
    """No item of exiftool is taken out of the record, as on the first use (Wafer stopped): the film of the ExifTool Preview
    Panel takes some out and back, and a shoot stopped in between leaves them out."""
    ini = profile_data_root(PROFILE) / scenes.PLUGIN_INI
    parser = ConfigParser(interpolation=None)
    parser.read(ini, encoding="utf-8-sig")
    filters = json.loads(parser.get("key_filter", "filters", fallback="{}"))
    if filters.pop("exiftool", None) is None:
        return
    parser.set("key_filter", "filters", json.dumps(filters))
    with ini.open("w", encoding="utf-8") as f:
        parser.write(f)


@contextmanager
def helper(app: App, **modules: str) -> Iterator[None]:
    """Wafer started again with the commands of HELPER_CODE (shoot.drop...) and the code of `modules`, and once more without them
    at the end."""
    folder = helper_folder()
    folder.mkdir()
    try:
        for name, code in {"commands": HELPER_CODE, **modules}.items():
            (folder / f"{name}.py").write_text(code, "utf-8")
        scenes.restart(app)
        yield
    finally:
        shutil.rmtree(folder)
        scenes.restart(app)


def section_shot(app: App, name: str, file: Path, title: str) -> None:
    """shots/<name>.png: the window (META_LAYOUT) with `file` in it and only the section `title` of the MetaViewer unfolded.
    Inside helper(), whose command folds the sections; without it, see apart.section."""
    app.open(file, wait=4)
    app.idle()
    app.go("shoot.only_section", title=title)
    rest(app)
    app.shot(name)
    app.go("shoot.only_section")


def section_box(data: dict) -> tuple:
    """The unfolded section of a section_shot's record (CSS px of the window), as far as the MetaViewer shows it."""
    _, top, _, height, _ = data["MetaViewerWidget"][0]
    x, y, w, h = next(b for b in data["collapsibleCard"] if b[3] >= FOLDED)[:4]
    return x, y, w, min(h, top + height - y)


@contextmanager
def source_folder(app: App, folder: Path) -> Iterator[None]:
    """`folder` a source folder beside the photos, its files collected; at the end the profile knows the photos alone again."""
    app.stop()
    if not settings().add_parent_folder(str(folder)):
        raise RuntimeError(f"could not add {folder}")
    try:
        app.start(app.scale)
        app.idle()
        yield
    finally:  # the settings first: they need no Viewer, which a stopped film may have left hung
        settings().remove_parent_folder(str(folder))
        app.stop()
        app.start(app.scale)
        app.idle()


@contextmanager
def plugin_off(app: App, name: str) -> Iterator[None]:
    """The plugin `name` ("<kind>:<class>", loader.qualify_plugin_name) turned off, Wafer restarted; then as it was."""
    ini = profile_data_root(PROFILE) / scenes.PLUGIN_INI
    saved = ini.read_bytes()
    app.stop()
    try:
        parser = ConfigParser(interpolation=None)
        parser.read_string(saved.decode("utf-8-sig"))
        overrides = json.loads(parser.get("plugins", "enabled_overrides", fallback="{}"))
        parser.set("plugins", "enabled_overrides", json.dumps({**overrides, name: False}))
        with ini.open("w", encoding="utf-8") as f:
            parser.write(f)
        app.start(app.scale)
        app.idle()
        yield
    finally:
        app.stop()
        ini.write_bytes(saved)
        app.start(app.scale)
        app.idle()


def animate(target: Path, n: int, motion: str, size: tuple[int, int] = (720, 480)) -> None:
    """`target`, a looping WebP of photo n that moves as MOTIONS says; made once, the same each time."""
    if target.exists():
        return
    whole = Image.open(photo(n)).convert("RGB")
    w, h = size
    fit = min(whole.width / w, whole.height / h)
    frames = []
    for i in range(FRAMES):
        x, y, near = MOTIONS[motion](2 * math.pi * i / FRAMES)
        cw, ch = w * fit / near, h * fit / near
        cx, cy = whole.width / 2 + x * (w * fit - cw) / 2, whole.height / 2 + y * (h * fit - ch) / 2
        frames.append(whole.resize(size, Image.LANCZOS, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)))
    target.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(target, save_all=True, append_images=frames[1:], duration=FRAME_MS, loop=0, quality=85, method=4)


def archive(target: Path, photos: dict[str, int]) -> None:
    """`target`, a ZIP file of photos: {name in it: photo n}."""
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as z:
        for name, n in photos.items():
            z.write(photo(n), name)


def camera_photo(target: Path, n: int) -> None:
    """`target`, photo n with what a camera writes into its files. The photos of the material hold nothing of the kind, so the
    camera and its settings are made up."""
    if target.exists():
        return
    exif = Image.Exif()
    exif.update({Base.Make: "Wafer Camera", Base.Model: "WC-100", Base.DateTime: "2025:05:18 09:42:10", Base.Software: "WC-100 Ver.1.0"})
    exif.get_ifd(IFD.Exif).update(
        {
            Base.DateTimeOriginal: "2025:05:18 09:42:10",
            Base.DateTimeDigitized: "2025:05:18 09:42:10",
            Base.ExposureTime: 1 / 500,
            Base.FNumber: 5.6,
            Base.ISOSpeedRatings: 400,
            Base.FocalLength: 200.0,
            Base.LensModel: "70-200mm F4",
            Base.ExposureProgram: 3,
            Base.MeteringMode: 5,
            Base.WhiteBalance: 0,
        }
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.open(photo(n)).save(target, quality=92, exif=exif)


def animation_frames(path: Path, size: tuple[int, int], cover: bool) -> list[Image.Image]:
    """The frames of an animated picture at `size` (2x px) as Wafer draws them: filling it and cut (cover), or whole on black."""
    out = []
    with Image.open(path) as im:
        for i in range(im.n_frames):
            im.seek(i)
            frame = im.convert("RGB")
            scale = (max if cover else min)(size[0] / frame.width, size[1] / frame.height)
            frame = frame.resize((max(1, round(frame.width * scale)), max(1, round(frame.height * scale))), Image.LANCZOS)
            picture = Image.new("RGB", size)
            picture.paste(frame, ((size[0] - frame.width) // 2, (size[1] - frame.height) // 2))
            out.append(picture)
    return out


def rest(app: App, seconds: float = 2.0) -> None:
    time.sleep(seconds)
    app.idle()
