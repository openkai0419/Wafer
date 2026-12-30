from types import SimpleNamespace

import pytest
from PySide6 import QtWidgets

from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.bridge import UI
from wafer.qt.commands.command.context import CommandContext, Lazy
from wafer.qt.commands.command.payload import CommandPayload
from wafer.qt.commands.command.state import CommandOptionStore
from wafer.qt.common.notifier import Notifier
from wafer.builtins.commands.recollect import FileRecollectCommands, _folder_prefixes
from wafer.core.common.paths import normalize_path
import wafer.builtins.commands.recollect as recollect_cmds


@pytest.fixture(autouse=True)
def _no_registered_instances(monkeypatch):
    monkeypatch.setattr(InstanceRegistry, "_instance", InstanceRegistry())


def _ctx(**extras):
    return CommandContext.create(None, "*", extras=extras)


@pytest.fixture
def files(tmp_path):
    folder, other = tmp_path / "folder", tmp_path / "other"
    folder.mkdir()
    other.mkdir()
    a, b, c = folder / "a.jpg", folder / "b.jpg", other / "c.jpg"
    for f in (a, b, c):
        f.write_bytes(b"x")
    return SimpleNamespace(folder=normalize_path(str(folder)), other=normalize_path(str(other)), a=str(a), b=str(b), c=str(c), virtual=f"{folder}/x.zip::inner.jpg")


FOLDER_PREFIX_CASES = {
    "sources of two files in one folder": (lambda f: {"sources": [f.a, f.b]}, "folder"),
    "a selected folder is kept as is": (lambda f: {"path": f.folder}, "folder"),
    "virtual sources are skipped": (lambda f: {"sources": [f.virtual]}, ""),
    "a lone source is not read": (lambda f: {"source": f.a}, ""),
    "sources win over paths": (lambda f: {"sources": [f.a], "paths": [f.c]}, "folder"),
    "empty sources fall back to paths": (lambda f: {"sources": [], "paths": [f.c]}, "other"),
    "paths win over path": (lambda f: {"paths": [f.a], "path": f.c}, "folder"),
    "empty paths fall back to path": (lambda f: {"paths": [], "path": f.c}, "other"),
    "sources of only empty entries give nothing": (lambda f: {"sources": [None, ""], "path": f.c}, ""),
    "lazy sources are read": (lambda f: {"sources": Lazy(lambda: [f.c, f.a])}, "other,folder"),
    "duplicates collapse in order": (lambda f: {"paths": [f.c, f.a, f.c, f.b]}, "other,folder"),
    "nothing selected": (lambda f: {}, ""),
}


@pytest.mark.parametrize(("make", "expected"), FOLDER_PREFIX_CASES.values(), ids=FOLDER_PREFIX_CASES.keys())
def test_folder_prefixes(files, make, expected):
    assert _folder_prefixes(_ctx(**make(files))) == [getattr(files, name) for name in expected.split(",") if name]


def test_reset_all_fans_out_over_registered_collectors(monkeypatch):
    calls = []
    monkeypatch.setattr(recollect_cmds.collector_resolver, "names", lambda: ["exif", "wd14"])
    monkeypatch.setattr(recollect_cmds.parser_resolver, "names", lambda: ["novelai"])
    monkeypatch.setattr(recollect_cmds, "_current_db", lambda ctx: "db0")
    monkeypatch.setattr(recollect_cmds.ConfirmDialog, "ask", staticmethod(lambda *a, **k: k["buttons"][0]))
    monkeypatch.setattr(recollect_cmds.Recollect, "reset", staticmethod(lambda **kw: calls.append(kw) or 1))
    recollect_cmds.db_reset_all({}, delete=True)
    assert [c["collector"] for c in calls] == ["exif", "novelai", "wd14"]
    assert all(c["delete"] for c in calls)


@pytest.fixture
def recollect_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(recollect_cmds.ConfirmDialog, "ask", staticmethod(lambda *a, **k: calls.append(("ask", a, k)) or k["buttons"][0]))
    monkeypatch.setattr(recollect_cmds.Recollect, "forget", staticmethod(lambda **kw: calls.append(("forget", kw)) or 1))
    monkeypatch.setattr(recollect_cmds.Recollect, "reset", staticmethod(lambda **kw: calls.append(("reset", kw)) or 1))
    monkeypatch.setattr(recollect_cmds.Recollect, "rescan", staticmethod(lambda **kw: calls.append(("rescan", kw)) or 1))
    return calls


def _register_window(database_name):
    UI.register_instance("MainWindow", SimpleNamespace(database_name=database_name))


def test_folder_recollect_uses_the_database_the_context_names(recollect_calls, tmp_path):
    _register_window("window_db")

    recollect_cmds.folder_forget(_ctx(path=str(tmp_path), database_name="panel_db"))

    assert [call[1]["db_scope"] for call in recollect_calls if call[0] == "forget"] == ["panel_db"]


def test_recollect_falls_back_to_the_window_database(recollect_calls, tmp_path):
    _register_window("window_db")

    recollect_cmds.folder_forget(_ctx(path=str(tmp_path)))

    assert [call[1]["db_scope"] for call in recollect_calls if call[0] == "forget"] == ["window_db"]


def test_folder_rescan_sends_the_folder_without_asking(recollect_calls, tmp_path):
    recollect_cmds.folder_rescan(_ctx(path=str(tmp_path), database_name="panel_db"))

    assert recollect_calls == [("rescan", {"db_scope": "panel_db", "prefixes": [normalize_path(str(tmp_path))]})]


def test_database_rescan(recollect_calls):
    _register_window("window_db")

    recollect_cmds.db_rescan(_ctx())
    recollect_cmds.all_db_rescan(_ctx())

    assert recollect_calls == [("rescan", {"db_scope": "window_db", "prefixes": None}), ("rescan", {"db_scope": "*", "prefixes": None})]


class NoSelectionPanel(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self):
        super().__init__()
        self.init_command_binding("Mapping")

    def extend_context(self, ctx, cmd, event=None, key=None, source=None):
        return {}


@pytest.fixture
def notices():
    infos = []
    Notifier.on_info.connect(infos.append)
    yield infos
    Notifier.on_info.disconnect(infos.append)


@pytest.mark.parametrize(
    ("command_id", "args"),
    [
        ("file.recollect.files.reset_prefix", {"prefix": "exif"}),
        ("file.recollect.files.reset_all", {}),
        ("file.recollect.files.forget", {}),
        ("file.recollect.folder.rescan", {}),
        ("file.recollect.folder.reset_prefix", {"prefix": "exif"}),
        ("file.recollect.folder.reset_all", {}),
        ("file.recollect.folder.forget", {}),
    ],
)
def test_recollecting_a_selection_without_one_only_says_so(qtbot, monkeypatch, tmp_path, recollect_calls, notices, command_id, args):
    monkeypatch.setattr(CommandOptionStore, "_instance", None)
    monkeypatch.setattr(CommandOptionStore, "_default_path", None)
    CommandOptionStore.configure(tmp_path / "command_options.json")
    monkeypatch.setattr(recollect_cmds.collector_resolver, "names", lambda: ["exif"])
    FileRecollectCommands.register()
    _register_window("window_db")
    panel = NoSelectionPanel()
    qtbot.addWidget(panel)

    panel.exec_command(CommandPayload(command_id, args), source="key")

    assert recollect_calls == []
    assert notices == ["No files selected"]
