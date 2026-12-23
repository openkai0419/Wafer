import io
import sys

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


def test_check_fails_on_a_broken_rule_and_only_tells_a_notice(capsys):
    from wikitools import check

    notice = check.Finding("a", check.RULE_STILL_MOTION, "#s: 再生が始ま")
    broken = check.Finding("b", check.RULE_BROKEN_LINK, "c.html#gone")
    assert wiki.report([notice]) == 0
    assert wiki.report([notice, broken]) == 1
    assert capsys.readouterr().out.splitlines()[-2:] == ["b: リンク切れ: c.html#gone", f"{wiki.NOTICE_PREFIX}a: {check.RULE_STILL_MOTION}: #s: 再生が始ま"]
