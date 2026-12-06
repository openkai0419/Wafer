import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCOPES = ("viewer", "tray", "webui")
ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = ROOT / "tests" / "integration" / "builtin_order.json"


def snapshot(scope: str) -> dict:
    from PySide6.QtWidgets import QApplication

    from wafer.builtins.registration import register_all
    from wafer.plugin.kinds import PLUGIN_KIND_COMMAND
    from wafer.plugin.loader import plugin_registries
    from wafer.qt.commands.command.menu import MenuHub, split_menu_path
    from wafer.qt.commands.command.state import CommandOptionStore

    QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as folder:
        CommandOptionStore.configure(Path(folder) / "command_options.json")
        registries = plugin_registries()
        register_all(registries)
        registries[PLUGIN_KIND_COMMAND].activate(scope)
        hub = MenuHub.instance()
        paths = {command_id: hub.get_path_by_command_id(command_id) for command_id in sorted(hub._all_paths)}
        roots = sorted({parts[0] for parts in map(split_menu_path, paths.values()) if parts})
        return {
            "registries": {kind: [cls.NAME for cls in registry.list_all()] for kind, registry in registries.items() if kind != PLUGIN_KIND_COMMAND},
            "menus": {root: hub.collect_items_by_folder(root) for root in roots},
            "paths": paths,
        }


def write_golden() -> None:
    golden = {}
    for scope in SCOPES:
        with tempfile.TemporaryDirectory() as appdata:
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "WIN_PD_OVERRIDE_LOCAL_APPDATA": appdata}
            result = subprocess.run([sys.executable, "-m", "test_support.builtin_order_snapshot", scope], env=env, cwd=ROOT, capture_output=True, text=True, check=True)
        golden[scope] = json.loads(result.stdout)
    GOLDEN_PATH.write_text(json.dumps(golden, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write_golden()
    else:
        sys.stdout.write(json.dumps(snapshot(sys.argv[1]), ensure_ascii=False))
