import pytest
from PySide6 import QtCore, QtWidgets


def test_a_run_that_shows_nothing_fails(ui):
    with pytest.raises(AssertionError, match="showed no modal dialog or popup"):
        ui.run_modal(lambda: None, lambda dialog: None)


def test_a_run_that_shows_nothing_leaves_later_dialogs_alone(qtbot, ui):
    used = []
    with pytest.raises(AssertionError):
        ui.run_modal(lambda: None, used.append)
    dialog = QtWidgets.QDialog()
    qtbot.addWidget(dialog)
    dialog.setModal(True)
    dialog.show()
    qtbot.waitExposed(dialog)

    for _ in range(10):
        QtCore.QCoreApplication.processEvents()

    assert used == []
    assert dialog.isVisible()
    dialog.close()


def test_a_run_uses_the_dialog_it_opens_and_closes_it(qtbot, ui):
    dialog = QtWidgets.QDialog()
    qtbot.addWidget(dialog)

    assert ui.run_modal(dialog.exec, lambda shown: shown is dialog) is True
    assert not dialog.isVisible()
