"""The debug Wafer of the wiki (profile debug-wiki, which only knows the Photos database), driven through the debug ops.
It never sends real input: windows are only found, sized and printed through Win32, and the app is moved by the debug agent."""

import ctypes
import ctypes.wintypes as wt
import io
import json
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from debug import profile_setup
from debug.mcp_server import DebugSession
from wafer.core.common.paths import debug_profiles_dir, profile_data_root
from wafer.core.common.profile import PROFILE_ARG
from wafer.core.logs import AppLogger
from wafer.core.platform.process import AppProcess
from wafer.core.store.workspace import QueryPreset, UIPreset, WorkspaceStore
from wikitools.shoot.compose import CHANGED_PIXELS, changed_pixels, neutral, shots
from wikitools.shoot.turn import turn

REPO = Path(__file__).resolve().parents[4]
PROFILE = "debug-wiki"
LISTS_PROFILE = "debug-wiki-lists"  # made fresh from the sample template for each read of the lists, so its menus show the defaults
DATABASE = "Photos"
TURN_LOCK = debug_profiles_dir() / f"{PROFILE}.shoot.lock"  # beside the profiles, so every worktree waits on the same file
SCALE_ENV = "QT_SCALE_FACTOR"
DEFAULT_SCALE = 2.0
WINDOW_PREFIX = f"[{PROFILE}] "
LAUNCH_TIMEOUT = 120.0
CALL_TIMEOUT = 30.0
IDLE_TIMEOUT = 120.0
WEBUI_TIMEOUT = 60.0
TREE_DEPTH = 12
SHAPE_TOLERANCE = 0.02  # a picture shows a window when its sides are that window's times one scale, give or take rounding
PER_MONITOR_AWARE_V2 = -4
SWP_NOZORDER_NOACTIVATE = 0x0014
SPI_GETWORKAREA = 0x0030
PRINT_FULL_CONTENT = 2
WINDOW_AT = (20, 20)
SHADOW_CLASS = "SysShadow"  # the drop shadow Windows draws under a popup: a window of the popup's thread, not of the app
SETTLE_EVERY, SETTLE_TIMEOUT = 0.5, 20.0  # a shot is taken when two screenshots this far apart show the same; tiles still loading change it
DORMANT_PANELS = (
    "Toolbar", "Folder Tree", "Search", "GridViewer", "FileViewer", "MetaViewer", "ExifTool Preview", "Florence-2 Settings", "AI Tagger Settings",
    "Metadata Filter", "Update", "Log", "Batch Renamer", "Database Manager", "Folder Manager", "Plugin Manager", "Mapping",
)  # fmt: skip
UI_PRESET, QUERY_PRESET, EMPTY_PRESET = "wiki-x", "wiki-q", "wiki-empty"
ORDER = "name"  # photos.place() numbers the photos in a seeded shuffle, so name order mixes the folders like random order but repeats exactly


@cache
def user32() -> ctypes.WinDLL:
    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.SetProcessDpiAwarenessContext(ctypes.c_void_p(PER_MONITOR_AWARE_V2))
    return dll


def window_class(hwnd: int) -> str:
    name = ctypes.create_unicode_buffer(256)
    user32().GetClassNameW(hwnd, name, 256)
    return name.value


def top_windows(pid: int | None = None) -> list[tuple[int, str]]:
    """The visible top-level windows (of one process), in Z order, less the shadows Windows draws under popups."""
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, _):
        owner = wt.DWORD()
        user32().GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if user32().IsWindowVisible(hwnd) and (pid is None or owner.value == pid) and window_class(hwnd) != SHADOW_CLASS:
            n = user32().GetWindowTextLengthW(hwnd)
            title = ctypes.create_unicode_buffer(n + 1)
            user32().GetWindowTextW(hwnd, title, n + 1)
            found.append((hwnd, title.value))
        return True

    user32().EnumWindows(visit, 0)
    return found


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    user32().GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def client_of(hwnd: int) -> tuple[int, int]:
    """Where the inside of a window (its frame left out) starts on the screen."""
    point = wt.POINT(0, 0)
    user32().ClientToScreen(hwnd, ctypes.byref(point))
    return point.x, point.y


