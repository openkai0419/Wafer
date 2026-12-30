import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6 import QtWidgets

from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.bridge import UI, Command
from wafer.qt.commands.command.context import CommandContext, Lazy
from wafer.builtins.commands import file as file_mod
from wafer.builtins.commands.file import FileCommands
from wafer.core.platform.path_utils import get_os_new_folder_name
from wafer.core.common.virtual_paths import build_virtual_path


@pytest.fixture(autouse=True)
def _no_registered_instances(monkeypatch):
    monkeypatch.setattr(InstanceRegistry, "_instance", InstanceRegistry())


def _context(**values):
    return CommandContext.create(None, "*", extras={k: v for k, v in values.items() if v is not None})


def _ctx(path=None, paths=None, source=None, sources=None):
    if sources is None:
        sources = list(paths) if paths is not None else [path] if path is not None else None
    return _context(path=path, paths=list(paths) if paths else None, source=path if source is None else source, sources=sources)


def _path_only_ctx(path=None, paths=None):
    return _context(path=path, paths=list(paths) if paths else None)


def test_delete_files_cancel_does_not_delete(tmp_path, monkeypatch, qtbot):
    p = tmp_path / "a.txt"
    p.write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        file_mod.ThumbnailConfirmDialog,
        "exec",
        lambda self: setattr(self, "result_text", "Cancel"),
    )
    file_mod.delete_files(_ctx(path=str(p)))
    assert p.exists()


def test_file_commands_strict_source_required():
    logical = build_virtual_path("C:/data/archive.zip", "folder/image.png")

    assert file_mod._ctx_sources(_path_only_ctx()) == []
    assert file_mod._ctx_source(_path_only_ctx(path=logical)) is None


def test_file_commands_uses_explicit_source():
    assert file_mod._ctx_source(_ctx(source="C:/data/archive.zip")) == "C:/data/archive.zip"
    assert file_mod._ctx_sources(_ctx(source="C:/data/archive.zip")) == ["C:/data/archive.zip"]


def test_file_commands_reject_virtual_source():
    logical = build_virtual_path("C:/data/archive.zip", "folder/image.png")

    assert file_mod._ctx_source(_ctx(source=logical)) is None
    assert file_mod._ctx_sources(_ctx(sources=[logical])) == []


VIRTUAL = build_virtual_path("C:/data/archive.zip", "folder/image.png")


@pytest.mark.parametrize(
    ("extras", "paths", "path"),
    [
        ({"paths": ["F:/a", "F:/b", "F:/a"], "path": "F:/z"}, ["F:/a", "F:/b"], "F:/z"),
        ({"paths": ["F:/a", None, ""]}, ["F:/a"], "F:/a"),
        ({"paths": [], "path": "F:/z"}, ["F:/z"], "F:/z"),
        ({"paths": ("F:/a",), "path": "F:/z"}, ["F:/z"], "F:/z"),
        ({"paths": [None], "path": "F:/z"}, [], "F:/z"),
        ({"paths": Lazy(lambda: ["F:/a", "F:/b"])}, ["F:/a", "F:/b"], "F:/a"),
        ({"paths": ["F:/a", "F:/b"]}, ["F:/a", "F:/b"], "F:/a"),
        ({}, [], None),
    ],
)
def test_file_commands_read_paths_from_the_context(extras, paths, path):
    ctx = _context(**extras)
    assert ctx.paths() == paths
    assert file_mod._ctx_path(ctx) == path


