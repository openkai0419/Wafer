import threading

from wafer.app.viewer.search import SearchService
from wafer.builtins.filters import TextFilter, DirectoryFilter, ContainedFilesFilter


def _make_service():
    return SearchService(dbpath_getter=lambda: ":memory:")


def test_set_param_no_change():
    svc = _make_service()
    received = []
    svc.params_changed.connect(lambda d: received.append(d))
    val = svc.get("ascending")
    svc.set_param("ascending", val)
    assert received == []


def test_set_params_batch():
    svc = _make_service()
    received = []
    svc.params_changed.connect(lambda d: received.append(d))
    svc.set_params({"sort_by": "size", "ascending": False})
    assert svc.get("sort_by") == "size"
    assert svc.get("ascending") is False
    assert len(received) == 1
    assert "sort_by" in received[0]


def test_set_params_no_change():
    svc = _make_service()
    received = []
    svc.params_changed.connect(lambda d: received.append(d))
    svc.set_params({})
    assert received == []


def test_set_keys():
    svc = _make_service()
    svc.set_keys(["key1", "key2"])
    entries = svc.build_filter_entries()
    text_entry = entries[0]
    assert text_entry[0] is TextFilter
    assert text_entry[1]["keys"] == ["key1", "key2"]


def test_set_directories():
    svc = _make_service()
    svc.set_directories(["/dir/a", "/dir/b"])
    entries = svc.build_filter_entries()
    assert len(entries) == 2
    assert entries[1][0] is DirectoryFilter
    assert entries[1][1]["directories"] == ["/dir/a", "/dir/b"]


def test_build_filter_entries_basic():
    svc = _make_service()
    assert svc.build_filter_entries()[0][1]["trim_keywords"] is True
    svc.set_param("keywords", "test")
    svc.set_param("query_mode", "GLOB")
    svc.set_param("keyword_mode", "AND")
    svc.set_param("keyword_separator", ";")
    svc.set_param("trim_keywords", False)
    entries = svc.build_filter_entries()
    assert len(entries) == 1
    text_cls, text_params, op = entries[0]
    assert text_cls is TextFilter
    assert text_params["keywords"] == "test"
    assert text_params["query_mode"] == "GLOB"
    assert text_params["keyword_mode"] == "AND"
    assert text_params["keyword_separator"] == ";"
    assert text_params["trim_keywords"] is False
    assert op is None


def test_build_filter_entries_excludes_contained_files_when_disabled():
    svc = _make_service()
    svc.set_param("include_contained_files", False)
    entries = svc.build_filter_entries()
    assert entries[-1][0] is ContainedFilesFilter
    assert entries[-1][1] == {"include": False}


def test_resolve_sort():
    svc = _make_service()
    svc.set_param("sort_by", "modified")
    sort_cls = svc.resolve_sort()
    assert sort_cls.NAME == "modified"


def test_resolve_sort_default():
    svc = _make_service()
    sort_cls = svc.resolve_sort()
    assert sort_cls.NAME == "none"


def test_reset_state():
    svc = _make_service()
    svc.set_keys(["k"])
    svc.set_directories(["/d"])
    svc.reset_state()
    entries = svc.build_filter_entries()
    assert entries[0][1]["keys"] is None
    assert len(entries) == 1


def test_query_snapshot_changes_with_params():
    mutations = (
        lambda svc: svc.set_param("keywords", "changed"),
        lambda svc: svc.set_keys(["key1"]),
        lambda svc: svc.set_directories(["/dir"]),
        lambda svc: svc.set_param("include_contained_files", False),
        lambda svc: svc.set_param("contained_order", "grouped"),
    )
    for mutate in mutations:
        svc = _make_service()
        snap1 = svc._query_snapshot()
        mutate(svc)
        assert svc._query_snapshot() != snap1


