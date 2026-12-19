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