def print_window(hwnd: int) -> Image.Image:
    """The window as it draws itself (PrintWindow), whatever covers it on the screen."""
    gdi32 = ctypes.WinDLL("gdi32")
    left, top, right, bottom = window_rect(hwnd)
    w, h = right - left, bottom - top
    hdc = user32().GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    try:
        if not user32().PrintWindow(hwnd, mdc, PRINT_FULL_CONTENT):
            raise OSError(f"PrintWindow failed for window {hwnd}")

        class BitmapInfoHeader(ctypes.Structure):
            _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]  # fmt: skip

        info = BitmapInfoHeader()
        info.biSize, info.biWidth, info.biHeight, info.biPlanes, info.biBitCount = ctypes.sizeof(info), w, -h, 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(info), 0)
        return Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32().ReleaseDC(hwnd, hdc)


def pixels(png: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(png)) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def leaf(panel: str) -> dict:
    return {"type": "leaf", "panel": panel}


def split(orientation: str, sizes: tuple, *children) -> dict:
    """A split of the layout tree: "horizontal" or "vertical", the sizes in CSS px, panels by name or as splits."""
    return {"type": "split", "orientation": orientation, "sizes": list(sizes), "children": [leaf(c) if isinstance(c, str) else c for c in children]}


def panels_of(tree: dict) -> set[str]:
    return {tree["panel"]} if tree["type"] == "leaf" else set().union(*(panels_of(c) for c in tree["children"]))


def widgets(window: dict) -> dict:
    """Each visible widget of `window` (a node of the widget_tree op) by objectName (or class): [x, y, w, h, text] in CSS px
    from the window. Texts that are paths are recorded in their neutral form; "paths" holds their visible boxes for compose.load."""
    out: dict[str, list] = {"paths": []}

    def walk(node, x, y, clip, top=False):
        gx, gy, gw, gh = node["geometry"]
        ox, oy = (0, 0) if top else (x + gx, y + gy)
        if not node["visible"]:
            return
        text = neutral(node["text"])
        if text == node["text"]:  # a message with a path on a line of its own
            text = "\n".join(neutral(line) for line in text.split("\n"))
        out.setdefault(node["object_name"] or node["class"], []).append([ox, oy, gw, gh, text])
        box = (max(clip[0], ox), max(clip[1], oy), min(clip[2], ox + gw), min(clip[3], oy + gh))
        if box[2] > box[0] and box[3] > box[1]:
            out["paths"] += path_lines(node["text"], text, (ox, oy, gw, gh), box)
        for child in node["children"]:
            walk(child, ox, oy, box)

    walk(window, 0, 0, (0, 0, window["geometry"][2], window["geometry"][3]), top=True)
    return out


def path_lines(text: str, shown: str, rect: tuple[int, int, int, int], clip: tuple[int, int, int, int]) -> list[list]:
    """The boxes to paint a widget's paths over, with their neutral forms: the whole widget when its text is a path, else each
    line that is one (a message naming a folder), the lines taken as equally high."""
    lines, shown_lines = text.split("\n"), shown.split("\n")
    if len(lines) == 1 or len(shown_lines) != len(lines):
        return [[clip[0], clip[1], clip[2] - clip[0], clip[3] - clip[1], shown]] if shown != text else []
    y, h = rect[1], rect[3]
    out = []
    for k, (line, neutral_line) in enumerate(zip(lines, shown_lines, strict=True)):
        top, bottom = max(clip[1], y + h * k / len(lines)), min(clip[3], y + h * (k + 1) / len(lines))
        if neutral_line != line and bottom > top:
            out.append([clip[0], round(top), clip[2] - clip[0], round(bottom - top), neutral_line])
    return out


def windows_named(nodes: list[dict], wanted: str) -> list[dict]:
    """The visible windows among `nodes` whose class or objectName is `wanted`, the rightmost first."""
    if not wanted:
        raise ValueError("a shot must name its window (class or objectName); its paths are rewritten in that window only")
    found = [n for n in nodes if n["visible"] and wanted in (n["class"], n["object_name"])]
    return sorted(found, key=lambda n: (n["geometry"][0], n["geometry"][1]), reverse=True)


def scale_of(window: dict, size: tuple[int, int]) -> float:
    """The px per CSS px of a picture of `size` px of `window`; fails when the picture is not of that window's shape."""
    (w, h), (gw, gh) = size, window["geometry"][2:4]
    if gw > 0 and gh > 0 and abs(w / gw - h / gh) <= SHAPE_TOLERANCE * w / gw:
        return w / gw
    raise RuntimeError(f"the {w}x{h} px picture is not of the {gw}x{gh} window {window['class']}; its paths could not be rewritten")


