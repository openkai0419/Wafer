from __future__ import annotations

from configparser import ConfigParser

from ..core.common.helpers import try_json_loads
from .config import format_ini_value, read_ini, update_ini
from .installer import RestartScope
from . import installer_queue

_RESTART_SCOPE_NAMES = {"viewer": RestartScope.VIEWER, "tray": RestartScope.TRAY}


def _split_key(key: str) -> tuple[str, str]:
    section, _, option = key.partition("/")
    if not option:
        return "General", section
    return section, option


def _write_ini_value(key: str, value):
    section, option = _split_key(key)
    with update_ini() as cp:
        if not cp.has_section(section):
            cp.add_section(section)
        cp.set(section, option, format_ini_value(value))


def default_enabled_per_db(cls) -> bool:
    if cls.DEFAULT_ENABLED_PER_DB is not None:
        return bool(cls.DEFAULT_ENABLED_PER_DB)
    return bool(cls.DEFAULT_ENABLED)


class PluginSettings:
    def __init__(self, ini: ConfigParser | None = None):
        self._ini = ini

    @classmethod
    def snapshot(cls) -> PluginSettings:
        return cls(read_ini())

    def _value(self, key: str):
        section, option = _split_key(key)
        ini = self._ini if self._ini is not None else read_ini()
        raw = ini.get(section, option, fallback=None)
        return None if raw is None else try_json_loads(raw, raw)

    def enabled_overrides(self) -> dict[str, bool]:
        val = self._value("plugins/enabled_overrides")
        if not isinstance(val, dict):
            return {}
        return {str(k): v for k, v in val.items() if isinstance(v, bool)}

    def set_enabled_overrides(self, overrides: dict[str, bool]):
        clean = {str(k): bool(v) for k, v in sorted(overrides.items())}
        _write_ini_value("plugins/enabled_overrides", clean)

    def active_folders(self) -> list[str]:
        val = self._value("plugins/active_folders")
        return [str(f) for f in val] if isinstance(val, list) else []

    def set_active_folders(self, folders):
        _write_ini_value("plugins/active_folders", sorted(set(folders)))

    @staticmethod
    def resolve_enabled(qualified_name: str, plugin_cls: type, overrides: dict[str, bool] | None = None) -> bool:
        return bool((overrides or {}).get(qualified_name, plugin_cls.DEFAULT_ENABLED))

    @staticmethod
    def enabled_override(qualified_name: str, plugin_cls: type, enabled: bool) -> tuple[str, bool] | None:
        enabled = bool(enabled)
        if enabled == bool(plugin_cls.DEFAULT_ENABLED):
            return None
        return qualified_name, enabled

    def priority_order(self, key: str) -> list[str]:
        val = self._value(f"priority/{key}")
        return val if isinstance(val, list) else []

    def set_priority_order(self, key: str, order: list[str]):
        _write_ini_value(f"priority/{key}", order)

    def default_enabled_collectors(self) -> list[str] | None:
        val = self._value("collectors/default_enabled")
        return val if isinstance(val, list) else None

    def set_default_enabled_collectors(self, names: list[str]):
        _write_ini_value("collectors/default_enabled", sorted(names))

    def restart_scope(self) -> RestartScope:
        val = self._value("plugins/restart_scope")
        scope = RestartScope.NONE
        for name in val if isinstance(val, list) else ():
            scope |= _RESTART_SCOPE_NAMES.get(name, RestartScope.NONE)
        return scope

    def set_restart_scope(self, scope: RestartScope):
        _write_ini_value("plugins/restart_scope", [name for name, flag in _RESTART_SCOPE_NAMES.items() if flag in scope])

    def merge_restart_scope(self, scope: RestartScope):
        self.set_restart_scope(self.restart_scope() | scope)

    def clear_restart_scope(self):
        self.set_restart_scope(RestartScope.NONE)

    def needs_restart(self, extensions_dir: str) -> RestartScope:
        scope = self.restart_scope()
        if installer_queue.has_pending_queue(extensions_dir):
            scope |= RestartScope.ALL
        return scope

    def resolve_default_collectors(self) -> list[str]:
        saved = self.default_enabled_collectors()
        if saved is not None:
            return saved
        from .collector.handler import collector_resolver
        from .parser.handler import parser_resolver

        return [name for resolver in (collector_resolver, parser_resolver) for name in resolver.names() if default_enabled_per_db(resolver.registry.get(name))]
