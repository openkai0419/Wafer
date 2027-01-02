import io
import json
import shutil
from configparser import ConfigParser
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from debug import mcp_server
from debug.mcp_server import DebugError
from wafer.core.db.setting_db import SettingDB
from wafer.core.platform.window_lock import WindowLock
from wikitools import shoot
from wikitools.shoot import app as shoot_app
from wikitools.shoot import compose, kept, scenes, sources, webfilm
from wikitools.shoot.app import DATABASE, PROFILE, App

RED = (255, 0, 0)


@pytest.fixture
def calls(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(shoot_app, "TURN_LOCK", tmp_path / "turn.lock")
    monkeypatch.setattr(shoot_app.profile_setup, "stop_profile", lambda profile: seen.append(("stop", profile)))
    monkeypatch.setattr(shoot_app.DebugSession, "start", lambda self, checkout, profile: seen.append(("launch", profile)) or {"viewer": "viewer:1"})
    return seen


def test_app_stops_the_profile_when_the_body_raises(calls, tmp_path):
    with pytest.raises(RuntimeError, match="capture failed"), App.launch(tmp_path):
        raise RuntimeError("capture failed")
    assert calls == [("stop", PROFILE), ("launch", PROFILE), ("stop", PROFILE)]


def test_app_holds_the_turn_from_before_the_stop_until_after_the_last_stop(calls, monkeypatch, tmp_path):
    held = []
    monkeypatch.setattr(shoot_app.profile_setup, "stop_profile", lambda profile: held.append(WindowLock.is_held_at(str(tmp_path / "turn.lock"))))
    with App.launch(tmp_path, prepare=lambda: held.append("prepare")):
        pass
    assert held == [True, "prepare", True]
    assert not WindowLock.is_held_at(str(tmp_path / "turn.lock"))


def test_app_stops_the_profile_when_the_viewer_never_answers(calls, monkeypatch, tmp_path):
    def no_viewer(self, checkout, profile):
        raise DebugError("did not answer")

    monkeypatch.setattr(shoot_app.DebugSession, "start", no_viewer)
    with pytest.raises(DebugError), App.launch(tmp_path):
        pass
    assert calls[-1] == ("stop", PROFILE)


def test_app_stops_the_profile_when_the_session_fails_to_close(calls, monkeypatch, tmp_path):
    def broken_close(self):
        raise OSError("pipe broken")

    monkeypatch.setattr(shoot_app.DebugSession, "close", broken_close)
    with pytest.raises(OSError, match="pipe broken"), App.launch(tmp_path):
        pass
    assert calls[-1] == ("stop", PROFILE)


def test_op_calls_the_launched_viewer(calls, monkeypatch, tmp_path):
    sent = []
    monkeypatch.setattr(shoot_app.DebugSession, "call", lambda self, op, args, target, timeout: sent.append((op, args, target)) or [])
    with App.launch(tmp_path) as app:
        assert app.op("list_panels") == []
        app.op("screenshot", target="GridViewer", max_side=None)
        app.op("ping", process="viewer:1")
    assert sent == [("list_panels", {}, None), ("screenshot", {"target": "GridViewer", "max_side": None}, None), ("ping", {}, "viewer:1")]


def png_of(color: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(out, "PNG")
    return out.getvalue()


def test_settled_waits_until_the_window_stops_changing(calls, monkeypatch, tmp_path):
    """Tiles still loading change the window: the shot is the first screenshot that the next one repeats."""
    loading, loaded = png_of("gray"), png_of("white")
    screens = iter([loading, loaded, loaded])
    monkeypatch.setattr(shoot_app, "SETTLE_EVERY", 0)
    monkeypatch.setattr(shoot_app.DebugSession, "call", lambda self, op, args, target, timeout: next(screens))
    with App.launch(tmp_path) as app:
        assert app.settled("grid", "MainWindow") == loaded
    assert next(screens, None) is None


def test_idle_waits_for_the_photos_database(calls, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(shoot_app.DebugSession, "wait_idle", lambda self, timeout, target, database: seen.append(database) or {"idle": True})
    with App.launch(tmp_path) as app:
        assert app.idle() == {"idle": True}
    assert seen == [DATABASE]


def test_webui_waits_for_the_url_of_the_webui_it_started_not_the_last_one(calls, monkeypatch, tmp_path):
    """webui.json outlives the WebUI that wrote it; the URL of the last run points at a closed port."""
    monkeypatch.setattr(shoot_app, "profile_data_root", lambda profile: tmp_path / profile)
    monkeypatch.setattr(mcp_server, "profile_data_root", lambda profile: tmp_path / profile)
    monkeypatch.setattr(shoot_app.time, "sleep", lambda s: None)
    state = tmp_path / PROFILE / ".temp" / "webui.json"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"url": "http://127.0.0.1:50001/"}), encoding="utf-8")
    started, polls = [], []
    monkeypatch.setattr(shoot_app.AppProcess, "spawn", lambda args, cwd: started.append(args))

    def status(self):
        if started:
            polls.append(1)
            if len(polls) == 3:
                state.write_text(json.dumps({"url": "http://127.0.0.1:50002/"}), encoding="utf-8")
        return {"processes": [{"role": "webui"}] if started else [], "webui_url": self._webui_url(PROFILE)}

    monkeypatch.setattr(shoot_app.DebugSession, "status", status)
    with App.launch(tmp_path) as app:
        assert app.webui() == "http://127.0.0.1:50002/"


@pytest.mark.parametrize("grid", ["justified", None])
def test_layout_with_the_grid_viewer_puts_it_back_in_z_order(calls, monkeypatch, tmp_path, grid):
    """An orientation shot stopped halfway leaves its orientation in the profile."""
    orientation = ["grid.orientation_n"]

    def call(self, op, args, target, timeout):
        if op == "run_command" and args["id"].startswith("grid.orientation_"):
            orientation[0] = args["id"]

    monkeypatch.setattr(shoot_app.DebugSession, "call", call)
    monkeypatch.setattr(shoot_app.time, "sleep", lambda s: None)
    monkeypatch.setattr(App, "idle", lambda self: {"idle": True})
    monkeypatch.setattr(App, "store", lambda self: shoot_app.WorkspaceStore(str(tmp_path / "workspace.json")))
    with App.launch(tmp_path) as app:
        app.layout(scenes.STANDARD, grid, 100)
    assert orientation == ["grid.orientation_z"]


