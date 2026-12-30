import sqlite3
import sys

import pytest
from wafer.core.common.paths import normalize_path

from wafer.core.db.setting_db import SettingDB, read_folder_settings

TEST_DB_NAME = None


@pytest.fixture
def setting_db(tmp_path):
    return SettingDB(str(tmp_path / "settings.db"))


def test_source_folder_crud(setting_db):
    assert setting_db.add_source_folder("C:/photos") is True
    assert setting_db.add_source_folder("C:/photos") is False
    folders = setting_db.get_all_source_folders()
    assert len(folders) == 1
    assert setting_db.remove_source_folder("C:/photos") is True
    assert setting_db.remove_source_folder("C:/photos") is False
    assert setting_db.get_all_source_folders() == []


def test_ignore_folder_crud(setting_db):
    assert setting_db.add_ignore_folder("C:/temp") is True
    assert setting_db.add_ignore_folder("C:/temp") is False
    folders = setting_db.get_all_ignore_folders()
    assert len(folders) == 1
    assert setting_db.remove_ignore_folder("C:/temp") is True
    assert setting_db.remove_ignore_folder("C:/temp") is False
    assert setting_db.get_all_ignore_folders() == []


def test_ignore_pattern_crud(setting_db):
    assert setting_db.add_ignore_pattern("*cache*") is True
    assert setting_db.add_ignore_pattern("*cache*") is False
    patterns = setting_db.get_all_ignore_patterns()
    assert patterns == ["*cache*"]
    assert setting_db.remove_ignore_pattern("*cache*") is True
    assert setting_db.remove_ignore_pattern("*cache*") is False
    assert setting_db.get_all_ignore_patterns() == []


def test_ignore_pattern_normalizes_backslashes(setting_db):
    setting_db.add_ignore_pattern("path\\cache")
    assert setting_db.get_all_ignore_patterns() == ["path/cache"]


def test_apply_ignore_pattern_changes(setting_db):
    setting_db.add_ignore_pattern("*old*")
    setting_db.apply_ignore_pattern_changes(["*old*"], ["*new1*", "*new2*"])
    patterns = setting_db.get_all_ignore_patterns()
    assert "*old*" not in patterns
    assert set(patterns) == {"*new1*", "*new2*"}


def test_apply_source_folder_changes(setting_db):
    setting_db.add_source_folder("C:/old")
    setting_db.apply_source_folder_changes(["C:/old"], ["C:/new1", "C:/new2"])
    assert "C:/old" not in setting_db.get_all_source_folders()
    assert len(setting_db.get_all_source_folders()) == 2


def test_sync_leaves_what_changed_elsewhere_since_the_list_was_read(setting_db):
    for path in ("C:/kept", "C:/gone_here", "C:/gone_there"):
        setting_db.add_source_folder(path)
    read = setting_db.get_all_source_folders()
    setting_db.add_source_folder("C:/added_there")
    setting_db.remove_source_folder("C:/gone_there")

    setting_db.apply_source_folder_changes(read, [path for path in read if "gone_here" not in path] + ["C:/added_here"])

    assert set(setting_db.get_all_source_folders()) == {normalize_path(f"C:/{name}") for name in ("kept", "added_there", "added_here")}


def test_sync_keeps_a_folder_removed_and_added_again_in_another_spelling(setting_db):
    setting_db.add_source_folder("C:/photos")
    read = setting_db.get_all_source_folders()
    setting_db.apply_source_folder_changes(read, ["C:\\photos\\"])
    assert setting_db.get_all_source_folders() == read


def test_kv_store(setting_db):
    setting_db.set_setting("theme", "dark")
    assert setting_db.get_setting("theme") == "dark"
    setting_db.set_setting("theme", "light")
    assert setting_db.get_setting("theme") == "light"
    assert setting_db.get_setting("missing", "default") == "default"


def test_kv_store_complex_value(setting_db):
    setting_db.set_setting("config", {"a": 1, "b": [2, 3]})
    result = setting_db.get_setting("config")
    assert result == {"a": 1, "b": [2, 3]}


def test_invalid_table_raises(setting_db):
    with pytest.raises(ValueError, match="Invalid table"):
        setting_db._apply_entry_changes("invalid_table", [], [])
    with pytest.raises(ValueError, match="Invalid table"):
        setting_db._add_entry("malicious; DROP TABLE", "C:/")
    with pytest.raises(ValueError, match="Invalid table"):
        setting_db._remove_entry("bad_table", "C:/")
    with pytest.raises(ValueError, match="Invalid table"):
        setting_db._get_all_entries("bad_table")


def test_get_all_folder_settings(setting_db):
    setting_db.add_source_folder("C:/photos")
    setting_db.add_ignore_folder("C:/photos/temp")
    setting_db.add_ignore_pattern("*cache*")

    source_folders, ignores, patterns = setting_db.get_all_folder_settings()
    assert source_folders == setting_db.get_all_source_folders()
    assert ignores == setting_db.get_all_ignore_folders()
    assert patterns == setting_db.get_all_ignore_patterns()


def test_reading_folder_settings_never_creates_a_missing_database(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        read_folder_settings(tmp_path / "gone.db")

    assert list(tmp_path.iterdir()) == []


def test_reading_folder_settings_leaves_the_database_unchanged(tmp_path):
    path = tmp_path / "settings.db"
    db = SettingDB(str(path))
    db.add_source_folder("C:/photos")
    before = path.read_bytes()

    assert read_folder_settings(path) == (["C:/photos"], [], [])
    assert path.read_bytes() == before

def test_enabled_collectors_default_none(setting_db):
    assert setting_db.get_enabled_collectors() is None


def test_enabled_collectors_roundtrip(setting_db):
    setting_db.set_enabled_collectors(["exif", "ai_tags"])
    result = setting_db.get_enabled_collectors()
    assert result == ["exif", "ai_tags"]


def test_enabled_collectors_invalid_type(setting_db):
    setting_db.set_setting("enabled_collectors", "not_a_list")
    assert setting_db.get_enabled_collectors() is None


@pytest.mark.parametrize("name", ["Photos #1.db", "a%41b.db"])
def test_reads_a_database_whose_name_has_uri_characters(tmp_path, name):
    db = SettingDB(str(tmp_path / name))
    db.add_source_folder("C:/photos")

    assert db.get_all_source_folders() == ["C:/photos"]
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix == ".db") == [name]


def _use_profile(monkeypatch, profile):
    from wafer.core.common.profile import current_profile

    argv = ["main.py"] if profile is None else ["main.py", "--profile", profile]
    monkeypatch.setattr(sys, "argv", argv)
    current_profile.cache_clear()


@pytest.fixture
def _profile_cache_reset():
    from wafer.core.common.profile import current_profile

    current_profile.cache_clear()
    yield
    current_profile.cache_clear()


def test_add_source_folder_refuses_outside_sample_in_profile(setting_db, monkeypatch, tmp_path, _profile_cache_reset):
    sample = tmp_path / "s"
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(sample))
    _use_profile(monkeypatch, "debug-sdb")
    assert setting_db.add_source_folder(str(tmp_path / "real")) is False
    assert setting_db.add_source_folder(str(sample / "a")) is True
    assert len(setting_db.get_all_source_folders()) == 1


def test_add_source_folder_unchanged_without_profile(setting_db, monkeypatch, tmp_path, _profile_cache_reset):
    _use_profile(monkeypatch, None)
    assert setting_db.add_source_folder(str(tmp_path / "real")) is True
