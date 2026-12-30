from unittest.mock import MagicMock, patch

import pytest
from wafer.app.lifecycle import CloseReason
from wafer.builtins.commands import window as window_commands
from wafer.qt.commands.command.core import CommandVisibility


class _Ctx:
    def __init__(self, **instances):
        self._instances = dict(instances)

    def get_instance(self, name):
        return self._instances.get(name)


class TestCloseAll:
    def test_delegates_to_tray_when_tray_instance_present(self):
        tray = MagicMock()
        window_commands.close_all(_Ctx(Tray=tray))
        tray.close_all.assert_called_once_with()

    def test_sends_quit_all_to_tray_when_tray_process_exists(self):
        win = MagicMock()
        with patch.object(window_commands.AppProcess, "get_by_args_subset", return_value=[object()]) as sub, patch.object(window_commands.AppProcess, "force_close_all") as force:
            window_commands.close_all(_Ctx(MainWindow=win))

        sub.assert_called_once_with("--tray")
        win._node.send.assert_called_once_with("app.quit_all", dst="tray")
        force.assert_not_called()
        win.close.assert_not_called()

    def test_force_closes_when_tray_process_missing(self):
        win = MagicMock()
        with patch.object(window_commands.AppProcess, "get_by_args_subset", return_value=[]), patch.object(window_commands.AppProcess, "force_close_all") as force:
            window_commands.close_all(_Ctx(MainWindow=win))

        force.assert_called_once_with()
        assert win._close_reason == CloseReason.SHUTDOWN
        win.close.assert_called_once_with()
        win._node.send.assert_not_called()

    def test_noop_without_window_or_tray(self):
        window_commands.close_all(_Ctx())


class TestRestartAllFromTray:
    def test_uses_the_shutdown_path_instead_of_terminating_itself(self, monkeypatch):
        monkeypatch.setattr("wafer.plugin.settings.PluginSettings.clear_restart_scope", lambda self: None)
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands.AppProcess, "terminate_cmd", staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("the Tray must not terminate itself"))))

        tray = MagicMock()
        window_commands.restart_all(_Ctx(Tray=tray))

        tray.restart_all.assert_called_once_with()


