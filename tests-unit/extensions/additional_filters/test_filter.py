from __future__ import annotations

import hashlib
import os
import time
from contextlib import closing
from datetime import datetime

import pytest

from wafer.core.db.db_utils import open_readonly
from wafer.core.db.file_db import FileDB
from test_support.db_rows import filter_paths

from extensions.additional_filters.filter import (
    DateRangeFilter,
    is_date_key,
    _preset_to_epoch,
    _date_str_to_epoch,
    _resolve_date_value,
    _resolve_preset_ref,
)


def _setup_db(tmp_path, files=None, meta_num=None, source_num=None, tags_num=None):
    db_path = tmp_path / "test.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    source_overrides = {p: (mt, ct, col) for p, mt, ct, col in (source_num or [])}
    sources = [(path, hashlib.md5(path.encode()).hexdigest(), 100, *source_overrides.get(path, (1.0, None, None))) for path in files or []]
    db.upsert_sources(sources, [(path, path, os.path.basename(path), 1.0, None) for path in files or []])
    db.upsert_results([], list(meta_num or []), list(tags_num or []), [])
    db.close()
    return db_path


def _query(db_path, params):
    with closing(open_readonly(str(db_path))) as conn:
        return filter_paths(conn, DateRangeFilter, params)


class TestIsDateKey:
    def test_known_keys(self):
        assert is_date_key("modified") is True
        assert is_date_key("created") is True
        assert is_date_key("collected") is True

    def test_exif_datetime(self):
        assert is_date_key("exiftool.DateTimeOriginal") is True
        assert is_date_key("exiftool.DateTime") is True
        assert is_date_key("exiftool.DateTimeDigitized") is True
        assert is_date_key("exiftool.GPSDateStamp") is True
        assert is_date_key("exiftool.GPSTimeStamp") is True

    def test_non_date_keys(self):
        assert is_date_key("size") is False
        assert is_date_key("name") is False
        assert is_date_key("path") is False
        assert is_date_key("exiftool.LensMake") is False
        assert is_date_key("exiftool.Model") is False


class TestDateStrToEpoch:
    def test_end_of_day(self):
        start = _date_str_to_epoch("2024/01/15", end_of_day=False)
        end = _date_str_to_epoch("2024/01/15", end_of_day=True)
        assert end > start
        assert end - start == 86399

    def test_empty(self):
        assert _date_str_to_epoch("") is None
        assert _date_str_to_epoch(None) is None

    def test_invalid_format(self):
        assert _date_str_to_epoch("not-a-date") is None

    def test_day_starts_at_local_midnight(self):
        assert _date_str_to_epoch("2024/01/15") == datetime(2024, 1, 15).timestamp()


class TestPresetToEpoch:
    def test_fixed_units(self):
        for value, unit, seconds in ((7, "days", 86400), (24, "hours", 3600), (2, "weeks", 604800)):
            now = time.time()
            result = _preset_to_epoch(value, unit)
            assert abs(result - (now - value * seconds)) < 1.0

    def test_months(self):
        result = _preset_to_epoch(1, "months")
        now = time.time()
        assert result < now
        assert now - result > 25 * 86400
        assert now - result < 35 * 86400

    def test_years(self):
        result = _preset_to_epoch(1, "years")
        now = time.time()
        assert result < now
        assert now - result > 360 * 86400
        assert now - result < 370 * 86400

    def test_ref_time_days(self):
        ref = _date_str_to_epoch("2024/06/15", end_of_day=True)
        result = _preset_to_epoch(7, "days", ref_time=ref)
        assert abs(result - (ref - 7 * 86400)) < 1.0

    def test_ref_time_months(self):
        ref = datetime(2024, 6, 15, 23, 59, 59).timestamp()
        result = _preset_to_epoch(1, "months", ref_time=ref)
        expected = datetime(2024, 5, 15, 23, 59, 59).timestamp()
        assert abs(result - expected) < 1.0


class TestResolveDateValue:
    def test_today_end_of_day(self):
        start = _resolve_date_value("today", end_of_day=False)
        end = _resolve_date_value("today", end_of_day=True)
        assert end > start
        assert end - start == 86399

    def test_date_string(self):
        result = _resolve_date_value("2024/06/15")
        expected = _date_str_to_epoch("2024/06/15")
        assert result == expected

    def test_empty(self):
        assert _resolve_date_value("") is None
        assert _resolve_date_value(None) is None


class TestResolvePresetRef:
    def test_today_or_empty_is_now(self):
        for ref in ("today", ""):
            now = time.time()
            assert abs(_resolve_preset_ref(ref) - now) < 1.0

    def test_date_string(self):
        result = _resolve_preset_ref("2024/06/15")
        expected = _date_str_to_epoch("2024/06/15", end_of_day=True)
        assert result == expected

    def test_invalid_string(self):
        now = time.time()
        result = _resolve_preset_ref("not-a-date")
        assert abs(result - now) < 1.0


