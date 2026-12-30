import ast
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DISPATCH_METHODS = {"event", "viewportEvent", "sceneEvent"}
SKIPPED_DIRS = {"__pycache__", ".packages", "lib"}


def _sources():
    # Prune while walking: .packages and lib hold vendored packages (thousands of files).
    for root in ("wafer", "extensions"):
        for dirpath, dirnames, filenames in os.walk(REPO / root):
            dirnames[:] = [name for name in dirnames if name not in SKIPPED_DIRS]
            for name in filenames:
                if name.endswith(".py"):
                    yield Path(dirpath, name)


def test_no_widget_handles_every_event_in_python():
    offenders = []
    for path in _sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)):
            for item in cls.body:
                if isinstance(item, ast.FunctionDef) and item.name in DISPATCH_METHODS:
                    offenders.append(f"{path.relative_to(REPO)}:{item.lineno} {cls.name}.{item.name}")
    assert not offenders, "Use installEventFilter or a specific handler (changeEvent, mouseMoveEvent ...): " + ", ".join(offenders)
