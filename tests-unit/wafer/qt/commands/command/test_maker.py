import pytest

from wafer.qt.commands.command.menu import MenuHub
from wafer.qt.commands.command.maker import MenuMaker
from wafer.qt.commands.command.core import CommandMeta


def plan_tokens(plan):
    return [item.token for item in plan.items]


def _register_dummy_menu():
    hub = MenuHub.instance()

    class _Dummy:
        pass

    cmd_paths = {
        "t.file.open": "file/t.file.open",
        "t.file.run": "file/t.file.run",
        "t.file.hide": "file/t.file.hide",
    }
    items = [
        "t.file.open",
        "t.file.run",
        "-",
        ":File",
        "t.file.hide",
    ]
    hub.register_paths(_Dummy, cmd_paths, items)


def test_menuplan_insert_by_id_applies_to_each_occurrence():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu(["t.file.open", "t.file.open"]).insert("t.file.open", [":X", "-", "t.file.run"])
    assert plan_tokens(plan) == [
        "t.file.open",
        ":X",
        "-",
        "t.file.run",
        "t.file.open",
        ":X",
        "-",
        "t.file.run",
    ]


def test_menuplan_insert_by_path_targets_single_token_match():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu(["file/t.file.open", "t.file.open"]).insert("file/t.file.open", ["t.file.run"])
    assert plan_tokens(plan) == ["file/t.file.open", "t.file.run", "t.file.open"]


def test_menuplan_hide_not_found_is_warning():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu(["t.file.open"]).hide(["t.file.missing"])
    assert plan_tokens(plan) == ["t.file.open"]


def test_menuplan_insert_not_found_is_error():
    _register_dummy_menu()
    maker = MenuMaker()
    with pytest.raises(ValueError):
        maker.menu(["t.file.open"]).insert("t.file.missing", ["t.file.run"])


def test_menuplan_add_appends_items():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu(["t.file.open"]).add(["-", "t.file.run"])
    assert plan_tokens(plan) == ["t.file.open", "-", "t.file.run"]


def test_menuplan_add_accepts_inline_command_meta():
    _register_dummy_menu()
    maker = MenuMaker()
    meta = CommandMeta(path="inline/t.inline", display="Inline", func=lambda ctx=None: None)
    plan = maker.menu(["t.file.open"]).add([meta])
    assert plan_tokens(plan)[-1] == "inline/t.inline"


def _unique_roots_from_tokens(tokens):
    seen = set()
    roots = []
    for t in tokens:
        if "/" not in t or t.startswith(":") or t == "-":
            continue
        r = t.split("/")[0]
        if r not in seen:
            seen.add(r)
            roots.append(r)
    return roots


