import inspect
import sqlite3
from collections.abc import Sequence

from ...core.db.file_db import PeerFinder
from ...core.logs import AppLogger
from ..registry import BatchPluginResolver, PluginRegistry
from .base import BaseParser, BaseParserPlugin, BaseSingletonParser, required_collectors


class ParserResolver(BatchPluginResolver):
    SINGLETON_BASE = BaseSingletonParser
    DEFAULT_CLASS = BaseParserPlugin

    def __init__(self):
        super().__init__(PluginRegistry())
        self.db_name = ""
        self.trigger_cache: dict[str, tuple[str, ...]] = {}

    def bind_db(self, db_name: str) -> None:
        self.db_name = db_name
        self.trigger_cache.clear()

    def refresh_trigger_keys(self) -> None:
        self.trigger_cache.clear()

    def trigger_keys(self, name: str) -> tuple[str, ...]:
        cls = self.registry.get(name)
        if cls is None:
            return ()
        cached = self.trigger_cache.get(name)
        if cached is not None:
            return cached
        try:
            keys = tuple(cls.trigger_keys(self.db_name))
        except Exception as e:
            AppLogger.warning(f"[ParserResolver] trigger_keys failed for {name}; using TRIGGER_KEYS", exc=e)
            keys = tuple(getattr(cls, "TRIGGER_KEYS", ()))
        self.trigger_cache[name] = keys
        return keys

    def required_collectors(self, name: str) -> dict[str, list[str]]:
        return required_collectors(self.trigger_keys(name))

    def parsers_for_keys(self, keys: set[str]) -> list[str]:
        return [cls.NAME for cls in self.registry.list_all() if keys & set(self.trigger_keys(cls.NAME))]

    def peer_finder(self, names: Sequence[str]) -> PeerFinder | None:
        classes = [cls for name in names if (cls := self.registry.get(name)) is not None and inspect.getattr_static(cls, "peers") is not inspect.getattr_static(BaseParser, "peers")]
        if not classes:
            return None

        def find(cursor: sqlite3.Cursor, sources: list[str]) -> dict[str, set[str]]:
            found: dict[str, set[str]] = {}
            for cls in classes:
                try:
                    peers = set(cls.peers(cursor, sources))
                except Exception as e:
                    AppLogger.warning(f"[ParserResolver] peers failed for {cls.NAME}; its peers are skipped", exc=e)
                    continue
                if peers:
                    found[cls.NAME] = peers
            return found

        return find


parser_resolver = ParserResolver()