def test_set_filter_entries_overrides_build():
    svc = _make_service()
    custom_entries = [(TextFilter, {"keywords": "custom", "keys": None, "query_mode": "GLOB", "keyword_mode": "AND", "keyword_separator": ","}, None)]
    svc.set_filter_entries(custom_entries)
    result = svc.build_filter_entries()
    assert len(result) == 1
    assert result[0][1]["keywords"] == "custom"


def test_set_filter_entries_none_reverts():
    svc = _make_service()
    svc.set_filter_entries([(TextFilter, {"keywords": "x"}, None)])
    svc.set_filter_entries(None)
    result = svc.build_filter_entries()
    assert result[0][1]["keywords"] == ""


def test_reset_state_clears_external_entries():
    svc = _make_service()
    svc.set_filter_entries([(TextFilter, {"keywords": "x"}, None)])
    svc.reset_state()
    result = svc.build_filter_entries()
    assert result[0][1]["keywords"] == ""


def test_snapshot_changes_with_external_entries():
    svc = _make_service()
    snap1 = svc._query_snapshot()
    svc.set_filter_entries([(TextFilter, {"keywords": "new", "keys": None, "query_mode": "GLOB", "keyword_mode": "AND", "keyword_separator": ","}, None)])
    snap2 = svc._query_snapshot()
    assert snap1 != snap2


def test_entries_builder_called_each_time():
    svc = _make_service()
    counter = [0]

    def builder():
        counter[0] += 1
        return [(TextFilter, {"keywords": f"kw{counter[0]}", "keys": None, "query_mode": "GLOB", "keyword_mode": "AND", "keyword_separator": ","}, None)]

    svc.set_entries_builder(builder)
    e1 = svc.build_filter_entries()
    e2 = svc.build_filter_entries()
    assert e1[0][1]["keywords"] == "kw1"
    assert e2[0][1]["keywords"] == "kw2"


def test_entries_builder_takes_priority_over_external():
    svc = _make_service()
    svc.set_filter_entries([(TextFilter, {"keywords": "static", "keys": None, "query_mode": "GLOB", "keyword_mode": "AND", "keyword_separator": ","}, None)])

    def builder():
        return [(TextFilter, {"keywords": "dynamic", "keys": None, "query_mode": "GLOB", "keyword_mode": "AND", "keyword_separator": ","}, None)]

    svc.set_entries_builder(builder)
    result = svc.build_filter_entries()
    assert result[0][1]["keywords"] == "dynamic"


def test_reset_state_keeps_entries_builder():
    svc = _make_service()
    svc.set_entries_builder(lambda: [(TextFilter, {"keywords": "x", "keys": None, "query_mode": "GLOB", "keyword_mode": "AND", "keyword_separator": ","}, None)])
    svc.reset_state()
    result = svc.build_filter_entries()
    assert result[0][1]["keywords"] == "x"


def _run_search_inline(svc, monkeypatch, execute):
    monkeypatch.setattr(svc._dispatcher, "post", lambda fn, **kwargs: fn())
    monkeypatch.setattr(svc._dispatcher, "invoke", lambda fn: fn())
    monkeypatch.setattr(svc._composer, "execute", execute)
    svc._start_search(("none", True, "separate", ()), [], None, True, "separate", True)


def _queue_searches(svc, monkeypatch, execute):
    tasks = []
    monkeypatch.setattr(svc._dispatcher, "post", lambda fn, **kwargs: tasks.append(fn))
    monkeypatch.setattr(svc._dispatcher, "invoke", lambda fn: fn())
    monkeypatch.setattr(svc._composer, "execute", execute)
    return tasks


def _execute_now(svc, force=False):
    svc._search_now(force=force)


def test_a_failed_search_clears_its_state(monkeypatch):
    svc = _make_service()
    failed, finished = [], []
    svc.search_failed.connect(lambda: failed.append(True))
    svc.search_finished.connect(lambda *a: finished.append(a))

    def broken(*args):
        raise RuntimeError("database is locked")

    _run_search_inline(svc, monkeypatch, broken)

    assert failed == [True]
    assert finished == []
    assert svc._running is None
    assert svc._last_snapshot is None