def test_app_stops_profile_when_capture_raises(calls, monkeypatch):
    def capture(app):
        raise RuntimeError("capture failed")

    page = SimpleNamespace(SHOTS=["a"], capture=capture, compose=lambda: pytest.fail("composed after a failed capture"))
    monkeypatch.setattr(shoot, "load_page", lambda name: page)
    monkeypatch.setattr(shoot, "prepare", lambda: None)
    monkeypatch.setattr(App, "idle", lambda self, timeout=0: {"idle": True})

    with pytest.raises(RuntimeError, match="capture failed"):
        shoot.run(["page"])

    launched = calls.index(("launch", PROFILE))
    assert calls[launched + 1 :] == [("stop", PROFILE)]


def test_the_shoot_starts_without_the_helper_a_killed_one_left(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "get_plugin_dir", lambda: str(tmp_path))
    monkeypatch.setattr(sources, "profile_data_root", lambda profile: tmp_path / "no profile")
    monkeypatch.setattr(kept, "KEPT", tmp_path / "nothing kept")
    monkeypatch.setattr(shoot.photos, "prepare", lambda: None)
    (tmp_path / "my_plugin").mkdir()
    left = tmp_path / sources.HELPER
    left.mkdir()
    (left / "commands.py").write_text("", "utf-8")
    shoot.prepare()
    shoot.prepare()
    assert [p.name for p in tmp_path.iterdir()] == ["my_plugin"]


@pytest.fixture
def shooting_profile(tmp_path, monkeypatch):
    """A shooting profile of plain files, and the shoot's own folders."""
    root = tmp_path / "profile"
    folders = (root / "data", root / "dirs")
    for folder in folders:
        folder.mkdir(parents=True)
        (folder / f"{DATABASE}.db").write_text("own", "utf-8")
    (root / scenes.PLUGIN_INI).write_text("own", "utf-8")
    monkeypatch.setattr(kept, "KEPT", tmp_path / "kept")
    monkeypatch.setattr(kept, "PARTIAL", tmp_path / "kept-partial")
    monkeypatch.setattr(kept, "ini", lambda: root / scenes.PLUGIN_INI)
    monkeypatch.setattr(kept, "folders", lambda: folders)
    return root


def profile_texts(root):
    return {file.relative_to(root).as_posix(): file.read_text("utf-8") for file in root.rglob("*") if file.is_file()}


def test_the_next_shoot_puts_back_the_profile_a_killed_one_kept(shooting_profile, tmp_path):
    before = profile_texts(shooting_profile)
    kept.keep()
    for name in before:
        (shooting_profile / name).write_text("for the shots", "utf-8")
    (shooting_profile / "data" / f"{DATABASE}.db-wal").write_text("for the shots", "utf-8")

    kept.put_back_leftover()

    assert profile_texts(shooting_profile) == before
    assert [p.name for p in tmp_path.iterdir()] == ["profile"]


def test_a_shoot_killed_while_it_copied_the_profile_puts_nothing_back(shooting_profile, monkeypatch):
    before = profile_texts(shooting_profile)
    copy = shutil.copy2

    def killed(source, target):
        if source.parent.name == "dirs":
            raise KeyboardInterrupt
        copy(source, target)

    monkeypatch.setattr(kept.shutil, "copy2", killed)
    with pytest.raises(KeyboardInterrupt):
        kept.keep()
    monkeypatch.setattr(kept.shutil, "copy2", copy)

    kept.put_back_leftover()
    assert profile_texts(shooting_profile) == before
    kept.keep()
    kept.put_back()
    assert profile_texts(shooting_profile) == before


PLUGINS = '[plugins]\nenabled_overrides = {"a": true}\n\n'


@pytest.fixture
def app_of_profile(shooting_profile):
    """An app that notes the profile's plugin settings each time Wafer starts."""
    (shooting_profile / scenes.PLUGIN_INI).write_text(PLUGINS, "utf-8")
    started = []
    ini = shooting_profile / scenes.PLUGIN_INI
    return SimpleNamespace(
        scale=2,
        started=started,
        titled=lambda title: False,
        idle=lambda: None,
        stop=lambda: started.append(None),
        start=lambda scale: started.append(ini.read_text("utf-8") if ini.is_file() else ""),
    )


def for_the_shots(root):
    for name in profile_texts(root):
        (root / name).write_text("for the shots", "utf-8")


@pytest.mark.parametrize("context", [kept.plugins_restored_on_failure, lambda app: kept.plugins_switched(app, {"b": False})], ids=["kept", "switched"])
def test_the_next_shoot_puts_back_the_plugins_a_killed_one_changed(shooting_profile, app_of_profile, tmp_path, context):
    before = profile_texts(shooting_profile)

    def killed():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt), context(app_of_profile):
        for_the_shots(shooting_profile)
        app_of_profile.stop = killed
        killed()
    assert profile_texts(shooting_profile) != before

    kept.put_back_leftover()

    assert profile_texts(shooting_profile) == before
    assert [p.name for p in tmp_path.iterdir()] == ["profile"]


def test_plugins_are_switched_for_the_shots_alone(shooting_profile, app_of_profile, tmp_path):
    before = profile_texts(shooting_profile)
    with kept.plugins_switched(app_of_profile, {"b": False}):
        config = ConfigParser(interpolation=None)
        config.read_string(app_of_profile.started[-1])
        assert json.loads(config.get("plugins", "enabled_overrides")) == {"a": True, "b": False}
    assert app_of_profile.started[-1] == PLUGINS
    assert profile_texts(shooting_profile) == before
    assert [p.name for p in tmp_path.iterdir()] == ["profile"]


@pytest.mark.parametrize("has_settings", [True, False])
def test_the_plugin_settings_are_written_back_when_the_shots_stop(shooting_profile, app_of_profile, has_settings):
    if not has_settings:
        (shooting_profile / scenes.PLUGIN_INI).unlink()
    before = profile_texts(shooting_profile)
    with pytest.raises(RuntimeError), kept.plugins_restored_on_failure(app_of_profile):
        (shooting_profile / scenes.PLUGIN_INI).write_text("for the shots", "utf-8")
        for_the_shots(shooting_profile)
        raise RuntimeError("stopped")
    assert profile_texts(shooting_profile) == before
    assert app_of_profile.started[-2:] == [None, PLUGINS if has_settings else ""]