class TestRestartAllPendingInstall:
    def _patch_common(self, monkeypatch, store, *, pending):
        monkeypatch.setattr(window_commands, "WorkspaceStore", MagicMock(instance=staticmethod(lambda: store)))
        monkeypatch.setattr("wafer.plugin.settings.PluginSettings.clear_restart_scope", lambda self: None)
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: pending)
        monkeypatch.setattr(window_commands, "get_plugin_dir", lambda: "/ext")
        monkeypatch.setattr(window_commands, "Notifier", MagicMock())

    def test_pending_delegates_to_tray_instance(self, monkeypatch):
        store = MagicMock()
        store.open_slot_ids.return_value = ["s1", "s2"]
        self._patch_common(monkeypatch, store, pending=True)
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: (_ for _ in ()).throw(AssertionError("should not force close"))))
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: (_ for _ in ()).throw(AssertionError("should not spawn"))))

        tray = MagicMock()
        win = MagicMock()
        window_commands.restart_all(_Ctx(Tray=tray, MainWindow=win))

        store.set_restore_slot_ids.assert_called_once_with(["s1", "s2"])
        tray.restart_all.assert_called_once_with()
        win.close.assert_not_called()

    def test_pending_delegates_to_tray_via_ipc(self, monkeypatch):
        store = MagicMock()
        store.open_slot_ids.return_value = ["s1"]
        self._patch_common(monkeypatch, store, pending=True)
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: [object()]))
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: (_ for _ in ()).throw(AssertionError("should not force close"))))

        win = MagicMock()
        window_commands.restart_all(_Ctx(MainWindow=win))

        store.set_restore_slot_ids.assert_called_once_with(["s1"])
        win._node.send.assert_called_once_with("app.restart_all", dst="tray")
        win.close.assert_not_called()

    def test_pending_force_terminates_when_tray_unreachable(self, monkeypatch):
        store = MagicMock()
        store.open_slot_ids.return_value = ["s1", "s2"]
        self._patch_common(monkeypatch, store, pending=True)
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: []))

        calls = []
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: calls.append("force")))
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: calls.append(("new_main", a))))

        win = MagicMock()
        window_commands.restart_all(_Ctx(MainWindow=win))

        store.set_restore_slot_ids.assert_called_once_with(["s1", "s2"])
        assert calls == ["force", ("new_main", ())]
        assert win._close_reason == CloseReason.SHUTDOWN
        win.close.assert_called_once_with()
        win.close_by_restart.assert_not_called()

    def test_force_path_releases_the_workspace_before_spawning_the_root(self, monkeypatch):
        store = MagicMock()
        store.open_slot_ids.return_value = ["s1"]
        self._patch_common(monkeypatch, store, pending=True)
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: []))

        calls = []
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: calls.append("force")))
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: calls.append(("new_main", a))))

        win = MagicMock()
        win.release_workspace.side_effect = lambda: calls.append("release")
        win.close.side_effect = lambda: calls.append("close")
        window_commands.restart_all(_Ctx(MainWindow=win))

        assert calls == ["force", "release", ("new_main", ()), "close"]

    def test_no_pending_uses_system_restart(self, monkeypatch):
        store = MagicMock()
        monkeypatch.setattr(window_commands, "WorkspaceStore", MagicMock(instance=staticmethod(lambda: store)))
        monkeypatch.setattr("wafer.plugin.settings.PluginSettings.clear_restart_scope", lambda self: None)
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: (_ for _ in ()).throw(AssertionError("should not force close"))))

        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: False))
        replaced = []
        monkeypatch.setattr(window_commands, "replace_webui", lambda: replaced.append(True))

        win = MagicMock()
        window_commands.restart_all(_Ctx(MainWindow=win))

        win._perform_system_restart.assert_called_once_with(include_self=True)
        win.close_by_restart.assert_called_once_with()
        assert replaced == []

    def test_no_pending_restarts_an_open_webui_after_the_tray(self, monkeypatch):
        monkeypatch.setattr("wafer.plugin.settings.PluginSettings.clear_restart_scope", lambda self: None)
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: True))

        order = MagicMock()
        monkeypatch.setattr(window_commands, "replace_webui", order.replace_webui)
        window_commands.restart_all(_Ctx(MainWindow=order.win))

        assert [name for name, _, _ in order.mock_calls if "__" not in name] == ["win._perform_system_restart", "replace_webui", "win.close_by_restart"]

    def test_no_pending_leaves_a_headless_webui_running(self, monkeypatch):
        monkeypatch.setattr("wafer.plugin.settings.PluginSettings.clear_restart_scope", lambda self: None)
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: True))
        monkeypatch.setattr(window_commands.WebUILock, "runs_headless", staticmethod(lambda: True))
        replaced = []
        monkeypatch.setattr(window_commands, "replace_webui", lambda: replaced.append(True))

        win = MagicMock()
        window_commands.restart_all(_Ctx(MainWindow=win))

        win._perform_system_restart.assert_called_once_with(include_self=True)
        assert replaced == []