def test_a_database_that_is_updating_reports_updating_instead_of_a_result(monkeypatch):
    svc = _make_service()
    updating, finished, failed = [], [], []
    svc.database_updating.connect(lambda: updating.append(True))
    svc.search_finished.connect(lambda *a: finished.append(a))
    svc.search_failed.connect(lambda: failed.append(True))

    def updating_db(engine, *args):
        engine.updating = True
        return [], [], []

    _run_search_inline(svc, monkeypatch, updating_db)

    assert updating == [True]
    assert finished == [] and failed == []
    assert svc._running is None
    assert svc._last_snapshot is None


def test_a_new_search_stops_the_running_one_and_only_the_new_result_arrives(monkeypatch):
    svc = _make_service()
    finished, failed = [], []
    svc.search_finished.connect(lambda *a: finished.append(a))
    svc.search_failed.connect(lambda: failed.append(True))
    searched = []

    def execute(engine, entries, *args):
        keywords = entries[0][1]["keywords"]
        searched.append(keywords)
        return [keywords], [keywords], [1.0]

    tasks = _queue_searches(svc, monkeypatch, execute)
    svc.set_param("keywords", "old")
    _execute_now(svc)
    svc.set_param("keywords", "new")
    _execute_now(svc)
    for task in tasks:
        task()

    assert searched == ["new"]
    assert failed == []
    assert finished == [(["new"], ["new"], [1.0], {"new": 0})]


def test_execute_tells_a_db_update_from_a_user_search_inside_the_debounce(monkeypatch):
    svc = _make_service()
    requests = []
    monkeypatch.setattr(svc, "_search_now", lambda **kwargs: requests.append(kwargs))

    svc.execute(db_updated=True)
    svc.execute()
    SearchService._execute_requested.__wrapped__(svc)
    svc.execute(db_updated=True)
    svc.execute(db_updated=True)
    SearchService._execute_requested.__wrapped__(svc)
    SearchService._execute_requested.__wrapped__(svc)

    assert requests == [{"force": True, "db_updated": False}, {"force": True, "db_updated": True}]


def test_the_same_conditions_as_the_running_search_do_not_start_another(monkeypatch):
    svc = _make_service()
    tasks = _queue_searches(svc, monkeypatch, lambda *a: ([], [], []))

    _execute_now(svc)
    _execute_now(svc)

    assert len(tasks) == 1


def test_the_shown_conditions_are_not_searched_again(monkeypatch):
    svc = _make_service()
    tasks = _queue_searches(svc, monkeypatch, lambda *a: ([], [], []))
    _execute_now(svc)
    tasks.pop()()

    _execute_now(svc)
    assert tasks == []
    _execute_now(svc, force=True)
    assert len(tasks) == 1


def test_going_back_to_the_shown_conditions_replaces_a_running_search(monkeypatch):
    svc = _make_service()
    finished = []
    svc.search_finished.connect(lambda *a: finished.append(a[0]))
    tasks = _queue_searches(svc, monkeypatch, lambda engine, entries, *a: ([entries[0][1]["keywords"]], [""], [1.0]))
    svc.set_param("keywords", "a")
    _execute_now(svc)
    tasks.pop()()

    svc.set_param("keywords", "ab")
    _execute_now(svc)
    svc.set_param("keywords", "a")
    _execute_now(svc)
    for task in tasks:
        task()

    assert finished == [["a"], ["a"]]


def test_a_search_closes_its_engine(monkeypatch):
    svc = _make_service()
    closed = []
    monkeypatch.setattr("wafer.core.db.query.FileSearchEngine.close", lambda self: closed.append(self))

    _run_search_inline(svc, monkeypatch, lambda *a: ([], [], []))

    assert len(closed) == 1


