from __future__ import annotations

import sys

from .instance import SESSION_ID, WebUILock
from .settings import WebUISettings, browse_url
from .state import write_state


def run_headless(host: str, port: int):
    import threading

    from ..startup import StartupTasks
    from .backend.server import run_server

    threading.Thread(target=StartupTasks(headless=True).run, name="webui-update-check", daemon=True).start()
    url = browse_url(host, port)
    run_server(host, port, allowed_hosts=WebUISettings().allowed_hosts(), on_started=lambda: write_state(url))


def run_ui(app, lock: WebUILock, host: str, port: int):
    from ..startup import StartupTasks
    from .backend.server import WebServer
    from .window import WebUIWindow

    app.setQuitOnLastWindowClosed(False)
    server = WebServer(host, port, allowed_hosts=WebUISettings().allowed_hosts(), session_id=SESSION_ID)
    window = WebUIWindow(server, lock)
    window.bind_remote_logs()
    server.on_started = lambda: write_state(server.browse_url)
    server.on_app_shutdown = window.request_shutdown
    server.on_failed = window.report_failure
    server.start()
    window.show()
    StartupTasks().run()
    sys.exit(app.exec())