@pytest.mark.parametrize(
    ("extras", "sources", "source"),
    [
        ({"sources": ["C:/a", "C:/b", "C:/a"], "source": "C:/z"}, ["C:/a", "C:/b"], "C:/z"),
        ({"sources": ["C:/a", VIRTUAL, None, ""]}, ["C:/a"], None),
        ({"sources": [], "source": "C:/z"}, ["C:/z"], "C:/z"),
        ({"sources": ("C:/a",), "source": "C:/z"}, ["C:/z"], "C:/z"),
        ({"sources": Lazy(lambda: ["C:/a", "C:/b"]), "source": "C:/b"}, ["C:/a", "C:/b"], "C:/b"),
        ({"source": VIRTUAL}, [], None),
        ({"sources": [VIRTUAL]}, [], None),
        ({"path": "C:/a", "paths": ["C:/a"]}, [], None),
    ],
)
def test_file_commands_read_sources_from_the_context(extras, sources, source):
    ctx = _context(**extras)
    assert file_mod._ctx_sources(ctx) == sources
    assert file_mod._ctx_source(ctx) == source


VIRTUALS = [build_virtual_path("C:/data/archive.zip", f"image{i}.png") for i in range(5)]
MUST_TARGET = "(file ops must target source files)"
NOT_PROVIDED = "[file_cmd] context did not provide 'source'/'sources'; file operation skipped. UI must populate source via extend_context()."


@pytest.mark.parametrize(
    ("extras", "warnings"),
    [
        ({"source": VIRTUAL}, [f"[file_cmd] virtual source rejected: {VIRTUAL} {MUST_TARGET}"]),
        ({"sources": [VIRTUAL]}, [f"[file_cmd] virtual source rejected: {VIRTUAL} {MUST_TARGET}"]),
        ({"sources": ["C:/a", *VIRTUALS[:2]]}, [f"[file_cmd] virtual sources rejected: {VIRTUALS[0]}, {VIRTUALS[1]} {MUST_TARGET}"]),
        ({"sources": VIRTUALS[:3]}, [f"[file_cmd] virtual sources rejected: {VIRTUALS[0]}, {VIRTUALS[1]}, {VIRTUALS[2]} {MUST_TARGET}"]),
        ({"sources": VIRTUALS}, [f"[file_cmd] virtual sources rejected: {VIRTUALS[0]}, {VIRTUALS[1]}, {VIRTUALS[2]} and 2 more {MUST_TARGET}"]),
        ({"sources": [None]}, []),
        ({"sources": [None, ""], "source": "C:/z"}, []),
        ({"sources": []}, [NOT_PROVIDED]),
        ({"sources": ("C:/a",)}, [NOT_PROVIDED]),
        ({}, [NOT_PROVIDED]),
        ({"sources": ["C:/a"]}, []),
    ],
)
def test_copy_path_explains_what_it_skipped(qtbot, monkeypatch, extras, warnings):
    logged = []
    monkeypatch.setattr(file_mod.AppLogger, "warning", lambda msg, *a, **k: logged.append(msg))

    file_mod.copy_path(_context(**extras))

    assert logged == warnings


def test_copy_path_copies_each_selected_source_once(qtbot):
    from PySide6 import QtGui

    file_mod.copy_path(_context(sources=["C:/a", "C:/b", "C:/a"], source="C:/b"))
    assert QtGui.QGuiApplication.clipboard().text() == '["C:/a", "C:/b"]'


def _record_opened_urls(monkeypatch):
    from PySide6 import QtGui

    opened = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toLocalFile())))
    return opened


def test_open_file_opens_the_source_with_the_default_app(monkeypatch):
    opened = _record_opened_urls(monkeypatch)
    file_mod.open_file(_ctx(source="C:/data/a.png"))
    assert opened == ["C:/data/a.png"]


def test_open_file_skips_virtual_and_missing_sources(monkeypatch):
    opened = _record_opened_urls(monkeypatch)
    file_mod.open_file(_ctx(source=build_virtual_path("C:/data/archive.zip", "image.png")))
    file_mod.open_file(_path_only_ctx(path="C:/data/a.png"))
    assert opened == []


def _wait_file_cmd_pool(qtbot):
    assert file_mod._file_cmd_pool.pool.waitForDone(5000)
    qtbot.wait(50)


