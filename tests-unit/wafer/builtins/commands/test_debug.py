from wafer.builtins.commands import debug
from wafer.qt.commands.command.core import CommandRegistry


def test_debug_commands_stay_out_of_a_normal_build(monkeypatch):
    monkeypatch.setattr(debug, "DEV_MODE", False)
    monkeypatch.setattr(CommandRegistry, "_instance", None)

    debug.DebugCommands.register()

    assert CommandRegistry.instance().get_all_commands() == {}
