from wafer.plugin.kinds import PLUGIN_KINDS, plugin_kind_label
from wafer.plugin.loader import plugin_base_kinds


def test_all_loader_registry_keys_have_kind_metadata():
    assert set(plugin_base_kinds().values()) == set(PLUGIN_KINDS)


def test_unknown_kind_label_is_title_cased():
    assert plugin_kind_label("unknown_kind") == "Unknown Kind"
