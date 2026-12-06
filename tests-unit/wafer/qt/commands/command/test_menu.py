import pytest
from unittest.mock import MagicMock

from wafer.qt.commands.command.menu import (
    split_menu_path,
    is_sep_token,
    sep_path,
    is_section_token,
    section_parts,
    prefixed_path,
    prefixed_item_token,
    normalize_command_meta,
    DragMenuGroup,
    MenuGroup,
    MenuHub,
)
from wafer.qt.commands.command.core import CommandMeta, CommandRegistry, register_command_defs


@pytest.fixture(autouse=True)
def _isolate_registry():
    reg = CommandRegistry.instance()
    prev = dict(reg._commands)
    yield
    reg._commands = prev


class TestSplitMenuPath:
    def test_simple(self):
        assert split_menu_path("file/open") == ["file", "open"]
        assert split_menu_path("/file//open/") == ["file", "open"]
        assert split_menu_path("cmd") == ["cmd"]

    def test_empty_string(self):
        assert split_menu_path("") == []


class TestIsSepToken:
    def test_separator(self):
        assert is_sep_token("-") is True

    def test_path_separator(self):
        assert is_sep_token("file/-") is True

    def test_not_separator(self):
        assert is_sep_token("file/open") is False

    def test_non_string(self):
        assert is_sep_token(42) is False

    def test_empty(self):
        assert is_sep_token("") is False


class TestSepPath:
    def test_simple_separator(self):
        assert sep_path("-") == []

    def test_path_separator(self):
        assert sep_path("file/-") == ["file"]

    def test_not_separator(self):
        assert sep_path("file/open") == []


class TestIsSectionToken:
    def test_section(self):
        assert is_section_token(":Label") is True

    def test_path_section(self):
        assert is_section_token("file/:Label") is True

    def test_not_section(self):
        assert is_section_token("file/open") is False

    def test_non_string(self):
        assert is_section_token(42) is False

    def test_empty(self):
        assert is_section_token("") is False


class TestSectionParts:
    def test_simple_section(self):
        assert section_parts(":Label") == ["Label"]

    def test_path_section(self):
        assert section_parts("file/:Label") == ["file", "Label"]

    def test_empty(self):
        assert section_parts("") == []


class TestPrefixedPath:
    def test_no_base(self):
        assert prefixed_path([], "cmd") == "cmd"

    def test_with_base(self):
        assert prefixed_path(["file"], "open") == "file/open"

    def test_already_prefixed(self):
        assert prefixed_path(["file"], "file/open") == "file/open"

    def test_different_prefix(self):
        assert prefixed_path(["file"], "view/zoom") == "file/view/zoom"


class TestPrefixedItemToken:
    def test_no_base(self):
        assert prefixed_item_token([], "cmd") == "cmd"

    def test_separator(self):
        result = prefixed_item_token(["file"], "-")
        assert result == "file/-"

    def test_section(self):
        result = prefixed_item_token(["file"], ":Label")
        assert result == "file/:Label"

    def test_command(self):
        result = prefixed_item_token(["file"], "open")
        assert result == "file/open"


class TestNormalizeCommandMeta:
    def test_basic(self):
        meta = CommandMeta(path="open", display="Open", func=lambda ctx: None)
        normalize_command_meta(["file"], meta)
        assert meta.id == "open"
        assert meta.path == "file/open"
        nested = CommandMeta(path="sub/deep/cmd", display="Cmd", func=lambda ctx: None)
        normalize_command_meta(["root"], nested)
        assert nested.id == "cmd"

    def test_no_path_raises(self):
        meta = CommandMeta(path="", display="X", func=lambda ctx: None)
        with pytest.raises(ValueError, match="path is required"):
            normalize_command_meta([], meta)

    def test_separator_path_raises(self):
        meta = CommandMeta(path="-", display="Sep", func=lambda ctx: None)
        with pytest.raises(ValueError, match="Invalid command path"):
            normalize_command_meta([], meta)

    def test_section_path_raises(self):
        meta = CommandMeta(path=":Label", display="Sec", func=lambda ctx: None)
        with pytest.raises(ValueError, match="Invalid command path"):
            normalize_command_meta([], meta)


