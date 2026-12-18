import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from debug import profile_setup
from debug.mcp_server import DebugSession

REPO = Path(__file__).resolve().parents[4]
PROFILE = "debug-wiki"
DATABASE = "Photos"
LAUNCH_TIMEOUT = 120.0
CALL_TIMEOUT = 30.0
IDLE_TIMEOUT = 120.0


class App:
    """The debug Wafer of the wiki: profile debug-wiki, which only knows the Photos database."""

    def __init__(self, session: DebugSession):
        self.session = session

    @classmethod
    @contextmanager
    def launch(cls, checkout: Path = REPO) -> Iterator["App"]:
        """Starts debug-wiki from `checkout` (stopping one left running first) and always stops it on the way out."""
        session = DebugSession()
        profile_setup.stop_profile(PROFILE)
        try:
            session.profile, session.checkout, session.launched_at = PROFILE, checkout, time.time()
            profile_setup.launch_process(checkout, PROFILE)
            session._wait_for_viewer(PROFILE, LAUNCH_TIMEOUT)
            yield cls(session)
        finally:
            try:
                session.close()
            finally:
                profile_setup.stop_profile(PROFILE)

    def op(self, name: str, *, process: str | None = None, timeout: float = CALL_TIMEOUT, **args: Any) -> Any:
        """Runs a debug op (see debug/agent.py) in the Viewer, or in `process` ("viewer:<pid>", "tray:<pid>")."""
        return self.session.call(name, args, process, timeout)

    def idle(self, timeout: float = IDLE_TIMEOUT) -> dict:
        """Waits until the Viewer answers at once and every photo is collected."""
        sample = profile_setup.SAMPLE_DB_NAME
        profile_setup.SAMPLE_DB_NAME = DATABASE
        try:
            return self.session.wait_idle(timeout, None)
        finally:
            profile_setup.SAMPLE_DB_NAME = sample
