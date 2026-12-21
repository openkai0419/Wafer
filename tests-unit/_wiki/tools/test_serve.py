import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from wikitools import serve as serve_module
from wikitools.serve import RELOAD_SCRIPT, VERSION_PATH, State, Watcher, free_port, make_server, rebuild
from wikitools.site import build

REPO = Path(__file__).resolve().parents[3]
NAV = """
[[group]]
ja = "使い方"
en = "Guide"
items = [
  { page = "intro", ja = "はじめに", en = "Getting started" },
  { page = "later", ja = "あとで", en = "Later" },
]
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
    server = make_server(out, State(), 0, "127.0.0.1")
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


def test_watcher_skips_a_file_removed_before_stat(tmp_path, monkeypatch):
    gone = tmp_path / "gone.md"
    gone.write_text("x", encoding="utf-8")
    watcher = Watcher([tmp_path])
    real = Path.stat

    def stat(self, *args, **kwargs):
        if self.name == "gone.md":
            raise FileNotFoundError(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    assert watcher.snapshot() == {}


def test_failed_rebuild_keeps_previous_pages(tmp_path):
    root = make_wiki(tmp_path)
    out = tmp_path / "site"
    state = State()
    rebuild(root, out, state)
    assert state.error == "" and state.version == 1
    (root / "pages" / "ja" / "intro.md").write_bytes(b"title: \xff\xfe\n")
    rebuild(root, out, state)
    assert (out / "intro.html").is_file()
    assert state.error.startswith("build failed")
    assert state.version == 2


def test_a_build_crash_shows_where_it_happened(tmp_path, capsys):
    root = make_wiki(tmp_path)
    state = State()
    (root / "pages" / "ja" / "stray.md").write_text("title: x\n", encoding="utf-8")
    rebuild(root, tmp_path / "site", state)
    assert state.error == "build failed: pages/ja/stray.md is not listed in nav.toml"
    (root / "pages" / "ja" / "stray.md").unlink()
    (root / "pages" / "ja" / "intro.md").write_bytes(b"title: \xff\xfe\n")
    rebuild(root, tmp_path / "site", state)
    assert "Traceback" in state.error and "site.py" in state.error
    assert "site.py" in capsys.readouterr().out


def test_a_second_server_cannot_take_a_port_in_use(tmp_path):
    first = make_server(tmp_path, State(), 0, "127.0.0.1")
    try:
        with pytest.raises(OSError):
            make_server(tmp_path, State(), first.server_address[1], "0.0.0.0").server_close()
    finally:
        first.server_close()


@pytest.mark.timeout(120)
def test_serve_stops_when_its_port_is_in_use(tmp_path, capfd):
    taken = make_server(tmp_path, State(), 0, "127.0.0.1")
    try:
        serve_module.serve(make_wiki(tmp_path), tmp_path / "site", taken.server_address[1], browser=False)
    finally:
        taken.server_close()
    assert f"cannot listen on port {taken.server_address[1]}" in capfd.readouterr().out


@pytest.mark.parametrize(("mark", "code"), [("saved before the start", serve_module.RESTART), (None, 0)])
def test_serve_restarts_when_the_tools_changed_before_it_started(tmp_path, monkeypatch, mark, code):
    monkeypatch.setenv(serve_module.TOOLS_MARK, mark or Watcher([serve_module.TOOLS], "*.py").mark())
    polls = iter([None])

    def poll(_seconds):
        if next(polls, "stop") == "stop":
            raise KeyboardInterrupt

    monkeypatch.setattr(serve_module.time, "sleep", poll)
    assert serve_module.run(make_wiki(tmp_path), tmp_path / "site", 0, browser=False) == code


def run_serve(tmp_path, monkeypatch, **options) -> list[str]:
    opened: list[str] = []
    monkeypatch.setattr(serve_module.webbrowser, "open", opened.append)

    def stop(_seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(serve_module.time, "sleep", stop)
    assert serve_module.run(make_wiki(tmp_path), tmp_path / "site", 0, **options) == 0
    return opened


def test_serve_opens_the_page_in_the_browser(tmp_path, monkeypatch):
    [url] = run_serve(tmp_path, monkeypatch, browser=True)
    assert url.startswith("http://127.0.0.1:") and url.endswith("/")


def test_serve_without_browser_opens_nothing(tmp_path, monkeypatch):
    assert run_serve(tmp_path, monkeypatch, browser=False) == []


def test_watcher_pattern_skips_other_files(tmp_path):
    (tmp_path / "site.py").write_text("x", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    watcher = Watcher([tmp_path], "*.py")
    (tmp_path / "notes.txt").write_text("y", encoding="utf-8")
    (tmp_path / "sub" / "deep.py").write_text("z", encoding="utf-8")
    assert not watcher.changed()
    (tmp_path / "new.py").write_text("w", encoding="utf-8")
    assert watcher.changed()


def test_restart_mark_changes_with_every_start():
    first, second = json.loads(State().payload()), json.loads(State().payload())
    assert first["version"] == second["version"]
    assert first["boot"] != second["boot"]
    assert "${state.boot}:${state.version}" in RELOAD_SCRIPT


def fetch(url: str) -> str | None:
    try:
        return urllib.request.urlopen(url, timeout=2).read().decode("utf-8")
    except OSError:
        return None


def wait_for(condition, what: str, seconds: float = 60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


def browser_recorder(tmp_path: Path) -> tuple[str, Path]:
    """A BROWSER command for the webbrowser module that only writes down each address it is asked to open."""
    log = tmp_path / "opened.txt"
    script = tmp_path / "record_open.py"
    script.write_text(f"import sys\nwith open({str(log)!r}, 'a', encoding='utf-8') as f:\n    f.write(sys.argv[1] + '\\n')\n", encoding="utf-8")
    return f"{Path(sys.executable).as_posix()} {script.as_posix()} %s", log


@pytest.mark.timeout(120)
def test_serve_restarts_on_the_same_port_when_the_tools_change(tmp_path):
    tools = tmp_path / "tools"
    shutil.copytree(Path(serve_module.__file__).parent, tools / "wikitools", ignore=shutil.ignore_patterns("shoot", "__pycache__"))
    site_py = tools / "wikitools" / "site.py"
    root = make_wiki(tmp_path)
    port = free_port()
    browser, opened = browser_recorder(tmp_path)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(tools), *sys.path]), "BROWSER": browser}
    script = "import sys; from pathlib import Path; from wikitools.serve import serve; serve(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), host='127.0.0.1')"
    log = (tmp_path / "serve.log").open("wb")
    process = subprocess.Popen([sys.executable, "-c", script, str(root), str(tmp_path / "site"), str(port)], env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"

    def state() -> dict | None:
        text = fetch(base + VERSION_PATH)
        return json.loads(text) if text else None

    def touch(text: str) -> None:
        site_py.write_text(text, encoding="utf-8")
        stat = site_py.stat()
        os.utime(site_py, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    try:
        first = wait_for(state, "the first start")
        assert "Not written yet." in fetch(f"{base}/later.html")
        source = site_py.read_text("utf-8")

        touch(source + "\ndef broken(:\n")
        failed = wait_for(lambda: (s := state()) and "tools failed to load" in s["error"] and s, "the load error")
        assert failed["boot"] == first["boot"]
        assert "SyntaxError" in failed["error"]
        assert "Not written yet." in fetch(f"{base}/later.html")

        touch(source.replace("Not written yet.", "Coming soon."))
        restarted = wait_for(lambda: (s := state()) and s["boot"] != first["boot"] and s, "the restart")
        assert restarted["error"] == ""
        assert "Coming soon." in fetch(f"{base}/later.html")
        assert process.poll() is None
        assert len(opened.read_text("utf-8").splitlines()) == 1
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        process.wait(timeout=10)
        log.close()


@pytest.mark.parametrize(
    ("host", "header", "allowed"),
    [
        ("127.0.0.1", "127.0.0.1:{port}", True),
        ("127.0.0.1", "localhost:{port}", True),
        ("127.0.0.1", "192.168.1.5:{port}", False),
        ("127.0.0.1", "evil.example.com:{port}", False),
        ("0.0.0.0", "192.168.1.5:{port}", True),
        ("0.0.0.0", "100.110.1.2:{port}", True),
        ("0.0.0.0", "mypc:{port}", True),
        ("0.0.0.0", "mypc.tail1234.ts.net:{port}", True),
        ("0.0.0.0", "evil.example.com:{port}", False),
    ],
)
def test_host_header_is_checked_as_the_webui_does(tmp_path, host, header, allowed):
    server = make_server(tmp_path, State(), 0, "127.0.0.1")
    server.loopback = serve_module.loopback_host_headers(host, server.server_address[1])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        request = urllib.request.Request(f"http://127.0.0.1:{port}{VERSION_PATH}", headers={"Host": header.format(port=port)})
        try:
            status = urllib.request.urlopen(request, timeout=5).status
        except urllib.error.HTTPError as exc:
            status = exc.code
    finally:
        server.shutdown()
        server.server_close()
    assert status == (200 if allowed else 403)


def test_addresses_list_the_phone_addresses_only_on_every_interface():
    assert serve_module.addresses("127.0.0.1", 8765) == ["http://127.0.0.1:8765/ (this PC)"]
    lines = serve_module.addresses("0.0.0.0", 8765)
    assert lines[0] == "http://127.0.0.1:8765/ (this PC)"
    assert all(line.endswith(("(LAN)", "(Tailscale)")) for line in lines[1:])