def test_delete_files_keeps_the_file_when_trash_fails(tmp_path, monkeypatch, qtbot):
    p = tmp_path / "a.txt"
    p.write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        file_mod.ThumbnailConfirmDialog,
        "exec",
        lambda self: setattr(self, "result_text", "Delete"),
    )
    dummy = SimpleNamespace(send2trash=lambda *_a, **_k: (_ for _ in ()).throw(OSError("boom")))
    monkeypatch.setitem(sys.modules, "send2trash", dummy)
    warnings: list = []
    monkeypatch.setattr(file_mod.Notifier, "warning", lambda message, source=None, **kw: warnings.append(message))
    file_mod.delete_files(_ctx(path=str(p)))
    _wait_file_cmd_pool(qtbot)
    assert p.exists()
    assert warnings == ["Delete failed: a.txt"]


def test_delete_failure_is_reported_on_the_panel_that_started_the_delete(tmp_path, monkeypatch, qtbot):
    p = tmp_path / "a.txt"
    p.write_text("x", encoding="utf-8")
    window = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(window)
    panels = {}
    for name in ("GridViewer", "MetaViewer"):
        panel = QtWidgets.QWidget()
        panel.setProperty("layout_panel_name", name)
        QtWidgets.QVBoxLayout(panel).addWidget(QtWidgets.QLineEdit())
        layout.addWidget(panel)
        panels[name] = panel
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)

    def focus(panel):
        editor = panel.findChild(QtWidgets.QLineEdit)
        window.activateWindow()
        editor.setFocus()
        qtbot.waitUntil(lambda: QtWidgets.QApplication.focusWidget() is editor, timeout=3000)

    def confirm_while_focus_moves(dialog):
        focus(panels["MetaViewer"])
        dialog.result_text = "Delete"

    focus(panels["GridViewer"])
    monkeypatch.setattr(file_mod.ThumbnailConfirmDialog, "exec", confirm_while_focus_moves)
    dummy = SimpleNamespace(send2trash=lambda *_a, **_k: (_ for _ in ()).throw(OSError("boom")))
    monkeypatch.setitem(sys.modules, "send2trash", dummy)
    reported: list = []
    monkeypatch.setattr(file_mod.Notifier, "warning", lambda message, source=None, **kw: reported.append((message, source)))

    file_mod.delete_files(_ctx(path=str(p)))
    _wait_file_cmd_pool(qtbot)

    assert reported == [("Delete failed: a.txt", panels["GridViewer"])]
    window.close()


def test_delete_files_runs_delete_to_trash_off_the_main_thread(tmp_path, monkeypatch, qtbot):
    import threading

    p = tmp_path / "a.txt"
    p.write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        file_mod.ThumbnailConfirmDialog,
        "exec",
        lambda self: setattr(self, "result_text", "Delete"),
    )
    from wafer.core.platform.file_operations import OperationResult

    calls: list = []

    def fake_delete(paths):
        calls.append((list(paths), threading.current_thread()))
        return [OperationResult(action="delete", src=str(p), dst="", status="ok")]

    monkeypatch.setattr(file_mod, "delete_to_trash", fake_delete)
    file_mod.delete_files(_ctx(path=str(p)))
    _wait_file_cmd_pool(qtbot)
    assert calls and calls[0][0] == [str(p)]
    assert calls[0][1] is not threading.main_thread()


def test_count_delete_targets_stops_when_cancelled(tmp_path):
    from wafer.qt.common.dispatcher import CancelToken

    folder = tmp_path / "folder"
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("x", encoding="utf-8")
    (folder / "sub" / "b.txt").write_text("x", encoding="utf-8")
    (tmp_path / "c.txt").write_text("x", encoding="utf-8")

    assert file_mod._count_delete_targets([str(folder), str(tmp_path / "c.txt")], CancelToken()) == (3, True)
    assert file_mod._count_delete_targets([str(tmp_path / "c.txt")], CancelToken()) == (1, False)
    cancelled = CancelToken()
    cancelled.cancel()
    assert file_mod._count_delete_targets([str(folder)], cancelled) is None


