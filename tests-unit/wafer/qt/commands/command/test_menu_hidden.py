from wafer.qt.commands.command.core import CommandMeta, CommandRegistry
from wafer.qt.commands.command.maker import MenuMaker
from wafer.qt.commands.command.menu import MenuGroup, MenuHub


def plan_tokens(plan):
    return [item.token for item in plan.items]


def test_hidden_command_is_registered_but_not_listed_in_picker_menu():
    class _HiddenMenu(MenuGroup):
        NAME = "__TestHiddenMenu__"

        @classmethod
        def commands(cls):
            return [
                CommandMeta(path="__test_hidden_visible_cmd__", display="Visible", func=lambda ctx: None),
                CommandMeta(path="__test_hidden_internal_cmd__", display="Internal", func=lambda ctx: None, hidden=True),
            ]

    _HiddenMenu.register()

    reg = CommandRegistry.instance()
    assert reg.has_command("__test_hidden_visible_cmd__")
    assert reg.has_command("__test_hidden_internal_cmd__")

    hub = MenuHub.instance()
    assert hub.get_path_by_command_id("__test_hidden_visible_cmd__") == "__TestHiddenMenu__/__test_hidden_visible_cmd__"
    assert hub.get_path_by_command_id("__test_hidden_internal_cmd__") == "__TestHiddenMenu__/__test_hidden_internal_cmd__"

    maker = MenuMaker()
    tokens = plan_tokens(maker.from_folder("__TestHiddenMenu__"))
    assert "__test_hidden_visible_cmd__" in tokens
    assert "__test_hidden_internal_cmd__" not in tokens