class TestWebUI:
    def test_close_all_delegates_to_tray_via_ipc(self, monkeypatch):
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: [object()]))
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: (_ for _ in ()).throw(AssertionError("should not force close"))))

        webui = MagicMock()
        window_commands.close_all(_Ctx(WebUIWindow=webui))

        webui._node.send.assert_called_once_with("app.quit_all", dst="tray")
        webui.close.assert_not_called()

    def test_restart_all_force_path_leaves_the_record_to_the_broker(self, monkeypatch):
        store = MagicMock()
        monkeypatch.setattr(window_commands, "WorkspaceStore", MagicMock(instance=staticmethod(lambda: store)))
        monkeypatch.setattr("wafer.plugin.settings.PluginSettings.clear_restart_scope", lambda self: None)
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands, "get_plugin_dir", lambda: "/ext")
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: [object()] if a and a[0] == "--webui" else []))

        calls = []
        monkeypatch.setattr(window_commands.AppProcess, "force_close_all", staticmethod(lambda: calls.append("force")))
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: calls.append(("new_main", a))))

        webui = MagicMock()
        window_commands.restart_all(_Ctx(WebUIWindow=webui))

        store.record_windows.assert_not_called()
        assert calls == ["force", ("new_main", ())]
        webui.close.assert_called_once_with()

    def _notices(self, monkeypatch):
        notices = []
        monkeypatch.setattr(window_commands.Notifier, "info", staticmethod(lambda text, **_kw: notices.append(text)))
        return notices

    def test_start_webui_spawns_without_a_browser_when_not_running(self, monkeypatch):
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: False))
        monkeypatch.setattr(window_commands.webbrowser, "open", lambda url: (_ for _ in ()).throw(AssertionError("should not open a browser")))
        spawned = []
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: spawned.append(a)))
        self._notices(monkeypatch)

        window_commands.start_webui()

        assert spawned == [("--webui",)]

    def test_start_webui_raises_the_running_window_instead_of_spawning(self, monkeypatch):
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: True))
        monkeypatch.setattr(window_commands.WebUILock, "runs_headless", staticmethod(lambda: False))
        activated = []
        monkeypatch.setattr(window_commands, "activate_webui_window", lambda: activated.append(True) or True)
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: (_ for _ in ()).throw(AssertionError("should not spawn"))))
        notices = self._notices(monkeypatch)

        window_commands.start_webui()

        assert activated == [True]
        assert notices == []

    def test_start_webui_tells_a_headless_webui_is_already_running(self, monkeypatch):
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: True))
        monkeypatch.setattr(window_commands.WebUILock, "runs_headless", staticmethod(lambda: True))
        monkeypatch.setattr(window_commands, "activate_webui_window", lambda: True)
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: (_ for _ in ()).throw(AssertionError("should not spawn"))))
        notices = self._notices(monkeypatch)

        window_commands.start_webui()

        assert len(notices) == 1

    def test_open_webui_browser_opens_the_running_url(self, monkeypatch):
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: True))
        monkeypatch.setattr("wafer.app.webui.state.read_url", lambda: "http://127.0.0.1:8787")
        opened = []
        monkeypatch.setattr(window_commands.webbrowser, "open", lambda url: opened.append(url))

        window_commands.open_webui_browser()

        assert opened == ["http://127.0.0.1:8787"]

    def test_open_webui_browser_only_tells_when_not_running(self, monkeypatch):
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: False))
        monkeypatch.setattr("wafer.app.webui.state.read_url", lambda: "http://127.0.0.1:8787")
        monkeypatch.setattr(window_commands.webbrowser, "open", lambda url: (_ for _ in ()).throw(AssertionError("should not open a browser")))
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: (_ for _ in ()).throw(AssertionError("should not spawn"))))
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: []))
        notices = self._notices(monkeypatch)

        window_commands.open_webui_browser()

        assert notices == ["WebUI is not running"]

    @pytest.mark.parametrize(("locked", "processes"), [(True, []), (False, [object()])])
    def test_open_webui_browser_tells_that_the_webui_is_starting(self, monkeypatch, locked, processes):
        monkeypatch.setattr(window_commands.WebUILock, "is_open", classmethod(lambda cls: locked))
        monkeypatch.setattr("wafer.app.webui.state.read_url", lambda: "")
        monkeypatch.setattr(window_commands.webbrowser, "open", lambda url: (_ for _ in ()).throw(AssertionError("should not open a browser")))
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: processes))
        notices = self._notices(monkeypatch)

        window_commands.open_webui_browser()

        assert notices == ["WebUI is starting"]