def test_the_plugin_settings_stay_as_the_shots_left_them_when_they_end(shooting_profile, app_of_profile, tmp_path):
    with kept.plugins_restored_on_failure(app_of_profile):
        for_the_shots(shooting_profile)
    kept.put_back_leftover()
    assert set(profile_texts(shooting_profile).values()) == {"for the shots"}
    assert [p.name for p in tmp_path.iterdir()] == ["profile"]


def test_the_shoot_starts_with_every_exiftool_item_whatever_a_stopped_one_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "profile_data_root", lambda profile: tmp_path)
    ini = tmp_path / scenes.PLUGIN_INI
    other = {"mode": "blacklist", "keys": ["a"]}
    filters = {"exiftool": {"mode": "blacklist", "keys": ["File:Size"]}, "other": other}
    ini.write_text(f"[plugins]\nkept = 1\n\n[key_filter]\nfilters = {json.dumps(filters)}\n", "utf-8")

    sources.use_every_exiftool_item()

    parser = ConfigParser(interpolation=None)
    parser.read(ini, encoding="utf-8")
    assert json.loads(parser["key_filter"]["filters"]) == {"other": other}
    assert parser["plugins"]["kept"] == "1"


@pytest.mark.parametrize("rows", [{}, {"QListWidgetItem": [[0, 0, 90, 20, "this PC: another"]]}])
def test_a_shot_with_no_row_to_hide_this_machine_in_stops_the_shoot(monkeypatch, rows):
    monkeypatch.setattr(webfilm.socket, "gethostname", lambda: "REAL-PC")
    monkeypatch.setattr(webfilm, "record", lambda name: rows)
    with pytest.raises(RuntimeError, match="no row names this machine"):
        webfilm.rename_host("shot")


def test_a_notice_is_waited_for_and_its_absence_stops_the_shoot(monkeypatch):
    monkeypatch.setattr(scenes, "NOTICE_TIMEOUT", 0.3)
    shows = iter([[], ["toast"]])
    monkeypatch.setattr(scenes, "popups", lambda *args: next(shows))
    assert scenes.notice(None, "run", set()) == ["toast"]
    monkeypatch.setattr(scenes, "popups", lambda *args: [])
    with pytest.raises(RuntimeError, match="no notice"):
        scenes.notice(None, "run", set())


def test_load_rewrites_user_path(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path)
    image = Image.new("RGB", (400, 60), (30, 30, 30))
    ImageDraw.Draw(image).text((10, 10), "C:/Users/x/Pictures/a.jpg", font=ImageFont.truetype("segoeui.ttf", 12), fill=RED)
    image.save(tmp_path / "window.png")
    (tmp_path / "window.json").write_text(json.dumps({"scale": 1, "paths": [[8, 8, 300, 20, "D:/Photos/Pictures/a.jpg"]]}), "utf-8")

    loaded = compose.load("window")

    pixels = np.asarray(loaded, dtype=int)
    assert not ((pixels[..., 0] > 100) & (pixels[..., 0] > pixels[..., 1] + 40)).any()
    assert compose.neutral("C:/Users/x/Pictures/a.jpg") == "D:/Photos/Pictures/a.jpg"
    assert (pixels[8:28, 8:308].min(axis=2) > 200).any()


def test_run_reports_only_changed_media(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    for name, color in (("same", "gray"), ("changed", "gray")):
        Image.new("RGB", (64, 64), color).save(tmp_path / f"{name}.webp", lossless=True)

    def recompose():
        Image.new("RGB", (64, 64), "gray").save(tmp_path / "same.webp", lossless=True)
        Image.new("RGB", (64, 64), "white").save(tmp_path / "changed.webp", lossless=True)

    page = SimpleNamespace(SHOTS=["same", "changed"], capture=lambda app: pytest.fail("captured without capture"), compose=recompose)
    monkeypatch.setattr(shoot, "load_page", lambda name: page)

    assert shoot.run(["page"], capture=False) == ["changed"]


def test_pages_that_name_their_shots_alike_do_not_see_each_others(calls, tmp_path, monkeypatch):
    """Every page is shot before any is composed again alone: its shots are still its own."""
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path / "shots")
    monkeypatch.setattr(compose, "MEDIA", tmp_path / "media")
    monkeypatch.setattr(shoot, "prepare", lambda: None)
    monkeypatch.setattr(App, "idle", lambda self, timeout=0: {"idle": True})
    composed = []

    def page(text: str) -> SimpleNamespace:
        def capture(app: App) -> None:
            if "step" in app.taken:
                return
            app.record("step", {"text": text})
            app.taken.add("step")

        return SimpleNamespace(SHOTS=[], capture=capture, compose=lambda: composed.append(compose.record("step")["text"]))

    pages = {"search": page("search"), "metadata": page("metadata")}
    monkeypatch.setattr(shoot, "load_page", pages.__getitem__)
    shoot.run(["search", "metadata"])
    shoot.run(["search"], capture=False)
    assert composed == ["search", "metadata", "search"]


def test_run_reports_a_small_change_in_a_large_picture(tmp_path, monkeypatch):
    """A button label changing in a full window is a few hundred pixels of 2 million: it still counts as a change."""
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    Image.new("RGB", (1760, 1156), "gray").save(tmp_path / "window.webp", lossless=True)

    def recompose():
        picture = Image.new("RGB", (1760, 1156), "gray")
        picture.paste("white", (100, 100, 160, 112))
        picture.save(tmp_path / "window.webp", lossless=True)

    page = SimpleNamespace(SHOTS=["window"], capture=lambda app: pytest.fail("captured without capture"), compose=recompose)
    monkeypatch.setattr(shoot, "load_page", lambda name: page)

    assert shoot.run(["page"], capture=False) == ["window"]


def test_around_cuts_the_part_alone():
    window = Image.new("RGB", (60, 40), RED)
    window.paste((0, 0, 255), (6, 4, 18, 16))  # the part, 2x px
    cut, origin = compose.around(window, (3, 2, 6, 6))
    assert origin == (3, 2)
    assert cut.size == (12, 12)
    assert {cut.getpixel((0, 0)), cut.getpixel((11, 11))} == {(0, 0, 255)}


def test_around_stops_at_the_window_edge():
    cut, origin = compose.around(Image.new("RGB", (40, 20), RED), (-1, 4, 6, 10))
    assert origin == (0, 4)
    assert cut.size == (10, 12)


