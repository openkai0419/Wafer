import os
from types import SimpleNamespace
import pytest
from wafer.plugin.settings import PluginSettings, _write_ini_value, default_enabled_per_db
from wafer.plugin.installer import RestartScope
from wafer.plugin.kinds import PLUGIN_KINDS
from wafer.plugin.registry import PluginBase


class DefaultEnabledPlugin(PluginBase):
    DEFAULT_ENABLED = True


class DefaultDisabledPlugin(PluginBase):
    DEFAULT_ENABLED = False


class LoadedButOffPerDb(PluginBase):
    DEFAULT_ENABLED = True
    DEFAULT_ENABLED_PER_DB = False


class OnPerDbOnly(PluginBase):
    DEFAULT_ENABLED = False
    DEFAULT_ENABLED_PER_DB = True


@pytest.fixture(autouse=True)
def isolate_ini(tmp_path, monkeypatch):
    ini = str(tmp_path / "viewer_plugins.ini")
    monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini)
    yield ini


class TestPluginSettingsActiveFolders:
    def test_empty_when_no_file(self):
        assert PluginSettings().active_folders() == []

    def test_roundtrip_sorted_deduped(self):
        ps = PluginSettings()
        ps.set_active_folders(["video", "image", "image"])
        assert ps.active_folders() == ["image", "video"]

    def test_empty_roundtrip(self):
        ps = PluginSettings()
        ps.set_active_folders([])
        assert ps.active_folders() == []


class TestPluginSettingsEnabledOverrides:
    def test_empty_when_no_file(self):
        ps = PluginSettings()
        assert ps.enabled_overrides() == {}

    def test_roundtrip(self):
        ps = PluginSettings()
        ps.set_enabled_overrides({"viewer:Video": False, "grid:Zip": True})
        assert ps.enabled_overrides() == {"viewer:Video": False, "grid:Zip": True}

    def test_missing_override_uses_default_enabled(self):
        assert PluginSettings.resolve_enabled("viewer:DefaultEnabledPlugin", DefaultEnabledPlugin)
        assert not PluginSettings.resolve_enabled("viewer:DefaultDisabledPlugin", DefaultDisabledPlugin)

    def test_override_false_disables_default_enabled(self):
        overrides = {"viewer:DefaultEnabledPlugin": False}
        assert not PluginSettings.resolve_enabled("viewer:DefaultEnabledPlugin", DefaultEnabledPlugin, overrides)

    def test_override_true_enables_default_disabled(self):
        overrides = {"viewer:DefaultDisabledPlugin": True}
        assert PluginSettings.resolve_enabled("viewer:DefaultDisabledPlugin", DefaultDisabledPlugin, overrides)

    def test_enabled_override_omits_default_matching_state(self):
        assert PluginSettings.enabled_override("viewer:DefaultEnabledPlugin", DefaultEnabledPlugin, True) is None
        assert PluginSettings.enabled_override("viewer:DefaultEnabledPlugin", DefaultEnabledPlugin, False) == (
            "viewer:DefaultEnabledPlugin",
            False,
        )


class TestDefaultEnabledPerDb:
    def test_follows_default_enabled_when_unset(self):
        assert default_enabled_per_db(DefaultEnabledPlugin) is True
        assert default_enabled_per_db(DefaultDisabledPlugin) is False

    def test_per_db_overrides_default_enabled(self):
        assert default_enabled_per_db(LoadedButOffPerDb) is False
        assert default_enabled_per_db(OnPerDbOnly) is True

    def test_per_db_does_not_change_plugin_loading(self):
        assert PluginSettings.resolve_enabled("parser:LoadedButOffPerDb", LoadedButOffPerDb)

    @pytest.mark.parametrize("kind", ["collector", "parser"])
    def test_resolve_default_collectors(self, kind, monkeypatch):
        classes = {"loaded_off": LoadedButOffPerDb, "plain_on": DefaultEnabledPlugin, "per_db_on": OnPerDbOnly, "plain_off": DefaultDisabledPlugin}
        resolver = SimpleNamespace(names=lambda: list(classes), registry=classes)
        empty = SimpleNamespace(names=lambda: [], registry={})
        monkeypatch.setattr("wafer.plugin.collector.handler.collector_resolver", resolver if kind == "collector" else empty)
        monkeypatch.setattr("wafer.plugin.parser.handler.parser_resolver", resolver if kind == "parser" else empty)
        assert PluginSettings().resolve_default_collectors() == ["plain_on", "per_db_on"]

    def test_saved_defaults_win(self):
        ps = PluginSettings()
        ps.set_default_enabled_collectors(["loaded_off"])
        assert ps.resolve_default_collectors() == ["loaded_off"]


