import io
import sys

from scripts import wiki


def test_output_is_utf8_on_a_cp932_console(monkeypatch):
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp932", newline="\n")
    monkeypatch.setattr(sys, "stdout", console)
    wiki.use_utf8_output()
    sys.stdout.write("パネル \u203a 一覧\n")
    sys.stdout.flush()
    assert console.buffer.getvalue().decode("utf-8") == "パネル \u203a 一覧\n"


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
    def launch(*args, **kwargs):
        yield FakeApp()

    monkeypatch.setattr(sys, "argv", ["wiki.py"])
    monkeypatch.setattr(AppLogger, "set_role", lambda *a, **k: None)
    monkeypatch.setattr(shoot_app.App, "launch", launch)
    assert wiki.main(["lists", "--root", str(tmp_path)]) == 0
    assert waits == [{"database": None}]
    assert (tmp_path / "lists" / "app.json").is_file()
