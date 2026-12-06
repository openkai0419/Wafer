import pytest

from wafer.core.db.file_db import FileDB
from wafer.core.db.query import ALL_FILES_SQL, FileSearchEngine
import wafer.plugin.query.composer as composer_module
from wafer.plugin.query.composer import (
    CONTAINED_GROUPED,
    CONTAINED_GROUPED_REVERSED,
    CONTAINED_SEPARATE,
    SearchComposer,
    group_contained,
    normalize_contained_order,
)
from wafer.plugin.query.base import BaseFilterPlugin, BaseSortPlugin
from wafer.builtins.filters import TextFilter, DirectoryFilter, ContainedFilesFilter, SourceChildrenFilter
from wafer.builtins.sorts import (
    NaturalPathSort,
    NaturalNameSort,
    NoSort,
    ModifiedSort,
    CreatedSort,
    SizeSort,
    CollectedSort,
    RandomSort,
)
from wafer.core.common.paths import normalize_path
from wafer.core.common.virtual_paths import build_virtual_path, source_path


def np(p):
    return normalize_path(p)


@pytest.fixture
def populated_db(tmp_path):
    db_path = str(tmp_path / "test.db")
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    sources, images, metas, tags = [], [], [], []
    for i in range(200):
        d = "C:/photos/vacation" if i < 100 else "C:/photos/work"
        path = f"{d}/img_{i:04d}.jpg"
        source = path
        fhash = f"hash_{i:04d}"
        sources.append((source, fhash, 1000 + i, float(1700000000 + i), None, None))
        images.append((path, source, None, 1.5, None))
        metas.append((path, "dpi", f"{72 + (i % 4) * 24}", None))
        metas.append((path, "Comment", f"photo number {i}", None))
        if i % 3 == 0:
            metas.append((path, "Artist", f"photographer_{i % 5}", None))
        tags.append((source, "rating", f"{(i % 5) + 1}", float((i % 5) + 1)))
        if i % 2 == 0:
            tags.append((source, "category", "landscape" if i < 100 else "office", None))
    db.upsert_sources(sources, images, metas)
    db.upsert_results([], [], tags, [])
    db.conn.execute("ANALYZE")
    db.conn.commit()
    db.close()
    return db_path


@pytest.fixture
def special_db(tmp_path):
    db_path = str(tmp_path / "special.db")
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    sources, images, metas, tags = [], [], [], []
    special_names = [
        ("C:/data/100%_done.jpg", "100%_done.jpg", "h1", "val with %percent"),
        ("C:/data/under_score.jpg", "under_score.jpg", "h2", "has_underscore"),
        ("C:/data/back\\slash.jpg", "back\\slash.jpg", "h3", "back\\slash"),
        ("C:/data/star*glob.jpg", "star*glob.jpg", "h4", "star*val"),
        ("C:/data/question?.jpg", "question?.jpg", "h5", "question?val"),
        ("C:/data/normal.jpg", "normal.jpg", "h6", "normal value"),
        ("C:/data/UPPER.JPG", "UPPER.JPG", "h7", "UPPER VALUE"),
        ("C:/data/sub_dir/nested.jpg", "nested.jpg", "h8", "nested"),
    ]
    for path, name, fhash, comment in special_names:
        sources.append((path, fhash, 100, 1.0, None, None))
        images.append((path, path, None, 1.5, None))
        metas.append((path, "Comment", comment, None))
        tags.append((path, "rating", "3", 3.0))
    db.upsert_sources(sources, images, metas)
    db.upsert_results([], [], tags, [])
    db.conn.execute("ANALYZE")
    db.conn.commit()
    db.close()
    return db_path


@pytest.fixture
def contained_db(tmp_path):
    db_path = str(tmp_path / "contained.db")
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    archive = "C:/archives/temp.zip"
    child_a = build_virtual_path(archive, "a.png")
    child_b = build_virtual_path(archive, "nested/b.png")
    plain = "C:/photos/plain.png"
    db.upsert_sources(
        [
            (archive, "hash_zip", 1000, 1.0, None, None),
            (plain, "hash_plain", 2000, 2.0, None, None),
        ],
        [
            (archive, archive, "temp.zip", 1.0, None),
            (child_a, archive, "a.png", 1.0, "zip"),
            (child_b, archive, "b.png", 1.0, "zip"),
            (plain, plain, "plain.png", 1.0, None),
        ],
    )
    db.conn.execute("ANALYZE")
    db.conn.commit()
    db.close()
    return db_path, archive, child_a, child_b, plain


@pytest.fixture
def engine(populated_db):
    return FileSearchEngine(populated_db)


@pytest.fixture
def special_engine(special_db):
    return FileSearchEngine(special_db)


@pytest.fixture
def composer():
    return SearchComposer()


class TestTextFilterBuildPathQuery:
    def test_no_keys_require_false(self, engine):
        params = {"keys": [], "require_keys": False, "keywords": "photo"}
        sql, bind = TextFilter.build_file_query(params, np)
        assert sql is not None
        assert "files" in sql
        assert "meta_info" in sql
        assert "tags" in sql

    def test_glob_mode(self, engine):
        params = {"keys": ["path"], "keywords": "vacation", "query_mode": "GLOB"}
        sql, bind = TextFilter.build_file_query(params, np)
        assert "GLOB" in sql

    def test_and_keyword_mode(self, engine):
        params = {"keys": ["Comment"], "keywords": "photo,number", "keyword_separator": ",", "keyword_mode": "AND"}
        sql, bind = TextFilter.build_file_query(params, np)
        assert " AND " in sql