def test_a_search_sends_the_path_index_built_off_main(monkeypatch):
    svc = _make_service()
    finished = []
    svc.search_finished.connect(lambda *a: finished.append(a))

    _run_search_inline(svc, monkeypatch, lambda *a: (["a", "b"], ["sa", "sb"], [1.0, 2.0]))

    assert finished == [(["a", "b"], ["sa", "sb"], [1.0, 2.0], {"a": 0, "b": 1})]


def test_only_a_user_search_logs_its_result_at_info(monkeypatch):
    svc = _make_service()
    infos = []
    monkeypatch.setattr("wafer.app.viewer.search.AppLogger.info", infos.append)
    tasks = _queue_searches(svc, monkeypatch, lambda *a: (["a"], [""], [1.0]))

    svc._search_now(db_updated=True)
    tasks.pop()()
    assert infos == []

    svc.set_param("keywords", "x")
    svc._search_now()
    tasks.pop()()
    assert len(infos) == 1


class _SlowSearches:
    def __init__(self, svc, monkeypatch):
        self.calls = []
        self.posted = 0
        self.in_flight = 0
        self.max_in_flight = 0
        self.finished = []
        self.lock = threading.Lock()
        svc.search_finished.connect(lambda *a: self.finished.append(a[0]))
        post = svc._dispatcher.post

        def counting_post(fn, **kwargs):
            self.posted += 1
            post(fn, **kwargs)

        monkeypatch.setattr(svc._dispatcher, "post", counting_post)
        monkeypatch.setattr("wafer.app.viewer.search.run_search", self.run_search)

    def run_search(self, dbpath, search, should_stop):
        call = {"gate": threading.Event(), "should_stop": should_stop, "dbpath": dbpath}
        with self.lock:
            self.calls.append(call)
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        call["gate"].wait(10)
        with self.lock:
            self.in_flight -= 1
        if should_stop():
            return None
        return [len(self.calls) - 1], [""], [1.0], {}

    def release(self, index):
        self.calls[index]["gate"].set()

    def stopped(self, index):
        return self.calls[index]["should_stop"]()


def _request(svc, **kwargs):
    svc._search_now(**kwargs)


def test_db_updates_during_a_search_keep_it_running_and_rerun_once(qtbot, monkeypatch):
    svc = _make_service()
    searches = _SlowSearches(svc, monkeypatch)
    _request(svc)
    qtbot.waitUntil(lambda: len(searches.calls) == 1)

    for _ in range(3):
        _request(svc, db_updated=True)

    assert not searches.stopped(0)
    assert searches.posted == 1
    searches.release(0)
    qtbot.waitUntil(lambda: len(searches.calls) == 2)
    assert searches.finished == [[0]]
    searches.release(1)
    qtbot.waitUntil(lambda: len(searches.finished) == 2)
    assert searches.finished == [[0], [1]]
    assert searches.posted == 2
    assert searches.max_in_flight == 1


def test_a_user_search_replaces_a_young_search_after_its_thread_exits(qtbot, monkeypatch):
    svc = _make_service()
    searches = _SlowSearches(svc, monkeypatch)
    svc.set_param("keywords", "a")
    _request(svc)
    qtbot.waitUntil(lambda: len(searches.calls) == 1)

    svc.set_param("keywords", "b")
    _request(svc)

    assert searches.stopped(0)
    assert searches.posted == 1
    searches.release(0)
    qtbot.waitUntil(lambda: len(searches.calls) == 2)
    searches.release(1)
    qtbot.waitUntil(lambda: len(searches.finished) == 1)
    assert searches.finished == [[1]]
    assert searches.max_in_flight == 1


def test_a_user_search_waits_for_a_search_that_ran_long(qtbot, monkeypatch):
    svc = _make_service()
    monkeypatch.setattr(svc, "CANCEL_WITHIN_SECONDS", 0)
    searches = _SlowSearches(svc, monkeypatch)
    svc.set_param("keywords", "a")
    _request(svc)
    qtbot.waitUntil(lambda: len(searches.calls) == 1)

    svc.set_param("keywords", "b")
    _request(svc)
    svc.set_param("keywords", "c")
    _request(svc)

    assert not searches.stopped(0)
    assert searches.posted == 1
    searches.release(0)
    qtbot.waitUntil(lambda: len(searches.calls) == 2)
    assert searches.finished == [[0]]
    searches.release(1)
    qtbot.waitUntil(lambda: len(searches.finished) == 2)
    assert searches.posted == 2
    assert searches.max_in_flight == 1
    assert svc._last_snapshot == svc._query_snapshot()


