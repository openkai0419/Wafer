from wafer.plugin.rename.base import RenameConfigWidget


class _Target:
    text = "a"
    count = 1
    mode = "x"


def test_controls_write_the_value_and_announce_the_change(qtbot):
    target = _Target()
    widget = RenameConfigWidget()
    qtbot.addWidget(widget)
    then = []
    edit = widget.add_text(target, "text")
    box = widget.add_number("n: ", target, "count", 0, 10, then=lambda: then.append(target.count))
    choice = widget.add_choice("Mode", ["x", "y"], target, "mode")
    changes = []
    widget.changed.connect(lambda: changes.append(True))

    edit.setText("b")
    box.setValue(7)
    choice._pick("y")

    assert (target.text, target.count, target.mode) == ("b", 7, "y")
    assert then == [7]
    assert len(changes) == 3
