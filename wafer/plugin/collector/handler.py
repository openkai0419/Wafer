from ..registry import BatchPluginResolver, FilePluginRegistry
from .base import BaseCollectorPlugin, BaseSingletonCollector


class CollectorResolver(BatchPluginResolver):
    SINGLETON_BASE = BaseSingletonCollector
    DEFAULT_CLASS = BaseCollectorPlugin

    def __init__(self):
        super().__init__(FilePluginRegistry())

    def summary(self):
        return self.registry.summary()


collector_resolver = CollectorResolver()
