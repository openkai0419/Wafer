import pytest

from wafer.builtins.commands import query
from wafer.builtins.commands.query import QueryCommands
from wafer.qt.commands.binding.instance_registry import InstanceRegistry


def test_commands_include_sort_added_by_extension(monkeypatch):
    from wafer.plugin.query.base import BaseSortPlugin
    from wafer.plugin.query.handler import sort_registry

    class RatingSort(BaseSortPlugin):
        NAME = "rating"

    monkeypatch.setitem(sort_registry._plugins, "rating", RatingSort)

    items = {str(item.path): item for item in QueryCommands.commands() if hasattr(item, "path")}

    assert items["Sort By/qry.sort_rating"].display == "Rating"


class _Service:
    def __init__(self):
        self.params = {"contained_order": "separate"}
        self.executed = 0

    def get(self, key, default=None):
        return self.params.get(key, default)

    def set_param(self, key, value):
        self.params[key] = value

    def execute_if_auto(self):
        self.executed += 1


class _Ctx:
    def __init__(self, svc):
        self.svc = svc

    def get_instance(self, name):
        return self.svc if name == "SearchService" else None


@pytest.fixture
def svc(monkeypatch):
    service = _Service()
    registry = InstanceRegistry()
    monkeypatch.setattr(InstanceRegistry, "_instance", registry)
    monkeypatch.setattr(query, "_svc", lambda: service)
    return service


def _items():
    return {str(item.path): item for item in QueryCommands.commands() if hasattr(item, "path")}


def test_contained_order_commands_set_the_param_and_check_one(svc):
    items = _items()
    items["Contained Order/qry.contained_grouped"].func(_Ctx(svc))

    assert svc.get("contained_order") == "grouped"
    assert svc.executed == 1
    checked = {k: v.checked() for k, v in items.items() if k.startswith("Contained Order/")}
    assert checked == {
        "Contained Order/qry.contained_separate": False,
        "Contained Order/qry.contained_grouped": True,
        "Contained Order/qry.contained_grouped_reversed": False,
    }


def test_cycle_contained_order_wraps(svc):
    cycle = _items()["qry.cycle_contained_order"]
    seen = []
    for _ in range(3):
        cycle.func(_Ctx(svc))
        seen.append(svc.get("contained_order"))

    assert seen == ["grouped", "grouped_reversed", "separate"]


def test_cycle_contained_order_reports_the_new_order(svc, monkeypatch):
    from wafer.qt.common.notifier import Notifier

    notices = []
    monkeypatch.setattr(Notifier, "info", lambda text, **kw: notices.append(text))
    cycle = _items()["qry.cycle_contained_order"]
    for _ in range(3):
        cycle.func(_Ctx(svc))

    assert notices == ["Contained order: Grouped", "Contained order: Grouped, Reversed Inside", "Contained order: Separate"]


def test_choosing_a_contained_order_from_the_menu_does_not_notify(svc, monkeypatch):
    from wafer.qt.common.notifier import Notifier

    notices = []
    monkeypatch.setattr(Notifier, "info", lambda text, **kw: notices.append(text))
    _items()["Contained Order/qry.contained_grouped"].func(_Ctx(svc))

    assert notices == []