def _switchable_service():
    db = {"path": "A"}
    return SearchService(dbpath_getter=lambda: db["path"]), db


def test_switching_the_database_replaces_a_search_that_ran_long(qtbot, monkeypatch):
    svc, db = _switchable_service()
    monkeypatch.setattr(svc, "CANCEL_WITHIN_SECONDS", 0)
    searches = _SlowSearches(svc, monkeypatch)
    _request(svc)
    qtbot.waitUntil(lambda: len(searches.calls) == 1)

    db["path"] = "B"
    _request(svc)

    assert searches.stopped(0)
    assert searches.posted == 1
    searches.release(0)
    qtbot.waitUntil(lambda: len(searches.calls) == 2)
    assert searches.calls[1]["dbpath"] == "B"
    searches.release(1)
    qtbot.waitUntil(lambda: len(searches.finished) == 1)
    assert searches.finished == [[1]]
    assert searches.max_in_flight == 1


def test_a_result_from_a_database_switched_away_from_is_not_shown(qtbot, monkeypatch):
    svc, db = _switchable_service()
    searches = _SlowSearches(svc, monkeypatch)
    _request(svc)
    qtbot.waitUntil(lambda: len(searches.calls) == 1)

    db["path"] = "B"
    searches.release(0)
    qtbot.waitUntil(lambda: len(searches.calls) == 2)
    assert searches.finished == []
    assert searches.calls[1]["dbpath"] == "B"
    searches.release(1)
    qtbot.waitUntil(lambda: len(searches.finished) == 1)
    assert searches.finished == [[1]]
    assert searches.max_in_flight == 1


def test_switching_the_database_replaces_a_search_with_the_same_conditions(qtbot, monkeypatch):
    svc, db = _switchable_service()
    searches = _SlowSearches(svc, monkeypatch)
    _request(svc)
    qtbot.waitUntil(lambda: len(searches.calls) == 1)

    db["path"] = "B"
    _request(svc)

    assert searches.stopped(0)
    searches.release(0)
    qtbot.waitUntil(lambda: len(searches.calls) == 2)
    searches.release(1)
    qtbot.waitUntil(lambda: len(searches.finished) == 1)
    assert searches.finished == [[1]]
    assert searches.calls[1]["dbpath"] == "B"


def test_contained_order_is_passed_to_the_composer(monkeypatch):
    svc = _make_service()
    svc.set_param("contained_order", "grouped")
    seen = []

    def execute(engine, filter_entries, sort_plugin, ascending, contained_order):
        seen.append(contained_order)
        return [], [], []

    monkeypatch.setattr(svc._dispatcher, "post", lambda fn, **kwargs: fn())
    monkeypatch.setattr(svc._dispatcher, "invoke", lambda fn: fn())
    monkeypatch.setattr(svc._composer, "execute", execute)
    svc._search_now(force=True)

    assert seen == ["grouped"]


def test_changing_contained_order_reruns_the_search(monkeypatch):
    svc = _make_service()
    seen = []

    def execute(engine, filter_entries, sort_plugin, ascending, contained_order):
        seen.append(contained_order)
        return [], [], []

    monkeypatch.setattr(svc._dispatcher, "post", lambda fn, **kwargs: fn())
    monkeypatch.setattr(svc._dispatcher, "invoke", lambda fn: fn())
    monkeypatch.setattr(svc._composer, "execute", execute)
    svc._search_now()
    svc._search_now()
    svc.set_param("contained_order", "grouped_reversed")
    svc._search_now()

    assert seen == ["separate", "grouped_reversed"]
