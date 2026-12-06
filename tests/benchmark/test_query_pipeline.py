import json
import os
import random
import re
import sqlite3
import time
from pathlib import Path

import pytest

from wafer.builtins.filters import DirectoryFilter, TextFilter
from wafer.builtins.sorts import NaturalNameSort, NoSort
from wafer.core.db.db_utils import apply_read_pragmas
from wafer.core.db.file_db import FileDB
from wafer.core.db.query import ALL_FILES_SQL, FileSearchEngine
from wafer.core.db.schema import is_current_schema
from wafer.plugin.query.composer import SearchComposer
from test_support.app_data import REAL_APP_DATA_DIR

pytestmark = pytest.mark.benchmark

ROOT = Path(__file__).resolve().parents[2]
GENERATED_SIZES = [10_000, 50_000]
WARMUP = 2
ITERATIONS = 5


def _resolve_real_db_dir() -> Path:
    configured = os.environ.get("WAFER_DATA_DIR", "").strip()
    return Path(configured) if configured else REAL_APP_DATA_DIR / "data"


REAL_DB_DIR = _resolve_real_db_dir()
REAL_DBS = ["default", "nai"]
EXPLAIN_DIR = Path(os.environ.get("WAFER_BENCHMARK_EXPLAIN_DIR", ".temp/benchmark_query_plans"))
if not EXPLAIN_DIR.is_absolute():
    EXPLAIN_DIR = ROOT / EXPLAIN_DIR


def _populate(db_path, n, seed=42, with_exif=False):
    rng = random.Random(seed)
    folders = [f"C:/images/folder{i:03d}" for i in range(50)]
    subfolders = [f"sub{j:02d}" for j in range(10)]
    extensions = [".png", ".jpg", ".webp", ".gif", ".bmp"]
    exif_keys = ["exif.Software", "exif.Comment", "exif.Description", "exif.Source", "exif.Title", "exif.dpi"]

    source_e, file_e, meta_e = [], [], []

    for i in range(n):
        folder = rng.choice(folders)
        sub = rng.choice(subfolders) if rng.random() < 0.6 else ""
        ext = rng.choice(extensions)
        fname = f"img_{i:06d}{ext}"
        base = f"{folder}/{sub}" if sub else folder
        path = f"{base}/{fname}"
        file_hash = f"hash_{i:08x}"
        size = rng.randint(10_000, 50_000_000)
        modified = 1700000000.0 + rng.random() * 86400 * 365
        created = modified - rng.random() * 86400 * 30

        source_e.append((path, file_hash, size, modified, created, modified + 10))
        file_e.append((path, path, fname, rng.uniform(0.3, 3.0), ext))
        if with_exif and rng.random() < 0.75:
            for ek in exif_keys:
                if rng.random() < 0.7:
                    val = "".join(rng.choices("abcdefghijklmnop ", k=rng.randint(10, 80)))
                    meta_e.append((path, ek, val, None))

    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    for start in range(0, n, 5000):
        chunk = slice(start, start + 5000)
        chunk_paths = {entry[0] for entry in source_e[chunk]}
        db.upsert_sources(source_e[chunk], file_e[chunk], [entry for entry in meta_e if entry[0] in chunk_paths])
    db.conn.execute("ANALYZE")
    db.conn.commit()
    db.close()


def _measure(func, warmup=WARMUP, iterations=ITERATIONS):
    for _ in range(warmup):
        func()
    times = []
    result = None
    for _ in range(iterations):
        t0 = time.perf_counter()
        result = func()
        times.append(time.perf_counter() - t0)
    avg = sum(times) / len(times)
    return avg, min(times), max(times), result


def _measure_sql(conn, sql, params=(), warmup=WARMUP, iterations=ITERATIONS):
    cur = conn.cursor()
    for _ in range(warmup):
        cur.execute(sql, params).fetchall()
    times = []
    rows = None
    for _ in range(iterations):
        t0 = time.perf_counter()
        rows = cur.execute(sql, params).fetchall()
        times.append(time.perf_counter() - t0)
    cur.close()
    avg = sum(times) / len(times)
    return avg, min(times), max(times), len(rows)


