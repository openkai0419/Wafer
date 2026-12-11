from wafer.qt.widgets.compact_controls import DropdownButton, ToggleButton


class TestToggleButton:
    def test_initial_unchecked(self, qtbot):
        btn = ToggleButton("Trim")
        qtbot.addWidget(btn)
        assert not btn.isChecked()
        assert "\u25b8" in btn.text()

    def test_initial_checked(self, qtbot):
        btn = ToggleButton("Trim", True)
        qtbot.addWidget(btn)
        assert btn.isChecked()
        assert "\u25be" in btn.text()

    def test_toggle_emits_and_updates(self, qtbot):
        btn = ToggleButton("Test")
        qtbot.addWidget(btn)
        received = []
        btn.toggled.connect(received.append)
        btn.setChecked(True)
        assert received == [True]
        assert "\u25be" in btn.text()


class TestDropdownButton:
    def test_initial_value(self, qtbot):
        btn = DropdownButton("Key", ["a", "b", "c"], "b")
        qtbot.addWidget(btn)
        assert btn.value() == "b"
        assert "b" in btn.text()

    def test_default_first_choice(self, qtbot):
        btn = DropdownButton("Key", ["x", "y"])
        qtbot.addWidget(btn)
        assert btn.value() == "x"

    def test_empty_choices(self, qtbot):
        btn = DropdownButton("Key", [])
        qtbot.addWidget(btn)
        assert btn.value() == ""

    def test_pick_emits_signal(self, qtbot):
        btn = DropdownButton("Key", ["a", "b", "c"], "a")
        qtbot.addWidget(btn)
        received = []
        btn.value_changed.connect(received.append)
        btn._pick("c")
        assert received == ["c"]
        assert btn.value() == "c"
