import inspect
import types

from wafer.builtins.registration import import_builtin_modules, register_all
from wafer.plugin.loader import discover_plugins, plugin_base_kinds
from wafer.plugin.registry import PluginBase

SHARED_INTERMEDIATE_BASES: set[str] = set()


def unnamed_plugin_classes(module) -> list[str]:
    bases = plugin_base_kinds()
    return [
        f"{module.__name__}.{cls.__qualname__}"
        for _, cls in inspect.getmembers(module, inspect.isclass)
        if cls.__module__ == module.__name__ and cls not in bases and issubclass(cls, tuple(bases)) and not getattr(cls, "NAME", "")
    ]


class TestBuiltinModuleDiscovery:
    def test_import_builtin_modules_returns_modules(self):
        modules = import_builtin_modules()
        assert len(modules) > 0
        for mod in modules:
            assert inspect.ismodule(mod)

    def test_discover_plugins_finds_plugins(self):
        modules = import_builtin_modules()
        all_found = []
        for mod in modules:
            all_found.extend(discover_plugins(mod))
        assert len(all_found) > 0

    def test_discovered_builtins_are_pluginbase_subclass(self):
        modules = import_builtin_modules()
        for mod in modules:
            for registry_key, cls in discover_plugins(mod):
                assert issubclass(cls, PluginBase), f"{cls.__name__} is not PluginBase"

    def test_every_builtin_plugin_class_has_a_name(self):
        unnamed = [name for mod in import_builtin_modules() for name in unnamed_plugin_classes(mod) if name not in SHARED_INTERMEDIATE_BASES]
        assert unnamed == [], "These classes are never registered. Give them a NAME, or list them in SHARED_INTERMEDIATE_BASES if they are shared bases."

    def test_finds_a_plugin_class_that_discovery_drops(self):
        module = types.ModuleType("fake_builtin")
        exec(
            "from wafer.plugin.query.base import BaseSortPlugin\n"
            "class Named(BaseSortPlugin):\n"
            '    NAME = "named"\n'
            "class Unnamed(BaseSortPlugin):\n"
            "    pass\n"
            "class NotAPlugin:\n"
            "    pass\n",
            module.__dict__,
        )

        assert [cls.__name__ for _, cls in discover_plugins(module)] == ["Named"]
        assert unnamed_plugin_classes(module) == ["fake_builtin.Unnamed"]

    def test_discovered_builtins_have_int_priority(self):
        modules = import_builtin_modules()
        for mod in modules:
            for registry_key, cls in discover_plugins(mod):
                assert isinstance(cls.PRIORITY, int), f"{cls.__name__}.PRIORITY is not int"


class TestBuiltinNAMEUniqueness:
    def test_names_unique_per_registry_key(self):
        modules = import_builtin_modules()
        seen: dict[str, dict[str, str]] = {}
        for mod in modules:
            for registry_key, cls in discover_plugins(mod):
                if registry_key == "command":
                    continue
                bucket = seen.setdefault(registry_key, {})
                assert cls.NAME not in bucket, f"Duplicate NAME '{cls.NAME}' in registry '{registry_key}': {bucket[cls.NAME]} vs {cls.__name__}"
                bucket[cls.NAME] = cls.__name__

    def test_valid_registry_keys(self):
        valid_keys = {"viewer", "grid", "grid_overlay", "collector", "parser", "filter", "sort", "layout", "panel", "key_value_panel", "rename_source", "command", "imageloader"}
        modules = import_builtin_modules()
        for mod in modules:
            for registry_key, cls in discover_plugins(mod):
                assert registry_key in valid_keys, f"{cls.__name__} has invalid registry_key: {registry_key}"


class TestBuiltinExpectedPlugins:
    EXPECTED_GRID: set[str] = set()
    EXPECTED_GRID_OVERLAY = {"mark_overlay"}
    EXPECTED_IMAGELOADER = {"system_thumbnail"}
    EXPECTED_VIEWER = {"image"}
    EXPECTED_FILTER = {"text", "directory"}
    EXPECTED_SORT = {"path", "name", "modified", "created", "size", "collected", "random"}
    EXPECTED_LAYOUT = {"justified", "masonry"}
    EXPECTED_PANEL = {"database_manager", "batch_renamer", "plugin_manager", "folder_manager"}
    EXPECTED_RENAME = {"name", "fixed", "seq", "datetime", "meta", "random", "ext"}

    def _collect_names_by_key(self):
        modules = import_builtin_modules()
        by_key: dict[str, set[str]] = {}
        for mod in modules:
            for registry_key, cls in discover_plugins(mod):
                by_key.setdefault(registry_key, set()).add(cls.NAME)
        return by_key

    def test_expected_imageloader_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_IMAGELOADER.issubset(by_key.get("imageloader", set()))

    def test_expected_grid_overlay_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_GRID_OVERLAY.issubset(by_key.get("grid_overlay", set()))

    def test_expected_viewer_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_VIEWER.issubset(by_key.get("viewer", set()))

    def test_expected_filter_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_FILTER.issubset(by_key.get("filter", set()))

    def test_expected_sort_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_SORT.issubset(by_key.get("sort", set()))

    def test_expected_layout_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_LAYOUT.issubset(by_key.get("layout", set()))

    def test_expected_panel_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_PANEL.issubset(by_key.get("panel", set()))

    def test_expected_rename_source_builtins(self):
        by_key = self._collect_names_by_key()
        assert self.EXPECTED_RENAME.issubset(by_key.get("rename_source", set()))