def _measure_composer(engine, entries, sort_cls=NoSort, ascending=True):
    composer = SearchComposer()
    return _measure(lambda: composer.execute(engine, entries, sort_cls, ascending))


def _text_entry(keyword: str, op: str | None = None):
    return (
        TextFilter,
        {
            "keys": ["path"],
            "keywords": keyword,
            "query_mode": "LIKE",
            "keyword_mode": "OR",
            "require_keys": True,
        },
        op,
    )


def _composer_not_entries():
    return [
        _text_entry("folder0"),
        _text_entry(".gif", "NOT"),
        _text_entry("sub00", "OR"),
        _text_entry("sub01", "OR"),
        _text_entry("folder049", "OR"),
    ]


def _composer_or_entries():
    return [
        _text_entry(".gif"),
        _text_entry("sub00", "OR"),
        _text_entry("sub01", "OR"),
        _text_entry("folder049", "OR"),
    ]


def _fmt(avg, mn, mx, rows=None, label=""):
    row_str = f"  rows={rows}" if rows is not None else ""
    return f"{label}avg={avg * 1000:.2f}ms  min={mn * 1000:.2f}  max={mx * 1000:.2f}{row_str}"


def _safe_snapshot_name(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", text).strip("_") or "query_plan"


def _explain_snapshot(conn, label: str, n: int, queries: dict[str, tuple[str, tuple]]) -> dict[str, list[dict]]:
    plans = {}
    for name, (sql, params) in queries.items():
        plans[name] = [dict(row) for row in conn.execute(f"EXPLAIN QUERY PLAN {sql}", params)]
    EXPLAIN_DIR.mkdir(parents=True, exist_ok=True)
    path = EXPLAIN_DIR / f"{_safe_snapshot_name(label)}_n{n}.json"
    payload = {"label": label, "rows": n, "plans": plans}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  saved: {path}")
    return plans


def _open_readonly(path):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=True)
    conn.row_factory = sqlite3.Row
    apply_read_pragmas(conn)
    return conn


@pytest.fixture(params=GENERATED_SIZES, scope="module")
def gen_db(request, tmp_path_factory):
    n = request.param
    db_path = tmp_path_factory.mktemp(f"qbench_{n}") / "test.db"
    _populate(db_path, n, with_exif=(n >= 50_000))
    conn = _open_readonly(str(db_path))
    yield conn, n, str(db_path)
    conn.close()


@pytest.fixture(params=REAL_DBS, scope="module")
def real_db(request):
    name = request.param
    db_path = REAL_DB_DIR / f"{name}.db"
    if not db_path.exists():
        pytest.skip(f"{db_path} not found")
    conn = _open_readonly(str(db_path))
    if not is_current_schema(conn):
        conn.close()
        pytest.skip(f"{db_path} is not migrated to the integer-id schema")
    n = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    yield conn, n, name
    conn.close()


TEXT_KEYS = ("name", "path")
MULTI_KEYS = ("name", "path", "exif.Comment", "exif.Description", "exif.Title")


def _text(keywords, keys=TEXT_KEYS, keyword_mode="OR"):
    return TextFilter.build_file_query({"keys": list(keys), "keywords": keywords, "query_mode": "LIKE", "keyword_mode": keyword_mode, "require_keys": True}, str)


def _directory(directory, include_subfolders=True):
    return DirectoryFilter.build_file_query({"directories": [directory], "include_subfolders": include_subfolders}, str)


def _exclude(include, exclude):
    return f"SELECT id FROM files WHERE id IN ({include[0]}) AND id NOT IN ({exclude[0]})", [*include[1], *exclude[1]]


def _intersect(first, second):
    return f"{first[0]} INTERSECT {second[0]}", [*first[1], *second[1]]