class TestMenuHub:
    @pytest.fixture(autouse=True)
    def _reset_hub(self):
        hub = MenuHub.instance()
        prev_paths = dict(hub._all_paths)
        prev_by_menu = dict(hub._by_menu)
        prev_items = dict(hub._menu_items)
        yield
        hub._all_paths = prev_paths
        hub._by_menu = prev_by_menu
        hub._menu_items = prev_items
        hub._index_dirty = True

    def test_register_and_get_path(self):
        hub = MenuHub.instance()

        class FakeMenu:
            pass

        hub.register_paths(FakeMenu, {"open": "file/open"}, ["file/open"])
        assert hub.get_path_by_command_id("open") == "file/open"

    def test_get_path_unknown_command(self):
        hub = MenuHub.instance()
        assert hub.get_path_by_command_id("nonexistent") == ""

    def test_has_folder(self):
        hub = MenuHub.instance()

        class FakeMenu:
            pass

        hub.register_paths(FakeMenu, {"open": "file/open"}, ["file/open"])
        assert hub.has_folder("file")

    def test_has_folder_nonexistent(self):
        hub = MenuHub.instance()
        assert hub.has_folder("__nonexistent_folder__") is False

    def test_find_folder_prefixes_returns_nested_folder_path(self):
        hub = MenuHub.instance()

        class FakeMenu:
            pass

        hub.register_paths(FakeMenu, {"pf_a": "RootPF/Sub/pf_a", "pf_b": "RootPF/Sub/pf_b"}, ["RootPF/Sub/pf_a", "RootPF/Sub/pf_b"])
        assert "RootPF/Sub" in hub.find_folder_prefixes("Sub")

    def test_collect_items_by_folder(self):
        hub = MenuHub.instance()

        class FakeMenu:
            pass

        hub.register_paths(FakeMenu, {"col_x": "Collect/col_x", "col_y": "Collect/col_y"}, ["Collect/col_x", "Collect/col_y"])
        assert len(hub.collect_items_by_folder("Collect")) >= 2

    def test_menu_group_register_with_separator_registers_all_commands(self):
        class SepGroup(MenuGroup):
            NAME = "__TestSepGroup__"
            PRIORITY = 100

            @classmethod
            def commands(cls):
                return [
                    CommandMeta(path="__test_sep_cmd1__", display="Cmd 1", func=lambda ctx: None),
                    "-",
                    CommandMeta(path="__test_sep_cmd2__", display="Cmd 2", func=lambda ctx: None),
                ]

        try:
            SepGroup.register()
            reg = CommandRegistry.instance()
            assert reg.has_command("__test_sep_cmd1__")
            assert reg.has_command("__test_sep_cmd2__")
        finally:
            MenuGroup._flags.pop(SepGroup, None)


def _group(name: str, priority: int, items: list):
    return type(f"_G_{name.replace('/', '_')}_{priority}", (MenuGroup,), {"NAME": name, "PRIORITY": priority, "commands": classmethod(lambda cls: list(items))})


def _noop(ctx):
    return None


class TestNestedMenuGroups:
    def test_nested_name_places_commands_under_the_parent_folder(self):
        _group("__TNest__/Grid", 10, [":Grid", CommandMeta(path="__tnest_grid__", display="G", func=_noop)]).register()
        hub = MenuHub.instance()
        assert hub.get_path_by_command_id("__tnest_grid__") == "__TNest__/Grid/__tnest_grid__"
        assert hub.find_folder_prefixes("Grid") == ["__TNest__/Grid"]

    def test_no_separator_between_blocks_that_are_each_one_submenu(self):
        _group("__TSep__", 10, [CommandMeta(path="__tsep_direct__", display="D", func=_noop)]).register()
        _group("__TSep__/A", 20, [CommandMeta(path="__tsep_a__", display="A", func=_noop)]).register()
        _group("__TSep__/B", 30, [CommandMeta(path="__tsep_b__", display="B", func=_noop)]).register()
        assert MenuHub.instance().collect_items_by_folder("__TSep__") == [
            "__TSep__/__tsep_direct__",
            "__TSep__/-",
            "__TSep__/A/__tsep_a__",
            "__TSep__/B/__tsep_b__",
        ]

    def test_placing_a_registered_command_elsewhere_keeps_its_path_without_warning(self, monkeypatch):
        warnings = []
        monkeypatch.setattr("wafer.qt.commands.command.menu.AppLogger.warning", lambda msg, *a, **k: warnings.append(msg))
        _group("__TPlace__", 10, [CommandMeta(path="__tplace_cmd__", display="C", func=_noop)]).register()
        _group("__TPlaceOther__", 20, ["__tplace_cmd__"]).register()
        hub = MenuHub.instance()
        assert hub.get_path_by_command_id("__tplace_cmd__") == "__TPlace__/__tplace_cmd__"
        assert "__TPlaceOther__/__tplace_cmd__" in hub.collect_items_by_folder("__TPlaceOther__")
        assert warnings == []

    def test_definition_replaces_a_path_that_only_came_from_a_placement(self):
        _group("__TPlaceFirst__", 10, ["__tplace_late__"]).register()
        _group("__TPlaceDef__", 20, [CommandMeta(path="__tplace_late__", display="L", func=_noop)]).register()
        assert MenuHub.instance().get_path_by_command_id("__tplace_late__") == "__TPlaceDef__/__tplace_late__"

    def test_block_order_puts_builtin_groups_first(self):
        from wafer.plugin.registry import CommandGroupRegistry

        builtin = _group("__TOrder__", 0, [CommandMeta(path="__torder_builtin__", display="B", func=_noop)])
        saved = _group("__TOrder__/A", 0, [CommandMeta(path="__torder_a__", display="A", func=_noop)])
        unsaved = _group("__TOrder__/B", 0, [CommandMeta(path="__torder_b__", display="B", func=_noop)])
        same_name = _group("__TOrder__", 0, [CommandMeta(path="__torder_same_name__", display="S", func=_noop)])
        previous = MenuHub._instance
        MenuHub._instance = None
        hub = MenuHub.instance()
        reg = CommandGroupRegistry()

        def blocks():
            return [s for s in hub.collect_items_by_folder("__TOrder__") if not s.endswith("/-")]

        try:
            reg.register(unsaved)
            reg.register(saved)
            reg.register_builtin(builtin)
            reg.activate("viewer")
            reg.set_order(["__TOrder__/A"])
            assert blocks() == ["__TOrder__/__torder_builtin__", "__TOrder__/A/__torder_a__", "__TOrder__/B/__torder_b__"]

            reg.register(same_name)
            reg.activate("viewer")
            reg.set_order(["__TOrder__", "__TOrder__/A"])
            assert blocks() == ["__TOrder__/__torder_builtin__", "__TOrder__/__torder_same_name__", "__TOrder__/A/__torder_a__", "__TOrder__/B/__torder_b__"]
        finally:
            MenuHub._instance = previous