class TestBuildFileQuery:
    def test_preset_returns_between(self):
        params = {"target_key": "modified", "mode": "preset", "preset_value": 7, "preset_unit": "days"}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is not None
        assert "BETWEEN" in sql
        assert len(bind) == 2
        assert bind[0] < bind[1]

    def test_preset_with_date_ref(self):
        params = {
            "target_key": "modified",
            "mode": "preset",
            "preset_value": 7,
            "preset_unit": "days",
            "preset_ref": "2024/06/15",
        }
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is not None
        assert "BETWEEN" in sql
        ref_epoch = _date_str_to_epoch("2024/06/15", end_of_day=True)
        assert abs(bind[1] - ref_epoch) < 1.0

    def test_range_both(self):
        params = {"target_key": "modified", "mode": "range", "range_from": "2024/01/01", "range_to": "2024/12/31"}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is not None
        assert "BETWEEN" in sql
        assert len(bind) == 2

    def test_range_from_only(self):
        params = {"target_key": "modified", "mode": "range", "range_from": "2024/01/01", "range_to": ""}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is not None
        assert "<=" in sql
        assert len(bind) == 1

    def test_range_to_only(self):
        params = {"target_key": "modified", "mode": "range", "range_from": "", "range_to": "2024/12/31"}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is not None
        assert ">=" in sql
        assert len(bind) == 1

    def test_range_both_empty(self):
        params = {"target_key": "modified", "mode": "range", "range_from": "", "range_to": ""}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is None

    def test_preset_zero_value(self):
        params = {"target_key": "modified", "mode": "preset", "preset_value": 0, "preset_unit": "days"}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is None

    def test_invalid_mode(self):
        params = {"target_key": "modified", "mode": "invalid"}
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert sql is None

    def test_range_swaps_min_max(self):
        params = {
            "target_key": "modified",
            "mode": "range",
            "range_from": "2024/12/31",
            "range_to": "2024/01/01",
        }
        sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
        assert "BETWEEN" in sql
        assert bind[0] < bind[1]

    def test_range_covers_both_whole_days_in_either_order(self):
        expected = [datetime(2024, 1, 10).timestamp(), datetime(2024, 1, 18, 23, 59, 59).timestamp()]
        for range_from, range_to in (("2024/01/10", "2024/01/18"), ("2024/01/18", "2024/01/10")):
            params = {"target_key": "modified", "mode": "range", "range_from": range_from, "range_to": range_to}
            _sql, bind = DateRangeFilter.build_file_query(params, lambda p: p)
            assert bind == expected