class TestAllRootsPriority:
    @pytest.fixture(autouse=True)
    def _clean_hub(self):
        hub = MenuHub.instance()
        saved = (
            dict(hub._all_paths),
            dict(hub._by_menu),
            dict(hub._menu_items),
            dict(hub._folder_blocks),
            set(hub._folder_set),
            dict(hub._folder_prefix_map),
            list(hub._menu_order),
        )
        hub._all_paths.clear()
        hub._by_menu.clear()
        hub._menu_items.clear()
        hub._folder_blocks.clear()
        hub._folder_set.clear()
        hub._folder_prefix_map.clear()
        hub._menu_order = []
        hub._index_dirty = True
        yield
        hub._all_paths, hub._by_menu, hub._menu_items, hub._folder_blocks, hub._folder_set, hub._folder_prefix_map, hub._menu_order = saved
        hub._index_dirty = True

    @staticmethod
    def _make_group(name, priority, items, cmd_paths):
        ns = {"NAME": name, "PRIORITY": priority}
        cls = type(f"_G_{name}", (), ns)
        return cls, cmd_paths, items

    def _register(self, hub, groups):
        for cls, cmd_paths, items in groups:
            hub.register_paths(cls, cmd_paths, items)

    def test_roots_sorted_by_priority(self):
        hub = MenuHub.instance()
        groups = [
            self._make_group("Bravo", 20, ["Bravo/b.cmd"], {"b.cmd": "Bravo/b.cmd"}),
            self._make_group("Alpha", 10, ["Alpha/a.cmd"], {"a.cmd": "Alpha/a.cmd"}),
            self._make_group("Charlie", 30, ["Charlie/c.cmd"], {"c.cmd": "Charlie/c.cmd"}),
        ]
        self._register(hub, groups)
        maker = MenuMaker()
        plan = maker.all_roots()
        assert _unique_roots_from_tokens(plan_tokens(plan)) == ["Alpha", "Bravo", "Charlie"]

    def test_same_priority_preserves_insertion_order(self):
        hub = MenuHub.instance()
        groups = [
            self._make_group("Zulu", 0, ["Zulu/z.cmd"], {"z.cmd": "Zulu/z.cmd"}),
            self._make_group("Alpha", 0, ["Alpha/a.cmd"], {"a.cmd": "Alpha/a.cmd"}),
            self._make_group("Mid", 0, ["Mid/m.cmd"], {"m.cmd": "Mid/m.cmd"}),
        ]
        self._register(hub, groups)
        maker = MenuMaker()
        plan = maker.all_roots()
        assert _unique_roots_from_tokens(plan_tokens(plan)) == ["Zulu", "Alpha", "Mid"]

    def test_high_priority_at_bottom(self):
        hub = MenuHub.instance()
        groups = [
            self._make_group("Ext", 1000, ["Ext/x.cmd"], {"x.cmd": "Ext/x.cmd"}),
            self._make_group("Core", 10, ["Core/c.cmd"], {"c.cmd": "Core/c.cmd"}),
        ]
        self._register(hub, groups)
        maker = MenuMaker()
        plan = maker.all_roots()
        assert _unique_roots_from_tokens(plan_tokens(plan)) == ["Core", "Ext"]

    def test_menu_order_overrides_priority(self):
        hub = MenuHub.instance()
        groups = [
            self._make_group("Ext", 1000, ["Ext/x.cmd"], {"x.cmd": "Ext/x.cmd"}),
            self._make_group("Core", 10, ["Core/c.cmd"], {"c.cmd": "Core/c.cmd"}),
        ]
        self._register(hub, groups)
        hub.set_menu_order(["Ext", "Core"])
        maker = MenuMaker()
        plan = maker.all_roots()
        assert _unique_roots_from_tokens(plan_tokens(plan)) == ["Ext", "Core"]

    def test_ordered_items_placed_after_unordered(self):
        hub = MenuHub.instance()
        groups = [
            self._make_group("ExtA", 1000, ["ExtA/a.cmd"], {"a.cmd": "ExtA/a.cmd"}),
            self._make_group("Core", 10, ["Core/c.cmd"], {"c.cmd": "Core/c.cmd"}),
            self._make_group("ExtB", 2000, ["ExtB/b.cmd"], {"b.cmd": "ExtB/b.cmd"}),
        ]
        self._register(hub, groups)
        hub.set_menu_order(["ExtB", "ExtA"])
        maker = MenuMaker()
        plan = maker.all_roots()
        assert _unique_roots_from_tokens(plan_tokens(plan)) == ["Core", "ExtB", "ExtA"]

    def test_same_name_uses_min_priority(self):
        hub = MenuHub.instance()
        groups = [
            self._make_group("View", 55, ["View/a.cmd"], {"a.cmd": "View/a.cmd"}),
            self._make_group("View", 1200, ["View/b.cmd"], {"b.cmd": "View/b.cmd"}),
            self._make_group("Other", 100, ["Other/o.cmd"], {"o.cmd": "Other/o.cmd"}),
        ]
        self._register(hub, groups)
        maker = MenuMaker()
        plan = maker.all_roots()
        assert _unique_roots_from_tokens(plan_tokens(plan)) == ["View", "Other"]


