import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = json.loads((Path(__file__).parent / "builtin_order.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("scope", ["viewer", "tray", "webui"])
def test_builtin_order_is_unchanged(scope, tmp_path):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "WIN_PD_OVERRIDE_LOCAL_APPDATA": str(tmp_path)}
    result = subprocess.run([sys.executable, "-m", "test_support.builtin_order_snapshot", scope], env=env, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == GOLDEN[scope]