class TestQueryExecution:
    def test_preset_filters_recent(self, tmp_path):
        now = time.time()
        files = ["a.png", "b.png", "c.png"]
        source_num = [
            ("a.png", now, None, None),
            ("b.png", now - 3600, None, None),
            ("c.png", now - 86400 * 30, None, None),
        ]
        db = _setup_db(tmp_path, files=files, source_num=source_num)
        result = _query(db, {"target_key": "modified", "mode": "preset", "preset_value": 7, "preset_unit": "days"})
        assert "a.png" in result
        assert "b.png" in result
        assert "c.png" not in result

    def test_range_filters_between(self, tmp_path):
        from datetime import datetime, timezone

        t1 = datetime(2024, 3, 1, tzinfo=timezone.utc).timestamp()
        t2 = datetime(2024, 6, 15, tzinfo=timezone.utc).timestamp()
        t3 = datetime(2024, 12, 1, tzinfo=timezone.utc).timestamp()
        files = ["a.png", "b.png", "c.png"]
        source_num = [
            ("a.png", t1, None, None),
            ("b.png", t2, None, None),
            ("c.png", t3, None, None),
        ]
        db = _setup_db(tmp_path, files=files, source_num=source_num)
        result = _query(
            db,
            {
                "target_key": "modified",
                "mode": "range",
                "range_from": "2024/05/01",
                "range_to": "2024/08/01",
            },
        )
        assert "a.png" not in result
        assert "b.png" in result
        assert "c.png" not in result

    def test_exif_datetime_key(self, tmp_path):
        from datetime import datetime, timezone

        t1 = datetime(2024, 6, 15, 10, 0, 0, tzinfo=timezone.utc).timestamp()
        t2 = datetime(2023, 1, 1, 10, 0, 0, tzinfo=timezone.utc).timestamp()
        files = ["photo1.jpg", "photo2.jpg"]
        meta = [
            ("photo1.jpg", "exiftool.DateTimeOriginal", "2024:06:15 10:00:00", t1),
            ("photo2.jpg", "exiftool.DateTimeOriginal", "2023:01:01 10:00:00", t2),
        ]
        db = _setup_db(tmp_path, files=files, meta_num=meta)
        result = _query(
            db,
            {
                "target_key": "exiftool.DateTimeOriginal",
                "mode": "range",
                "range_from": "2024/01/01",
                "range_to": "2024/12/31",
            },
        )
        assert "photo1.jpg" in result
        assert "photo2.jpg" not in result

    def test_meta_key_ignores_other_keys_and_files_without_the_key(self, tmp_path):
        files = ["in.jpg", "out.jpg", "other_key.jpg", "none.jpg"]
        meta = [
            ("in.jpg", "exiftool.DateTimeOriginal", "", 1_700_000_000.0),
            ("out.jpg", "exiftool.DateTimeOriginal", "", 1_500_000_000.0),
            ("other_key.jpg", "exiftool.CreateDate", "", 1_700_000_000.0),
        ]
        db = _setup_db(tmp_path, files=files, meta_num=meta)
        params = {"target_key": "exiftool.DateTimeOriginal", "mode": "range", "range_from": "", "range_to": "2023/01/01"}
        assert _query(db, params) == {"in.jpg"}
        assert _query(db, {**params, "range_from": "2023/01/01", "range_to": ""}) == {"out.jpg"}

    def test_null_value_num_excluded(self, tmp_path):
        files = ["a.png"]
        meta = [("a.png", "exiftool.LensMake", "Canon", None)]
        db = _setup_db(tmp_path, files=files, meta_num=meta)
        result = _query(
            db,
            {
                "target_key": "exiftool.LensMake",
                "mode": "preset",
                "preset_value": 7,
                "preset_unit": "days",
            },
        )
        assert len(result) == 0

    @pytest.mark.parametrize("target_key", ["modified", "created", "collected"])
    def test_each_source_date_column(self, tmp_path, target_key):
        inside, outside = datetime(2024, 6, 15).timestamp(), datetime(2023, 6, 15).timestamp()
        column = ["modified", "created", "collected"].index(target_key)
        dates = {"a.png": inside, "b.png": outside}
        source_num = [(path, *(when if i == column else None for i in range(3))) for path, when in dates.items()]
        db = _setup_db(tmp_path, files=[*dates, "c.png"], source_num=source_num)
        params = {"target_key": target_key, "mode": "range", "range_from": "2024/01/01", "range_to": "2024/12/31"}
        assert _query(db, params) == {"a.png"}

    def test_date_key_reads_meta_info_only(self, tmp_path):
        when = datetime(2024, 6, 15).timestamp()
        db = _setup_db(
            tmp_path,
            files=["meta.png", "tag.png"],
            meta_num=[("meta.png", "exif.Date", "x", when)],
            tags_num=[("tag.png", "exif.Date", "x", when)],
        )
        params = {"target_key": "exif.Date", "mode": "range", "range_from": "2024/01/01", "range_to": "2024/12/31"}
        assert _query(db, params) == {"meta.png"}

    @pytest.mark.parametrize("folders", [[], ["C:/in"]], ids=["set", "per_file"])
    @pytest.mark.parametrize("target_key", ["modified", "exif.Date"])
    def test_composer_runs_the_filter_with_and_without_a_folder(self, tmp_path, folders, target_key):
        from wafer.builtins.filters import DirectoryFilter
        from wafer.builtins.sorts import NaturalPathSort
        from wafer.core.db.query import FileSearchEngine
        from wafer.plugin.query.composer import SearchComposer

        inside, outside = datetime(2024, 6, 15).timestamp(), datetime(2023, 6, 15).timestamp()
        files = {"C:/in/new.png": inside, "C:/in/old.png": outside, "C:/out/new.png": inside}
        db = _setup_db(
            tmp_path,
            files=list(files),
            source_num=[(path, when, None, None) for path, when in files.items()],
            meta_num=[(path, "exif.Date", "x", when) for path, when in files.items()],
        )
        params = {"target_key": target_key, "mode": "range", "range_from": "2024/01/01", "range_to": "2024/12/31"}
        scope = [(DirectoryFilter, {"directories": folders}, None)] if folders else []
        engine = FileSearchEngine(str(db))
        try:
            paths, _, _ = SearchComposer().execute(engine, [(DateRangeFilter, params, None), *scope], NaturalPathSort, True)
        finally:
            engine.close()
        assert paths == (["C:/in/new.png"] if folders else ["C:/in/new.png", "C:/out/new.png"])


class TestInheritableParams:
    def test_inherits_target_key(self):
        params = {"target_key": "created", "mode": "preset", "preset_value": 7, "preset_unit": "days"}
        inherited = DateRangeFilter.inheritable_params(params)
        assert inherited == {"target_key": "created"}