def window_of(nodes: list[dict], size: tuple[int, int], wanted: str) -> tuple[dict, float]:
    """The one window among `nodes` named `wanted` (class or objectName), which a picture of `size` px shows, and the
    picture's px per CSS px."""
    found = windows_named(nodes, wanted)
    if len(found) != 1:
        raise RuntimeError(f"{len(found)} windows {wanted} are open instead of 1; the paths of the picture could not be rewritten")
    return found[0], scale_of(found[0], size)


class App:
    def __init__(self, session: DebugSession, checkout: Path, profile: str = PROFILE):
        self.session = session
        self.checkout = checkout
        self.profile = profile
        self.scale: float | None = None
        self.taken: set[str] = set()

    @classmethod
    @contextmanager
    def launch(cls, checkout: Path = REPO, scale: float = DEFAULT_SCALE, prepare: Callable[[], None] = lambda: None) -> Iterator["App"]:
        """Waits for the turn of this shoot (turn.py), stops a debug-wiki left running, runs `prepare`, starts debug-wiki from
        `checkout` and always stops it on the way out."""
        with turn(checkout, TURN_LOCK):
            app = cls(DebugSession(), checkout)
            try:
                profile_setup.stop_profile(PROFILE)
                prepare()
                app.start(scale)
                yield app
            finally:
                app.stop()

    @classmethod
    @contextmanager
    def fresh(cls, checkout: Path = REPO, profile: str = LISTS_PROFILE) -> Iterator["App"]:
        """Starts `profile` made anew from the sample template, as a new user would find the app, and deletes it on the way out."""
        app = cls(DebugSession(), checkout, profile)
        try:
            profile_setup.ensure_profile(checkout, fresh=True, on_progress=AppLogger.info, profile=profile)
            app.session.start(checkout, profile)
            yield app
        finally:
            app.session.close()
            profile_setup.forget_profile(profile)

    def start(self, scale: float) -> None:
        before = os.environ.get(SCALE_ENV)
        os.environ[SCALE_ENV] = f"{scale:g}"
        try:
            self.session.start(self.checkout, PROFILE)
        finally:
            if before is None:
                os.environ.pop(SCALE_ENV)
            else:
                os.environ[SCALE_ENV] = before
        self.scale = scale

    def stop(self) -> None:
        try:
            self.session.close()
        finally:
            profile_setup.stop_profile(PROFILE)

    def at_scale(self, scale: float) -> None:
        """Restarts the app when its windows are drawn at another scale (Qt reads it once, at start)."""
        if scale != self.scale:
            self.stop()
            self.start(scale)
            self.idle()

    def op(self, name: str, *, process: str | None = None, timeout: float = CALL_TIMEOUT, **args: Any) -> Any:
        """Runs a debug op (see debug/agent.py) in the Viewer, or in `process` ("viewer:<pid>", "tray:<pid>")."""
        return self.session.call(name, args, process, timeout)

    def idle(self, timeout: float = IDLE_TIMEOUT, database: str | None = DATABASE) -> dict:
        """Waits until the Viewer answers at once and every photo of `database` is collected (None: only the Viewer)."""
        return self.session.wait_idle(timeout, None, database)

    def go(self, command: str, **args: Any) -> Any:
        return self.op("run_command", id=command, args=args)

    def processes(self, role: str) -> list[dict]:
        return [p for p in self.session.status()["processes"] if p["role"] == role]

    def window(self) -> int:
        viewer = self.processes("viewer")[0]["pid"]
        return next(h for h, title in top_windows(viewer) if title.startswith(WINDOW_PREFIX) and not title.endswith("WebUI"))

    def title(self) -> str:
        return dict(top_windows())[self.window()].removeprefix(WINDOW_PREFIX)

    def size(self, w: int, h: int, hwnd: int | None = None, at: tuple[int, int] = WINDOW_AT) -> None:
        """The outer size of the Viewer window (or of hwnd) in screen px, its top left at `at`."""
        user32().SetWindowPos(hwnd or self.window(), 0, *at, w, h, SWP_NOZORDER_NOACTIVATE)
        time.sleep(1.5)

    def to_right_edge(self) -> None:
        """The Viewer window against the right of the screen's work area, so a menu opened near its right opens leftward."""
        area = wt.RECT()
        user32().SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
        left, top, right, bottom = self.window_bounds()
        self.size(right - left, bottom - top, at=(area.right - (right - left), WINDOW_AT[1]))

    def titled(self, title: str) -> int | None:
        """The Viewer's window with this title (a floating panel), if it is open."""
        viewer = self.processes("viewer")[0]["pid"]
        return next((hwnd for hwnd, text in top_windows(viewer) if text.removeprefix(WINDOW_PREFIX) == title), None)

    def size_window(self, title: str, w: int, h: int) -> None:
        """The outer size of the Viewer's window with this title (a floating panel)."""
        hwnd = self.titled(title)
        if hwnd is None:
            raise RuntimeError(f"no window {title!r} is open")
        self.size(w, h, hwnd)

    def window_bounds(self) -> tuple[int, int, int, int]:
        """The Viewer window on the screen, frame included: left, top, right, bottom."""
        return window_rect(self.window())

    def client_origin(self) -> tuple[int, int]:
        """Where the inside of the Viewer window starts on the screen."""
        return client_of(self.window())

    def tree(self, process: str | None = None, depth: int = TREE_DEPTH) -> list[dict]:
        """The visible windows of the Viewer (or of `process`) as widget trees, `depth` levels deep."""
        return self.op("widget_tree", process=process, root=None, depth=depth)

    def geo(self) -> dict:
        """widgets() of the main window."""
        return widgets(next(n for n in self.tree() if n["class"] == "MainWindow"))

    def shot(self, name: str, target: str = "MainWindow", settle: bool = True, depth: int = TREE_DEPTH, process: str | None = None, **extra: Any) -> Image.Image:
        """shots/<name>.png from the debug screenshot of the window `target` (class or objectName) of the Viewer, or of
        `process` (its debug target), and shots/<name>.json: the widgets of that window (widgets(), `depth` levels deep), the
        Viewer's title and the px per CSS px, plus `extra`. settle=False takes the picture at once, for a window that never
        stops changing (an animation); compose then uses its positions only."""
        png = self.settled(name, target, process) if settle else self.op("screenshot", process=process, target=target, max_side=None)
        (shots() / f"{name}.png").write_bytes(png)
        image = Image.open(shots() / f"{name}.png")
        window, scale = window_of(self.tree(process, depth=depth), image.size, target)
        self.record(name, {**widgets(window), "title": self.title(), "scale": scale, **extra})
        self.taken.add(name)
        return image

    def settled(self, name: str, target: str | None, process: str | None = None) -> bytes:
        """The screenshot of `target` (of `process`) once the next one, SETTLE_EVERY s later, shows the same picture."""
        png = self.op("screenshot", process=process, target=target, max_side=None)
        deadline = time.monotonic() + SETTLE_TIMEOUT
        while time.monotonic() < deadline:
            time.sleep(SETTLE_EVERY)
            later = self.op("screenshot", process=process, target=target, max_side=None)
            a, b = pixels(png), pixels(later)
            if a.shape == b.shape and changed_pixels(a, b) <= CHANGED_PIXELS:
                return later
            AppLogger.debug(f"[wiki] {name} is still changing")
            png = later
        AppLogger.warning(f"[wiki] {name} still changed after {SETTLE_TIMEOUT:g}s; the shot may differ from the last run")
        return png

    def record(self, name: str, data: dict) -> None:
        shots().mkdir(parents=True, exist_ok=True)
        (shots() / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    def print_popups(self, name: str, window: str, before: set[int], pid: int | None = None, process: str | None = None) -> list[tuple[int, int, int, int]]:
        """shots/<name>_<k>.png of each window of the process (the Viewer by default; `process` is its debug target) that was not
        open in `before`, the rightmost first, as the Z order of popups changes from run to run. This assumes a submenu opens
        right of its menu, which holds for the window at WINDOW_AT. Every new window must be a `window` (class or objectName),
        told apart by where it stands; shots/<name>_<k>.json holds its widgets()."""
        pid = pid or self.processes("viewer")[0]["pid"]
        shots().mkdir(parents=True, exist_ok=True)
        rects = sorted((window_rect(h), h) for h, _ in top_windows(pid) if h not in before)[::-1]
        nodes = windows_named(self.tree(process), window)
        if len(nodes) > len(rects):  # some were open before, as the menu of a submenu: each new window is the one standing where it does
            nodes = [min(nodes, key=lambda n, r=rect: abs(n["geometry"][0] * self.scale - r[0]) + abs(n["geometry"][1] * self.scale - r[1])) for rect, _ in rects]
        if len(nodes) != len(rects):
            raise RuntimeError(f"{name}: {len(rects)} windows opened but {len(nodes)} {window} are open; their paths could not be rewritten")
        for k, ((_, hwnd), node) in enumerate(zip(rects, nodes, strict=True)):
            image = print_window(hwnd)
            image.save(shots() / f"{name}_{k}.png")
            self.record(f"{name}_{k}", {**widgets(node), "scale": scale_of(node, image.size)})
            self.taken.add(f"{name}_{k}")
        return [rect for rect, _ in rects]

    def open_windows(self, pid: int | None = None) -> set[int]:
        return {h for h, _ in top_windows(pid or self.processes("viewer")[0]["pid"])}

    def mouse(self, target: str, x: int, y: int, button: str = "left", kind: str = "click", modifiers: str = "") -> Any:
        return self.op("mouse", target=target, kind=kind, button=button, x=x, y=y, modifiers=modifiers)

    def key(self, sequence: str, target: str | None = None, process: str | None = None) -> Any:
        return self.op("key", target=target, sequence=sequence, process=process)

    def close_menus(self, process: str | None = None) -> None:
        for _ in range(4):
            if not self.op("modal_state", process=process):
                return
            self.key("Escape", process=process)
            time.sleep(0.5)

    def store(self) -> WorkspaceStore:
        return WorkspaceStore(str(profile_data_root(PROFILE) / "workspace.json"))

    def layout(self, tree: dict, grid: str | None = None, height: int | None = None, dormant: bool = True) -> None:
        """Arranges the window as `tree`; dormant puts every other panel to sleep. grid and height set the GridViewer, which
        is back in Z order whatever an earlier shoot stopped halfway left in the profile."""
        sleeping = {p: None for p in DORMANT_PANELS if p not in panels_of(tree)} if dormant else {}
        layout = {"mode": "locked", "tree": {"root": tree, "floating": {}, "collapsed": []}, "dormant": sleeping}
        self.store().save_preset(UIPreset(preset_id=UI_PRESET, name=UI_PRESET, component_states={"layout": layout}))
        self.go("ui_preset.apply", preset_id=UI_PRESET, restore_window_state=False)
        time.sleep(1.5 if grid else 2)
        if "GridViewer" in panels_of(tree):
            self.go("grid.orientation_z")
        if grid:
            self.go(f"grid.layout_{grid}")
            self.go("grid.set_scale", height=height)
            time.sleep(3)
            self.idle()

    def query(self, bars: list[dict], sort: str = ORDER, search: bool = True) -> None:
        self.store().save_preset(QueryPreset(preset_id=QUERY_PRESET, name=QUERY_PRESET, bars=bars, sort_by=sort))
        self.go("query_preset.apply", preset_id=QUERY_PRESET, mode="replace", restore_sort=True)
        time.sleep(1)
        if search:
            self.go("qry.search", force=True)
            time.sleep(4)
            self.idle()

    def clear_query(self) -> None:
        """An empty search: whatever an earlier run left in the field is gone."""
        self.store().save_preset(QueryPreset(preset_id=EMPTY_PRESET, name=EMPTY_PRESET, bars=[{"filter": "text", "params": {}}], sort_by=ORDER))
        self.go("query_preset.apply", preset_id=EMPTY_PRESET, mode="replace", restore_sort=True)
        time.sleep(1)

    def open(self, photo: Path, select_folder: bool = True, scroll_grid: bool = False, show_viewer: bool = True, wait: float = 3) -> None:
        self.go("file.open_path", path=str(photo), select_folder=select_folder, scroll_grid=scroll_grid, show_viewer=show_viewer)
        time.sleep(wait)

    def top(self) -> None:
        """The GridViewer scrolled to its first row."""
        for _ in range(4):
            self.go("grid.scroll_up", multiplier=60)
            time.sleep(0.5)
        time.sleep(1.5)
        self.idle()

    def webui(self) -> str:
        """Starts the WebUI of the profile (if it is not running) and returns its URL."""
        if not self.processes("webui"):
            (profile_data_root(self.profile) / ".temp" / "webui.json").unlink(missing_ok=True)
            AppProcess.spawn([AppProcess.base_command()[0], str(self.checkout / "main.py"), PROFILE_ARG, self.profile, "--webui"], cwd=str(self.checkout))
        deadline = time.monotonic() + WEBUI_TIMEOUT
        while not (url := self.session.status()["webui_url"]):
            if time.monotonic() > deadline:
                raise TimeoutError(f"the WebUI of {self.profile} did not start within {WEBUI_TIMEOUT:g}s")
            time.sleep(1)
        return url

    def target(self, role: str) -> str:
        """The debug target of the program `role` ("viewer", "tray", "webui"), the WebUI started if it is not running."""
        if role == "webui":
            self.webui()
        return f"{role}:{self.processes(role)[0]['pid']}"
