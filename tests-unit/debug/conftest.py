import shutil
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def tmp_path():
    path = Path(tempfile.mkdtemp(prefix="wafer-debug-"))
    yield path
    shutil.rmtree(path, ignore_errors=True)
