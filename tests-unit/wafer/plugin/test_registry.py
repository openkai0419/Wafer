import pytest
from wafer.plugin.kinds import PLUGIN_KIND_LAYOUT, PLUGIN_KIND_VIEWER
from wafer.plugin.registry import PluginBase, PluginRegistry, CommandGroupRegistry


class _FakeGroup(PluginBase):
    NAME = "FakeA"
    PRIORITY = 10
    SCOPE = "viewer"
    _registered = False

    @classmethod
    def register(cls):
        cls._registered = True


class _FakeGroupB(PluginBase):
    NAME = "FakeB"
    PRIORITY = 20
    SCOPE = "tray"
    _registered = False

    @classmethod
    def register(cls):
        cls._registered = True


class _FakeGroupStar(PluginBase):
    NAME = "FakeStar"
    PRIORITY = 5
    SCOPE = "*"
    _registered = False

    @classmethod
    def register(cls):
        cls._registered = True


class _SharedName1(PluginBase):
    NAME = "Shared"
    PRIORITY = 10
    SCOPE = "viewer"
    _registered = False

    @classmethod
    def register(cls):
        cls._registered = True


class _SharedName2(PluginBase):
    NAME = "Shared"
    PRIORITY = 20
    SCOPE = "viewer"
    _registered = False

    @classmethod
    def register(cls):
        cls._registered = True


@pytest.fixture(autouse=True)
def _reset_flags():
    for cls in (_FakeGroup, _FakeGroupB, _FakeGroupStar, _SharedName1, _SharedName2):
        cls._registered = False
    yield


@pytest.fixture(autouse=True)
def _keep_menu_block_order():
    from wafer.qt.commands.command.menu import MenuHub

    hub = MenuHub.instance()
    saved = hub._block_sort
    yield
    hub._block_sort = saved
    hub._index_dirty = True


class TestCommandGroupRegistry:
    def test_register_and_list_all(self):
        reg = CommandGroupRegistry()
        reg.register(_FakeGroup)
        reg.register(_FakeGroupB)
        assert reg.list_all() == [_FakeGroup, _FakeGroupB]

    def test_duplicate_register_ignored(self):
        reg = CommandGroupRegistry()
        reg.register(_FakeGroup)
        reg.register(_FakeGroup)
        assert len(reg.list_all()) == 1

    def test_activate_filters_by_scope(self):
        reg = CommandGroupRegistry()
        reg.register(_FakeGroup)
        reg.register(_FakeGroupB)
        reg.register(_FakeGroupStar)
        reg.activate("viewer")
        assert _FakeGroup._registered is True
        assert _FakeGroupStar._registered is True
        assert _FakeGroupB._registered is False

    def test_activate_does_not_double_register(self):
        reg = CommandGroupRegistry()
        reg.register(_FakeGroup)
        reg.activate("viewer")
        assert _FakeGroup._registered is True
        _FakeGroup._registered = False
        reg.activate("viewer")
        assert _FakeGroup._registered is False

    def test_names_dedup(self):
        reg = CommandGroupRegistry()
        reg.register(_SharedName1)
        reg.register(_SharedName2)
        names = reg.names()
        assert names.count("Shared") == 1

    def test_set_order_changes_sort(self):
        reg = CommandGroupRegistry()
        reg.register(_FakeGroup)
        reg.register(_FakeGroupB)
        reg.set_order(["FakeB", "FakeA"])
        assert reg.list_all() == [_FakeGroupB, _FakeGroup]

    def test_set_order_orders_the_menu_blocks(self, monkeypatch):
        from wafer.qt.commands.command.menu import MenuHub

        monkeypatch.setattr(MenuHub, "_instance", None)
        hub = MenuHub.instance()
        reg = CommandGroupRegistry()
        for group in (_FakeGroup, _FakeGroupB):
            hub.register_paths(group, {}, [])
            reg.register(group)
        reg.set_order(["FakeB", "FakeA"])
        assert hub.ordered_menu_classes() == [_FakeGroupB, _FakeGroup]

    def test_activate_ignores_set_order(self):
        order = []

        class _P10(PluginBase):
            NAME = "P10"
            PRIORITY = 10
            SCOPE = "viewer"

            @classmethod
            def register(cls):
                order.append("P10")

        class _P20(PluginBase):
            NAME = "P20"
            PRIORITY = 20
            SCOPE = "viewer"

            @classmethod
            def register(cls):
                order.append("P20")

        reg = CommandGroupRegistry()
        reg.register(_P10)
        reg.register(_P20)
        reg.set_order(["P20", "P10"])
        reg.activate("viewer")
        assert order == ["P10", "P20"]

    def test_activate_error_does_not_block_others(self):
        class _Broken(PluginBase):
            NAME = "Broken"
            PRIORITY = 100
            SCOPE = "viewer"

            @classmethod
            def register(cls):
                raise RuntimeError("boom")

        reg = CommandGroupRegistry()
        reg.register(_Broken)
        reg.register(_FakeGroup)
        reg.activate("viewer")
        assert _FakeGroup._registered is True


