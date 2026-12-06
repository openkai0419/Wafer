from __future__ import annotations

from contextlib import closing

import pytest

from extensions.color._color import rgb_to_packed
from extensions.color.filter import ColorFilter
from wafer.core.db.db_utils import open_readonly
from wafer.core.db.file_db import FileDB
from test_support.db_rows import filter_paths


def color_db(tmp_path, files, palette):
    db_path = tmp_path / "color.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.upsert_sources([(path, file_hash, 1, 1.0, None, None) for path, file_hash in files], [(path, path, None, 1.0, None) for path, _ in files])
    db.upsert_results([], [], [(path, f"color.{slot}", str(packed), packed) for path, slot, packed in palette], [])
    db.close()
    return db_path


def query(db_path, params):
    with closing(open_readonly(str(db_path))) as conn:
        return filter_paths(conn, ColorFilter, params)


def test_color_filter_sql_matches_tolerance(tmp_path):
    files = [("red.jpg", "h1"), ("mixed.jpg", "h2"), ("blue.jpg", "h3")]
    palette = [
        ("red.jpg", "palette.1", rgb_to_packed(255, 0, 0)),
        ("mixed.jpg", "palette.1", rgb_to_packed(230, 20, 20)),
        ("blue.jpg", "palette.1", rgb_to_packed(0, 0, 255)),
    ]
    db = color_db(tmp_path, files, palette)
    assert query(db, {"colors": [{"hex": "#ff0000", "tolerance": 0.1}], "mode": "OR"}) == {"red.jpg", "mixed.jpg"}


def test_color_filter_and_mode_requires_both_colors(tmp_path):
    files = [("both.jpg", "h1"), ("red.jpg", "h2")]
    palette = [
        ("both.jpg", "palette.1", rgb_to_packed(255, 0, 0)),
        ("both.jpg", "palette.2", rgb_to_packed(0, 0, 255)),
        ("red.jpg", "palette.1", rgb_to_packed(255, 0, 0)),
    ]
    db = color_db(tmp_path, files, palette)
    colors = [{"hex": "#ff0000", "tolerance": 0.01}, {"hex": "#0000ff", "tolerance": 0.01}]
    assert query(db, {"colors": colors, "mode": "AND"}) == {"both.jpg"}
    assert query(db, {"colors": colors, "mode": "OR"}) == {"both.jpg", "red.jpg"}


def test_files_sharing_a_hash_share_its_palette(tmp_path):
    files = [("a.jpg", "h1"), ("copy_of_a.jpg", "h1"), ("other.jpg", "h2")]
    palette = [("a.jpg", "palette.1", rgb_to_packed(255, 0, 0)), ("other.jpg", "palette.1", rgb_to_packed(0, 255, 0))]
    db = color_db(tmp_path, files, palette)
    assert query(db, {"colors": [{"hex": "#ff0000", "tolerance": 0.05}]}) == {"a.jpg", "copy_of_a.jpg"}


def test_slots_outside_the_palette_are_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr("extensions.color.filter.palette_keys", lambda: ("palette.1",))
    files = [("first.jpg", "h1"), ("second.jpg", "h2")]
    palette = [("first.jpg", "palette.1", rgb_to_packed(255, 0, 0)), ("second.jpg", "palette.2", rgb_to_packed(255, 0, 0))]
    db = color_db(tmp_path, files, palette)
    assert query(db, {"colors": [{"hex": "#ff0000", "tolerance": 0.05}]}) == {"first.jpg"}


def test_no_enabled_color_does_not_filter():
    assert ColorFilter.build_file_query({"colors": [{"hex": "#ff0000", "enabled": False}]}, str) == (None, [])
    assert ColorFilter.build_file_condition({"colors": []}, str) == (None, [])


@pytest.mark.parametrize("folders", [[], ["C:/in"]], ids=["set", "per_file"])
def test_composer_runs_the_filter_with_and_without_a_folder(tmp_path, folders):
    from wafer.builtins.filters import DirectoryFilter
    from wafer.builtins.sorts import NaturalPathSort
    from wafer.core.db.query import FileSearchEngine
    from wafer.plugin.query.composer import SearchComposer

    files = [("C:/in/red.jpg", "h1"), ("C:/in/blue.jpg", "h2"), ("C:/out/red.jpg", "h1")]
    palette = [("C:/in/red.jpg", "palette.1", rgb_to_packed(255, 0, 0)), ("C:/in/blue.jpg", "palette.1", rgb_to_packed(0, 0, 255))]
    db = color_db(tmp_path, files, palette)
    scope = [(DirectoryFilter, {"directories": folders}, None)] if folders else []
    engine = FileSearchEngine(str(db))
    try:
        params = {"colors": [{"hex": "#ff0000", "tolerance": 0.05}]}
        paths, _, _ = SearchComposer().execute(engine, [(ColorFilter, params, None), *scope], NaturalPathSort, True)
    finally:
        engine.close()
    assert paths == (["C:/in/red.jpg"] if folders else ["C:/in/red.jpg", "C:/out/red.jpg"])


def test_color_filter_uses_dynamic_palette_keys(monkeypatch):
    monkeypatch.setattr("extensions.color.filter.palette_keys", lambda: ("palette.1", "palette.2", "palette.3"))
    sql, params = ColorFilter.build_file_query({"colors": [{"hex": "#ff0000", "tolerance": 0.1}], "mode": "OR"}, str)
    condition, condition_params = ColorFilter.build_file_condition({"colors": [{"hex": "#ff0000", "tolerance": 0.1}], "mode": "OR"}, str)
    assert "k.key IN (?,?,?)" in sql
    assert "WHERE key IN (?,?,?)" in condition
    assert params[:3] == condition_params[:3] == ["color.palette.1", "color.palette.2", "color.palette.3"]
