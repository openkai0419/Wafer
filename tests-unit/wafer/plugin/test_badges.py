import pytest

from wafer.plugin import badges
from wafer.plugin.badges import ExtensionBadge, resolve_badge, badge_sort_key


@pytest.fixture
def known(monkeypatch):
    table = {"fav": ExtensionBadge.PREFERRED, "plain": None, "big": ExtensionBadge.HEAVY}
    monkeypatch.setattr(badges, "KNOWN_EXTENSIONS", table)
    return table


def test_known_folder_uses_its_badge(known):
    for name, badge in known.items():
        assert resolve_badge(name) == badge


def test_unknown_folder_is_external(known):
    assert resolve_badge("my_custom_plugin") == ExtensionBadge.EXTERNAL


def test_sort_preferred_then_plain_then_heavy_then_external(known):
    folders = ["unknown", "big", "plain", "fav"]
    assert sorted(folders, key=badge_sort_key) == ["fav", "plain", "big", "unknown"]
