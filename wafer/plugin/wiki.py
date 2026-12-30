import re

from .badges import KNOWN_EXTENSIONS
from .kinds import plugin_kind_label

WIKI_URL = "https://openkai0419.github.io/Wafer/"

_WORD_START_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_NOT_IN_ANCHOR_RE = re.compile(r"[^a-z0-9]+")


def extension_wiki_url(extension: str) -> str | None:
    """The wiki page of an extension that comes with Wafer; None for any other, which has no page."""
    return f"{WIKI_URL}extension-{extension}.html" if extension in KNOWN_EXTENSIONS else None


def plugin_wiki_url(extension: str, registry_key: str, plugin_cls: type) -> str | None:
    """The plugin's heading on the page of its extension; the browser shows the top of the page when it has no such heading."""
    page = extension_wiki_url(extension)
    return f"{page}#{plugin_anchor(registry_key, plugin_cls)}" if page else None


def plugin_anchor(registry_key: str, plugin_cls: type) -> str:
    """layout-multi-span for the layout multiSpan; command-widgets-video-grid for the command group Widgets/Video titled Grid."""
    words = _WORD_START_RE.sub("-", f"{plugin_cls.NAME} {plugin_cls.TITLE}")
    return _NOT_IN_ANCHOR_RE.sub("-", f"{plugin_kind_label(registry_key)} {words}".lower()).strip("-")
