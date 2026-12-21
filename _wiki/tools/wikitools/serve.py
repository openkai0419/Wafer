import hashlib
import ipaddress
import json
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wafer.app.webui.backend.server import is_rebinding_safe_host, loopback_host_headers
from wafer.app.webui.settings import browse_url
from wikitools import check
from wikitools.lists import load, load_panels
from wikitools.parts import WikiError
from wikitools.site import build

VERSION_PATH = "/__version"
POLL_SECONDS = 0.5
WATCHED = ("pages", "theme", "media", "lists", "nav.toml")
TOOLS = Path(__file__).resolve().parent
RESTART = 3
NO_PORT = 4
TOOLS_MARK = "WIKI_TOOLS_MARK"
RELOAD_SCRIPT = """<script>
(() => {
  let seen = null;
  const box = document.createElement("pre");
  box.style.cssText = "position:fixed;left:0;right:0;bottom:0;margin:0;padding:8px 12px;max-height:40vh;overflow:auto;background:#7a1f1f;color:#fff;font:12px/1.5 monospace;z-index:99999;display:none";
  document.addEventListener("DOMContentLoaded", () => document.body.append(box));
  setInterval(async () => {
    try {
      const state = await (await fetch("/__version", { cache: "no-store" })).json();
      const mark = `${state.boot}:${state.version}`;
      if (seen !== null && mark !== seen) return location.reload();
      seen = mark;
      box.textContent = state.error;
      box.style.display = state.error ? "block" : "none";
    } catch (e) {}
  }, 1000);
})();
</script>"""


class Watcher:
    """Polls the modification times of the files under `paths` (files or folders)."""

    def __init__(self, paths: list[Path], pattern: str = "**/*"):
        self.paths = paths
        self.pattern = pattern
        self.seen = self.snapshot()

    def snapshot(self) -> dict[Path, int]:
        files: dict[Path, int] = {}
        for path in self.paths:
            for file in [path] if path.is_file() else sorted(path.glob(self.pattern)) if path.is_dir() else []:
                try:
                    if file.is_file():
                        files[file] = file.stat().st_mtime_ns
                except OSError:
                    continue
        return files

    def mark(self) -> str:
        return hashlib.sha1(repr(sorted((str(path), stamp) for path, stamp in self.seen.items())).encode()).hexdigest()

    def changed(self) -> bool:
        now = self.snapshot()
        moved = now != self.seen
        self.seen = now
        return moved


class State:
    """What the served pages poll. `boot` changes with every start, so a restarted server reloads the pages too."""

    def __init__(self) -> None:
        self.boot = uuid.uuid4().hex
        self.version = 0
        self.error = ""
        self.tools_error = ""

    def payload(self) -> bytes:
        error = "\n".join(text for text in (self.tools_error, self.error) if text)
        return json.dumps({"boot": self.boot, "version": self.version, "error": error}).encode()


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

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        if self.server.host_allowed(self.headers.get("Host", "")):
            return True
        self.send_error(403, "host is not allowed")
        return False

    def log_message(self, format, *args) -> None:
        pass


class Server(ThreadingHTTPServer):
    """Checks the Host header as the WebUI does, so a page on another site cannot read the wiki through DNS rebinding."""

    allow_reuse_address = False  # on Windows it lets a second server listen on a port already in use

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # else Windows lets 0.0.0.0 and 127.0.0.1 share one port
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
        self.loopback = loopback_host_headers(self.server_address[0], self.server_address[1])

    def host_allowed(self, host_header: str) -> bool:
        return host_header in self.loopback if self.loopback is not None else is_rebinding_safe_host(host_header)


def make_server(out: Path, state: State, port: int, host: str) -> ThreadingHTTPServer:
    return Server((host, port), partial(Handler, directory=str(out), state=state))


def addresses(host: str, port: int) -> list[str]:
    """The address to open on this PC, then, when listening on every interface, the ones a phone opens."""
    lines = [f"{browse_url(host, port)}/ (this PC)"]
    if host == "0.0.0.0":
        for ip in sorted({info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}):
            address = ipaddress.ip_address(ip)
            if not address.is_loopback and not address.is_link_local:
                tailscale = address in ipaddress.ip_network("100.64.0.0/10")
                lines.append(f"http://{ip}:{port}/ ({'Tailscale' if tailscale else 'LAN'})")
    return lines


