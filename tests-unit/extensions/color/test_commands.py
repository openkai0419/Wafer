from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6 import QtGui
import pytest

from extensions.color import commands
from extensions.color.commands import apply_color_filter, apply_selected_color
from extensions.color.filter import ColorFilter
from extensions.color.widget import ColorFilterWidget
from wafer.app.viewer.widgets.search_container import SearchContainer
from wafer.plugin.query.handler import filter_registry


def test_apply_color_filter_appends_ratio_tolerance():
    search = SimpleNamespace(param_widgets=MagicMock(return_value=[]), apply_bars=MagicMock())
    apply_color_filter(search, hex_color="#ff0000", tolerance=1.0, mode="append_and", join="AND")
    bars = search.apply_bars.call_args.args[0]
    assert search.apply_bars.call_args.kwargs["mode"] == "append"
    assert "op" not in bars[0]
    assert bars[0]["params"]["mode"] == "OR"
    assert bars[0]["params"]["colors"][0]["tolerance"] == pytest.approx(1.0)


def test_apply_selected_color_updates_selected_widget():
    widget = SimpleNamespace(has_selection=MagicMock(return_value=True), replace_selected_color=MagicMock(return_value=True))
    search = SimpleNamespace(param_widgets=MagicMock(return_value=[widget]))
    apply_selected_color(search, hex_color="#ff0000")
    widget.replace_selected_color.assert_called_once_with("#FF0000")


def test_apply_selected_color_says_so_when_no_color_is_selected(qapp, monkeypatch):
    widget = ColorFilterWidget()
    before = widget.read_params()
    notifier = MagicMock()
    monkeypatch.setattr(commands, "Notifier", notifier)

    apply_selected_color(SimpleNamespace(param_widgets=MagicMock(return_value=[widget])), hex_color="#ff0000")

    notifier.info.assert_called_once()
    assert widget.read_params() == before


def test_apply_color_filter_appends_to_last_color_widget(qapp):
    first = ColorFilterWidget()
    last = ColorFilterWidget()
    first.add_color("#445566")
    last.add_color("#445566")
    search = SimpleNamespace(param_widgets=MagicMock(return_value=[first, last]), apply_bars=MagicMock())

    apply_color_filter(search, hex_color="#112233", tolerance=0.25)

    colors = last.read_params()["colors"]
    assert colors[-1]["hex"] == "#112233".upper()
    assert colors[-1]["tolerance"] == pytest.approx(0.25)
    search.apply_bars.assert_not_called()


def test_apply_color_filter_ignores_existing_duplicate_color(qapp):
    color_widget = ColorFilterWidget()
    color_widget.add_color("#112233", 0.25)
    before = color_widget.read_params()["colors"]
    search = SimpleNamespace(param_widgets=MagicMock(return_value=[color_widget]), apply_bars=MagicMock())

    apply_color_filter(search, hex_color="#112233", tolerance=0.5)

    after = color_widget.read_params()["colors"]
    assert after == before
    search.apply_bars.assert_not_called()


class TestClickedColorBecomesTheFilter:
    @pytest.fixture()
    def search(self, qapp, monkeypatch):
        monkeypatch.setattr(filter_registry, "get", lambda name: ColorFilter if name == "color" else None)
        container = SearchContainer()
        container._on_remove_row(container._rows[0])
        return container

    @staticmethod
    def _rows(search) -> list[tuple[bool, list[str]]]:
        return [(row.is_enabled(), [color["hex"] for color in row.get_param_widget().read_params()["colors"]]) for row in search.filter_rows("color")]

    def test_a_row_that_is_off_is_left_alone(self, search):
        apply_color_filter(search, hex_color="#112233")
        search.filter_rows("color")[0].set_enabled(False)

        apply_color_filter(search, hex_color="#112233")
        apply_color_filter(search, hex_color="#445566")

        assert self._rows(search) == [(False, ["#112233"]), (True, ["#112233", "#445566"])]

    def test_the_gray_of_a_row_just_added_is_replaced(self, search):
        search._add_row(ColorFilter)
        changed = MagicMock()
        search.filter_changed.connect(changed)

        apply_color_filter(search, hex_color="#112233", tolerance=0.25)

        assert self._rows(search) == [(True, ["#112233"])]
        assert search.param_widgets("color")[0].read_params()["colors"][0]["tolerance"] == pytest.approx(0.25)
        changed.assert_called_once()

        apply_color_filter(search, hex_color="#445566")
        assert self._rows(search) == [(True, ["#112233", "#445566"])]

    def test_the_gray_of_a_second_row_just_added_is_replaced(self, search):
        apply_color_filter(search, hex_color="#112233")
        search._add_row(ColorFilter)

        apply_color_filter(search, hex_color="#445566")

        assert self._rows(search) == [(True, ["#112233"]), (True, ["#445566"])]

    def test_a_gray_that_was_clicked_stays(self, search):
        search._add_row(ColorFilter)

        apply_color_filter(search, hex_color="#808080")
        apply_color_filter(search, hex_color="#112233")

        assert self._rows(search) == [(True, ["#808080", "#112233"])]

    def test_a_gray_that_was_picked_stays(self, search, monkeypatch):
        search._add_row(ColorFilter)
        monkeypatch.setattr("extensions.color.widget.ColorPickerDialog.get_color", lambda *args, **kwargs: QtGui.QColor("#808080"))
        search.param_widgets("color")[0]._rows[0]._on_swatch_clicked()

        apply_color_filter(search, hex_color="#112233")

        assert self._rows(search) == [(True, ["#808080", "#112233"])]

    def test_a_gray_whose_tolerance_was_changed_stays(self, search):
        search._add_row(ColorFilter)
        search.param_widgets("color")[0]._rows[0]._tolerance.setValue(35.0)

        apply_color_filter(search, hex_color="#112233")

        assert self._rows(search) == [(True, ["#808080", "#112233"])]
