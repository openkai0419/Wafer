from PySide6 import QtWidgets

from wafer.builtins.mark.panel import MarkTagPanelPlugin
from wafer.builtins.mark.registry import MarkRegistry


def test_update_data_checks_the_badges_of_the_file_marks(qtbot):
    reg = MarkRegistry.instance()
    on = reg.add("Panel Mark On", "#112233", storage_scope="tag")
    off = reg.add("Panel Mark Off", "#445566", storage_scope="tag")
    try:
        plugin = MarkTagPanelPlugin()
        card = plugin.create_card(scope="tag")
        qtbot.addWidget(card)

        plugin.update_data({on: "1"}, {}, "/p", "h", "db", scope="tag")

        checked = {b.mark_id: b.isChecked() for b in card.findChildren(QtWidgets.QToolButton) if getattr(b, "mark_id", None) in (on, off)}
        assert checked == {on: True, off: False}
    finally:
        reg.remove(on)
        reg.remove(off)
