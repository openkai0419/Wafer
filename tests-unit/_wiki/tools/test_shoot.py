import json
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from debug.mcp_server import DebugError
from wikitools import shoot
from wikitools.shoot import app as shoot_app
from wikitools.shoot import compose
from wikitools.shoot.app import DATABASE, PROFILE, App

RED = (255, 0, 0)


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(shoot_app.profile_setup, "stop_profile", lambda profile: seen.append(("stop", profile)))
    monkeypatch.setattr(shoot_app.DebugSession, "start", lambda self, checkout, profile: seen.append(("launch", profile)) or {"viewer": "viewer:1"})
    return seen


def test_app_stops_the_profile_when_the_body_raises(calls, tmp_path):
    with pytest.raises(RuntimeError, match="capture failed"), App.launch(tmp_path):
        raise RuntimeError("capture failed")
    assert calls == [("stop", PROFILE), ("launch", PROFILE), ("stop", PROFILE)]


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


def test_idle_waits_for_the_photos_database(calls, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(shoot_app.DebugSession, "wait_idle", lambda self, timeout, target, database: seen.append(database) or {"idle": True})
    with App.launch(tmp_path) as app:
        assert app.idle() == {"idle": True}
    assert seen == [DATABASE]


def test_app_stops_profile_when_capture_raises(calls, monkeypatch):
    def capture(app):
        raise RuntimeError("capture failed")

    page = SimpleNamespace(SHOTS=["a"], capture=capture, compose=lambda: pytest.fail("composed after a failed capture"))
    monkeypatch.setattr(shoot, "load_page", lambda name: page)
    monkeypatch.setattr(shoot.photos, "prepare", lambda: None)
    monkeypatch.setattr(App, "idle", lambda self, timeout=0: {"idle": True})

    with pytest.raises(RuntimeError, match="capture failed"):
        shoot.run(["page"])

    launched = calls.index(("launch", PROFILE))
    assert calls[launched + 1 :] == [("stop", PROFILE)]


def test_load_rewrites_user_path(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "SHOTS", tmp_path)
    image = Image.new("RGB", (400, 60), (30, 30, 30))
    ImageDraw.Draw(image).text((10, 10), "C:/Users/x/Pictures/a.jpg", font=ImageFont.truetype("segoeui.ttf", 12), fill=RED)
    image.save(tmp_path / "window.png")
    (tmp_path / "window.json").write_text(json.dumps({"scale": 1, "paths": [[8, 8, 300, 20, "C:/Users/x/Pictures/a.jpg"]]}), "utf-8")

    loaded = compose.load("window")

    pixels = np.asarray(loaded, dtype=int)
    assert not ((pixels[..., 0] > 100) & (pixels[..., 0] > pixels[..., 1] + 40)).any()
    assert compose.neutral("C:/Users/x/Pictures/a.jpg") == "D:/Photos/Pictures/a.jpg"
    assert (pixels[8:28, 8:308].min(axis=2) > 200).any()


def test_run_reports_only_changed_media(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "MEDIA", tmp_path)
    for name, color in (("same", "gray"), ("changed", "gray")):
        Image.new("RGB", (8, 8), color).save(tmp_path / f"{name}.webp", lossless=True)

    def recompose():
        Image.new("RGB", (8, 8), "gray").save(tmp_path / "same.webp", lossless=True)
        Image.new("RGB", (8, 8), "white").save(tmp_path / "changed.webp", lossless=True)

    page = SimpleNamespace(SHOTS=["same", "changed"], capture=lambda app: pytest.fail("captured without capture"), compose=recompose)
    monkeypatch.setattr(shoot, "load_page", lambda name: page)

    assert shoot.run(["page"], capture=False) == ["changed"]