def _in_files(file_sql):
    return "" if file_sql == ALL_FILES_SQL else f" WHERE m.id IN ({file_sql})"


def _fetch_basic(file_sql):
    return f"SELECT m.path, m.source, m.aspect_ratio FROM files_full AS m{_in_files(file_sql)}"


def _fetch_sorted(file_sql, column):
    return f"{_fetch_basic(file_sql)} ORDER BY m.{column} DESC, m.path DESC"


def _fetch_name_column(file_sql):
    return f"SELECT m.path, m.source, m.aspect_ratio, m.name FROM files_full AS m{_in_files(file_sql)}"


def _list_all_keys(file_sql):
    return f"""
WITH matched AS ({file_sql})
SELECT k.key AS "key", COUNT(*) AS freq FROM (
    SELECT DISTINCT kv.file_id AS file_id, kv.key_id AS key_id
    FROM matched AS mp
    JOIN meta_info AS kv ON kv.file_id = mp.id
    UNION ALL
    SELECT DISTINCT f.id, t.key_id
    FROM matched AS mp
    JOIN files AS f ON f.id = mp.id
    JOIN sources AS s ON s.id = f.source_id
    JOIN tags AS t ON t.hash_id = s.hash_id
) AS items JOIN keys AS k ON k.id = items.key_id GROUP BY k.key ORDER BY freq DESC
"""


def _count_only(file_sql):
    return f"SELECT COUNT(*) FROM ({file_sql})"


def _name_sort_python(conn, file_sql, params=()):
    from wafer.core.common.formatting import natural_key

    def run():
        rows = list(conn.execute(_fetch_name_column(file_sql), params).fetchall())
        rows.sort(key=lambda r: natural_key(r["name"] or ""))
        return rows

    return run


