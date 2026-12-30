import inspect
import types

from wafer.builtins.registration import import_builtin_modules
from wafer.plugin.loader import discover_plugins, plugin_base_kinds


def unnamed_plugin_classes(module) -> list[str]:
    bases = plugin_base_kinds()
    return [
        f"{module.__name__}.{cls.__qualname__}"
        for _, cls in inspect.getmembers(module, inspect.isclass)
        if cls.__module__ == module.__name__ and cls not in bases and issubclass(cls, tuple(bases)) and not getattr(cls, "NAME", "")
    ]


def test_every_builtin_plugin_class_has_a_name():
    unnamed = [name for mod in import_builtin_modules() for name in unnamed_plugin_classes(mod)]
    assert unnamed == [], "These classes are never registered. Give them a NAME."


def test_unnamed_plugin_classes_finds_a_class_that_discovery_drops():
    module = types.ModuleType("fake_builtin")
    exec(
        'from wafer.plugin.query.base import BaseSortPlugin\nclass Named(BaseSortPlugin):\n    NAME = "named"\nclass Unnamed(BaseSortPlugin):\n    pass\nclass NotAPlugin:\n    pass\n',
        module.__dict__,
    )

    assert [cls.__name__ for _, cls in discover_plugins(module)] == ["Named"]
    assert unnamed_plugin_classes(module) == ["fake_builtin.Unnamed"]


def test_builtin_names_are_unique_per_registry_key():
    seen: dict[str, dict[str, str]] = {}
    for mod in import_builtin_modules():
        for registry_key, cls in discover_plugins(mod):
            if registry_key == "command":
                continue
            bucket = seen.setdefault(registry_key, {})
            assert cls.NAME not in bucket, f"Duplicate NAME '{cls.NAME}' in registry '{registry_key}': {bucket[cls.NAME]} vs {cls.__name__}"
            bucket[cls.NAME] = cls.__name__
