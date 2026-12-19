import json
import sys
import threading
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wikitools import check
from wikitools.lists import load_panels
from wikitools.site import build

VERSION_PATH = "/__version"
POLL_SECONDS = 0.5
WATCHED = ("pages", "theme", "media", "lists", "nav.toml")
RELOAD_SCRIPT = """<script>
(() => {
  let seen = null;
  const box = document.createElement("pre");
  box.style.cssText = "position:fixed;left:0;right:0;bottom:0;margin:0;padding:8px 12px;max-height:40vh;overflow:auto;background:#7a1f1f;color:#fff;font:12px/1.5 monospace;z-index:99999;display:none";
  document.addEventListener("DOMContentLoaded", () => document.body.append(box));
  setInterval(async () => {
    try {
      const state = await (await fetch("/__version", { cache: "no-store" })).json();
      if (seen !== null && state.version !== seen) return location.reload();
      seen = state.version;
      box.textContent = state.error;
      box.style.display = state.error ? "block" : "none";
    } catch (e) {}
  }, 1000);
})();
</script>"""


class Watcher:
    """Polls the modification times of the files under `paths` (files or folders)."""

    def __init__(self, paths: list[Path]):
        self.paths = paths
        self.seen = self.snapshot()

    def snapshot(self) -> dict[Path, int]:
        files: dict[Path, int] = {}
        for path in self.paths:
            for file in [path] if path.is_file() else sorted(path.rglob("*")) if path.is_dir() else []:
                try:
                    if file.is_file():
                        files[file] = file.stat().st_mtime_ns
                except OSError:
                    continue
        return files

    def changed(self) -> bool:
        now = self.snapshot()
        moved = now != self.seen
        self.seen = now
        return moved


class State:
    def __init__(self) -> None:
        self.version = 0
        self.error = ""

    def payload(self) -> bytes:
        return json.dumps({"version": self.version, "error": self.error}).encode()


def inject(html: str) -> str:
    head, body_end, tail = html.rpartition("</body>")
    return head + RELOAD_SCRIPT + body_end + tail if body_end else html + RELOAD_SCRIPT


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, state: State, **kwargs):
        self.state = state
        super().__init__(*args, **kwargs)

    def send_body(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.split("?")[0] == VERSION_PATH:
            return self.send_body(self.state.payload(), "application/json")
        target = Path(self.translate_path(self.path))
        if target.is_dir():
            target = target / "index.html"
        if target.suffix == ".html" and target.is_file():
            return self.send_body(inject(target.read_text("utf-8")).encode(), "text/html; charset=utf-8")
        super().do_GET()

    def handle(self) -> None:
        try:
            super().handle()
        except ConnectionError:
            pass

    def log_message(self, format, *args) -> None:
        pass


def make_server(out: Path, state: State, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(out), state=state))


def rebuild(root: Path, out: Path, state: State) -> None:
    """Builds and checks the text rules. On failure the previous pages stay served and the error is shown."""
    try:
        site = build(root, out)
        findings = [*check.check_text(site, load_panels(root)), *check.check_lists(root)]
    except Exception as exc:  # the dev server's top-level loop must survive any bad save
        state.error = f"build failed: {exc}"
        sys.stdout.write(f"{state.error}\n")
    else:
        state.error = "\n".join(f"{f.page}: {f.rule}: {f.text}" for f in findings)
        for line in state.error.splitlines():
            sys.stdout.write(f"{line}\n")
        sys.stdout.write(f"built {len(site.pages)} pages, {len(findings)} findings\n")
    state.version += 1
    sys.stdout.flush()


def serve(root: Path, out: Path, port: int = 8765, browser: bool = True) -> None:
    state = State()
    rebuild(root, out, state)
    server = make_server(out, state, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    sys.stdout.write(f"{url} (Ctrl+C to stop)\n")
    sys.stdout.flush()
    if browser:
        webbrowser.open(url)
    watcher = Watcher([root / name for name in WATCHED])
    try:
        while True:
            time.sleep(POLL_SECONDS)
            if watcher.changed():
                rebuild(root, out, state)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