def rebuild(root: Path, out: Path, state: State) -> None:
    """Builds and checks the pages against the app's names and lists. On failure the previous pages stay served and the error is shown."""
    try:
        site = build(root, out)
        findings = [*check.check_text(site, load_panels(root)), *check.check_menu_names(site, load(root)), *check.check_lists(root)]
    except Exception as exc:  # the dev server's top-level loop must survive any bad save
        state.error = f"build failed: {exc}" if isinstance(exc, WikiError) else f"build failed:\n{traceback.format_exc().strip()}"
        sys.stdout.write(f"{state.error}\n")
    else:
        state.error = "\n".join(f"{f.page}: {f.rule}: {f.text}" for f in findings)
        for line in state.error.splitlines():
            sys.stdout.write(f"{line}\n")
        sys.stdout.write(f"built {len(site.pages)} pages, {len(findings)} findings\n")
    state.version += 1
    sys.stdout.flush()


def tools_env() -> dict[str, str]:
    paths = [str(TOOLS.parent), *(path for path in sys.path if path)]
    return {**os.environ, "PYTHONPATH": os.pathsep.join(paths)}


def load_tools() -> str:
    """Imports the saved tools in a fresh process. Returns the error, or "" when they load."""
    result = subprocess.run(
        [sys.executable, "-c", "import wikitools.serve"],
        env=tools_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return "" if result.returncode == 0 else f"tools failed to load, still serving the previous tools:\n{result.stderr.strip()}"


def run(root: Path, out: Path, port: int, browser: bool, host: str = "127.0.0.1") -> int:
    """Serves until Ctrl+C (returns 0) or until the tools change and load (returns RESTART). Returns NO_PORT when another
    program holds the port."""
    sources = Watcher([root / name for name in WATCHED])
    tools = Watcher([TOOLS], "*.py")  # before the server answers: a change made once it answers is never missed
    if os.environ.get(TOOLS_MARK, tools.mark()) != tools.mark():
        tools.seen = {}  # saved after serve recorded them, maybe after this process imported them: restart on the first poll
    state = State()
    rebuild(root, out, state)
    try:
        server = make_server(out, state, port, host)
    except OSError as exc:
        sys.stdout.write(f"cannot listen on port {port} (in use?): {exc}\n")
        return NO_PORT
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"{browse_url(host, server.server_address[1])}/"
    sys.stdout.write("".join(f"{line}\n" for line in addresses(host, server.server_address[1])) + "Ctrl+C to stop\n")
    sys.stdout.flush()
    if browser:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(POLL_SECONDS)
            if tools.changed():
                state.tools_error = load_tools()
                if not state.tools_error:
                    sys.stdout.write("tools changed, restarting\n")
                    sys.stdout.flush()
                    return RESTART
                sys.stdout.write(f"{state.tools_error}\n")
                sys.stdout.flush()
                state.version += 1
            if sources.changed():
                rebuild(root, out, state)
    except KeyboardInterrupt:
        return 0
    finally:
        server.shutdown()
        server.server_close()


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def serve(root: Path, out: Path, port: int = 8765, browser: bool = True, host: str = "0.0.0.0") -> None:
    """Runs the server in a child process and starts a new one on the same port when the tools change."""
    port = port or free_port()
    tools = Watcher([TOOLS], "*.py")
    while True:
        tools.changed()
        command = [sys.executable, "-m", "wikitools.serve", str(root), str(out), str(port), "1" if browser else "0", host]
        child = subprocess.Popen(command, env={**tools_env(), TOOLS_MARK: tools.mark()})
        try:
            code = child.wait()
        except KeyboardInterrupt:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
            return
        browser = False
        if code in (0, NO_PORT):
            return
        if code != RESTART:
            sys.stdout.write(f"serve stopped (exit {code}); waiting for a tool change\n")
            sys.stdout.flush()
            try:
                while not tools.changed():
                    time.sleep(POLL_SECONDS)
            except KeyboardInterrupt:
                return


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    root, out, port, browser, host = argv
    try:
        return run(Path(root), Path(out), int(port), browser == "1", host)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
