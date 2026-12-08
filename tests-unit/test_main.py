import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

MAIN = Path(__file__).resolve().parents[1] / "main.py"

ROLE_ARGS = [
    [],
    ["--tray"],
    ["--viewer"],
    ["--webui"],
    ["--indexer", "sample"],
    ["--collector", "sample", "--plugin", "color"],
    ["--parser", "sample", "--plugin", "exif"],
]


@pytest.mark.parametrize("role_args", ROLE_ARGS, ids=lambda args: " ".join(args) or "root")
@pytest.mark.parametrize("profile_first", [True, False], ids=["profile-first", "profile-last"])
def test_parser_accepts_the_profile_with_every_role(role_args, profile_first):
    from main import build_parser

    profile = ["--profile", "debug-x"]
    argv = profile + role_args if profile_first else role_args + profile
    args = build_parser().parse_args(argv)

    assert args.profile == "debug-x"


def test_parser_leaves_the_profile_unset_without_the_option():
    from main import build_parser

    assert build_parser().parse_args(["--tray"]).profile is None


def test_parser_rejects_a_non_debug_profile(capsys):
    from main import build_parser

    with pytest.raises(SystemExit):
        build_parser().parse_args(["--profile", "release", "--tray"])
    assert "--profile" in capsys.readouterr().err


def test_parser_reads_the_equals_form_like_the_runtime():
    from main import build_parser
    from wafer.core.common.profile import profile_from_args

    argv = ["--tray", "--profile=debug-x"]
    assert build_parser().parse_args(argv).profile == "debug-x"
    assert profile_from_args(["main.py", *argv]) == "debug-x"


@pytest.mark.parametrize("argv", [["--prof", "debug-x", "--tray"], ["--tra", "--profile", "debug-x"]])
def test_parser_rejects_abbreviated_options(argv, capsys):
    from main import build_parser

    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)
    assert exc.value.code != 0
    assert "unrecognized arguments" in capsys.readouterr().err