def test_unfound_command_returns_an_unfound_item():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu(["t.file.open", "no.such.cmd", "t.file.run"])
    assert [(item.kind, item.command_id) for item in plan.items] == [("cmd", "t.file.open"), ("unfound", "no.such.cmd"), ("cmd", "t.file.run")]


def test_unfound_path_command_returns_an_unfound_item():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu(["some/folder/no.exist"])
    assert [(item.kind, item.command_id) for item in plan.items] == [("unfound", "no.exist")]


def test_unfound_does_not_break_other_items():
    _register_dummy_menu()
    maker = MenuMaker()
    plan = maker.menu([":Section", "t.file.open", "missing.cmd", "-", "t.file.run"])
    assert [(item.kind, item.token) for item in plan.items] == [("section", ":Section"), ("cmd", "t.file.open"), ("unfound", "missing.cmd"), ("sep", "-"), ("cmd", "t.file.run")]


def _group(name: str, priority: int, items: list):
    from wafer.qt.commands.command.menu import MenuGroup

    return type(f"_MG_{name.replace('/', '_')}_{priority}", (MenuGroup,), {"NAME": name, "PRIORITY": priority, "commands": classmethod(lambda cls: list(items))})


def _noop(ctx):
    return None


def test_from_folder_with_a_nested_path_flattens_to_that_folder():
    _group("__MNest__/Viewer", 10, [":Viewer", CommandMeta(path="__mnest_zoom__", display="Zoom", func=_noop)]).register()
    tokens = plan_tokens(MenuMaker().from_folder("__MNest__/Viewer"))
    assert tokens == [":Viewer", "__mnest_zoom__"]


def test_from_folder_joins_a_list_of_folders_with_a_separator():
    _group("__MJoinA__", 10, [CommandMeta(path="__mjoin_a__", display="A", func=_noop)]).register()
    _group("__MJoinB__", 10, [CommandMeta(path="__mjoin_b__", display="B", func=_noop)]).register()
    assert plan_tokens(MenuMaker().from_folder(["__MJoinA__", "__MJoinB__"])) == ["__mjoin_a__", "-", "__mjoin_b__"]


def test_hide_folder_also_drops_its_sections_and_separators():
    _group("__MHide__", 10, [":Header", CommandMeta(path="__mhide_a__", display="A", func=_noop), "-", CommandMeta(path="__mhide_b__", display="B", func=_noop)]).register()
    _group("__MKeep__", 10, [CommandMeta(path="__mkeep_a__", display="K", func=_noop)]).register()
    tokens = plan_tokens(MenuMaker().menu(["__MHide__", "__MKeep__"]).hide(["__MHide__"]))
    assert tokens == ["__MKeep__/__mkeep_a__"]


def test_hide_a_nested_folder_drops_only_that_folder():
    _group("__MOuter__/Inner", 10, [":Inner", CommandMeta(path="__mouter_inner__", display="I", func=_noop)]).register()
    _group("__MOuter__", 10, [CommandMeta(path="__mouter_keep__", display="K", func=_noop)]).register()
    tokens = plan_tokens(MenuMaker().menu(["__MOuter__"]).hide(["__MOuter__/Inner"]))
    assert [token for token in tokens if not token.endswith("/-")] == ["__MOuter__/__mouter_keep__"]


def test_all_roots_puts_the_fixed_roots_first_in_their_order():
    from wafer.qt.commands.command.menu import MenuPath

    _group("__MExtraRoot__", -1000, [CommandMeta(path="__mextra_root__", display="E", func=_noop)]).register()
    roots = []
    for token in plan_tokens(MenuMaker().all_roots()):
        root = token.split("/")[0]
        if root not in roots:
            roots.append(root)
    fixed = [r for r in roots if r in MenuPath.ROOTS]
    assert fixed == [r for r in MenuPath.ROOTS if r in fixed]
    assert roots[: len(fixed)] == fixed
    assert roots.index("__MExtraRoot__") >= len(fixed)
