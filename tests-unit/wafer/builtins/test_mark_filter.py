import pytest

from wafer.builtins.filters import DirectoryFilter
from wafer.builtins.mark.filter import MarkFilter
from wafer.builtins.sorts import NaturalPathSort
from wafer.core.db.file_db import FileDB
from wafer.core.db.query import FileSearchEngine
from wafer.plugin.query.composer import SearchComposer


def _norm(p):
    return p


@pytest.fixture
def mark_engine(tmp_path):
    db_path = tmp_path / "marks.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    files = ["C:/m/a.jpg", "C:/m/b.jpg", "C:/m/c.jpg", "C:/m/d.jpg"]
    db.upsert_sources([(p, f"h{i}", 1, 1.0, None, None) for i, p in enumerate(files)], [(p, p, None, 1.0, None) for p in files])
    db.upsert_results(
        [],
        [("C:/m/a.jpg", "mark.1", "1", None), ("C:/m/b.jpg", "mark.2", "1", None)],
        [("C:/m/a.jpg", "mark.2", "1", None), ("C:/m/c.jpg", "mark.1", "1", None), ("C:/m/c.jpg", "mark.2", "1", None)],
        [],
    )
    db.close()
    engine = FileSearchEngine(db_path)
    yield engine
    engine.close()


@pytest.mark.parametrize("scope", [[], [(DirectoryFilter, {"directories": ["C:/m"]}, None)]], ids=["set", "per_file"])
@pytest.mark.parametrize(
    ("mark_ids", "mode", "expected"),
    [
        (["1"], "OR", ["C:/m/a.jpg", "C:/m/c.jpg"]),
        (["1", "2"], "OR", ["C:/m/a.jpg", "C:/m/b.jpg", "C:/m/c.jpg"]),
        (["1", "2"], "AND", ["C:/m/a.jpg", "C:/m/c.jpg"]),
        (["1", "1"], "AND", ["C:/m/a.jpg", "C:/m/c.jpg"]),
    ],
)
def test_mark_filter_matches_marks_in_meta_and_tags(mark_engine, mark_ids, mode, expected, scope):
    paths, _, _ = SearchComposer().execute(mark_engine, [(MarkFilter, {"mark_ids": mark_ids, "mode": mode}, None), *scope], NaturalPathSort, True)
    assert paths == expected


def test_mark_filter_empty_returns_none():
    sql, params = MarkFilter.build_file_query({"mark_ids": []}, _norm)
    assert sql is None
    assert params == []


def test_mark_filter_or_single_id():
    sql, params = MarkFilter.build_file_query({"mark_ids": ["1"], "mode": "OR"}, _norm)
    assert sql is not None
    assert "meta_info" in sql.lower()
    assert "tags" in sql.lower()
    assert "UNION ALL" in sql
    assert params.count("mark.1") == 2


def test_mark_filter_or_multi():
    sql, params = MarkFilter.build_file_query({"mark_ids": ["1", "2"], "mode": "OR"}, _norm)
    assert sql is not None
    assert "mark.1" in params and "mark.2" in params
    assert params.count("mark.1") == 2


def test_mark_filter_and_multi():
    sql, params = MarkFilter.build_file_query({"mark_ids": ["1", "2", "3"], "mode": "AND"}, _norm)
    assert sql is not None
    assert "GROUP BY" in sql
    assert "HAVING" in sql
    assert "UNION ALL" in sql
    assert params[-1] == 3
    assert params.count("mark.1") == 2


def test_mark_filter_and_single_falls_back():
    sql, params = MarkFilter.build_file_query({"mark_ids": ["1"], "mode": "AND"}, _norm)
    assert sql is not None
    assert "GROUP BY" not in sql
