import pytest

from wafer.builtins.commands import query
from wafer.builtins.commands.query import QueryCommands
from wafer.qt.commands.binding.instance_registry import InstanceRegistry


def _command_paths(items):
    return {str(item.path) for item in items if hasattr(item, "path")}


def test_commands_exclude_removed_query_option_commands():
    paths = _command_paths(QueryCommands.commands())

    assert "qry.search" in paths
    assert "qry.toggle_auto_execute" in paths
    assert "qry.toggle_auto_execute_on_file_update" in paths
    assert "qry.toggle_auto_execute_on_meta_update" in paths
    assert "qry.toggle_auto_execute_on_update" not in paths
    assert "qry.toggle_include_subfolders" in paths
    assert "Sort By/qry.sort_none" in paths
    assert "qry.cycle_sort" in paths
    assert "qry.cycle_order" in paths
    assert "Sort Order/qry.order_asc" in paths
    assert "Sort Order/qry.order_desc" in paths

    assert "Text Mode/qry.mode_glob" not in paths
    assert "Text Mode/qry.mode_like" not in paths
    assert "Join Mode/qry.keyword_and" not in paths
    assert "Join Mode/qry.keyword_or" not in paths
    assert "qry.cycle_mode" not in paths
    assert "qry.cycle_keyword" not in paths
    assert "qry.set_keyword_delimiter" not in paths


def test_requery_on_parameter_change_is_separated_from_auto_execute_on_updates():
    items = QueryCommands.commands()
    paths = [str(item.path) if hasattr(item, "path") else item for item in items]
    requery = paths.index("qry.toggle_auto_execute")

    assert items[requery].display == "Re-query on Parameter Change"
    assert paths[requery + 1 : requery + 4] == [
        "-",
        "qry.toggle_auto_execute_on_file_update",
        "qry.toggle_auto_execute_on_meta_update",
    ]


def test_commands_include_sort_added_by_extension(monkeypatch):
    from wafer.plugin.query.base import BaseSortPlugin
    from wafer.plugin.query.handler import sort_registry

    class RatingSort(BaseSortPlugin):
        NAME = "rating"

    monkeypatch.setitem(sort_registry._plugins, "rating", RatingSort)

    items = {str(item.path): item for item in QueryCommands.commands() if hasattr(item, "path")}

    assert items["Sort By/qry.sort_rating"].display == "Rating"
    assert items["Sort By/qry.sort_path"].display == "Path"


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
