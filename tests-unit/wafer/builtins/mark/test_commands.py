import pytest

from wafer.builtins.mark import commands as mark_commands
from wafer.qt.commands.command.context import CommandContext, Lazy


@pytest.fixture
def sent(monkeypatch):
    batches = []
    monkeypatch.setattr(mark_commands, "_resolve_id", lambda name: name)
    monkeypatch.setattr(mark_commands, "_send_batch", lambda ctx, paths, upserts, deletes, *, scope: batches.append(paths))
    return batches


@pytest.mark.parametrize(
    ("extras", "expected"),
    [
        ({"paths": ["a", "b", "a"], "path": "z"}, ["a", "b", "a"]),
        ({"paths": ["a", None, ""]}, ["a"]),
        ({"paths": [], "path": "z"}, ["z"]),
        ({"paths": ("a",), "path": "z"}, ["z"]),
        ({"paths": Lazy(lambda: ["a", "b"])}, ["a", "b"]),
        ({"path": "z"}, ["z"]),
    ],
)
def test_mark_commands_take_the_paths_from_the_context(sent, extras, expected):
    mark_commands.remove_mark(CommandContext.create(None, "*", extras=extras), name="fav")
    assert sent == [expected]


def test_mark_commands_without_paths_send_nothing(sent):
    mark_commands.remove_mark(CommandContext.create(None, "*", extras={"paths": [None]}), name="fav")
    mark_commands.remove_mark(CommandContext.create(None, "*"), name="fav")
    assert sent == []