class TestTextFilterExecution:
    def test_search_filepath(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "vacation"}, None)]
        paths, sources, aspects = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 100
        assert all("vacation" in p for p in paths)

    def test_search_meta(self, engine, composer):
        entries = [(TextFilter, {"keys": ["dpi"], "keywords": "72"}, None)]
        paths, sources, aspects = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) > 0
        assert len(paths) == 50

    def test_search_tags(self, engine, composer):
        entries = [(TextFilter, {"keys": ["rating"], "keywords": "1"}, None)]
        paths, sources, aspects = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 40

    def test_search_file_hash_uses_sources(self, engine, composer):
        entries = [(TextFilter, {"keys": ["file_hash"], "keywords": "hash_0001"}, None)]
        paths, sources, aspects = composer.execute(engine, entries, NaturalNameSort, True)
        assert paths == ["C:/photos/vacation/img_0001.jpg"]

    def test_search_with_exclude(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "img,-work", "keyword_separator": ","}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert all("work" not in p for p in paths)
        assert len(paths) == 100

    def test_empty_keywords_returns_all(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "", "keyword_separator": ","}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 200

    def test_no_match(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "nonexistent_xyz"}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 0

    def test_trim_keywords_false_matches_leading_space(self, engine, composer):
        params = {"keys": ["Comment"], "keywords": " 5", "keyword_separator": ",", "query_mode": "LIKE"}
        kept, _, _ = composer.execute(engine, [(TextFilter, {**params, "trim_keywords": False}, None)], NaturalNameSort, True)
        trimmed, _, _ = composer.execute(engine, [(TextFilter, params, None)], NaturalNameSort, True)
        assert sorted(int(p[-8:-4]) for p in kept) == [5, *range(50, 60)]
        assert len(trimmed) > len(kept)


class TestContainedFilesFilterBuildPathQuery:
    def test_include_true_noops(self):
        sql, bind = ContainedFilesFilter.build_file_query({"include": True}, np)
        assert sql is None
        assert bind == []

    def test_include_false_uses_source_extension_index(self):
        sql, bind = ContainedFilesFilter.build_file_query({"include": False}, np)
        assert sql == "SELECT id FROM files WHERE source_extension IS NULL"
        assert bind == []


class TestSourceChildrenFilterBuildPathQuery:
    def test_source_children_query_uses_source_and_prefix(self):
        sql, bind = SourceChildrenFilter.build_file_query({"source": "C:/archives/temp.zip"}, np)
        assert sql == "SELECT id FROM files WHERE source_id = (SELECT id FROM sources WHERE source = ?) AND (path >= ? AND path < ?)"
        assert bind == ["C:/archives/temp.zip", "C:/archives/temp.zip::", "C:/archives/temp.zip:;"]

    def test_source_children_empty_source_noops(self):
        sql, bind = SourceChildrenFilter.build_file_query({"source": ""}, np)
        assert sql is None
        assert bind == []


class TestFileSearchEngineSourceChildren:
    def test_has_source_children_detects_virtual_members(self, contained_db):
        db_path, archive, _child_a, _child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        try:
            assert engine.has_source_children(archive) is True
            assert engine.has_source_children(plain) is False
        finally:
            engine.close()

    def test_has_source_children_uses_virtual_path_prefix(self, tmp_path):
        db_path = str(tmp_path / "prefix_children.db")
        db = FileDB(db_path)
        db.start()
        db.initialize_database()
        archive = "C:/archives/legacy.zip"
        child = build_virtual_path(archive, "legacy.png")
        db.upsert_sources(
            [(archive, "hash_zip", 1000, 1.0, None, None)],
            [
                (archive, archive, "legacy.zip", 1.0, None),
                (child, archive, "legacy.png", 1.0, None),
            ],
        )
        db.close()

        engine = FileSearchEngine(db_path)
        try:
            assert engine.has_source_children(archive) is True
        finally:
            engine.close()