class TestPluginSettingsPriorityOrder:
    def test_empty_when_no_file(self):
        ps = PluginSettings()
        assert ps.priority_order("viewer") == []

    def test_roundtrip(self):
        ps = PluginSettings()
        ps.set_priority_order("viewer", ["animated", "video", "image"])
        assert ps.priority_order("viewer") == ["animated", "video", "image"]

    def test_all_registry_keys_independent(self):
        ps = PluginSettings()
        for key in PLUGIN_KINDS:
            ps.set_priority_order(key, [f"{key}_a", f"{key}_b"])
        for key in PLUGIN_KINDS:
            assert ps.priority_order(key) == [f"{key}_a", f"{key}_b"]


class TestSnapshot:
    def test_reads_the_file_once_for_every_value(self, monkeypatch):
        ps = PluginSettings()
        ps.set_enabled_overrides({"viewer:Video": False})
        ps.set_priority_order("viewer", ["video", "image"])
        snapshot = PluginSettings.snapshot()

        def fail():
            raise AssertionError("read the file again")

        monkeypatch.setattr("wafer.plugin.settings.read_ini", fail)

        assert snapshot.enabled_overrides() == {"viewer:Video": False}
        assert [snapshot.priority_order(key) for key in ("viewer", "grid")] == [["video", "image"], []]

    def test_plain_settings_read_the_latest_file(self):
        reader = PluginSettings()
        PluginSettings().set_priority_order("viewer", ["a"])
        PluginSettings().set_priority_order("viewer", ["b"])

        assert reader.priority_order("viewer") == ["b"]


class TestRestartScope:
    def test_none_when_no_file(self):
        ps = PluginSettings()
        assert ps.restart_scope() == RestartScope.NONE

    def test_set_roundtrip(self):
        ps = PluginSettings()
        for scope in (RestartScope.VIEWER, RestartScope.TRAY, RestartScope.ALL):
            ps.set_restart_scope(scope)
            assert ps.restart_scope() == scope

    def test_merge_viewer_then_tray(self):
        ps = PluginSettings()
        ps.merge_restart_scope(RestartScope.VIEWER)
        assert ps.restart_scope() == RestartScope.VIEWER
        ps.merge_restart_scope(RestartScope.TRAY)
        scope = ps.restart_scope()
        assert RestartScope.VIEWER in scope
        assert RestartScope.TRAY in scope

    def test_clear_scope(self):
        ps = PluginSettings()
        ps.set_restart_scope(RestartScope.ALL)
        ps.clear_restart_scope()
        assert ps.restart_scope() == RestartScope.NONE

    def test_needs_restart_with_pending_packages(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wafer.plugin.installer_queue.has_pending_queue", lambda d: True)
        ps = PluginSettings()
        scope = ps.needs_restart(str(tmp_path))
        assert RestartScope.VIEWER in scope
        assert RestartScope.TRAY in scope

    def test_needs_restart_no_pending_no_scope(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wafer.plugin.installer_queue.has_pending_queue", lambda d: False)
        ps = PluginSettings()
        assert ps.needs_restart(str(tmp_path)) == RestartScope.NONE

    def test_needs_restart_viewer_scope_only(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wafer.plugin.installer_queue.has_pending_queue", lambda d: False)
        ps = PluginSettings()
        ps.set_restart_scope(RestartScope.VIEWER)
        scope = ps.needs_restart(str(tmp_path))
        assert scope == RestartScope.VIEWER
        assert RestartScope.TRAY not in scope


class TestIniLowLevel:
    def test_write_creates_directory(self, isolate_ini):
        assert not os.path.isfile(isolate_ini)
        _write_ini_value("section/key", "value")
        assert os.path.isfile(isolate_ini)

    def test_failed_write_leaves_the_file_intact(self, isolate_ini, monkeypatch):
        PluginSettings().set_enabled_overrides({"viewer:Video": False})
        before = open(isolate_ini, encoding="utf-8").read()

        def fail(path, parser):
            raise OSError("disk full")

        monkeypatch.setattr("wafer.plugin.config.write_ini", fail)
        with pytest.raises(OSError):
            PluginSettings().set_restart_scope(RestartScope.ALL)
        assert open(isolate_ini, encoding="utf-8").read() == before
        assert PluginSettings().enabled_overrides() == {"viewer:Video": False}

    def test_shares_the_file_with_plugin_config(self):
        from wafer.plugin.config import PluginConfig

        PluginSettings().set_active_folders(["image"])
        PluginConfig("wd14", {"a": 1}).save(a=3)
        assert PluginSettings().active_folders() == ["image"]
        assert PluginConfig("wd14", {"a": 1}).load() == {"a": 3}
