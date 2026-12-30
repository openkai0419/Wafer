import io
import sys
from types import SimpleNamespace

import pytest

from scripts import wiki


def use_cp932_console(monkeypatch) -> dict[str, io.TextIOWrapper]:
    """Call in the test body: wiki reconfigures sys.stdout and sys.stderr, and between setup and call pytest puts its own capture files back there."""
    streams = {name: io.TextIOWrapper(io.BytesIO(), encoding="cp932", newline="\n") for name in ("stdout", "stderr")}
    for name, stream in streams.items():
        monkeypatch.setattr(sys, name, stream)
    return streams


@pytest.mark.parametrize("name", ["stdout", "stderr"])
def test_output_is_utf8_on_a_cp932_console(monkeypatch, name):
    console = use_cp932_console(monkeypatch)
    wiki.use_utf8_output()
    stream = getattr(sys, name)
    stream.write("パネル › 一覧\n")
    stream.flush()
    assert console[name].buffer.getvalue().decode("utf-8") == "パネル › 一覧\n"


def test_lists_does_not_wait_for_the_photos_database(monkeypatch, tmp_path):
    from contextlib import contextmanager

    from wafer.core.logs import AppLogger
    from wikitools.shoot import app as shoot_app

    waits = []

    class FakeApp:
        def idle(self, *args, **kwargs):
            waits.append(kwargs)

        def target(self, role):
            return f"{role}:1"

        def op(self, name, **args):
            return []

    @contextmanager
    def fresh(*args, **kwargs):
        yield FakeApp()

    def launch(*args, **kwargs):
        raise AssertionError("lists must read a fresh profile, not start the shoot's debug app")

    monkeypatch.setattr(sys, "argv", ["wiki.py"])
    monkeypatch.setattr(AppLogger, "set_role", lambda *a, **k: None)
    monkeypatch.setattr(shoot_app.App, "fresh", fresh)
    monkeypatch.setattr(shoot_app.App, "launch", launch)
    use_cp932_console(monkeypatch)
    assert wiki.main(["lists", "--root", str(tmp_path)]) == 0
    assert waits == [{"database": None}]
    assert (tmp_path / "lists" / "app.json").is_file()


def test_stale_lists_everything_beside_a_page_whose_code_is_written_wrong(monkeypatch, tmp_path, capsys):
    from wikitools import code, fresh, lists

    monkeypatch.setattr(wiki, "ROOT", tmp_path)
    monkeypatch.setattr(wiki, "written_pages", lambda root: ["bad", "view"])
    monkeypatch.setattr(lists, "load", lambda root: lists.AppLists([], [], [], []))
    monkeypatch.setattr(lists, "load_panels", lambda root: [])
    monkeypatch.setattr(code, "watched_files", lambda repo: {"wafer/y.py": "2"})
    fresh.write(fresh.page_record_path(tmp_path, "bad"), {"code": "無し"})
    fresh.write(fresh.page_record_path(tmp_path, "view"), {"code": ["wafer/y.py"], "files": {"wafer/y.py": "1"}})
    assert wiki.run_stale(SimpleNamespace(root=tmp_path)) == 0
    out = capsys.readouterr().out
    assert 'bad: code はファイルの一覧か "none": 無し' in out
    assert "  ページ: view" in out
    assert out.endswith("見直すページ 2、見るファイル 1\n")


def test_check_fails_on_a_broken_rule_and_only_tells_a_notice(capsys):
    from wikitools import check

    notice = check.Finding("a", check.RULE_STILL_MOTION, "#s: 再生が始ま")
    broken = check.Finding("b", check.RULE_BROKEN_LINK, "c.html#gone")
    assert wiki.report([notice]) == 0
    assert wiki.report([notice, broken]) == 1
    assert capsys.readouterr().out.splitlines()[-2:] == ["b: リンク切れ: c.html#gone", f"{wiki.NOTICE_PREFIX}a: {check.RULE_STILL_MOTION}: #s: 再生が始ま"]


@pytest.mark.parametrize(
    ("argv", "opened"),
    [([], {"changed"}), (["--all"], None), (["--root", "elsewhere"], None)],
)
def test_check_opens_the_changed_pages_unless_asked_for_all_or_another_wiki(monkeypatch, tmp_path, argv, opened):
    from wikitools import changed, check, lists

    asked = []
    for name in [name for name in vars(check) if name.startswith("check_")]:
        monkeypatch.setattr(check, name, lambda *args: [])
    monkeypatch.setattr(check, "check_browser", lambda out, only: asked.append(only) or [])
    monkeypatch.setattr(changed, "changed_pages", lambda *args: {"changed"})
    monkeypatch.setattr(lists, "load", lambda root: None)
    monkeypatch.setattr(lists, "load_panels", lambda root: None)
    monkeypatch.setattr(wiki, "build", lambda root, out: None)
    argv = [str(tmp_path) if arg == "elsewhere" else arg for arg in argv]
    use_cp932_console(monkeypatch)
    assert wiki.main(["check", *argv]) == 0
    assert asked == [opened]