def _plugin(name: str, priority: int = 0, label: str = ""):
    return type(label or f"_P_{name}", (PluginBase,), {"NAME": name, "PRIORITY": priority})


def _display_registry():
    return PluginRegistry(PLUGIN_KIND_LAYOUT)


def _builtins_and_extensions():
    reg = _display_registry()
    b1, b2 = _plugin("B1"), _plugin("B2")
    e1, e2, e3 = _plugin("E1"), _plugin("E2"), _plugin("E3")
    reg.register_builtin(b1)
    reg.register_builtin(b2)
    for cls in (e1, e2, e3):
        reg.register(cls)
    return reg, (b1, b2, e1, e2, e3)


def test_display_order_puts_builtins_first_then_saved_then_rest():
    reg, (b1, b2, e1, e2, e3) = _builtins_and_extensions()
    reg.set_order(["E3", "E1"])
    assert reg.list_all() == [b1, b2, e3, e1, e2]


def test_display_order_ignores_priority():
    reg = _display_registry()
    builtin, extension = _plugin("builtin", 0), _plugin("extension", 100)
    reg.register_builtin(builtin)
    reg.register(extension)
    assert reg.list_all() == [builtin, extension]
    reg.set_order(["extension", "builtin"])
    assert reg.list_all() == [builtin, extension]


def test_saved_order_with_builtin_or_missing_names_keeps_builtins_first():
    reg, (b1, b2, e1, e2, e3) = _builtins_and_extensions()
    reg.set_order(["B2", "gone", "E1"])
    assert reg.list_all() == [b1, b2, e1, e2, e3]


def test_extension_replacing_builtin_name_is_not_builtin_and_moves_to_end():
    reg = _display_registry()
    builtin_text, other, extension_text = _plugin("text"), _plugin("other"), _plugin("text", label="_ExtensionText")
    reg.register_builtin(builtin_text)
    reg.register(other)
    reg.register(extension_text)
    assert reg.list_all() == [other, extension_text]
    assert reg.is_builtin(extension_text) is False


def test_registering_the_same_class_again_keeps_its_place():
    reg = _display_registry()
    b1, e1 = _plugin("B1"), _plugin("E1")
    reg.register_builtin(b1)
    reg.register(e1)
    reg.register(b1)
    assert reg.list_all() == [b1, e1]
    assert reg.is_builtin(b1)


def test_same_name_with_equal_priority_keeps_the_later_class():
    reg = PluginRegistry()
    first, second = _plugin("same", 50, "_First"), _plugin("same", 50, "_Second")
    reg.register(first)
    reg.register(second)
    assert reg.list_all() == [second]


def test_priority_kind_keeps_saved_then_priority():
    reg = PluginRegistry(PLUGIN_KIND_VIEWER)
    low, high, saved = _plugin("low", 0), _plugin("high", 100), _plugin("saved", -5)
    reg.register_builtin(low)
    reg.register(high)
    reg.register(saved)
    assert reg.list_all() == [high, low, saved]
    reg.set_order(["gone", "saved"])
    assert reg.list_all() == [saved, high, low]


def test_display_order_accepts_classes_without_name():
    from wafer.plugin.registry import order_plugins

    nameless = type("_Nameless", (), {})
    saved = _plugin("saved")
    builtin = _plugin("builtin")
    result = order_plugins([nameless, saved, builtin], ["saved"], display_order=True, is_builtin=lambda cls: cls is builtin)
    assert result == [builtin, saved, nameless]


def test_display_name_is_display_name_or_name():
    from wafer.plugin.registry import plugin_title

    named = type("Named", (PluginBase,), {"NAME": "named", "DISPLAY_NAME": "Named One"})
    bare = type("Bare", (PluginBase,), {"NAME": "bare"})
    titled = type("Titled", (PluginBase,), {"NAME": "bare", "TITLE": "Grid"})
    assert [named.display_name(), bare.display_name()] == ["Named One", "bare"]
    assert [plugin_title(named), plugin_title(titled)] == ["Named One", "bare (Grid)"]


def test_menu_group_is_named_by_the_menu_it_fills():
    from wafer.plugin.registry import plugin_title
    from wafer.qt.commands.command.menu import MenuGroup

    group = type("ClipCommands", (MenuGroup,), {"NAME": "Widgets/Clip", "TITLE": "Grid"})
    renamed = type("RenamedCommands", (MenuGroup,), {"NAME": "Widgets/Clip", "DISPLAY_NAME": "Clip"})
    assert group.display_name() == "Widgets \u203a Clip"
    assert plugin_title(group) == "Widgets \u203a Clip (Grid)"
    assert renamed.display_name() == "Clip"