def test_confirm_delete_cancels_counting_when_the_dialog_closes(tmp_path, monkeypatch):
    tokens: list = []

    class RecordingToken(file_mod.CancelToken):
        def __init__(self):
            super().__init__()
            tokens.append(self)

    monkeypatch.setattr(file_mod, "CancelToken", RecordingToken)
    monkeypatch.setattr(
        file_mod.ThumbnailConfirmDialog,
        "exec",
        lambda self: setattr(self, "result_text", "Cancel"),
    )
    assert file_mod._confirm_delete(_ctx(path=str(tmp_path)), [str(tmp_path)]) is False
    assert tokens and tokens[0].is_cancelled()


def test_show_in_explorer_ignores_missing_path():
    file_mod.show_in_explorer(_ctx(path="Z:/__missing__"))


def test_make_new_folder_here_creates_folder(tmp_path):
    folder = file_mod.make_new_folder_here(_ctx(path=str(tmp_path)))
    assert folder is not None
    assert (tmp_path / get_os_new_folder_name()).exists()


def test_make_new_folder_here_unique_names(tmp_path):
    name = get_os_new_folder_name()
    (tmp_path / name).mkdir()
    folder = file_mod.make_new_folder_here(_ctx(path=str(tmp_path)))
    assert folder is not None
    assert (tmp_path / f"{name} (2)").exists()