class TestDirectoryFilterExecution:
    def test_filter_vacation(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"]}, None),
            (DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 100
        assert all("vacation" in p for p in paths)
        directory_only, _, _ = composer.execute(engine, entries[1:], NaturalNameSort, True)
        assert directory_only == paths

    def test_filter_both(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"]}, None),
            (DirectoryFilter, {"directories": ["C:/photos/vacation", "C:/photos/work"]}, None),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 200

    def test_no_subfolders(self, special_engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "require_keys": True}, None),
            (DirectoryFilter, {"directories": ["C:/data"], "include_subfolders": False}, None),
        ]
        paths, _, _ = composer.execute(special_engine, entries, NaturalNameSort, True)
        assert all("sub_dir" not in p for p in paths)
        assert len(paths) == 7

    def test_no_subfolders_keeps_members_in_folders_of_a_direct_archive(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        entries = [(DirectoryFilter, {"directories": ["C:/archives"], "include_subfolders": False}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalPathSort, True)
        assert set(paths) == {archive, child_a, child_b}
        entries = [(DirectoryFilter, {"directories": ["C:/"], "include_subfolders": False}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalPathSort, True)
        assert paths == []


class TestContainedFilesFilterExecution:
    def test_contained_files_can_be_excluded(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        paths, _, _ = composer.execute(engine, [(ContainedFilesFilter, {"include": False}, None)], NaturalPathSort, True)
        assert set(paths) == {archive, plain}
        assert child_a not in paths
        assert child_b not in paths

    def test_source_children_lists_archive_members_only(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        paths, sources, _ = composer.execute(engine, [(SourceChildrenFilter, {"source": archive}, None)], NaturalPathSort, True)
        assert paths == [child_a, child_b]
        assert sources == [archive, archive]
        assert plain not in paths


class TestComposerCombineLogic:
    def test_single_filter(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "img_0001"}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 1

    def test_and_combine(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "vacation"}, None),
            (TextFilter, {"keys": ["Comment"], "keywords": "photo number 0"}, "AND"),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) > 0
        assert all("vacation" in p for p in paths)

    def test_or_combine(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "img_0001"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_0002"}, "OR"),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 2

    def test_not_subtracts_filter(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "img_000"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_0001"}, "NOT"),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 9
        assert all("img_000" in p for p in paths)
        assert all("img_0001" not in p for p in paths)

    def test_not_binds_weaker_than_or(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "img_000"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_0001"}, "NOT"),
            (TextFilter, {"keys": ["path"], "keywords": "img_0100"}, "OR"),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 9
        assert all("img_0100" not in p for p in paths)

    def test_not_is_right_associative(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "vacation"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_000"}, "NOT"),
            (TextFilter, {"keys": ["path"], "keywords": "img_0001"}, "NOT"),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 91
        assert any("img_0001" in p for p in paths)
        assert all("img_0000" not in p for p in paths)

    def test_no_filters(self, engine, composer):
        entries = []
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 200

    def test_empty_keys_returns_nothing(self, engine, composer):
        entries = [(TextFilter, {"keys": []}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 0

    def test_none_keys_returns_nothing(self, engine, composer):
        entries = [(TextFilter, {"keys": None}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 0

    def test_filter_returns_none_skipped(self, engine, composer):
        entries = [
            (DirectoryFilter, {}, None),
            (TextFilter, {"keys": ["path"], "keywords": "vacation"}, None),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 100


class TestComposerSorting:
    def test_natural_name_sort_asc(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        names = [p.rsplit("/", 1)[-1] for p in paths]
        assert names == sorted(names, key=lambda s: [int(c) if c.isdigit() else c.casefold() for c in __import__("re").compile(r"(\d+)").split(s)])

    def test_natural_name_sort_desc(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, False)
        names = [p.rsplit("/", 1)[-1] for p in paths]
        assert names == sorted(names, key=lambda s: [int(c) if c.isdigit() else c.casefold() for c in __import__("re").compile(r"(\d+)").split(s)], reverse=True)

    def test_natural_path_sort(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        paths, _, _ = composer.execute(engine, entries, NaturalPathSort, True)
        assert len(paths) == 200
        assert paths[0] < paths[-1]

    def test_column_sorts_return_all(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        for sort, ascending in ((ModifiedSort, True), (CreatedSort, False), (SizeSort, True), (CollectedSort, True)):
            paths, _, _ = composer.execute(engine, entries, sort, ascending)
            assert len(paths) == 200, sort.NAME

    def test_random_sort(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        paths1, _, _ = composer.execute(engine, entries, RandomSort, True)
        paths2, _, _ = composer.execute(engine, entries, RandomSort, True)
        assert len(paths1) == 200
        assert set(paths1) == set(paths2)


class TestComposerReturnFormat:
    def test_returns_three_lists(self, engine, composer):
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        result = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(result) == 3
        paths, sources, aspects = result
        assert len(paths) == len(sources) == len(aspects) == 200

    def test_db_not_found(self, composer):
        engine = FileSearchEngine("/nonexistent/path.db")
        entries = [(TextFilter, {"keys": ["path"]}, None)]
        paths, sources, aspects = composer.execute(engine, entries, NaturalNameSort, True)
        assert paths == []
        assert sources == []
        assert aspects == []


class TestSpecialCharacterSearch:
    def test_percent_in_path(self, special_engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "100%", "query_mode": "LIKE"}, None)]
        paths, _, _ = composer.execute(special_engine, entries, NaturalNameSort, True)
        assert len(paths) == 1
        assert "100%" in paths[0]

    def test_underscore_in_path(self, special_engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "under_score", "query_mode": "LIKE"}, None)]
        paths, _, _ = composer.execute(special_engine, entries, NaturalNameSort, True)
        assert len(paths) == 1

    def test_glob_star(self, special_engine, composer):
        entries = [(TextFilter, {"keys": ["path"], "keywords": "normal", "query_mode": "GLOB"}, None)]
        paths, _, _ = composer.execute(special_engine, entries, NaturalNameSort, True)
        assert len(paths) == 1


class TestPostFilter:
    def test_custom_post_filter(self, engine, composer):
        class EvenIndexFilter(BaseFilterPlugin):
            NAME = "even_idx"

            @classmethod
            def build_file_query(cls, params, normalize_path):
                return None, []

            @classmethod
            def post_filter(cls, params, rows):
                return [r for i, r in enumerate(rows) if i % 2 == 0]

        entries = [
            (TextFilter, {"keys": ["path"]}, None),
            (EvenIndexFilter, {}, "AND"),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert len(paths) == 100


class TestComposerCombineStatic:
    def test_and_or_groups(self):
        sql, params = SearchComposer._combine(
            [
                ("SELECT id FROM a", ["p1"], None),
                ("SELECT id FROM b", ["p2"], "AND"),
                ("SELECT id FROM c", ["p3"], "OR"),
            ]
        )
        assert "INTERSECT" in sql
        assert "UNION" in sql
        assert params == ["p1", "p2", "p3"]

    def test_three_and(self):
        sql, params = SearchComposer._combine(
            [
                ("SELECT id FROM a", [], None),
                ("SELECT id FROM b", [], "AND"),
                ("SELECT id FROM c", [], "AND"),
            ]
        )
        assert sql.count("INTERSECT") == 2
        assert "UNION" not in sql


class TestComposerListAllKeys:
    def test_all_keys_returned(self, engine, composer):
        entries = []
        keys = composer.list_all_keys(engine, entries)
        key_names = [k for k, _ in keys]
        assert {"Comment", "dpi", "rating", "path", "Artist", "category"} <= set(key_names)

    def test_filepath_count_equals_file_count(self, engine, composer):
        keys = composer.list_all_keys(engine, [], sort_by_freq=True)
        fp_count = next(f for k, f in keys if k == "path")
        assert fp_count == 200

    def test_file_hash_count_equals_file_count(self, engine, composer):
        keys = composer.list_all_keys(engine, [], sort_by_freq=True)
        file_hash_count = next(f for k, f in keys if k == "file_hash")
        assert file_hash_count == 200

    def test_filepath_count_filtered_by_directory(self, engine, composer):
        entries = [
            (DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None),
        ]
        keys = composer.list_all_keys(engine, entries, sort_by_freq=True)
        fp_count = next(f for k, f in keys if k == "path")
        assert fp_count == 100

    def test_sort_by_freq(self, engine, composer):
        entries = []
        keys = composer.list_all_keys(engine, entries, sort_by_freq=True)
        freqs = [f for _, f in keys]
        assert freqs == sorted(freqs, reverse=True)

    def test_sort_by_name(self, engine, composer):
        entries = []
        keys = composer.list_all_keys(engine, entries, sort_by_freq=False)
        key_names = [k for k, _ in keys]
        assert key_names == sorted(key_names)

    def test_filtered_directory_counts(self, engine, composer):
        all_keys = composer.list_all_keys(engine, [], sort_by_freq=True)
        vac_keys = composer.list_all_keys(
            engine,
            [(DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None)],
            sort_by_freq=True,
        )
        all_comment = next(f for k, f in all_keys if k == "Comment")
        vac_comment = next(f for k, f in vac_keys if k == "Comment")
        assert vac_comment < all_comment

    def test_not_filter_restricts_key_counts(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "vacation"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_000"}, "NOT"),
        ]
        keys = composer.list_all_keys(engine, entries, sort_by_freq=True)
        fp_count = next(f for k, f in keys if k == "path")
        assert fp_count == 90

    def test_db_not_found(self, composer):
        engine = FileSearchEngine("/nonexistent/path.db")
        keys = composer.list_all_keys(engine, [])
        assert keys == []


class TestDirectoryFilterGlobalScope:
    def test_and_consistent_with_and_without_directory(self, engine, composer):
        entries_no_dir = [
            (TextFilter, {"keys": ["path"], "keywords": "vacation"}, None),
            (TextFilter, {"keys": ["rating"], "keywords": "1"}, "AND"),
        ]
        entries_with_all_dir = [
            (TextFilter, {"keys": ["path"], "keywords": "vacation"}, None),
            (TextFilter, {"keys": ["rating"], "keywords": "1"}, "AND"),
            (DirectoryFilter, {"directories": ["C:/photos/vacation", "C:/photos/work"]}, None),
        ]
        paths_no_dir, _, _ = composer.execute(engine, entries_no_dir, NaturalNameSort, True)
        paths_all_dir, _, _ = composer.execute(engine, entries_with_all_dir, NaturalNameSort, True)
        assert set(paths_no_dir) == set(paths_all_dir)

    def test_directory_always_intersects_with_or_groups(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "img_0001"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_0101"}, "OR"),
            (DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert all("vacation" in p for p in paths)
        assert len(paths) == 1
        assert "img_0001" in paths[0]

    def test_directory_intersects_entire_union(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "img_000"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_010"}, "OR"),
            (DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None),
        ]
        paths, _, _ = composer.execute(engine, entries, NaturalNameSort, True)
        assert all("vacation" in p for p in paths)
        expected = {p for p in paths if "img_000" in p or "img_010" in p}
        assert set(paths) == expected

    def test_list_all_keys_directory_restricts_or_groups(self, engine, composer):
        entries = [
            (TextFilter, {"keys": ["path"], "keywords": "img_000"}, None),
            (TextFilter, {"keys": ["path"], "keywords": "img_010"}, "OR"),
            (DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None),
        ]
        keys = composer.list_all_keys(engine, entries, sort_by_freq=True)
        fp_count = next(f for k, f in keys if k == "path")
        assert fp_count == 10


@pytest.fixture
def tied_engine(tmp_path):
    db_path = str(tmp_path / "tied.db")
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    files = [("C:/t/b/x.jpg", 10.0), ("C:/t/other/z.jpg", 10.0), ("C:/t/a/y.jpg", 20.0), ("C:/t/c/x.jpg", 10.0), ("C:/t/a/x.jpg", 10.0)]
    db.upsert_sources(
        [(path, f"hash_{i}", 100, modified, None, None) for i, (path, modified) in enumerate(files)],
        [(path, path, None, 1.0, None) for path, _ in files],
    )
    db.conn.commit()
    db.close()
    return FileSearchEngine(db_path)


class PathListFilter(BaseFilterPlugin):
    NAME = "path_list"

    @classmethod
    def build_file_query(cls, params, normalize_path):
        paths = params["paths"]
        return f"SELECT id FROM files WHERE path IN ({','.join('?' for _ in paths)})", list(paths)


class RatingSort(BaseSortPlugin):
    NAME = "rating_sort"
    META_KEY = "rating"


class ArtistSort(BaseSortPlugin):
    NAME = "artist_sort"
    META_KEY = "Artist"


class TestComposerFolderIntersection:
    ROW_FILTERS = {
        "has_key_sparse": [(TextFilter, {"keys": ["Artist"]}, None)],
        "has_key_tag": [(TextFilter, {"keys": ["category"]}, None)],
        "keyword": [(TextFilter, {"keys": ["Comment"], "keywords": "number 1"}, None)],
        "exclude": [(TextFilter, {"keys": ["Comment", "rating"], "keywords": "photo,-3", "keyword_separator": ","}, None)],
        "all_keys": [(TextFilter, {"keys": [], "require_keys": False, "keywords": "landscape"}, None)],
        "all_keys_exclude": [(TextFilter, {"keys": [], "require_keys": False, "keywords": "-office"}, None)],
        "file_hash": [(TextFilter, {"keys": ["file_hash"], "keywords": "hash_01"}, None)],
        "and": [(TextFilter, {"keys": ["dpi"], "keywords": "72"}, None), (TextFilter, {"keys": ["rating"], "keywords": "2"}, "AND")],
        "or": [(TextFilter, {"keys": ["Artist"]}, None), (TextFilter, {"keys": ["category"]}, "OR")],
        "not": [(TextFilter, {"keys": ["path"]}, None), (TextFilter, {"keys": ["category"]}, "NOT")],
    }
    FOLDERS = {
        "one": [(DirectoryFilter, {"directories": ["C:/photos/vacation"]}, None)],
        "both": [(DirectoryFilter, {"directories": ["C:/photos/vacation", "C:/photos/work"]}, None)],
        "missing": [(DirectoryFilter, {"directories": ["Z:/none"]}, None)],
        "no_subfolders": [(DirectoryFilter, {"directories": ["C:/photos"], "include_subfolders": False}, None)],
    }

    @pytest.mark.parametrize("folder", FOLDERS)
    @pytest.mark.parametrize("rows", ROW_FILTERS)
    def test_result_equals_row_filters_intersected_with_folder(self, engine, composer, rows, folder):
        row_entries, folder_entries = self.ROW_FILTERS[rows], self.FOLDERS[folder]
        matched, _, _ = composer.execute(engine, row_entries, NaturalPathSort, True)
        in_folder, _, _ = composer.execute(engine, folder_entries, NaturalPathSort, True)
        combined, _, _ = composer.execute(engine, row_entries + folder_entries, NaturalPathSort, True)
        assert combined == [p for p in matched if p in set(in_folder)]

    @pytest.mark.parametrize("rows", ["has_key_sparse", "exclude", "or"])
    def test_list_all_keys_equals_keys_of_matching_files(self, engine, composer, rows):
        entries = self.ROW_FILTERS[rows] + self.FOLDERS["one"]
        matched, _, _ = composer.execute(engine, entries, NaturalPathSort, True)
        expected = composer.list_all_keys(engine, [(PathListFilter, {"paths": matched}, None)], sort_by_freq=True)
        assert composer.list_all_keys(engine, entries, sort_by_freq=True) == expected

    @pytest.mark.parametrize("folder", [None, "one", "both"])
    @pytest.mark.parametrize("sort", [RatingSort, ArtistSort])
    def test_meta_key_sort_orders_filtered_files_by_value_then_path(self, engine, composer, folder, sort):
        entries = self.ROW_FILTERS["has_key_sparse"] + self.FOLDERS.get(folder, [])
        matched, _, _ = composer.execute(engine, entries, NaturalPathSort, True)
        by_value, _, _ = composer.execute(engine, entries, sort, True)
        rating = {p: int(p[-8:-4]) % 5 + 1 for p in matched}
        expected = sorted(matched, key=lambda p: (rating[p], p)) if sort is RatingSort else sorted(matched)
        assert by_value == expected

    def test_a_row_filter_without_a_file_condition_falls_back_to_its_file_query(self, engine, composer):
        class QueryOnly(PathListFilter):
            NAME = "query_only"

            @classmethod
            def build_file_condition(cls, params, normalize_path, files_alias="f"):
                return None, []

        entry = (QueryOnly, {"paths": ["C:/photos/vacation/img_0001.jpg", "C:/photos/vacation/img_0002.jpg", "C:/photos/work/img_0101.jpg"]}, None)
        in_folder, _, _ = composer.execute(engine, self.FOLDERS["one"], NaturalPathSort, True)
        matched, _, _ = composer.execute(engine, [entry], NaturalPathSort, True)
        combined, _, _ = composer.execute(engine, [entry, *self.FOLDERS["one"]], NaturalPathSort, True)
        assert combined == [p for p in matched if p in set(in_folder)]
        assert combined == ["C:/photos/vacation/img_0001.jpg", "C:/photos/vacation/img_0002.jpg"]

    def test_row_filter_result_is_limited_to_folder(self, engine, composer):
        paths, _, _ = composer.execute(engine, [(PathListFilter, {"paths": ["C:/photos/vacation/img_0001.jpg", "C:/photos/work/img_0101.jpg"]}, None), *self.FOLDERS["one"]], NaturalPathSort, True)
        assert paths == ["C:/photos/vacation/img_0001.jpg"]


def test_excluding_a_word_keeps_files_whose_value_is_missing(tmp_path, composer):
    db_path = str(tmp_path / "null_name.db")
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    files = ["C:/n/a.jpg", "C:/n/b.jpg"]
    db.upsert_sources([(p, f"h{i}", 1, 1.0, None, None) for i, p in enumerate(files)], [(p, p, None, 1.0, None) for p in files])
    db.conn.execute("UPDATE files SET name = NULL WHERE path = 'C:/n/a.jpg'")
    db.conn.commit()
    db.close()
    engine = FileSearchEngine(db_path)
    text = (TextFilter, {"keys": ["name"], "keywords": "-b.jpg"}, None)
    try:
        alone, _, _ = composer.execute(engine, [text], NaturalPathSort, True)
        in_folder, _, _ = composer.execute(engine, [text, (DirectoryFilter, {"directories": ["C:/n"]}, None)], NaturalPathSort, True)
    finally:
        engine.close()
    assert alone == in_folder == ["C:/n/a.jpg"]


class TestComposerTieOrder:
    ASC = ["C:/t/a/x.jpg", "C:/t/b/x.jpg", "C:/t/c/x.jpg", "C:/t/other/z.jpg", "C:/t/a/y.jpg"]

    @pytest.mark.parametrize("folder", [[], [(DirectoryFilter, {"directories": ["C:/t"]}, None)]])
    def test_equal_sort_values_are_ordered_by_path(self, tied_engine, composer, folder):
        entries = [(TextFilter, {"keys": ["path"]}, None), *folder]
        ascending, _, _ = composer.execute(tied_engine, entries, ModifiedSort, True)
        descending, _, _ = composer.execute(tied_engine, entries, ModifiedSort, False)
        by_size, _, _ = composer.execute(tied_engine, entries, SizeSort, True)
        assert ascending == self.ASC
        assert descending == self.ASC[::-1]
        assert by_size == sorted(self.ASC)

    @pytest.mark.parametrize("folder", [[], [(DirectoryFilter, {"directories": ["C:/t"]}, None)]])
    def test_a_column_sort_on_file_hash_orders_by_hash(self, tied_engine, composer, folder):
        class HashSort(BaseSortPlugin):
            NAME = "hash_sort"
            SORT_COLUMN = "file_hash"

        by_hash = ["C:/t/b/x.jpg", "C:/t/other/z.jpg", "C:/t/a/y.jpg", "C:/t/c/x.jpg", "C:/t/a/x.jpg"]
        assert composer.execute(tied_engine, folder, HashSort, True)[0] == by_hash
        assert composer.execute(tied_engine, folder, HashSort, False)[0] == by_hash[::-1]


class TestAllPathsFolding:
    def test_empty_path_text_row_is_all_paths(self):
        assert TextFilter.build_file_query({"keys": ["path"], "keywords": ""}, np) == (ALL_FILES_SQL, [])
        assert TextFilter.build_file_query({"keys": ["path", "Artist"], "keywords": " , ", "keyword_separator": ","}, np) == (ALL_FILES_SQL, [])

    def test_keys_without_path_are_not_all_paths(self):
        sql, _ = TextFilter.build_file_query({"keys": ["Artist"], "keywords": ""}, np)
        assert sql != ALL_FILES_SQL

    def test_and_with_all_paths_keeps_the_other_side(self):
        other = ("SELECT id FROM a", ["p"])
        assert SearchComposer._combine([(ALL_FILES_SQL, [], None), (*other, "AND")]) == other
        assert SearchComposer._combine([(*other, None), (ALL_FILES_SQL, [], "AND")]) == other

    def test_or_with_all_paths_is_all_paths(self):
        assert SearchComposer._combine([("SELECT id FROM a", ["p"], None), (ALL_FILES_SQL, [], "OR")]) == (ALL_FILES_SQL, [])

    def test_no_constraint_reads_files_directly(self, engine):
        assert SearchComposer.compose_file_query(engine, [(TextFilter, {"keys": ["path"]}, None)]) == (ALL_FILES_SQL, [])

    def test_and_all_paths_matches_filter_alone(self, engine, composer):
        tagged = (TextFilter, {"keys": ["category"], "keywords": "office"})
        alone, _, _ = composer.execute(engine, [(*tagged, None)], ModifiedSort, True)
        with_all, _, _ = composer.execute(engine, [(TextFilter, {"keys": ["path"]}, None), (*tagged, "AND")], ModifiedSort, True)
        assert with_all == alone
        assert len(alone) == 50


class TestDirectoryFilterCondition:
    def test_condition_is_a_path_range_on_the_given_files_alias(self):
        condition, bind = DirectoryFilter.build_file_condition({"directories": ["C:/photos/work"]}, np, "i")
        assert condition == "((i.path >= ? AND i.path < ?))"
        assert bind == ["C:/photos/work/", "C:/photos/work0"]

    def test_no_subfolders_adds_a_slash_check(self):
        condition, bind = DirectoryFilter.build_file_condition({"directories": ["C:/data"], "include_subfolders": False}, np)
        assert "instr(" in condition
        assert bind == ["C:/data/", "C:/data0", len("C:/data/") + 1, len("C:/data/") + 1]

    def test_sibling_folders_with_longer_names_are_excluded(self, tmp_path, composer):
        db_path = str(tmp_path / "siblings.db")
        db = FileDB(db_path)
        db.start()
        db.initialize_database()
        files = ["C:/p/a/1.jpg", "C:/p/a b/2.jpg", "C:/p/a0/3.jpg", "C:/p/a-/4.jpg", "C:/p/ab/5.jpg", "C:/p/a/sub/6.jpg"]
        db.upsert_sources([(p, f"h{i}", 1, 1.0, None, None) for i, p in enumerate(files)], [(p, p, None, 1.0, None) for p in files])
        db.conn.commit()
        db.close()
        engine = FileSearchEngine(db_path)
        try:
            paths, _, _ = composer.execute(engine, [(DirectoryFilter, {"directories": ["C:/p/a"]}, None)], ModifiedSort, True)
            direct, _, _ = composer.execute(engine, [(DirectoryFilter, {"directories": ["C:/p/a"], "include_subfolders": False}, None)], ModifiedSort, True)
        finally:
            engine.close()
        assert sorted(paths) == ["C:/p/a/1.jpg", "C:/p/a/sub/6.jpg"]
        assert direct == ["C:/p/a/1.jpg"]

    @pytest.mark.parametrize("root", ["D:\\", "D:", "D:/"])
    def test_drive_root_matches_the_whole_drive(self, tmp_path, composer, root):
        db_path = str(tmp_path / "drive.db")
        db = FileDB(db_path)
        db.start()
        db.initialize_database()
        files = ["D:/a.jpg", "D:/x/b.jpg", "E:/c.jpg"]
        db.upsert_sources([(p, f"h{i}", 1, 1.0, None, None) for i, p in enumerate(files)], [(p, p, None, 1.0, None) for p in files])
        db.conn.commit()
        db.close()
        engine = FileSearchEngine(db_path)
        try:
            paths, _, _ = composer.execute(engine, [(DirectoryFilter, {"directories": [root]}, None)], ModifiedSort, True)
            direct, _, _ = composer.execute(engine, [(DirectoryFilter, {"directories": [root], "include_subfolders": False}, None)], ModifiedSort, True)
        finally:
            engine.close()
        assert sorted(paths) == ["D:/a.jpg", "D:/x/b.jpg"]
        assert direct == ["D:/a.jpg"]

    def test_default_condition_wraps_the_file_query(self):
        assert ContainedFilesFilter.build_file_condition({"include": False}, np, "i") == ("i.id IN (SELECT id FROM files WHERE source_extension IS NULL)", [])
        assert ContainedFilesFilter.build_file_condition({"include": True}, np) == (None, [])


class TestComposerFastFetch:
    @pytest.mark.parametrize("folder", TestComposerFolderIntersection.FOLDERS)
    @pytest.mark.parametrize("rows", TestComposerFolderIntersection.ROW_FILTERS)
    def test_fast_fetch_matches_row_fetch(self, engine, composer, rows, folder):
        entries = TestComposerFolderIntersection.ROW_FILTERS[rows] + TestComposerFolderIntersection.FOLDERS[folder]
        fast = composer.execute(engine, entries, ModifiedSort, True)
        by_rows = composer.execute(engine, entries, NaturalPathSort, True)
        unsorted = composer.execute(engine, entries, NoSort, True)
        assert sorted(zip(*fast)) == sorted(zip(*by_rows))
        assert sorted(zip(*unsorted)) == sorted(zip(*by_rows))

    def test_sources_of_archive_members_are_the_archive(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        try:
            paths, sources, aspects = composer.execute(engine, [], ModifiedSort, True)
        finally:
            engine.close()
        assert dict(zip(paths, sources)) == {archive: archive, child_a: archive, child_b: archive, plain: plain}
        assert aspects == [1.0] * 4

    def test_post_filter_is_detected_by_override_only(self):
        class Plain(BaseFilterPlugin):
            NAME = "plain_filter"

            @classmethod
            def build_file_query(cls, params, normalize_path):
                return None, []

        class Posting(Plain):
            NAME = "posting_filter"

            @classmethod
            def post_filter(cls, params, rows):
                return rows

        class StaticPosting(Plain):
            NAME = "static_posting_filter"

            @staticmethod
            def post_filter(params, rows):
                return rows

        assert not TextFilter.has_post_filter()
        assert not Plain.has_post_filter()
        assert Posting.has_post_filter()
        assert StaticPosting.has_post_filter()


@pytest.fixture
def shared_key_engine(tmp_path):
    db_path = str(tmp_path / "shared_key.db")
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    files = ["C:/s/a.jpg", "C:/s/b.jpg", "C:/s/c.jpg", "C:/t/d.jpg"]
    db.upsert_sources([(p, f"h{i}", 1, 1.0, None, None) for i, p in enumerate(files)], [(p, p, None, 1.0, None) for p in files])
    db.upsert_results(
        [],
        [("C:/s/a.jpg", "shared", "m", None), ("C:/s/b.jpg", "shared", "m", None), ("C:/t/d.jpg", "shared", "m", None), ("C:/t/d.jpg", "also", "m", None), ("C:/s/a.jpg", "meta_only", "m", None)],
        [("C:/s/b.jpg", "shared", "t", None), ("C:/s/c.jpg", "shared", "t", None), ("C:/t/d.jpg", "also", "t", None), ("C:/s/c.jpg", "also", "t", None)],
        [],
    )
    db.conn.commit()
    db.close()
    engine = FileSearchEngine(db_path)
    yield engine
    engine.close()


class TestListAllKeysSharedKey:
    def test_key_in_meta_and_tags_counts_each_file_once(self, shared_key_engine, composer):
        counts = dict(composer.list_all_keys(shared_key_engine, []))
        assert (counts["shared"], counts["also"], counts["meta_only"]) == (4, 2, 1)
        folder = [(DirectoryFilter, {"directories": ["C:/s"]}, None)]
        in_folder = dict(composer.list_all_keys(shared_key_engine, folder))
        assert (in_folder["shared"], in_folder["also"], in_folder["meta_only"]) == (3, 1, 1)
        tagged = [(TextFilter, {"keys": ["also"], "keywords": "t"}, None)]
        assert dict(composer.list_all_keys(shared_key_engine, tagged))["shared"] == 2


def _group(paths, reverse_inside=False):
    return group_contained(paths, [source_path(p) for p in paths], [float(i) for i in range(len(paths))], reverse_inside)


class TestGroupContained:
    def test_members_follow_their_archive_in_natural_order(self):
        z = "C:/a/z.zip"
        m2 = build_virtual_path(z, "img2.png")
        m10 = build_virtual_path(z, "img10.png")
        paths = [m10, "C:/a/p.png", z, m2]
        out, srcs, asp = group_contained(paths, [source_path(p) for p in paths], [1.0, 2.0, 3.0, 4.0], reverse_inside=False)
        assert out == ["C:/a/p.png", z, m2, m10]
        assert srcs == ["C:/a/p.png", z, z, z]
        assert asp == [2.0, 3.0, 4.0, 1.0]

    def test_reverse_inside_keeps_the_archive_first(self):
        z = "C:/a/z.zip"
        m2 = build_virtual_path(z, "img2.png")
        m10 = build_virtual_path(z, "img10.png")
        out, _, _ = _group([m10, "C:/a/p.png", z, m2], reverse_inside=True)
        assert out == ["C:/a/p.png", z, m10, m2]

    def test_group_without_archive_row_sits_at_its_natural_first_member(self):
        z = "C:/a/z.zip"
        m2 = build_virtual_path(z, "img2.png")
        m10 = build_virtual_path(z, "img10.png")
        out, _, _ = _group(["C:/a/p.png", m10, "C:/a/q.png", m2])
        assert out == ["C:/a/p.png", "C:/a/q.png", m2, m10]

    def test_reverse_inside_without_archive_row_keeps_the_natural_first_position(self):
        z = "C:/a/z.zip"
        m2 = build_virtual_path(z, "img2.png")
        m10 = build_virtual_path(z, "img10.png")
        out, _, _ = _group(["C:/a/p.png", m2, "C:/a/q.png", m10], reverse_inside=True)
        assert out == ["C:/a/p.png", m10, m2, "C:/a/q.png"]

    def test_no_members_returns_the_same_lists(self):
        paths = ["C:/a/p.png", "C:/a/q.png"]
        sources = list(paths)
        aspects = [1.0, 2.0]
        out = group_contained(paths, sources, aspects, False)
        assert out[0] is paths and out[1] is sources and out[2] is aspects

    def test_archive_and_bak_sibling_stay_apart_in_path_order(self):
        z = "C:/a/z.zip"
        m2 = build_virtual_path(z, "img2.png")
        out, _, _ = _group([z, "C:/a/z.zip.bak", m2])
        assert out == [z, m2, "C:/a/z.zip.bak"]

    def test_same_name_archives_in_different_folders_are_separate_groups(self):
        zx, zy = "C:/x/a.zip", "C:/y/a.zip"
        mx, my = build_virtual_path(zx, "1.png"), build_virtual_path(zy, "1.png")
        out, _, _ = _group([zx, zy, my, mx])
        assert out == [zx, mx, zy, my]


class TestComposerContainedOrder:
    def test_execute_grouped_with_random_sort_keeps_members_after_archive(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        for _ in range(20):
            paths, _, _ = composer.execute(engine, [], RandomSort, True, CONTAINED_GROUPED)
            i = paths.index(archive)
            assert paths[i : i + 3] == [archive, child_a, child_b]

    def test_execute_grouped_ignores_outer_descending_inside(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        paths, _, _ = composer.execute(engine, [], NaturalPathSort, False, CONTAINED_GROUPED)
        i = paths.index(archive)
        assert paths[i : i + 3] == [archive, child_a, child_b]
        paths, _, _ = composer.execute(engine, [], NaturalPathSort, True, CONTAINED_GROUPED_REVERSED)
        i = paths.index(archive)
        assert paths[i : i + 3] == [archive, child_b, child_a]

    def test_execute_separate_is_unchanged(self, contained_db, composer, monkeypatch):
        db_path, *_ = contained_db
        engine = FileSearchEngine(db_path)
        expected = {(sort, asc): composer.execute(engine, [], sort, asc) for sort in (NaturalPathSort, NaturalNameSort, NoSort, ModifiedSort, CreatedSort, SizeSort, CollectedSort) for asc in (True, False)}

        def fail(*args, **kwargs):
            raise AssertionError("group_contained must not run for separate")

        monkeypatch.setattr(composer_module, "group_contained", fail)
        for (sort, asc), result in expected.items():
            assert composer.execute(engine, [], sort, asc, CONTAINED_SEPARATE) == result

    def test_execute_grouped_on_the_fast_path(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        for sort in (SizeSort, NoSort):
            paths, _, _ = composer.execute(engine, [], sort, True, CONTAINED_GROUPED)
            i = paths.index(archive)
            assert paths[i : i + 3] == [archive, child_a, child_b]

    def test_execute_rejects_unknown_order(self, contained_db, composer):
        engine = FileSearchEngine(contained_db[0])
        with pytest.raises(ValueError):
            composer.execute(engine, [], NaturalPathSort, True, "nope")

    def test_execute_grouped_when_only_members_match(self, contained_db, composer):
        db_path, archive, child_a, child_b, plain = contained_db
        engine = FileSearchEngine(db_path)
        entries = [(TextFilter, {"keys": ["name"], "keywords": ".png"}, None)]
        separate, _, _ = composer.execute(engine, entries, NaturalPathSort, False)
        assert separate == [plain, child_b, child_a]
        paths, _, _ = composer.execute(engine, entries, NaturalPathSort, False, CONTAINED_GROUPED)
        assert paths == [plain, child_a, child_b]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("grouped", "grouped"), ("grouped_reversed", "grouped_reversed"), ("separate", "separate"), ("bogus", "separate"), (None, "separate")],
)
def test_normalize_contained_order_falls_back_to_separate(value, expected):
    assert normalize_contained_order(value) == expected