class TestMenuGroupRegister:
    def test_register_reads_the_commands_once_per_class(self):
        calls = []

        def commands(cls):
            calls.append(cls)
            return [CommandMeta(path="__tonce_cmd__", display="O", func=_noop)]

        group = type("_TOnce", (MenuGroup,), {"NAME": "__TOnce__", "PRIORITY": 10, "commands": classmethod(commands)})
        group.register()
        group.register()
        assert calls == [group]
        assert MenuHub.instance().get_path_by_command_id("__tonce_cmd__") == "__TOnce__/__tonce_cmd__"
        assert CommandRegistry.instance().get_command("__tonce_cmd__").meta.path == "__TOnce__/__tonce_cmd__"

    def test_a_subclass_can_wrap_register(self):
        class Gated(MenuGroup):
            NAME = "__TGated__"
            PRIORITY = 10
            enabled = False

            @classmethod
            def commands(cls):
                return [CommandMeta(path="__tgated_cmd__", display="G", func=_noop)]

            @classmethod
            def register(cls):
                if not cls.enabled:
                    return
                super().register()

        Gated.register()
        assert not CommandRegistry.instance().has_command("__tgated_cmd__")
        Gated.enabled = True
        Gated.register()
        assert CommandRegistry.instance().has_command("__tgated_cmd__")
        assert MenuHub.instance().collect_items_by_folder("__TGated__") == ["__TGated__/__tgated_cmd__"]

    def test_a_drag_group_registers_its_commands_without_menu_items(self):
        meta = CommandMeta(path="__tdrag_cmd__", display="D", category="drag", drag_callbacks={"start": _noop})
        type("_TDrag", (DragMenuGroup,), {"NAME": "__TDrag__", "PRIORITY": 10, "commands": classmethod(lambda cls: [meta])}).register()
        hub = MenuHub.instance()
        assert CommandRegistry.instance().get_command("__tdrag_cmd__").meta is meta
        assert meta.path == "__TDrag__/__tdrag_cmd__"
        assert hub.get_path_by_command_id("__tdrag_cmd__") == ""
        assert not hub.has_folder("__TDrag__")

    def test_a_drag_group_takes_only_command_metas(self):
        group = type("_TDragBad", (DragMenuGroup,), {"NAME": "__TDragBad__", "PRIORITY": 10, "commands": classmethod(lambda cls: ["-"])})
        with pytest.raises(ValueError, match="list\\[CommandMeta\\]"):
            group.register()

    def test_a_folder_read_between_registrations_shows_the_later_ones(self):
        hub = MenuHub.instance()
        _group("__TLate__", 10, [CommandMeta(path="__tlate_a__", display="A", func=_noop)]).register()
        assert hub.collect_items_by_folder("__TLate__") == ["__TLate__/__tlate_a__"]
        assert hub.find_folder_prefixes("__TLateSub__") == []
        _group("__TLate__/__TLateSub__", 20, [CommandMeta(path="__tlate_b__", display="B", func=_noop)]).register()
        assert hub.collect_items_by_folder("__TLate__") == ["__TLate__/__tlate_a__", "__TLate__/-", "__TLate__/__TLateSub__/__tlate_b__"]
        assert hub.has_folder("__TLate__/__TLateSub__")
        assert hub.find_folder_prefixes("__TLateSub__") == ["__TLate__/__TLateSub__"]