class TestGeneratedDB:
    def test_01_full_scan_no_filter(self, gen_db):
        conn, n, _ = gen_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_basic(ALL_FILES_SQL))
        print(f"\n[gen n={n:,}] Full scan (no filter):  {_fmt(avg, mn, mx, rows)}")

    def test_02_text_single_keyword(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _text("img_0001")
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Text filter single kw:  {_fmt(avg, mn, mx, rows)}")

    def test_03_text_rare_keyword(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _text("img_000001")
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Text filter rare kw:    {_fmt(avg, mn, mx, rows)}")

    def test_04_text_broad_keyword(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _text("folder01")
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Text filter broad kw:   {_fmt(avg, mn, mx, rows)}")

    def test_05_text_and_keywords(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _text(["folder01", "png"], keyword_mode="AND")
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Text AND keywords:      {_fmt(avg, mn, mx, rows)}")

    def test_06_dir_filter(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _directory("C:/images/folder010")
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Dir filter:             {_fmt(avg, mn, mx, rows)}")

    def test_07_dir_filter_no_subfolder(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _directory("C:/images/folder010", include_subfolders=False)
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Dir filter (no sub):    {_fmt(avg, mn, mx, rows)}")

    def test_08_text_plus_dir(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _intersect(_text("img_0001"), _directory("C:/images/folder010"))
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Text + Dir INTERSECT:   {_fmt(avg, mn, mx, rows)}")

    def test_09_exclude_filter(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _exclude(_text("folder01"), _text("gif"))
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Include - Exclude:      {_fmt(avg, mn, mx, rows)}")

    def test_10_full_fetch_no_sort(self, gen_db):
        conn, n, _ = gen_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_basic(ALL_FILES_SQL))
        print(f"\n[gen n={n:,}] Full fetch (no sort):   {_fmt(avg, mn, mx, rows)}")

    def test_11_full_fetch_sort_modified(self, gen_db):
        conn, n, _ = gen_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_sorted(ALL_FILES_SQL, "modified"))
        print(f"\n[gen n={n:,}] Full + sort modified:   {_fmt(avg, mn, mx, rows)}")

    def test_12_full_fetch_sort_name_python(self, gen_db):
        conn, n, _ = gen_db
        avg, mn, mx, result = _measure(_name_sort_python(conn, ALL_FILES_SQL))
        print(f"\n[gen n={n:,}] Full + name (python):   {_fmt(avg, mn, mx, len(result))}")

    def test_13_filtered_fetch_sort_modified(self, gen_db):
        conn, n, _ = gen_db
        file_sql, params = _text("folder01")
        avg, mn, mx, rows = _measure_sql(conn, _fetch_sorted(file_sql, "modified"), params)
        print(f"\n[gen n={n:,}] Filtered + sort mod:    {_fmt(avg, mn, mx, rows)}")

    def test_14_list_all_keys_full(self, gen_db):
        conn, n, _ = gen_db
        avg, mn, mx, rows = _measure_sql(conn, _list_all_keys(ALL_FILES_SQL))
        print(f"\n[gen n={n:,}] list_all_keys (full):   {_fmt(avg, mn, mx, rows)}")

    def test_15_list_all_keys_filtered(self, gen_db):
        conn, n, _ = gen_db
        file_sql, params = _text("folder01")
        avg, mn, mx, rows = _measure_sql(conn, _list_all_keys(file_sql), params)
        print(f"\n[gen n={n:,}] list_all_keys (filt):   {_fmt(avg, mn, mx, rows)}")

    def test_16_count_only_full(self, gen_db):
        conn, n, _ = gen_db
        avg, mn, mx, _rows = _measure_sql(conn, _count_only(ALL_FILES_SQL))
        print(f"\n[gen n={n:,}] COUNT(*) full:          {_fmt(avg, mn, mx)}")

    def test_17_count_only_filtered(self, gen_db):
        conn, n, _ = gen_db
        file_sql, params = _text("folder01")
        avg, mn, mx, _rows = _measure_sql(conn, _count_only(file_sql), params)
        print(f"\n[gen n={n:,}] COUNT(*) filtered:      {_fmt(avg, mn, mx)}")

    def test_18_step_breakdown_path_query(self, gen_db):
        conn, n, _ = gen_db
        file_sql, params = _text("folder01")

        print(f"\n[gen n={n:,}] === Step Breakdown ===")

        avg1, mn1, mx1, rows1 = _measure_sql(conn, file_sql, params)
        print(f"  Step1 file_subquery:      {_fmt(avg1, mn1, mx1, rows1)}")

        avg2, mn2, mx2, rows2 = _measure_sql(conn, _fetch_basic(file_sql), params)
        print(f"  Step2 JOIN files_full:    {_fmt(avg2, mn2, mx2, rows2)}")

        avg3, mn3, mx3, rows3 = _measure_sql(conn, _fetch_sorted(file_sql, "modified"), params)
        print(f"  Step3 + SQL sort mod:     {_fmt(avg3, mn3, mx3, rows3)}")

        avg4, mn4, mx4, result4 = _measure(_name_sort_python(conn, file_sql, params))
        print(f"  Step4 + Py sort name:     {_fmt(avg4, mn4, mx4, len(result4))}")

    def test_19_multi_key_search(self, gen_db):
        conn, n, _ = gen_db
        sql, params = _text("img_0001", keys=MULTI_KEYS)
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[gen n={n:,}] Multi-key search:       {_fmt(avg, mn, mx, rows)}")

    def test_20_explain_query_plan(self, gen_db):
        conn, n, _ = gen_db
        if n != GENERATED_SIZES[0]:
            pytest.skip("explain only on smallest")
        text_sql, text_params = _text("folder01")
        dir_sql, dir_params = _directory("C:/images/folder010")

        queries = {
            "text_filter": (text_sql, tuple(text_params)),
            "dir_filter": (dir_sql, tuple(dir_params)),
            "full_fetch": (_fetch_basic(ALL_FILES_SQL), ()),
            "sort_modified": (_fetch_sorted(ALL_FILES_SQL, "modified"), ()),
            "list_keys": (_list_all_keys(ALL_FILES_SQL), ()),
        }
        print(f"\n[gen n={n:,}] === EXPLAIN QUERY PLAN ===")
        plans = _explain_snapshot(conn, "gen", n, queries)
        for name, rows in plans.items():
            print(f"\n  --- {name} ---")
            for row in rows:
                print(f"    {row}")

    def test_21_composer_not_right_associative(self, gen_db):
        _conn, n, db_path = gen_db
        engine = FileSearchEngine(db_path)
        assert engine._connect_if_needed()
        try:
            entries = _composer_not_entries()
            avg, mn, mx, result = _measure_composer(engine, entries, NoSort)
            paths, _, _ = result
            print(f"\n[gen n={n:,}] Composer NOT right-assoc: {_fmt(avg, mn, mx, len(paths))}")
            assert paths
            assert all(".gif" not in path and "/sub00/" not in path and "/sub01/" not in path and "folder049" not in path for path in paths)

            avg, mn, mx, result = _measure_composer(engine, entries, NaturalNameSort)
            print(f"[gen n={n:,}] Composer NOT + name sort: {_fmt(avg, mn, mx, len(result[0]))}")

            avg, mn, mx, keys = _measure(lambda: SearchComposer().list_all_keys(engine, entries, sort_by_freq=True))
            print(f"[gen n={n:,}] Composer NOT list_keys:  {_fmt(avg, mn, mx, len(keys))}")
            assert any(key == "path" for key, _freq in keys)
        finally:
            engine.close()

    def test_22_composer_not_vs_or_width(self, gen_db):
        _conn, n, db_path = gen_db
        engine = FileSearchEngine(db_path)
        assert engine._connect_if_needed()
        try:
            not_avg, not_min, not_max, not_result = _measure_composer(engine, _composer_not_entries(), NoSort)
            or_avg, or_min, or_max, or_result = _measure_composer(engine, _composer_or_entries(), NoSort)
            ratio = not_avg / or_avg if or_avg else 0.0
            print(f"\n[gen n={n:,}] Composer OR width:        {_fmt(or_avg, or_min, or_max, len(or_result[0]))}")
            print(f"[gen n={n:,}] Composer NOT width:       {_fmt(not_avg, not_min, not_max, len(not_result[0]))} ratio_vs_or={ratio:.2f}x")
            assert len(not_result[0]) + len(or_result[0]) >= n * 0.6
        finally:
            engine.close()

    def test_23_composer_not_explain_query_plan(self, gen_db):
        conn, n, db_path = gen_db
        if n != GENERATED_SIZES[0]:
            pytest.skip("explain only on smallest")
        engine = FileSearchEngine(db_path)
        assert engine._connect_if_needed()
        try:
            file_sql, params = SearchComposer.compose_file_query(engine, _composer_not_entries())
            queries = {
                "composer_not_file_count": (_count_only(file_sql), tuple(params)),
                "composer_not_fetch": (_fetch_basic(file_sql), tuple(params)),
            }
            print(f"\n[gen n={n:,}] === Composer NOT EXPLAIN QUERY PLAN ===")
            plans = _explain_snapshot(conn, "gen_composer_not", n, queries)
            for name, rows in plans.items():
                print(f"\n  --- {name} ---")
                for row in rows:
                    print(f"    {row}")
        finally:
            engine.close()


class TestRealDB:
    def test_01_full_scan_no_filter(self, real_db):
        conn, n, name = real_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_basic(ALL_FILES_SQL))
        print(f"\n[{name} n={n:,}] Full scan:              {_fmt(avg, mn, mx, rows)}")

    def test_02_text_single_keyword(self, real_db):
        conn, n, name = real_db
        first_name = conn.execute("SELECT name FROM files WHERE name IS NOT NULL LIMIT 1").fetchone()
        if not first_name:
            pytest.skip("no name metadata")
        fragment = first_name[0][:6]
        sql, params = _text(fragment)
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[{name} n={n:,}] Text filter ({fragment}):  {_fmt(avg, mn, mx, rows)}")

    def test_03_text_broad_keyword(self, real_db):
        conn, n, name = real_db
        sql, params = _text(".png")
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[{name} n={n:,}] Text broad (.png):     {_fmt(avg, mn, mx, rows)}")

    def test_04_dir_filter(self, real_db):
        conn, n, name = real_db
        sample = conn.execute("SELECT path FROM files LIMIT 1").fetchone()
        if not sample:
            pytest.skip("no files")
        parts = sample[0].replace("\\", "/").split("/")
        directory = "/".join(parts[:3]) if len(parts) >= 3 else parts[0]
        sql, params = _directory(directory)
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[{name} n={n:,}] Dir filter:             {_fmt(avg, mn, mx, rows)}")

    def test_05_full_fetch_sort_modified(self, real_db):
        conn, n, name = real_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_sorted(ALL_FILES_SQL, "modified"))
        print(f"\n[{name} n={n:,}] Full + sort modified:   {_fmt(avg, mn, mx, rows)}")

    def test_06_full_fetch_sort_name_python(self, real_db):
        conn, n, name = real_db
        avg, mn, mx, result = _measure(_name_sort_python(conn, ALL_FILES_SQL))
        print(f"\n[{name} n={n:,}] Full + name (python):   {_fmt(avg, mn, mx, len(result))}")

    def test_07_list_all_keys_full(self, real_db):
        conn, n, name = real_db
        avg, mn, mx, rows = _measure_sql(conn, _list_all_keys(ALL_FILES_SQL))
        print(f"\n[{name} n={n:,}] list_all_keys (full):   {_fmt(avg, mn, mx, rows)}")

    def test_08_step_breakdown(self, real_db):
        conn, n, name = real_db
        first_name = conn.execute("SELECT name FROM files WHERE name IS NOT NULL LIMIT 1").fetchone()
        if not first_name:
            pytest.skip("no name metadata")
        fragment = first_name[0][:6]
        file_sql, params = _text(fragment)

        print(f"\n[{name} n={n:,}] === Step Breakdown (kw={fragment}) ===")

        avg1, mn1, mx1, rows1 = _measure_sql(conn, file_sql, params)
        print(f"  Step1 file_subquery:      {_fmt(avg1, mn1, mx1, rows1)}")

        avg2, mn2, mx2, rows2 = _measure_sql(conn, _fetch_basic(file_sql), params)
        print(f"  Step2 JOIN files_full:    {_fmt(avg2, mn2, mx2, rows2)}")

        avg3, mn3, mx3, rows3 = _measure_sql(conn, _fetch_sorted(file_sql, "modified"), params)
        print(f"  Step3 + SQL sort mod:     {_fmt(avg3, mn3, mx3, rows3)}")

        avg4, mn4, mx4, result4 = _measure(_name_sort_python(conn, file_sql, params))
        print(f"  Step4 + Py sort name:     {_fmt(avg4, mn4, mx4, len(result4))}")

    def test_09_explain_query_plan(self, real_db):
        conn, n, name = real_db
        text_sql, text_params = _text(".png")
        sample = conn.execute("SELECT path FROM files LIMIT 1").fetchone()
        directory = "/".join(sample[0].replace("\\", "/").split("/")[:3]) if sample else "X"
        dir_sql, dir_params = _directory(directory)

        queries = {
            "text_filter": (text_sql, tuple(text_params)),
            "dir_filter": (dir_sql, tuple(dir_params)),
            "full_fetch": (_fetch_basic(ALL_FILES_SQL), ()),
            "sort_modified": (_fetch_sorted(ALL_FILES_SQL, "modified"), ()),
            "list_keys": (_list_all_keys(ALL_FILES_SQL), ()),
        }
        print(f"\n[{name} n={n:,}] === EXPLAIN QUERY PLAN ===")
        plans = _explain_snapshot(conn, f"real_{name}", n, queries)
        for qname, rows in plans.items():
            print(f"\n  --- {qname} ---")
            for row in rows:
                print(f"    {row}")

    def test_10_full_fetch_sort_size(self, real_db):
        conn, n, name = real_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_sorted(ALL_FILES_SQL, "size"))
        print(f"\n[{name} n={n:,}] Full + sort size:       {_fmt(avg, mn, mx, rows)}")

    def test_11_full_fetch_sort_created(self, real_db):
        conn, n, name = real_db
        avg, mn, mx, rows = _measure_sql(conn, _fetch_sorted(ALL_FILES_SQL, "created"))
        print(f"\n[{name} n={n:,}] Full + sort created:    {_fmt(avg, mn, mx, rows)}")

    def test_12_multi_key_search(self, real_db):
        conn, n, name = real_db
        sql, params = _text(".png", keys=MULTI_KEYS)
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[{name} n={n:,}] Multi-key search:       {_fmt(avg, mn, mx, rows)}")

    def test_13_text_filter_name_only(self, real_db):
        conn, n, name = real_db
        sql, params = _text(".png", keys=("name",))
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[{name} n={n:,}] Name-only filter:       {_fmt(avg, mn, mx, rows)}")

    def test_14_text_filter_path_only(self, real_db):
        conn, n, name = real_db
        sql, params = _text(".png", keys=("path",))
        avg, mn, mx, rows = _measure_sql(conn, sql, params)
        print(f"\n[{name} n={n:,}] Path-only filter:       {_fmt(avg, mn, mx, rows)}")

    def test_15_composer_full_pipeline(self, real_db):
        conn, n, name = real_db
        file_sql, params = _text(".png")
        avg, mn, mx, rows = _measure_sql(conn, _fetch_sorted(file_sql, "modified"), params)
        print(f"\n[{name} n={n:,}] Full pipeline (text+sort): {_fmt(avg, mn, mx, rows)}")


class TestPragmaImpact:
    def test_cache_size_impact(self, gen_db):
        conn, n, db_path = gen_db
        if n != GENERATED_SIZES[-1]:
            pytest.skip("only largest")

        file_sql, params = _text("folder01")
        sql = _fetch_sorted(file_sql, "modified")

        print(f"\n[gen n={n:,}] === Cache Size Impact ===")
        for cache_kb in [2000, 10000, 50000, 100000]:
            conn2 = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            conn2.row_factory = sqlite3.Row
            conn2.execute(f"PRAGMA cache_size=-{cache_kb}")
            conn2.execute("PRAGMA temp_store=MEMORY")
            conn2.execute("PRAGMA mmap_size=134217728")
            avg, mn, mx, rows = _measure_sql(conn2, sql, params)
            conn2.close()
            print(f"  cache={cache_kb}KB: {_fmt(avg, mn, mx, rows)}")

    def test_mmap_impact(self, gen_db):
        conn, n, db_path = gen_db
        if n != GENERATED_SIZES[-1]:
            pytest.skip("only largest")

        file_sql, params = _text("folder01")
        sql = _fetch_sorted(file_sql, "modified")

        print(f"\n[gen n={n:,}] === mmap_size Impact ===")
        for mmap_mb in [0, 64, 128, 256, 512]:
            conn2 = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            conn2.row_factory = sqlite3.Row
            conn2.execute("PRAGMA cache_size=-10000")
            conn2.execute("PRAGMA temp_store=MEMORY")
            conn2.execute(f"PRAGMA mmap_size={mmap_mb * 1024 * 1024}")
            avg, mn, mx, rows = _measure_sql(conn2, sql, params)
            conn2.close()
            print(f"  mmap={mmap_mb}MB: {_fmt(avg, mn, mx, rows)}")


class TestAlternativeApproaches:
    def test_covering_index_simulation(self, gen_db):
        conn, n, db_path = gen_db
        if n != GENERATED_SIZES[-1]:
            pytest.skip("only largest")

        conn2 = sqlite3.connect(db_path)
        conn2.row_factory = sqlite3.Row
        apply_read_pragmas(conn2)

        conn2.execute("PRAGMA query_only=OFF")
        conn2.execute("CREATE INDEX IF NOT EXISTS idx_meta_info_covering ON meta_info(key_id, value, file_id)")
        conn2.execute("ANALYZE")
        conn2.execute("PRAGMA query_only=ON")

        sql, params = _text("folder01", keys=MULTI_KEYS)
        print(f"\n[gen n={n:,}] === Covering Index Test ===")

        avg1, mn1, mx1, rows1 = _measure_sql(conn, sql, params)
        avg2, mn2, mx2, rows2 = _measure_sql(conn2, sql, params)
        print(f"  Original:   {_fmt(avg1, mn1, mx1, rows1)}")
        print(f"  +Covering:  {_fmt(avg2, mn2, mx2, rows2)}")
        ratio = avg2 / avg1 if avg1 > 0 else float("inf")
        print(f"  Ratio: {ratio:.2f}x")

        conn2.close()

    def test_path_like_vs_prefix(self, gen_db):
        conn, n, _ = gen_db
        if n != GENERATED_SIZES[-1]:
            pytest.skip("only largest")

        print(f"\n[gen n={n:,}] === LIKE vs prefix match ===")

        avg1, mn1, mx1, rows1 = _measure_sql(
            conn,
            "SELECT id FROM files WHERE path LIKE ? ESCAPE '\\'",
            ("%folder010%",),
        )
        avg2, mn2, mx2, rows2 = _measure_sql(
            conn,
            "SELECT id FROM files WHERE path >= ? AND path < ?",
            ("C:/images/folder010/", "C:/images/folder010" + chr(0x10FFFF)),
        )
        print(f"  LIKE infix:  {_fmt(avg1, mn1, mx1, rows1)}")
        print(f"  Range prefix:{_fmt(avg2, mn2, mx2, rows2)}")

    def test_sort_sql_vs_python_natural(self, gen_db):
        conn, n, _ = gen_db
        if n != GENERATED_SIZES[-1]:
            pytest.skip("only largest")

        avg1, mn1, mx1, rows1 = _measure_sql(conn, _fetch_sorted(ALL_FILES_SQL, "modified"))
        avg2, mn2, mx2, result2 = _measure(_name_sort_python(conn, ALL_FILES_SQL))
        avg3, mn3, mx3, rows3 = _measure_sql(conn, _fetch_basic(ALL_FILES_SQL))

        print(f"\n[gen n={n:,}] === Sort Cost Comparison ===")
        print(f"  No sort:        {_fmt(avg3, mn3, mx3, rows3)}")
        print(f"  SQL sort (mod): {_fmt(avg1, mn1, mx1, rows1)}")
        print(f"  Python natural: {_fmt(avg2, mn2, mx2, len(result2))}")
        print(f"  Sort overhead (SQL):  {(avg1 - avg3) * 1000:.2f}ms")
        print(f"  Sort overhead (Py):   {(avg2 - avg3) * 1000:.2f}ms")

    def test_files_full_view_vs_direct_join(self, gen_db):
        conn, n, _ = gen_db
        if n != GENERATED_SIZES[-1]:
            pytest.skip("only largest")

        sql_view = "SELECT m.path, m.source, m.aspect_ratio FROM files_full AS m"
        sql_direct = """
        SELECT f.path, s.source, f.aspect_ratio
        FROM files AS f
        JOIN sources AS s ON s.id = f.source_id
        """

        print(f"\n[gen n={n:,}] === files_full view vs direct join ===")
        avg1, mn1, mx1, rows1 = _measure_sql(conn, sql_view)
        avg2, mn2, mx2, rows2 = _measure_sql(conn, sql_direct)
        print(f"  files_full view: {_fmt(avg1, mn1, mx1, rows1)}")
        print(f"  Direct join:     {_fmt(avg2, mn2, mx2, rows2)}")
