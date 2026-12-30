import shutil
import tempfile
from pathlib import Path

import pytest

from scripts.worktree import main_root, remove_links


@pytest.fixture
def tmp_path():
    parent = main_root().parent / ".temp" / "wafer-debug-tests"
    parent.mkdir(parents=True, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix="wafer-debug-", dir=parent))
    yield path
    remove_links(path)
    shutil.rmtree(path)
