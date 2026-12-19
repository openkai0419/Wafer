import os
import threading
import urllib.request
from pathlib import Path

from wikitools.serve import RELOAD_SCRIPT, VERSION_PATH, State, Watcher, make_server
from wikitools.site import build

REPO = Path(__file__).resolve().parents[3]
NAV = """
[[group]]
ja = "使い方"
en = "Guide"
items = [{ page = "intro", ja = "はじめに", en = "Getting started" }]
"""


def make_wiki(tmp_path: Path) -> Path:
    root = tmp_path / "_wiki"
    (root / "pages" / "ja").mkdir(parents=True)
    (root / "theme").mkdir()
    (root / "nav.toml").write_text(NAV, encoding="utf-8")
    (root / "pages" / "ja" / "intro.md").write_text("title: はじめに\nlead: 最初です。\n", encoding="utf-8")
    template = (REPO / "_wiki" / "theme" / "template.html").read_text("utf-8")
    (root / "theme" / "template.html").write_text(template, encoding="utf-8")
    return root


def test_watcher_sees_saved_md(tmp_path):
    page = tmp_path / "pages" / "a.md"
    page.parent.mkdir()
    page.write_text("x", encoding="utf-8")
    watcher = Watcher([tmp_path / "pages"])
    assert not watcher.changed()
    stat = page.stat()
    os.utime(page, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert watcher.changed()
    assert not watcher.changed()
    (tmp_path / "pages" / "b.md").write_text("y", encoding="utf-8")
    assert watcher.changed()


def test_reload_script_only_in_served_pages(tmp_path):
    root = make_wiki(tmp_path)
    out = tmp_path / "site"
    build(root, out)
    assert "__version" not in (out / "intro.html").read_text("utf-8")
    server = make_server(out, State(), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        served = urllib.request.urlopen(f"{base}/intro.html").read().decode("utf-8")
        assert RELOAD_SCRIPT in served
        assert VERSION_PATH in served
        assert b'"version"' in urllib.request.urlopen(base + VERSION_PATH).read()
    finally:
        server.shutdown()
        server.server_close()
    assert "__version" not in (out / "intro.html").read_text("utf-8")