def test_around_of_a_set_size_shows_more_of_the_window_where_the_part_meets_its_edge():
    """A part at the window's right edge, cut to a set size: the picture ends at the edge and reaches further left."""
    cut, origin = compose.around(Image.new("RGB", (40, 20), RED), (10, 2, 10, 5), (12, 8))
    assert origin == (8, 2)
    assert cut.size == (24, 16)


def test_around_refuses_a_set_size_the_window_cannot_hold():
    with pytest.raises(ValueError, match="cannot hold"):
        compose.around(Image.new("RGB", (40, 20), RED), (1, 2, 6, 6), (30, 10))


def test_ink_is_white_over_a_picture_and_the_page_color_off_it():
    picture = Image.new("RGB", (20, 20), RED)
    page = Image.new("RGB", (30, 24), (0, 0, 0))
    ink = Image.new("L", page.size, 0)
    ImageDraw.Draw(ink).line((0, 12, page.width, 12), fill=255, width=3)
    compose.ink_over(page, ink, (28, 29, 32), (picture, 0, 0))
    assert page.getpixel((10, 12)) == compose.PAPER
    assert page.getpixel((26, 12)) == (28, 29, 32)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not on PATH")
def test_video_that_fails_halfway_keeps_the_last_film(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    (tmp_path / "film.mp4").write_bytes(b"the last film")
    with pytest.raises(RuntimeError, match="frame 3"), compose.video("film", (16, 16)) as write:
        for k in range(3):
            write(Image.new("RGB", (16, 16), (k * 80, 0, 0)))
        raise RuntimeError("frame 3 could not be drawn")
    assert [p.name for p in tmp_path.iterdir()] == ["film.mp4"]
    assert (tmp_path / "film.mp4").read_bytes() == b"the last film"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not on PATH")
def test_video_whose_ffmpeg_stops_names_the_film_and_keeps_the_last_one(tmp_path, monkeypatch):
    """libx264 refuses an odd size, so ffmpeg ends before the frames are written."""
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    (tmp_path / "film.mp4").write_bytes(b"the last film")
    with pytest.raises(RuntimeError, match=r"film\.mp4"), compose.video("film", (17, 15)) as write:
        for _ in range(200):
            write(Image.new("RGB", (17, 15)))
    assert [p.name for p in tmp_path.iterdir()] == ["film.mp4"]
    assert (tmp_path / "film.mp4").read_bytes() == b"the last film"


def test_mouse_film_that_fails_keeps_the_last_poster(tmp_path, monkeypatch):
    from contextlib import contextmanager

    @contextmanager
    def failing_video(name, size, fps=30):
        yield lambda frame: None
        raise RuntimeError(f"ffmpeg could not write {name}.mp4")

    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    monkeypatch.setattr(compose, "video", failing_video)
    pictures = [Image.new("RGB", (400, 400))]
    with pytest.raises(RuntimeError, match="ffmpeg"):
        compose.mouse_film("film", lambda theme: pictures, [compose.Move(0, (10, 10), (20, 20), 0.1)])
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not on PATH")
def test_video_that_ends_replaces_the_last_film(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    (tmp_path / "film.mp4").write_bytes(b"the last film")
    with compose.video("film", (16, 16)) as write:
        for k in range(3):
            write(Image.new("RGB", (16, 16), (k * 80, 0, 0)))
    assert [p.name for p in tmp_path.iterdir()] == ["film.mp4"]
    assert (tmp_path / "film.mp4").read_bytes()[4:8] == b"ftyp"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not on PATH")
@pytest.mark.parametrize("cover", [False, True])
def test_clip_frames_fit_the_player_and_start_again_after_the_last(tmp_path, monkeypatch, cover):
    """A wide clip of 3 frames (red, green, blue) in a square player: contain leaves black above it, cover fills the player;
    after the third frame the first comes again, as a looping player shows it."""
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    colors = [(250, 0, 0), (0, 250, 0), (0, 0, 250)]
    with compose.video("clip", (64, 16), fps=3) as write:
        for color in colors:
            write(Image.new("RGB", (64, 16), color))
    frames = compose.clip_frames(tmp_path / "clip.mp4", (32, 32), fps=3, cover=cover)
    shown = [next(frames) for _ in range(7)]
    frames.close()

    def near(pixel, color):
        return all(abs(a - b) < 70 for a, b in zip(pixel, color, strict=True))

    assert {f.size for f in shown} == {(32, 32)}
    assert [near(f.getpixel((16, 16)), colors[k % 3]) for k, f in enumerate(shown)] == [True] * 7
    assert near(shown[0].getpixel((16, 1)), colors[0] if cover else (0, 0, 0))


def test_print_popups_names_the_submenu_first_whatever_the_z_order(calls, monkeypatch, tmp_path):
    """A submenu opens right of its menu; the Z order of the two windows changes from run to run."""
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path)
    rects = {1: (10, 10, 200, 400), 2: (210, 40, 500, 900), 3: (0, 0, 2000, 1300)}
    monkeypatch.setattr(shoot_app, "window_rect", rects.__getitem__)
    monkeypatch.setattr(shoot_app, "print_window", lambda hwnd: Image.new("RGB", (rects[hwnd][2] - rects[hwnd][0], 4)))
    menus = [node("QMenu", (r[0] // 2, 0, (r[2] - r[0]) // 2, 2)) for r in (rects[1], rects[2])]
    monkeypatch.setattr(shoot_app.DebugSession, "call", lambda self, op, args, target, timeout: menus)
    with App.launch(tmp_path) as app:
        for order in ([(1, "menu"), (2, "submenu"), (3, "window")], [(2, "submenu"), (1, "menu"), (3, "window")]):
            monkeypatch.setattr(shoot_app, "top_windows", lambda pid, order=order: order)
            assert app.print_popups("m", "QMenu", before={3}, pid=7) == [rects[2], rects[1]]
            assert [Image.open(tmp_path / f"m_{k}.png").width for k in (0, 1)] == [290, 190]


ROOT = (0, 0, 10, 10)
POPUPS = {"": [ROOT], "File": [(-10, 0, 0, 10), ROOT], "Process": [(20, 0, 30, 10), ROOT], "Widgets": [(20, 5, 30, 15), ROOT]}


def menu_app(monkeypatch, shown, popups=POPUPS, origin=(-scenes.MENU_BUTTON[0], -scenes.MENU_BUTTON[1]), scale=1, window=(-20, -20, 100, 100)):
    """An app whose menu button opens, try by try, the root menu and the submenu titled shown[try] ("": none) on top of it.
    By default the button is clicked at (0, 0) of the screen, where ROOT stands, inside the window."""
    monkeypatch.setattr(scenes.time, "sleep", lambda s: None)
    tries = iter(shown)
    app = SimpleNamespace(taken=set(), recorded={}, at_scale=lambda scale: None, size=lambda w, h: None, open_windows=lambda: set(), key=lambda key: None, close_menus=lambda: None)
    app.scale, app.client_origin, app.window_bounds = scale, lambda: origin, lambda: window
    app.mouse = lambda *a: setattr(app, "top", next(tries)) or {"window_position": list(scenes.MENU_BUTTON)}
    app.op = lambda op, **k: {"title": app.top} if op == "modal_state" else None
    app.print_popups = lambda name, window, before: popups[app.top]
    app.record = app.recorded.__setitem__
    return app


def test_main_menu_opens_the_menus_again_when_a_submenu_did_not_open(monkeypatch):
    """The submenu sometimes stays shut: the shot is taken again instead of composing a picture without it."""
    app = menu_app(monkeypatch, ["", "Widgets"])
    scenes.main_menu(app, "m", "Widgets")
    assert app.recorded == {"m": {"popups": POPUPS["Widgets"]}}


def test_main_menu_opens_the_menus_again_when_another_submenu_opened(monkeypatch):
    """File's submenu has opened for Process: as many menus as asked, yet the picture would show the wrong one."""
    app = menu_app(monkeypatch, ["File", "Process"])
    scenes.main_menu(app, "m", "Process")
    assert app.recorded == {"m": {"popups": POPUPS["Process"]}}


def test_main_menu_stops_when_the_submenu_never_opens_right(monkeypatch):
    app = menu_app(monkeypatch, ["File"] * scenes.MENU_TRIES)
    with pytest.raises(RuntimeError, match="Process"):
        scenes.main_menu(app, "m", "Process")
    assert app.recorded == {}


def test_main_menu_stops_when_the_menu_opens_away_from_its_button(monkeypatch):
    """The menu opened at the real cursor, low right on the screen: pushed up by the screen's edge, its submenu opened left."""
    menu, submenu = (2144, 864, 2406, 1260), (1836, 628, 2150, 1440)
    app = menu_app(monkeypatch, ["Widgets"] * scenes.MENU_TRIES, {"Widgets": [menu, submenu]}, origin=(28, 51), scale=2, window=(20, 20, 1996, 1298))
    with pytest.raises(RuntimeError, match="Widgets"):
        scenes.main_menu(app, "m", "Widgets")
    assert app.recorded == {}


@pytest.mark.parametrize(
    "popups, why",
    [
        ([ROOT], ""),
        ([(20, 0, 30, 10), ROOT], ""),
        ([ROOT, (-90, 0, -30, 10)], "not at the click"),
        ([(20, 0, 30, 10), (40, 0, 50, 10)], "not at the click"),
        ([(60, 0, 70, 10), ROOT], "next to its menu"),
        ([(10, -15, 20, -5), ROOT], "next to its menu"),
        ([(20, 5, 30, 150), ROOT], "runs out of the window"),
    ],
    ids=["one menu", "right of the menu", "submenu on the left", "away from the click", "submenu away from its menu", "submenu above its menu", "out of the window"],
)
def test_misplaced_says_why_the_menus_do_not_stand_as_the_pictures_take_them(popups, why):
    reason = scenes.misplaced(popups, (0, 0), (-20, -20, 100, 100))
    assert (why in reason) if why else reason == ""


def test_misplaced_without_a_window_takes_menus_anywhere():
    assert scenes.misplaced([(20, 0, 30, 900), ROOT], (0, 0), None) == ""


def tray_app(monkeypatch, popup):
    """A Tray whose icon's menu, asked for at TRAY_MENU_AT, opens `popup`."""
    monkeypatch.setattr(scenes.time, "sleep", lambda s: None)
    app = SimpleNamespace(taken=set(), scale=2, processes=lambda role: [{"pid": 7, "target": "tray:7"}], open_windows=lambda pid: set(), close_menus=lambda target: None)
    app.op = lambda op, **k: {"title": ""} if op == "modal_state" else None
    app.print_popups = lambda name, window, before, pid, target: [popup]
    return app


def test_tray_menu_takes_the_menu_opened_where_it_was_asked_for(monkeypatch):
    x, y = (v * 2 for v in scenes.TRAY_MENU_AT)
    scenes.tray_menu(tray_app(monkeypatch, (x, y, x + 262, y + 204)))


def test_tray_menu_stops_when_the_screens_edge_pushed_the_menu_up(monkeypatch):
    """Asked for 40 px above the screen's bottom, the menu of 204 px stood 164 px higher than asked."""
    x, y = (v * 2 for v in scenes.TRAY_MENU_AT)
    with pytest.raises(RuntimeError, match="tray: .*not at the click"):
        scenes.tray_menu(tray_app(monkeypatch, (x, y - 164, x + 262, y + 40)))


USER_PATH = "C:/Users/x/Pictures/2025 City/a.jpg"


def node(cls, geometry, text="", children=(), visible=True):
    return {"class": cls, "object_name": "", "text": text, "visible": visible, "geometry": list(geometry), "children": list(children)}


def floating_tree():
    label = node("QLabel", (10, 20, 80, 10), USER_PATH)
    return [node("MainWindow", (14, 26, 980, 620), children=[node("QLabel", (0, 0, 50, 10), "C:/Users/x/b/c.jpg")]), node("FloatingWindow", (300, 300, 100, 50), "Plugin Manager", [label])]


def test_widgets_records_the_paths_of_a_window_in_their_neutral_form():
    geo = shoot_app.widgets(floating_tree()[1])
    assert geo["paths"] == [[10, 20, 80, 10, "D:/Photos/2025 City/a.jpg"]]
    assert geo["QLabel"] == [[10, 20, 80, 10, "D:/Photos/2025 City/a.jpg"]]
    assert "Users" not in json.dumps(geo)


def fake_app(monkeypatch, tmp_path, tree, picture_size):
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path)
    monkeypatch.setattr(shoot_app, "SETTLE_EVERY", 0)
    out = io.BytesIO()
    Image.new("RGB", picture_size, "gray").save(out, "PNG")
    answers = {"screenshot": out.getvalue(), "widget_tree": tree}
    monkeypatch.setattr(shoot_app.DebugSession, "call", lambda self, op, args, target, timeout: answers[op])
    monkeypatch.setattr(App, "title", lambda self: "Wafer")


def test_shot_of_another_window_records_the_paths_of_that_window(calls, monkeypatch, tmp_path):
    fake_app(monkeypatch, tmp_path, floating_tree(), (200, 100))
    with App.launch(tmp_path) as app:
        app.shot("pm", "FloatingWindow")
    data = json.loads((tmp_path / "pm.json").read_text("utf-8"))
    assert data["paths"] == [[10, 20, 80, 10, "D:/Photos/2025 City/a.jpg"]]
    assert data["scale"] == 2


def test_shot_of_the_main_window_records_its_own_paths(calls, monkeypatch, tmp_path):
    fake_app(monkeypatch, tmp_path, floating_tree(), (1960, 1240))
    with App.launch(tmp_path) as app:
        app.shot("main")
    data = json.loads((tmp_path / "main.json").read_text("utf-8"))
    assert data["paths"] == [[0, 0, 50, 10, "D:/Photos/b/c.jpg"]]
    assert data["MainWindow"][0][2:4] == [980, 620] and data["scale"] == 2


def test_shot_without_a_window_of_its_size_stops(calls, monkeypatch, tmp_path):
    fake_app(monkeypatch, tmp_path, floating_tree(), (500, 100))
    with pytest.raises(RuntimeError, match="FloatingWindow"), App.launch(tmp_path) as app:
        app.shot("pm", "FloatingWindow")


def test_shot_without_the_name_of_its_window_stops(calls, monkeypatch, tmp_path):
    fake_app(monkeypatch, tmp_path, floating_tree(), (200, 100))
    with pytest.raises(ValueError, match="name its window"), App.launch(tmp_path) as app:
        app.shot("pm", None)


def test_shot_picks_its_window_by_name_among_windows_of_the_same_shape(calls, monkeypatch, tmp_path):
    """A picture of 1960x1240 px fits the 980x620 MainWindow and the 490x310 Plugin Manager alike."""
    plugin_manager = node("FloatingWindow", (300, 300, 490, 310), "Plugin Manager", [node("QLabel", (10, 20, 80, 10), USER_PATH)])
    fake_app(monkeypatch, tmp_path, [floating_tree()[0], plugin_manager], (1960, 1240))
    with App.launch(tmp_path) as app:
        app.shot("pm", "FloatingWindow")
    data = json.loads((tmp_path / "pm.json").read_text("utf-8"))
    assert data["paths"] == [[10, 20, 80, 10, "D:/Photos/2025 City/a.jpg"]] and data["scale"] == 4


def test_shot_stops_when_two_windows_bear_its_name(calls, monkeypatch, tmp_path):
    fake_app(monkeypatch, tmp_path, [*floating_tree(), node("FloatingWindow", (600, 300, 100, 50))], (200, 100))
    with pytest.raises(RuntimeError, match="2 windows FloatingWindow"), App.launch(tmp_path) as app:
        app.shot("pm", "FloatingWindow")


def popups(monkeypatch, tmp_path, rects, tree):
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path)
    monkeypatch.setattr(shoot_app, "window_rect", rects.__getitem__)
    monkeypatch.setattr(shoot_app, "print_window", lambda hwnd: Image.new("RGB", (rects[hwnd][2] - rects[hwnd][0], rects[hwnd][3] - rects[hwnd][1])))
    monkeypatch.setattr(shoot_app, "top_windows", lambda pid: [(h, "") for h in rects])
    monkeypatch.setattr(shoot_app.DebugSession, "call", lambda self, op, args, target, timeout: tree)


def test_print_popups_takes_the_menu_not_another_window_of_its_shape(calls, monkeypatch, tmp_path):
    """A tooltip of the menu's shape, listed first, must not take the menu's paths."""
    tip = node("QTipLabel", (5, 5, 100, 200))
    menu = node("StickyMenu", (5, 5, 100, 200), children=[node("QAction", (3, 3, 90, 20), USER_PATH)])
    popups(monkeypatch, tmp_path, {1: (10, 10, 210, 410)}, [tip, menu])
    with App.launch(tmp_path) as app:
        app.print_popups("m", "StickyMenu", before=set(), pid=7)
    assert json.loads((tmp_path / "m_0.json").read_text("utf-8"))["paths"] == [[3, 3, 90, 20, "D:/Photos/2025 City/a.jpg"]]


def test_print_popups_stops_when_a_new_window_is_not_a_menu(calls, monkeypatch, tmp_path):
    menu = node("StickyMenu", (5, 5, 100, 200))
    popups(monkeypatch, tmp_path, {1: (10, 10, 210, 410), 2: (300, 10, 500, 410)}, [menu, node("QTipLabel", (150, 5, 100, 200))])
    with pytest.raises(RuntimeError, match="2 windows opened but 1 StickyMenu"), App.launch(tmp_path) as app:
        app.print_popups("m", "StickyMenu", before=set(), pid=7)


def test_print_popups_takes_for_each_new_window_the_menu_standing_where_it_does(calls, monkeypatch, tmp_path):
    """A menu open before keeps its window; the submenu that opens beside it is the menu standing where the new window does."""
    menu = node("StickyMenu", (5, 5, 100, 200), children=[node("QAction", (3, 3, 90, 20), "File")])
    submenu = node("StickyMenu", (105, 20, 150, 430), children=[node("QAction", (3, 3, 140, 20), "Plugin Manager")])
    popups(monkeypatch, tmp_path, {1: (10, 10, 210, 410), 2: (210, 40, 510, 900)}, [menu, submenu])
    with App.launch(tmp_path) as app:
        assert app.print_popups("m", "StickyMenu", before={1}, pid=7) == [(210, 40, 510, 900)]
    assert json.loads((tmp_path / "m_0.json").read_text("utf-8"))["QAction"][0][4] == "Plugin Manager"


def test_print_popups_records_the_paths_of_each_menu(calls, monkeypatch, tmp_path):
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path)
    rects = {1: (10, 10, 210, 410), 2: (210, 40, 510, 900)}
    monkeypatch.setattr(shoot_app, "window_rect", rects.__getitem__)
    monkeypatch.setattr(shoot_app, "print_window", lambda hwnd: Image.new("RGB", (rects[hwnd][2] - rects[hwnd][0], rects[hwnd][3] - rects[hwnd][1])))
    monkeypatch.setattr(shoot_app, "top_windows", lambda pid: [(1, "menu"), (2, "submenu")])
    menu = node("StickyMenu", (5, 5, 100, 200), children=[node("QAction", (3, 3, 90, 20), USER_PATH)])
    submenu = node("StickyMenu", (105, 20, 150, 430), children=[node("QAction", (3, 3, 140, 20), "Plugin Manager")])
    asked = []
    monkeypatch.setattr(shoot_app.DebugSession, "call", lambda self, op, args, target, timeout: asked.append(target) or [menu, submenu])
    with App.launch(tmp_path) as app:
        app.print_popups("m", "StickyMenu", before=set(), pid=7, process="tray:7")
    first, second = (json.loads((tmp_path / f"m_{k}.json").read_text("utf-8")) for k in (0, 1))
    assert second["paths"] == [[3, 3, 90, 20, "D:/Photos/2025 City/a.jpg"]] and second["scale"] == 2
    assert first["paths"] == [] and first["QAction"][0][4] == "Plugin Manager"
    assert asked == ["tray:7"]


def test_web_record_keeps_the_visible_text_and_where_paths_stand():
    rows = [[10, 20, 300, 16, USER_PATH], [10, 40, 80, 16, "Photos"], [10, 60, 200, 16, "saved in C:/Users/x"]]
    page = SimpleNamespace(evaluate=lambda script: rows)
    data = scenes.web_record(page, 900)
    assert data["viewport"] == 900 and data["scale"] == 2
    assert data["paths"] == [[10, 20, 300, 16, "D:/Photos/2025 City/a.jpg"]]
    assert data["texts"] == ["D:/Photos/2025 City/a.jpg", "Photos", "saved in C:/Users/x"]


def test_check_private_sees_a_user_path_the_web_record_kept(tmp_path):
    from wikitools.check import check_private

    (tmp_path / "shots").mkdir()
    page = SimpleNamespace(evaluate=lambda script: [[0, 0, 10, 10, "saved in C:/Users/x"]])
    (tmp_path / "shots" / "web.json").write_text(json.dumps(scenes.web_record(page, 300)), "utf-8")
    assert [f.page for f in check_private(tmp_path)] == ["web"]


def test_moved_finds_how_far_the_grid_scrolled_between_two_shots():
    grid = shoot.load_page("panel-grid")
    rows = np.random.default_rng(3).random((900, 60)).astype(np.float32) * 255
    for shift in (grid.MATCH_STEP * 7, grid.MATCH_STEP * 61):
        a, b = rows[:600], rows[shift // grid.MATCH_STEP : shift // grid.MATCH_STEP + 600]
        assert grid.moved(a, b) == shift


PUSHED_UP = (30, -100, 40, 200)  # a submenu of Widgets too high for the screen: pushed up, out of the window


def clicking_app(monkeypatch, shown, popups):
    app = menu_app(monkeypatch, shown, popups)
    app.clicked = []
    answer = app.op
    app.op = lambda op, **k: app.clicked.append(k["text"]) if op == "modal_click" else answer(op, **k)
    return app


def test_main_menu_opens_items_one_in_the_other_and_takes_a_tall_menu(monkeypatch):
    """Widgets > GridViewer is higher than the screen at 2x: Qt pushes it up, out of the window, and that is how it stands."""
    popups = {"GridViewer": [PUSHED_UP, (20, 5, 30, 15), ROOT]}
    app = clicking_app(monkeypatch, ["GridViewer"], popups)
    scenes.main_menu(app, "m", "Widgets", "GridViewer", tall=True)
    assert app.clicked == ["Widgets", "GridViewer"]
    assert app.recorded == {"m": {"popups": popups["GridViewer"]}}


def test_main_menu_stops_when_a_menu_that_is_not_tall_runs_out_of_the_window(monkeypatch):
    app = clicking_app(monkeypatch, ["GridViewer"] * scenes.MENU_TRIES, {"GridViewer": [PUSHED_UP, (20, 5, 30, 15), ROOT]})
    with pytest.raises(RuntimeError, match="GridViewer"):
        scenes.main_menu(app, "m", "Widgets", "GridViewer")
    assert app.recorded == {}


def test_misplaced_takes_a_submenu_pushed_up_by_the_screens_edge_beside_its_menu():
    assert scenes.misplaced([(10, -15, 20, 5), ROOT], (0, 0), None) == ""


def collecting_app(monkeypatch, bars):
    """An app whose collection, once confirmed, shows the (value, maximum) of `bars` look by look."""
    folders = shoot.load_page("folders")
    monkeypatch.setattr(folders.time, "sleep", lambda s: None)
    monkeypatch.setattr(scenes.time, "sleep", lambda s: None)
    looks = iter(bars)
    app = SimpleNamespace(taken=set(), done=[], at_scale=lambda scale: None, size=lambda w, h: None, layout=lambda tree, grid, height, dormant: None)
    app.go = lambda command: app.done.append(command)
    app.op = lambda op, **k: {"title": "Recollect All"} if op == "modal_state" else app.done.append(k["text"])
    app.shot = lambda name, settle: app.done.append((name, app.bar))
    app.idle = lambda: app.done.append("idle")
    state = {}

    def call(op, args, target, timeout):
        if args["prop"] == "value":
            state["bar"] = next(looks)
        app.bar = state["bar"]
        return state["bar"][0 if args["prop"] == "value" else 1]

    app.session = SimpleNamespace(call=call)
    return folders, app


def test_collecting_takes_the_window_once_the_bar_shows_enough(monkeypatch):
    folders, app = collecting_app(monkeypatch, [(0, 0), (1, 2008), (1004, 2008), (1604, 2008)])
    folders.collecting(app)
    assert app.done == ["file.recollect.db.reset_all", "Recollect", ("collecting", (1004, 2008)), "idle"]


def test_collecting_stops_when_the_bar_never_shows_enough(monkeypatch):
    """The collection ended between two looks (the bar shows 0 of its maximum again), or never started."""
    folders, app = collecting_app(monkeypatch, [(1, 2008), (0, 2008), (0, 2008)])
    clock = iter([0, 0, folders.COLLECT_TIMEOUT / 2, folders.COLLECT_TIMEOUT + 1])
    monkeypatch.setattr(folders, "time", SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda s: None))
    with pytest.raises(RuntimeError, match=r"did not reach 30% .*\(last 0 / 2008\)"):
        folders.collecting(app)
    assert ("collecting", (0, 2008)) not in app.done


@pytest.mark.parametrize(
    ("path", "shown"),
    [
        ("C:/Users/x/AppData/Local/Wafer-debug/debug-wiki/scratch/Photos", "D:/Photos"),
        ("C:\\Users\\x\\scratch\\Photos\\2025 Mountains", "D:/Photos/2025 Mountains"),
        ("C:/Users/x/scratch/Photos/2025 Mountains/photo_1.jpg", "D:/Photos/2025 Mountains/photo_1.jpg"),
    ],
)
def test_the_photo_folder_and_the_folders_in_it_are_shown_under_the_neutral_root(path, shown):
    assert compose.neutral(path) == shown


@pytest.mark.parametrize(
    ("path", "shown"),
    [
        ("C:\\Users\\x\\AppData\\Local\\Wafer-debug\\debug-wiki\\scratch\\Camera", "D:/Camera"),
        ("C:/Users/x/scratch/Camera/2026 Summer", "D:/Camera/2026 Summer"),
    ],
)
def test_another_folder_of_the_scratch_is_shown_on_the_neutral_drive(path, shown):
    assert compose.neutral(path) == shown


def test_widgets_paints_over_only_the_line_of_a_message_that_is_a_path():
    message = node("QLabel", (40, 10, 300, 40), "Are you sure to Ignore this folder?\n  C:/Users/x/scratch/Camera/2026 Summer")
    geo = shoot_app.widgets(node("ConfirmDialog", (300, 300, 400, 100), "Confirm", [message]))
    assert geo["paths"] == [[40, 30, 300, 20, "D:/Camera/2026 Summer"]]
    assert geo["QLabel"] == [[40, 10, 300, 40, "Are you sure to Ignore this folder?\nD:/Camera/2026 Summer"]]


def test_widgets_records_the_rows_of_a_list_that_show_the_photo_folder():
    rows = node("QListWidget", (0, 40, 300, 80), children=[node("QListWidgetItem", (2, 2, 290, 17), "C:/Users/x/scratch/Photos")])
    geo = shoot_app.widgets(node("FloatingWindow", (300, 300, 320, 200), "Database Manager", [rows]))
    assert geo["paths"] == [[2, 42, 290, 17, "D:/Photos"]]


def shots(tmp_path, monkeypatch, **sizes):
    """Plain shots (2x) of these CSS sizes, recorded with no paths."""
    monkeypatch.setattr(compose, "SHOTS_ROOT", tmp_path)
    for name, (w, h) in sizes.items():
        Image.new("RGB", (w * 2, h * 2), (90, 90, 90)).save(tmp_path / f"{name}.png")
        (tmp_path / f"{name}.json").write_text(json.dumps({"scale": 2, "paths": [], "layers": []}), "utf-8")


def test_a_dialog_stands_in_the_middle_of_the_window_and_its_question_in_the_middle_of_it(tmp_path, monkeypatch):
    shots(tmp_path, monkeypatch, window=(400, 300), dialog=(100, 50), question=(60, 20))
    film = compose.Dialogs("window", (0, 0, 400, 300), top=40)
    G = compose.G
    assert film.dialog_at("dialog") == ((G + 150) * 2, (G + 40) * 2)
    assert film.dialog_at("question", "dialog") == ((G + 150 + 20) * 2, (G + 40 + 15) * 2)


def test_a_window_fades_to_the_bare_mat(tmp_path, monkeypatch):
    shots(tmp_path, monkeypatch, window=(40, 30))
    film = compose.Dialogs("window", (0, 0, 40, 30))
    film.add("window")
    film.fade("window", 3)
    frames = film.frames("")
    assert len(frames) == 4
    assert {frames[-1].getpixel((x, y)) for x in range(frames[-1].width) for y in range(frames[-1].height)} == {(0x1B, 0x1C, 0x1F)}


@pytest.mark.parametrize(("width", "left"), [(100, "middle"), (500, "edge")])
def test_a_window_laid_over_a_cut_stands_in_its_middle_or_from_its_left_when_wider(tmp_path, monkeypatch, width, left):
    shots(tmp_path, monkeypatch, main=(300, 200), opened=(width, 80))
    film = compose.Layers("main", (0, 0, 300, 200), (300, 200))
    G, top = compose.G, compose.WINDOW_TOP
    x = (film.width_2x - width * 2) // 2 if left == "middle" else (G + top) * 2
    assert film.window_at("opened") == (x, (G + top) * 2)


def test_a_popup_stands_where_it_opened_from_its_window(tmp_path, monkeypatch):
    shots(tmp_path, monkeypatch, window=(400, 300), dialog=(200, 100), listing=(80, 40))
    film = compose.Dialogs("window", (0, 0, 400, 300), top=40)
    film.offsets["listing"] = (30, 50)
    x, y = film.dialog_at("dialog")
    assert film.dialog_at("listing", "dialog") == (x + 30, y + 50)


class Panels:
    """A window whose part takes `share` of each CSS px the window gains, as panels beside it share the rest; `limit` is the
    largest the part grows."""

    def __init__(self, share, limit=(10_000, 10_000)):
        self.outer, self.share, self.limit, self.sizes = [1000, 800], share, limit, []

    def window_bounds(self):
        return (0, 0, *self.outer)

    def size(self, w, h):
        self.outer = [w, h]
        self.sizes.append((w, h))

    def idle(self):
        pass

    def part(self):
        return tuple(min(self.limit[k], 200 + (self.outer[k] - (1000, 800)[k]) / 2 * self.share) for k in (0, 1))


def test_fit_steps_by_how_much_the_last_resize_moved_the_part(monkeypatch):
    app = Panels(share=0.5)
    monkeypatch.setattr(scenes, "shown", lambda app, part: app.part())
    scenes.fit(app, None, (300, 260))
    assert app.part() == (300, 260)
    assert len(app.sizes) == 2


def test_fit_stops_when_the_part_never_reaches_the_size(monkeypatch):
    app = Panels(share=0.5, limit=(250, 250))
    monkeypatch.setattr(scenes, "shown", lambda app, part: app.part())
    with pytest.raises(RuntimeError, match="could not be fitted"):
        scenes.fit(app, None, (300, 260))
    assert len(app.sizes) == scenes.FIT_TRIES