class TestWindowRestartCommands:
    def test_restart_tray_calls_process(self, monkeypatch):
        calls = []
        monkeypatch.setattr("wafer.builtins.commands.window.installer_queue.has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(
            "wafer.builtins.commands.window.AppProcess",
            type(
                "",
                (),
                {
                    "tray_pid": staticmethod(lambda: None),
                    "terminate_cmd": staticmethod(lambda *a, **kw: calls.append(("terminate", a))),
                    "new_main": staticmethod(lambda *a: calls.append(("new_main", a))),
                },
            )(),
        )
        window_commands.restart_tray(_Ctx())
        assert ("terminate", ("--tray",)) in calls
        assert ("new_main", ("--tray",)) in calls

    def test_restart_tray_terminates_the_lock_owner_without_scanning_processes(self, monkeypatch):
        calls = []
        no_scan = staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not scan every process")))
        monkeypatch.setattr(window_commands.installer_queue, "has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands.AppProcess, "tray_pid", staticmethod(lambda: 4321))
        monkeypatch.setattr(window_commands.AppProcess, "terminate_cmd", no_scan)
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", no_scan)
        monkeypatch.setattr(window_commands.psutil, "Process", lambda pid: ("proc", pid))
        monkeypatch.setattr(window_commands.AppProcess, "terminate_and_wait", staticmethod(lambda procs: calls.append(("terminate", procs))))
        monkeypatch.setattr(window_commands.AppProcess, "new_main", staticmethod(lambda *a: calls.append(("new_main", a))))

        window_commands.restart_tray(_Ctx())

        assert calls == [("terminate", [("proc", 4321)]), ("new_main", ("--tray",))]

    def test_close_all_sends_to_the_lock_owner_without_scanning_processes(self, monkeypatch):
        monkeypatch.setattr(window_commands.AppProcess, "tray_pid", staticmethod(lambda: 4321))
        monkeypatch.setattr(window_commands.AppProcess, "get_by_args_subset", staticmethod(lambda *a: (_ for _ in ()).throw(AssertionError("must not scan every process"))))

        win = MagicMock()
        window_commands.close_all(_Ctx(MainWindow=win))

        win._node.send.assert_called_once_with("app.quit_all", dst="tray")

    def test_restart_tray_from_the_tray_does_not_terminate_itself(self, monkeypatch):
        monkeypatch.setattr("wafer.builtins.commands.window.installer_queue.has_pending_queue", lambda _dir: False)
        monkeypatch.setattr(window_commands.AppProcess, "terminate_cmd", staticmethod(lambda *a, **k: (_ for _ in ()).throw(AssertionError("the Tray must not terminate itself"))))

        tray = MagicMock()
        window_commands.restart_tray(_Ctx(Tray=tray))

        tray.restart_self.assert_called_once_with()


def _debug_open_visibility():
    return next(c for c in window_commands.WindowRestartCommands.commands() if getattr(c, "path", None) == "debug.open").visibility


def test_open_debug_private_without_debug_dir(tmp_path):
    with patch.object(window_commands, "get_app_root_dir", return_value=tmp_path), patch.object(window_commands, "current_profile", return_value=None):
        assert _debug_open_visibility() is CommandVisibility.PRIVATE


def test_open_debug_private_in_profile(tmp_path):
    (tmp_path / "debug").mkdir()
    (tmp_path / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    with patch.object(window_commands, "get_app_root_dir", return_value=tmp_path), patch.object(window_commands, "current_profile", return_value="debug-x"):
        assert _debug_open_visibility() is CommandVisibility.PRIVATE


def test_open_debug_shown_and_spawns_launch(tmp_path):
    (tmp_path / "debug").mkdir()
    (tmp_path / "debug" / "profile_setup.py").write_text("", encoding="utf-8")
    with patch.object(window_commands, "get_app_root_dir", return_value=tmp_path), patch.object(window_commands, "current_profile", return_value=None):
        assert _debug_open_visibility() is CommandVisibility.NORMAL
        with patch.object(window_commands.AppProcess, "base_command", return_value=["py.exe", "main.py"]), patch.object(window_commands.AppProcess, "spawn") as spawn, patch.object(window_commands.Notifier, "info") as info:
            window_commands.open_debug(None)
    spawn.assert_called_once_with(["py.exe", "-m", "debug.profile_setup", "--profile", "debug-tools", "launch", "--checkout", str(tmp_path)], cwd=tmp_path)
    info.assert_called_once()
