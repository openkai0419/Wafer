class TestElidingLabel:
    def test_keeps_full_text_in_tooltip_and_small_minimum_hint(self, qtbot):
        from wafer.qt.widgets.eliding import ElidingLabel

        label = ElidingLabel("A" * 200, minimum_hint_width=40)
        qtbot.addWidget(label)
        assert label.toolTip() == "A" * 200
        assert label.full_text() == "A" * 200
        assert label.minimumSizeHint().width() == 40


class TestElidingToolButton:
    def test_keeps_full_text_in_tooltip_and_small_minimum_hint(self, qtbot):
        from wafer.qt.widgets.eliding import ElidingToolButton

        button = ElidingToolButton("B" * 200, minimum_hint_width=24, width_margin=8)
        qtbot.addWidget(button)
        assert button.toolTip() == "B" * 200
        assert button.full_text() == "B" * 200
        assert button.minimumSizeHint().width() == 24


def test_both_widgets_elide_to_their_width_and_restore_full_text(qtbot):
    from wafer.qt.widgets.eliding import ElidingLabel, ElidingToolButton

    for cls in (ElidingLabel, ElidingToolButton):
        widget = cls("C" * 200)
        qtbot.addWidget(widget)
        widget.show()
        widget.resize(60, 20)
        assert widget.text() != "C" * 200
        assert widget.text().endswith("…")
        widget.resize(4000, 20)
        assert widget.text() == "C" * 200
        assert widget.full_text() == "C" * 200
        widget.close()
