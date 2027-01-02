import re
from pathlib import Path

import pytest

from wafer.core.common.paths import get_plugin_dir
from wafer.plugin.badges import KNOWN_EXTENSIONS
from wafer.plugin.loader import PluginLoader
from wafer.plugin.registry import PluginBase
from wafer.plugin.wiki import extension_wiki_url, plugin_anchor, plugin_wiki_url

PAGES = Path(__file__).resolve().parents[3] / "_wiki" / "pages"


def plugin(name, title=""):
    return type("Fake", (PluginBase,), {"NAME": name, "TITLE": title})


@pytest.mark.parametrize(
    ("kind", "name", "title", "anchor"),
    [
        ("imageloader", "image", "", "loader-image"),
        ("layout", "multiSpanTiling", "", "layout-multi-span-tiling"),
        ("filter", "date_range", "", "filter-date-range"),
        ("command", "Widgets/Video", "Grid", "command-widgets-video-grid"),
    ],
)
def test_anchor_joins_the_kind_and_the_words_of_the_name(kind, name, title, anchor):
    assert plugin_anchor(kind, plugin(name, title)) == anchor


def test_an_extension_of_the_users_own_has_no_page():
    assert extension_wiki_url("my_extension") is None
    assert plugin_wiki_url("my_extension", "grid", plugin("mine")) is None


@pytest.mark.parametrize("extension", sorted(KNOWN_EXTENSIONS))
def test_the_wiki_has_the_heading_each_plugin_opens(extension):
    text = (PAGES / "ja" / f"extension-{extension}.md").read_text(encoding="utf-8")
    headings = set(re.findall(r"^### .*\{#([a-z0-9-]+)", text, re.MULTILINE))
    found = PluginLoader.discover_extension(str(Path(get_plugin_dir()) / extension))
    assert found
    assert {plugin_anchor(kind, cls) for kind, cls in found} == headings
