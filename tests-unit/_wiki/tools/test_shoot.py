import pytest
from debug.mcp_server import DebugError
from wikitools.shoot import app as shoot_app
from wikitools.shoot.app import PROFILE, App


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(shoot_app.profile_setup, "stop_profile", lambda profile: seen.append(("stop", profile)))
    monkeypatch.setattr(shoot_app.profile_setup, "launch_process", lambda checkout, profile: seen.append(("launch", profile)) or 1)
    monkeypatch.setattr(shoot_app.DebugSession, "_wait_for_viewer", lambda self, profile, timeout: seen.append(("viewer", profile)) or "viewer:1")
    return seen


def test_app_stops_the_profile_when_the_body_raises(calls, tmp_path):
    with pytest.raises(RuntimeError, match="capture failed"), App.launch(tmp_path):
        raise RuntimeError("capture failed")
    assert calls == [("stop", PROFILE), ("launch", PROFILE), ("viewer", PROFILE), ("stop", PROFILE)]


def test_app_stops_the_profile_when_the_viewer_never_answers(calls, monkeypatch, tmp_path):
    def no_viewer(self, profile, timeout):
        raise DebugError("did not answer")

    monkeypatch.setattr(shoot_app.DebugSession, "_wait_for_viewer", no_viewer)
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


def test_idle_reads_the_photos_database_and_leaves_the_sample_name(calls, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(shoot_app.DebugSession, "wait_idle", lambda self, timeout, target: seen.append(shoot_app.profile_setup.SAMPLE_DB_NAME) or {"idle": True})
    before = shoot_app.profile_setup.SAMPLE_DB_NAME
    with App.launch(tmp_path) as app:
        assert app.idle() == {"idle": True}
    assert seen == [shoot_app.DATABASE] and shoot_app.profile_setup.SAMPLE_DB_NAME == before
