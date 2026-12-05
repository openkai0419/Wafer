from wafer.plugin.settings import PluginSettings, _write_ini_value


class TestIniReadWrite:
    def test_write_and_read_string(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "test.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        _write_ini_value("General/theme", "dark")
        assert PluginSettings()._value("General/theme") == "dark"

    def test_write_and_read_list(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "test.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        _write_ini_value("plugins/active_folders", ["image", "video"])
        result = PluginSettings()._value("plugins/active_folders")
        assert result == ["image", "video"]

    def test_read_missing_key_returns_none(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "test.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        assert PluginSettings()._value("nope/key") is None

    def test_read_missing_file_returns_none(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "nonexistent.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        assert PluginSettings()._value("section/key") is None


class TestPluginSettings:
    def test_priority_order_roundtrip(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "priority.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        ps = PluginSettings()
        ps.set_priority_order("grid", ["image", "animated", "system_thumbnail"])
        result = ps.priority_order("grid")
        assert result == ["image", "animated", "system_thumbnail"]

    def test_priority_order_missing(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "empty.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        ps = PluginSettings()
        assert ps.priority_order("grid") == []

    def test_default_enabled_collectors_roundtrip(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "defaults.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        ps = PluginSettings()
        ps.set_default_enabled_collectors(["exif", "ffmpeg"])
        result = ps.default_enabled_collectors()
        assert result == ["exif", "ffmpeg"]

    def test_default_enabled_collectors_missing(self, tmp_path, monkeypatch):
        ini_path = str(tmp_path / "empty.ini")
        monkeypatch.setattr("wafer.plugin.config._ini_path", lambda: ini_path)

        ps = PluginSettings()
        assert ps.default_enabled_collectors() is None
