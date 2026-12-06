import pytest
from wafer.plugin.layout.base import BaseLayoutPlugin
from wafer.plugin.kinds import PLUGIN_KIND_LAYOUT
from wafer.plugin.registry import PluginRegistry


class _DummyLayout(BaseLayoutPlugin):
    NAME = "dummy"
    DISPLAY_NAME = "Dummy"
    PRIORITY = 50

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return None


class _HighPriorityLayout(BaseLayoutPlugin):
    NAME = "highpri"
    DISPLAY_NAME = "HighPri"
    PRIORITY = 200

    @classmethod
    def create_calculator(cls, aspect_ratios, base_size, spacing, container_width, container_height, orientation):
        return None


def test_register_and_get():
    reg = PluginRegistry(PLUGIN_KIND_LAYOUT)
    reg.register(_DummyLayout)
    assert reg.get("dummy") is _DummyLayout


def test_get_unknown_returns_none():
    reg = PluginRegistry(PLUGIN_KIND_LAYOUT)
    assert reg.get("nonexistent") is None


def test_list_all_puts_builtins_first_and_ignores_priority():
    reg = PluginRegistry(PLUGIN_KIND_LAYOUT)
    reg.register(_HighPriorityLayout)
    reg.register_builtin(_DummyLayout)
    assert reg.list_all() == [_DummyLayout, _HighPriorityLayout]


def test_names():
    reg = PluginRegistry(PLUGIN_KIND_LAYOUT)
    reg.register(_DummyLayout)
    reg.register(_HighPriorityLayout)
    assert reg.names() == ["dummy", "highpri"]


def test_register_overwrites_same_name():
    reg = PluginRegistry(PLUGIN_KIND_LAYOUT)
    reg.register(_DummyLayout)

    class _DummyLayout2(BaseLayoutPlugin):
        NAME = "dummy"
        DISPLAY_NAME = "Dummy2"
        PRIORITY = 99

        @classmethod
        def create_calculator(cls, *a, **kw):
            return None

    reg.register(_DummyLayout2)
    assert reg.get("dummy") is _DummyLayout2
    assert len(reg.list_all()) == 1
