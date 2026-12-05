from __future__ import annotations

import re

from ..kinds import PLUGIN_KIND_FILTER, PLUGIN_KIND_SORT
from ..registry import PluginRegistry

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_]\w*$")


class SortRegistry(PluginRegistry):
    def register(self, plugin_cls):
        mk = getattr(plugin_cls, "META_KEY", None)
        if mk is not None and not _IDENTIFIER_RE.fullmatch(mk):
            raise ValueError(f"Invalid META_KEY {mk!r} on {plugin_cls.__name__}")
        super().register(plugin_cls)


filter_registry = PluginRegistry(PLUGIN_KIND_FILTER)
sort_registry = SortRegistry(PLUGIN_KIND_SORT)
