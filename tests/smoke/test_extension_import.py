import os

import pytest

from wafer.core.common.paths import get_plugin_dir
from wafer.plugin.loader import import_extension


EXTENSIONS_DIR = get_plugin_dir()
EXTENSION_FOLDERS = sorted(name for name in os.listdir(EXTENSIONS_DIR) if os.path.isdir(os.path.join(EXTENSIONS_DIR, name)) and not name.startswith(".") and name != "__pycache__")


@pytest.mark.parametrize("ext_name", EXTENSION_FOLDERS)
def test_extension_imports_and_provides_plugins(ext_name):
    failed: list[str] = []
    found = import_extension(ext_name, os.path.join(EXTENSIONS_DIR, ext_name), failed)
    assert failed == []
    assert found, f"{ext_name} provides no plugin class"