def test_make_new_folder_here_with_file_path(tmp_path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("x", encoding="utf-8")
    folder = file_mod.make_new_folder_here(_ctx(path=str(file_path)))
    assert folder is not None
    assert (tmp_path / get_os_new_folder_name()).exists()


def test_rename_file_success(tmp_path, monkeypatch):
    f = tmp_path / "old.txt"
    f.write_text("hi", encoding="utf-8")
    from wafer.qt.widgets import dialogs as _dlg_mod

    monkeypatch.setattr(
        _dlg_mod.InputDialog,
        "get_text",
        staticmethod(lambda *a, **k: "new.txt"),
    )
    file_mod.rename_file(_ctx(path=str(f)))
    assert not f.exists()
    assert (tmp_path / "new.txt").exists()


def test_rename_file_tells_the_user_the_new_name(tmp_path, monkeypatch):
    f = tmp_path / "old.txt"
    f.write_text("hi", encoding="utf-8")
    from wafer.qt.widgets import dialogs as _dlg_mod

    shown = []
    monkeypatch.setattr(file_mod.Notifier, "info", shown.append)
    monkeypatch.setattr(_dlg_mod.InputDialog, "get_text", staticmethod(lambda *a, **k: "new.txt"))
    file_mod.rename_file(_ctx(path=str(f)))
    assert shown == ["Renamed: old.txt → new.txt"]


def _window_ctx(window, **kwargs):
    UI.register_instance("MainWindow", window)
    return _ctx(**kwargs)


@pytest.mark.parametrize("command", ["batch_rename", "batch_rename_add", "batch_rename_remove"])
def test_batch_rename_without_files_tells_the_user(command, monkeypatch):
    shown = []
    monkeypatch.setattr(file_mod.Notifier, "info", shown.append)
    window = MagicMock()
    getattr(file_mod, command)(_window_ctx(window))
    assert shown == ["No files selected"]
    window._layout_manager.ensure_panel_visible.assert_not_called()


def test_rename_file_cancel(tmp_path, monkeypatch):
    f = tmp_path / "old.txt"
    f.write_text("hi", encoding="utf-8")
    from wafer.qt.widgets import dialogs as _dlg_mod

    monkeypatch.setattr(
        _dlg_mod.InputDialog,
        "get_text",
        staticmethod(lambda *a, **k: None),
    )
    file_mod.rename_file(_ctx(path=str(f)))
    assert f.exists()


def test_rename_file_same_name(tmp_path, monkeypatch):
    f = tmp_path / "old.txt"
    f.write_text("hi", encoding="utf-8")
    from wafer.qt.widgets import dialogs as _dlg_mod

    monkeypatch.setattr(
        _dlg_mod.InputDialog,
        "get_text",
        staticmethod(lambda *a, **k: "old.txt"),
    )
    file_mod.rename_file(_ctx(path=str(f)))
    assert f.exists()


def test_rename_file_conflict(tmp_path, monkeypatch):
    f = tmp_path / "old.txt"
    f.write_text("hi", encoding="utf-8")
    (tmp_path / "taken.txt").write_text("x", encoding="utf-8")
    from wafer.qt.widgets import dialogs as _dlg_mod

    monkeypatch.setattr(
        _dlg_mod.InputDialog,
        "get_text",
        staticmethod(lambda *a, **k: "taken.txt"),
    )
    from wafer.core.platform.file_operations import OperationResult

    monkeypatch.setattr(
        file_mod,
        "rename_files_with_ui",
        lambda renames, **kw: [OperationResult(action="skip", src=str(f), dst="", status="skipped")],
    )
    file_mod.rename_file(_ctx(path=str(f)))
    assert f.exists()


def test_rename_file_invalid_name(tmp_path, monkeypatch):
    f = tmp_path / "old.txt"
    f.write_text("hi", encoding="utf-8")
    from wafer.qt.widgets import dialogs as _dlg_mod

    monkeypatch.setattr(
        _dlg_mod.InputDialog,
        "get_text",
        staticmethod(lambda *a, **k: "bad<name>.txt"),
    )
    file_mod.rename_file(_ctx(path=str(f)))
    assert f.exists()


def test_rename_file_no_path():
    file_mod.rename_file(_ctx())


def test_make_new_folder_here_custom_name(tmp_path):
    folder = file_mod.make_new_folder_here(_ctx(path=str(tmp_path)), folder_name="MyFolder")
    assert folder is not None
    assert (tmp_path / "MyFolder").exists()


def test_make_new_folder_here_returns_none_without_path():
    result = file_mod.make_new_folder_here(_ctx(path=None))
    assert result is None


def test_make_new_folder_here_requires_source(tmp_path):
    result = file_mod.make_new_folder_here(_path_only_ctx(path=str(tmp_path)))
    assert result is None
    assert list(tmp_path.iterdir()) == []


def test_paste_here_requires_source(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(file_mod, "paste_clipboard_files", lambda *a, **k: called.append((a, k)))

    file_mod.paste_here(_path_only_ctx(path=str(tmp_path)))

    assert called == []


def test_paste_here_rejects_virtual_source(tmp_path, monkeypatch):
    called = []
    logical = build_virtual_path(str(tmp_path / "archive.zip"), "folder/image.png")
    monkeypatch.setattr(file_mod, "paste_clipboard_files", lambda *a, **k: called.append((a, k)))

    file_mod.paste_here(_ctx(source=logical))

    assert called == []


def test_make_new_folder_here_rejects_virtual_source(tmp_path):
    logical = build_virtual_path(str(tmp_path / "archive.zip"), "folder/image.png")

    assert file_mod.make_new_folder_here(_ctx(source=logical)) is None
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def option_store(tmp_path):
    from wafer.qt.commands.command.state import CommandOptionStore

    previous_path = CommandOptionStore._default_path
    store = CommandOptionStore.configure(tmp_path / "opts.json")
    FileCommands.register()
    try:
        yield store
    finally:
        CommandOptionStore._default_path = previous_path
        store._reconfigure(previous_path if previous_path is not None else Path(os.devnull))


def test_open_path_reveals_the_normalized_path():
    window = MagicMock()

    file_mod.open_path(_window_ctx(window), path="f:\\p\\sub\\a.png", select_folder=True, scroll_grid=True, show_viewer=False)

    window.path_revealer.reveal.assert_called_once_with("F:/p/sub/a.png", select_folder=True, scroll_grid=True, show_viewer=False)


def test_open_path_accepts_a_pasted_quoted_path():
    window = MagicMock()

    file_mod.open_path(_window_ctx(window), path=' "f:\\p\\a b.png" \n', select_folder=False, scroll_grid=False, show_viewer=True)

    window.path_revealer.reveal.assert_called_once_with("F:/p/a b.png", select_folder=False, scroll_grid=False, show_viewer=True)


def test_open_path_with_only_quotes_or_spaces_reveals_nothing(monkeypatch):
    window = MagicMock()
    warnings = []
    monkeypatch.setattr(file_mod.Notifier, "warning", staticmethod(lambda message: warnings.append(message)))

    file_mod.open_path(_window_ctx(window), path=' "" ')

    window.path_revealer.reveal.assert_not_called()
    assert warnings == ["No path to open"]


def test_open_path_without_path_asks_for_it(option_store, monkeypatch):
    asked = []
    monkeypatch.setattr(Command, "_show_options_for_required", staticmethod(lambda command_id, *a, **k: asked.append(command_id)))

    Command.invoke("file.open_path")

    assert asked == ["file.open_path"]


def test_open_path_forgets_the_path_but_remembers_the_toggles(option_store, monkeypatch):
    from wafer.qt.commands.command import option_dialog

    class FakeDialog:
        def __init__(self, cls, parent, execute_callback=None, auto_required=False, **kw):
            self.execute_callback = execute_callback

        def exec(self):
            self.execute_callback({"path": "F:/p/a.png", "select_folder": True, "scroll_grid": True, "show_viewer": False})
            return 1

    monkeypatch.setattr(option_dialog, "CommandOptionsDialog", FakeDialog)
    Command.invoke("file.open_path")

    assert Command.get_args("file.open_path") == {"path": "", "select_folder": True, "scroll_grid": True, "show_viewer": False}

    asked = []
    monkeypatch.setattr(Command, "_show_options_for_required", staticmethod(lambda command_id, *a, **k: asked.append(command_id)))
    Command.invoke("file.open_path")

    assert asked == ["file.open_path"]


def test_open_with_sends_the_selected_sources(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(file_mod, "platform_open_with", lambda program, paths: calls.append((program, paths)) or True)
    a, b = str(tmp_path / "a.png"), str(tmp_path / "b.png")

    file_mod.open_with(_ctx(path=a, paths=[a, b]), program="C:/apps/editor.exe")

    assert calls == [("C:/apps/editor.exe", [a, b])]


def test_open_with_tells_the_user_when_it_cannot_start(monkeypatch, tmp_path):
    warnings = []
    monkeypatch.setattr(file_mod, "platform_open_with", lambda program, paths: False)
    monkeypatch.setattr(file_mod.Notifier, "warning", staticmethod(lambda message: warnings.append(message)))

    file_mod.open_with(_ctx(path=str(tmp_path / "a.png")), program="C:/apps/editor.exe")

    assert warnings == ["Could not open with editor.exe"]


def test_open_with_without_program_asks_for_it(option_store, monkeypatch):
    asked = []
    monkeypatch.setattr(Command, "_show_options_for_required", staticmethod(lambda command_id, *a, **k: asked.append(command_id)))

    Command.invoke("file.open_with")

    assert asked == ["file.open_with"]


def test_a_file_opened_from_the_grid_does_not_move_it(followed_grid):
    ctx = followed_grid.context_at(16, path="/img/16.png")

    file_mod.show_file(ctx)

    assert followed_grid.model.path() == "/img/16.png"
    assert followed_grid.position() == 700


def test_a_file_opened_from_another_panel_moves_the_grid(followed_grid):
    ctx = followed_grid.context_at(16, widget=QtWidgets.QWidget(), path="/img/16.png")

    file_mod.show_file(ctx)

    assert followed_grid.model.path() == "/img/16.png"
    assert followed_grid.position() != 700


def test_a_file_opens_without_a_follower(grid_parts):
    ctx = grid_parts.context_at(16, path="/img/16.png")

    file_mod.show_file(ctx)

    assert grid_parts.model.path() == "/img/16.png"