def test_a_repeated_profile_stops_the_process_before_it_starts(tmp_path):
    env = {**os.environ, "WIN_PD_OVERRIDE_LOCAL_APPDATA": str(tmp_path)}
    done = subprocess.run(
        [sys.executable, str(MAIN), "--profile", "debug-x", "--profile", "debug-y", "--version"],
        env=env,
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert done.returncode != 0
    assert "--profile was given more than once" in done.stderr
    assert "Wafer " not in done.stdout


def _run_main(monkeypatch, argv, runtime_profile):
    import main

    errors = []
    started = []
    monkeypatch.setattr(sys, "argv", ["main.py", *argv])
    monkeypatch.setattr(main, "current_profile", lambda: runtime_profile)
    monkeypatch.setattr(main.AppLogger, "error", lambda message, *args, **kwargs: errors.append(message))
    monkeypatch.setattr(main, "_entry_tray", lambda: started.append("tray"))
    return main, errors, started


def test_main_refuses_to_start_when_parser_and_runtime_disagree(monkeypatch):
    main, errors, started = _run_main(monkeypatch, ["--tray", "--profile", "debug-x"], None)

    with pytest.raises(SystemExit) as exc:
        main.main()
    assert exc.value.code != 0
    assert started == []
    assert len(errors) == 1 and "debug-x" in errors[0] and "--profile" in errors[0]


def test_main_starts_when_parser_and_runtime_agree(monkeypatch):
    main, errors, started = _run_main(monkeypatch, ["--tray", "--profile=debug-x"], "debug-x")

    main.main()
    assert started == ["tray"]
    assert errors == []


def test_main_refuses_a_profile_when_the_debug_tools_are_not_shipped(monkeypatch, tmp_path):
    main, errors, started = _run_main(monkeypatch, ["--tray", "--profile", "debug-x"], "debug-x")
    monkeypatch.setattr(main, "get_app_root_dir", lambda: tmp_path)

    with pytest.raises(SystemExit) as exc:
        main.main()
    assert exc.value.code != 0
    assert started == []
    assert len(errors) == 1 and "debug-x" in errors[0] and str(tmp_path / "debug") in errors[0]


def test_main_starts_without_a_profile_when_the_debug_tools_are_not_shipped(monkeypatch, tmp_path):
    main, errors, started = _run_main(monkeypatch, ["--tray"], None)
    monkeypatch.setattr(main, "get_app_root_dir", lambda: tmp_path)

    main.main()
    assert started == ["tray"]
    assert errors == []


def call_names(mock) -> list[str]:
    return [name for name, _, _ in mock.mock_calls]


class TestDirectLaunch:
    def launch(self, restore_ids, *argv):
        store = MagicMock()
        store.get_restore_slot_ids.return_value = restore_ids
        store.get_restore_webui.return_value = False
        order = MagicMock()
        order.claim.return_value = "lock"
        with (
            patch("main._create_app") as create,
            patch("main._wait_install_then_load_plugins", order.wait),
            patch("main._sync_explorer_menu"),
            patch("main.AppProcess"),
            patch("main._entry_viewer") as viewer,
            patch("main._entry_launcher", order.launcher),
            patch("wafer.app.viewer.workspace_launch.claim_workspace", order.claim),
            patch("wafer.app.viewer.workspace_launch.AppProcess") as spawner,
            patch("wafer.core.store.workspace.WorkspaceStore.instance", return_value=store),
            patch("sys.argv", ["main.py", *argv]),
        ):
            from main import main

            main()
        order.create = create
        return create.return_value, viewer, spawner, order

    def test_no_restore_ids_claims_a_new_workspace(self):
        app, viewer, spawner, order = self.launch([])
        order.claim.assert_called_once_with(None)
        viewer.assert_called_once_with(app, lock="lock")
        spawner.new_main.assert_not_called()

    def test_single_restore_id(self):
        app, viewer, spawner, order = self.launch(["s1"])
        order.claim.assert_called_once_with("s1")
        viewer.assert_called_once_with(app, lock="lock")
        spawner.new_main.assert_not_called()

    def test_multiple_restore_ids(self):
        app, viewer, spawner, order = self.launch(["s1", "s2", "Work"])
        viewer.assert_called_once_with(app, lock="lock")
        assert spawner.new_main.call_args_list == [call("--viewer", "--slot", "s2"), call("--viewer", "--slot", "Work")]

    def test_the_first_workspace_is_claimed_before_plugins_load(self):
        _, _, _, order = self.launch(["s1"])
        names = call_names(order)
        assert names.index("claim") < names.index("wait")

    def test_an_open_first_workspace_exits_before_plugins_load_and_brings_the_others_forward(self):
        store = MagicMock()
        store.get_restore_slot_ids.return_value = ["s1", "s2"]
        store.get_restore_webui.return_value = False
        with (
            patch("main._create_app"),
            patch("main._wait_install_then_load_plugins") as wait,
            patch("main._sync_explorer_menu"),
            patch("main.AppProcess"),
            patch("main._entry_viewer") as viewer,
            patch("wafer.app.viewer.workspace_launch.claim_workspace", return_value=None),
            patch("wafer.app.viewer.workspace_launch.AppProcess") as spawner,
            patch("wafer.core.store.workspace.WorkspaceStore.instance", return_value=store),
            patch("sys.argv", ["main.py"]),
        ):
            from main import main

            with pytest.raises(SystemExit) as exited:
                main()
        assert exited.value.code == 0
        wait.assert_not_called()
        viewer.assert_not_called()
        assert spawner.new_main.call_args_list == [call("--viewer", "--slot", "s2")]

    def test_file_path_hands_over_to_the_launcher_without_becoming_a_viewer(self, tmp_path):
        file_path = tmp_path / "a.png"
        file_path.write_bytes(b"x")
        _, viewer, spawner, order = self.launch(["s1", "s2"], str(file_path))
        order.launcher.assert_called_once_with(str(file_path))
        order.create.assert_not_called()
        viewer.assert_not_called()
        order.claim.assert_not_called()
        order.wait.assert_not_called()
        spawner.new_main.assert_not_called()

    def test_folder_path_falls_back_to_a_normal_launch(self, tmp_path):
        app, viewer, spawner, order = self.launch(["s1", "s2"], str(tmp_path))
        order.launcher.assert_not_called()
        order.claim.assert_called_once_with("s1")
        viewer.assert_called_once_with(app, lock="lock")
        assert spawner.new_main.call_args_list == [call("--viewer", "--slot", "s2")]


def test_launcher_shows_the_picker_without_shared_opengl_or_plugins():
    with (
        patch("main._create_app") as create,
        patch("main._ensure_tray_unless_pending"),
        patch("main._sync_explorer_menu"),
        patch("main._load_plugins") as load_plugins,
        patch("main._wait_install_then_load_plugins") as wait_then_load,
        patch("main.setproctitle"),
        patch("wafer.app.viewer.workspace_launch.run_open_path") as open_path,
    ):
        from main import _entry_launcher

        _entry_launcher("C:/a.png")
    create.assert_called_once_with(shared_opengl=False)
    open_path.assert_called_once_with(create.return_value, "C:/a.png")
    load_plugins.assert_not_called()
    wait_then_load.assert_not_called()


@pytest.mark.parametrize("shared_opengl", [True, False])
def test_create_app_shares_opengl_contexts_only_when_asked(shared_opengl):
    with (
        patch("main._enable_shared_opengl_contexts") as enable,
        patch("PySide6.QtWidgets.QApplication"),
        patch("wafer.qt.common.app_icon.get_icon"),
        patch("wafer.qt.common.tooltip.install_instant_tooltips"),
        patch("main.AppLogger.on_uncaught_exception") as on_uncaught,
    ):
        from main import _create_app
        from wafer.qt.widgets.dialogs import show_unexpected_error

        _create_app(shared_opengl=shared_opengl)
    assert enable.called is shared_opengl
    on_uncaught.connect.assert_called_once_with(show_unexpected_error)


class TestTrayStartup:
    @patch("main._entry_tray")
    @patch("main._bootstrap_plugins_for_tray")
    def test_tray_mode_delegates_only_to_entry_tray(self, mock_bootstrap, mock_entry_tray):
        with patch("sys.argv", ["main.py", "--tray"]):
            from main import main

            main()

        mock_entry_tray.assert_called_once_with()
        mock_bootstrap.assert_not_called()

    @patch("main._bootstrap_plugins_for_tray")
    def test_entry_tray_skips_bootstrap_when_lock_exists(self, mock_bootstrap):
        class BusyLock:
            def __enter__(self):
                raise FileExistsError()

            def __exit__(self, exc_type, exc_val, exc_tb):
                return False

        with patch("main.SafeProcessLock", return_value=BusyLock()):
            from main import _entry_tray

            _entry_tray()

        mock_bootstrap.assert_not_called()

    @staticmethod
    def run_entry_tray(restart_requested) -> list:
        order = []

        class HeldLock:
            def __enter__(self):
                order.append("lock")
                return self

            def __exit__(self, exc_type, exc_val, exc_tb):
                order.append("unlock")
                return False

        app = MagicMock()
        app.exec.return_value = 0
        tray = MagicMock()
        tray.restart_requested = restart_requested
        with (
            patch("main.sys.exit", side_effect=SystemExit),
            patch("wafer.app.tray.main_tray.TrayApp", return_value=tray),
            patch("wafer.qt.common.tooltip.install_instant_tooltips"),
            patch("PySide6.QtWidgets.QApplication", side_effect=lambda *_a, **_k: order.append("qapp") or app),
            patch("wafer.qt.common.app_icon.get_icon", return_value=object()),
            patch("main.list_setting_db_names", return_value=[]),
            patch("main.AppProcess.terminate_and_wait"),
            patch("main.AppProcess.get_by_args_subset", side_effect=lambda *_a, **_k: order.append("get_indexers") or []),
            patch("main._bootstrap_plugins_for_tray", side_effect=lambda: order.append("bootstrap")),
            patch("main.SafeProcessLock", return_value=HeldLock()),
            patch("main.AppProcess.new_main", side_effect=lambda *args: order.append(args) if "--tray" in args else None),
        ):
            from main import _entry_tray

            with pytest.raises(SystemExit):
                _entry_tray()
        return order

    def test_entry_tray_bootstraps_inside_the_lock_before_the_qt_app(self):
        order = self.run_entry_tray(restart_requested=False)
        assert order[:4] == ["lock", "bootstrap", "get_indexers", "qapp"]
        assert ("--tray",) not in order

    def test_a_restarting_tray_starts_the_next_one_after_releasing_its_lock(self):
        order = self.run_entry_tray(restart_requested=True)
        assert order.index("unlock") < order.index(("--tray",))


@patch("main.constants.MEMWATCH", False)
@patch("wafer.core.profiling.profiler")
@patch("main.setproctitle")
class TestEntryViewer:
    def test_runs_the_viewer_with_the_claimed_lock_and_open_request(self, _title, _profiler):
        app, lock, request = MagicMock(), MagicMock(), MagicMock()
        with patch("wafer.app.viewer.workspace_launch.run_viewer") as run:
            from main import _entry_viewer

            _entry_viewer(app, lock=lock, open_request=request)

        run.assert_called_once_with(app, lock, open_request=request)

    def test_pick_hands_over_to_the_picker(self, _title, _profiler):
        app = MagicMock()
        with patch("wafer.app.viewer.workspace_launch.run_pick", side_effect=SystemExit) as pick:
            from main import _entry_viewer

            with pytest.raises(SystemExit):
                _entry_viewer(app, pick=True, seed_slot="s1")

        pick.assert_called_once_with(app, "s1")

    @pytest.mark.parametrize("pick", [False, True])
    def test_image_loaders_are_preloaded_before_the_window_opens(self, _title, _profiler, pick):
        order = MagicMock()
        with (
            patch("wafer.plugin.imageloader.handler.image_loader_resolver.preload", order.preload),
            patch("wafer.app.viewer.workspace_launch.run_viewer", order.viewer),
            patch("wafer.app.viewer.workspace_launch.run_pick", order.pick),
        ):
            from main import _entry_viewer

            _entry_viewer(MagicMock(), pick=pick, seed_slot="s1")
        names = call_names(order)
        assert names.index("preload") < names.index("pick" if pick else "viewer")


class TestEntryWebUI:
    def run_webui(self, *argv, lock):
        order = MagicMock()
        order.claim.return_value = lock
        with (
            patch("main._create_app") as create,
            patch("main.setproctitle"),
            patch("main.AppLogger"),
            patch("main._ensure_tray_unless_pending", order.ensure_tray),
            patch("main._wait_install_then_load_plugins", order.wait),
            patch("wafer.plugin.loader.get_command_registry"),
            patch("wafer.app.webui.instance.claim_webui", order.claim),
            patch("wafer.app.webui.settings.WebUISettings.resolve_bind", return_value=("127.0.0.1", 1)),
            patch("wafer.app.webui.entry.run_ui", order.run_ui),
            patch("sys.argv", ["main.py", "--webui", *argv]),
        ):
            from main import main

            main()
        return create.return_value, order

    def test_an_open_webui_exits_before_plugins_load(self):
        _, order = self.run_webui(lock=None)
        order.ensure_tray.assert_not_called()
        order.wait.assert_not_called()
        order.run_ui.assert_not_called()

    def test_the_claimed_lock_reaches_the_window_and_is_released_at_the_end(self):
        lock = MagicMock()
        app, order = self.run_webui("--no-browser", lock=lock)
        order.run_ui.assert_called_once_with(app, lock, "127.0.0.1", 1, open_browser=False)
        lock.release.assert_called_once_with()


class TestViewerArguments:
    def run_viewer_args(self, *argv, lock="lock", order=None):
        order = order or MagicMock()
        order.claim.return_value = lock
        with (
            patch("main._create_app") as create,
            patch("main._wait_install_then_load_plugins", order.wait),
            patch("main._entry_viewer", order.viewer),
            patch("wafer.app.viewer.workspace_launch.claim_workspace", order.claim),
            patch("wafer.app.viewer.workspace_launch.send_open_request", order.send),
            patch("sys.argv", ["main.py", "--viewer", *argv]),
        ):
            from main import main

            main()
        return create.return_value, order

    def test_pick_flags_reach_the_viewer_entry_without_claiming(self):
        app, order = self.run_viewer_args("--pick", "--seed-slot", "s1")
        order.claim.assert_not_called()
        order.viewer.assert_called_once_with(app, lock=None, pick=True, seed_slot="s1", open_request=None)

    def test_slot_is_claimed_before_plugins_load(self):
        _, order = self.run_viewer_args("--slot", "s1")
        order.claim.assert_called_once_with("s1")
        names = call_names(order)
        assert names.index("claim") < names.index("wait") < names.index("viewer")

    def test_an_open_slot_exits_before_plugins_load(self):
        order = MagicMock()
        with pytest.raises(SystemExit) as exited:
            self.run_viewer_args("--slot", "s1", lock=None, order=order)
        assert exited.value.code == 0
        order.wait.assert_not_called()

    def test_open_path_reaches_the_viewer_with_its_database(self):
        from wafer.app.viewer.workspace_launch import OpenRequest

        _, order = self.run_viewer_args("--slot", "s1", "--open-path", "C:/a b.png", "--open-database", "db")
        assert order.viewer.call_args.kwargs["open_request"] == OpenRequest("C:/a b.png", "db")
        assert order.viewer.call_args.kwargs["lock"] == "lock"

    def test_open_path_to_a_taken_workspace_is_sent_to_its_window(self):
        from wafer.app.viewer.workspace_launch import OpenRequest

        store = MagicMock()
        taken_slot = store.get_slot.return_value
        order = MagicMock()
        with patch("wafer.core.store.workspace.WorkspaceStore.instance", return_value=store):
            with pytest.raises(SystemExit) as exited:
                self.run_viewer_args("--slot", "s1", "--open-path", "C:/a.png", lock=None, order=order)
        assert exited.value.code == 0
        store.get_slot.assert_called_once_with("s1")
        order.send.assert_called_once_with(taken_slot, OpenRequest("C:/a.png", ""))
        order.wait.assert_not_called()


class TestPluginLoadingPerRole:
    def run_role(self, *argv):
        entries = MagicMock()
        with (
            patch("sys.argv", ["main.py", *argv]),
            patch("main.setproctitle"),
            patch("main._entry_indexer", entries.indexer),
            patch("main._entry_collector", entries.collector),
            patch("main._entry_parser", entries.parser),
            patch("main._load_plugins", entries.load_all),
            patch("wafer.plugin.loader.load_indexer_plugins", entries.load_indexer),
            patch("wafer.plugin.loader.load_worker_plugins", entries.load_worker),
        ):
            from main import main

            main()
        return entries

    def test_tray_writes_the_index(self):
        with (
            patch("wafer.plugin.startup_install.run_pending_installs"),
            patch("wafer.plugin.loader.load_plugins") as load,
            patch("wafer.plugin.loader.get_command_registry"),
        ):
            from main import _bootstrap_plugins_for_tray

            _bootstrap_plugins_for_tray()
        load.assert_called_once_with(write_index=True)

    def test_indexer_loads_through_the_index_before_it_starts(self):
        entries = self.run_role("--indexer", "db", "--parent-pid", "7")
        entries.load_all.assert_not_called()
        entries.indexer.assert_called_once_with("db", parent_pid=7)
        names = call_names(entries)
        assert names.index("load_indexer") < names.index("indexer")

    @pytest.mark.parametrize("role", ["collector", "parser"])
    def test_worker_loads_only_its_own_plugin_before_it_starts(self, role):
        entries = self.run_role(f"--{role}", "db", "--plugin", "color")
        entries.load_all.assert_not_called()
        entries.load_worker.assert_called_once_with(role, "color")
        getattr(entries, role).assert_called_once_with("db", "color", parent_pid=None)
        names = call_names(entries)
        assert names.index("load_worker") < names.index(role)


def imported_openblas_threads(preset):
    env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"}
    if preset is not None:
        env["OPENBLAS_NUM_THREADS"] = preset
    code = "import os, main; print(os.environ['OPENBLAS_NUM_THREADS'])"
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=25, cwd=str(MAIN.parent))
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()[-1]


def test_importing_main_limits_openblas_threads_unless_preset():
    assert int(imported_openblas_threads(None)) > 0
    assert imported_openblas_threads("1") == "1"


def test_a_launch_without_a_console_discards_output_instead_of_keeping_it():
    code = 'import sys; sys.stdout = None; sys.stderr = None; import main; sys.__stdout__.write(f\'{getattr(sys.stdout, "name", None)}|{getattr(sys.stderr, "name", None)}\')'
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=25, cwd=str(MAIN.parent))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == f"{os.devnull}|{os.devnull}"
