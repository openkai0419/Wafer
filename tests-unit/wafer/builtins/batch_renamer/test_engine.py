import pytest
from pathlib import Path

from wafer.plugin.rename.base import SegmentInfo
from wafer.builtins.rename_sources import (
    NameSource,
    FixedSource,
    SequentialSource,
)
from wafer.builtins.batch_renamer.engine import (
    ExtSource,
    PostProcess,
    RenameColumn,
    RenameResult,
    RenameEngine,
    file_key,
)


class TestPostProcess:
    def test_no_op(self):
        assert PostProcess().apply("hello") == "hello"

    def test_trim(self):
        assert PostProcess(trim_start=2, trim_end=5).apply("abcdefg") == "cde"

    def test_trim_start_only(self):
        assert PostProcess(trim_start=3).apply("abcde") == "de"

    def test_trim_end_only(self):
        assert PostProcess(trim_end=-1).apply("abcde") == "abcd"

    def test_trim_start_zero(self):
        assert PostProcess(trim_start=0).apply("abcde") == "abcde"

    def test_trim_end_zero(self):
        assert PostProcess(trim_end=0).apply("abcde") == ""

    def test_find_replace(self):
        assert PostProcess(find="a", replace="x").apply("banana") == "bxnxnx"

    def test_find_replace_regex(self):
        assert PostProcess(find=r"\d+", replace="N", find_regex=True).apply("abc123def") == "abcNdef"

    def test_find_replace_regex_invalid(self):
        pp = PostProcess(find="[invalid", replace="x", find_regex=True)
        assert pp.apply("test") == "test"

    def test_case_upper(self):
        assert PostProcess(case_mode="upper").apply("hello") == "HELLO"

    def test_case_lower(self):
        assert PostProcess(case_mode="lower").apply("HeLLo") == "hello"

    def test_case_title(self):
        assert PostProcess(case_mode="title").apply("hello world") == "Hello World"

    def test_prefix_suffix(self):
        assert PostProcess(prefix="[", suffix="]").apply("x") == "[x]"

    def test_combined(self):
        pp = PostProcess(find="a", replace="x", case_mode="upper", prefix="(", suffix=")")
        assert pp.apply("abca") == "(XBCX)"


class TestRenameColumn:
    def test_post_process_applies_unless_the_cell_was_overridden(self):
        col = RenameColumn(NameSource(), PostProcess(prefix="X_"))
        seg = _seg(stem="test")
        assert col.evaluate(seg, "k") == "X_test"
        col.overrides["k"] = "raw"
        assert col.evaluate(seg, "k") == "raw"
        assert col.evaluate(seg, "other") == "X_test"


class TestRenameEngine:
    def test_simple(self):
        paths = [Path("a.jpg"), Path("b.jpg")]
        cols = [RenameColumn(NameSource())]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert len(results) == 2
        assert results[0].new_name == "a.jpg"
        assert results[1].new_name == "b.jpg"
        assert not results[0].conflict
        assert not results[1].conflict

    def test_with_fixed(self):
        paths = [Path("a.jpg"), Path("b.jpg")]
        cols = [RenameColumn(FixedSource("prefix_")), RenameColumn(NameSource())]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].new_name == "prefix_a.jpg"
        assert results[1].new_name == "prefix_b.jpg"

    @pytest.mark.parametrize("columns", [[RenameColumn(FixedSource(""))], [RenameColumn(NameSource(), enabled=False)], []])
    def test_a_name_of_only_the_extension_is_invalid(self, columns):
        results, _ = RenameEngine.preview([Path("a.jpg")], columns, RenameColumn(ExtSource()))
        assert results[0].new_name == ".jpg"
        assert results[0].errors

    def test_a_name_that_starts_with_a_dot_is_valid(self):
        results, _ = RenameEngine.preview([Path(".gitignore"), Path(".env.txt")], [RenameColumn(NameSource())], RenameColumn(ExtSource()))
        assert [r.new_name for r in results] == [".gitignore", ".env.txt"]
        assert not any(r.has_issue for r in results)

    def test_conflict_detection(self):
        paths = [Path("a.jpg"), Path("b.jpg")]
        cols = [RenameColumn(FixedSource("same"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].conflict
        assert results[1].conflict

    def test_sequential(self):
        paths = [Path("x.jpg"), Path("y.jpg"), Path("z.jpg")]
        cols = [RenameColumn(SequentialSource(start=1, step=1, padding=3))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].new_name == "001.jpg"
        assert results[1].new_name == "002.jpg"
        assert results[2].new_name == "003.jpg"

    def test_disabled_column(self):
        paths = [Path("a.jpg")]
        cols = [
            RenameColumn(FixedSource("skip_"), enabled=False),
            RenameColumn(NameSource()),
        ]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].new_name == "a.jpg"

    def test_segments_include_all(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(FixedSource("x")), RenameColumn(NameSource())]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert len(results[0].segments) == 3
        assert results[0].segments[0] == "x"
        assert results[0].segments[1] == "a"
        assert results[0].segments[2] == ".jpg"

    def test_remove_ext(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(NameSource())]
        ext = RenameColumn(ExtSource("remove"))
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].new_name == "a"

    def test_metadata_pass_through(self):
        paths = [Path("a.jpg")]
        from wafer.builtins.rename_sources import MetaSource

        cols = [RenameColumn(MetaSource(key="width"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext, metadata={file_key(paths[0]): {"width": "1920"}})
        assert results[0].new_name == "1920.jpg"

    def test_sequence_numbers_follow_the_given_order(self):
        paths = [Path("b.jpg"), Path("a.jpg")]
        cols = [RenameColumn(SequentialSource(start=1, step=1, padding=1))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext, sequence=[Path("a.jpg"), Path("b.jpg")])
        assert results[0].new_name == "2.jpg"
        assert results[1].new_name == "1.jpg"

    def test_case_insensitive_conflict(self):
        paths = [Path("a.jpg"), Path("b.jpg")]
        cols_a = [RenameColumn(FixedSource("test"))]
        cols_a[0].overrides[file_key(Path("a.jpg"))] = "Name"
        cols_a[0].overrides[file_key(Path("b.jpg"))] = "name"
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols_a, ext)
        assert results[0].conflict
        assert results[1].conflict

    def test_empty_paths(self):
        results, _ = RenameEngine.preview(
            [],
            [RenameColumn(NameSource())],
            RenameColumn(ExtSource()),
        )
        assert results == []

    def test_errors_on_invalid_filename(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(FixedSource("CON"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert "reserved_name" in results[0].errors

    def test_no_errors_on_valid_filename(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(NameSource())]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].errors == []

    def test_conflict_with_existing_sibling(self):
        paths = [Path("a.jpg"), Path("b.jpg")]
        cols = [RenameColumn(FixedSource("b"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].conflict

    def test_no_conflict_across_different_dirs(self):
        paths = [Path("dir1/a.jpg"), Path("dir2/b.jpg")]
        cols = [RenameColumn(FixedSource("same"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert not results[0].conflict
        assert not results[1].conflict

    def test_existing_sibling_conflict_respects_dir(self):
        paths = [Path("dir1/a.jpg"), Path("dir2/b.jpg")]
        cols = [RenameColumn(FixedSource("b"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert not results[0].conflict
        assert not results[1].conflict

    def test_errors_on_path_separator(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(FixedSource("sub/name"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert "invalid_chars" in results[0].errors

    def test_errors_on_backslash(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(FixedSource("sub\\name"))]
        ext = RenameColumn(ExtSource())
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert "invalid_chars" in results[0].errors

    def test_ext_disabled_removes_extension(self):
        paths = [Path("a.jpg")]
        cols = [RenameColumn(NameSource())]
        ext = RenameColumn(ExtSource(), enabled=False)
        results, _ = RenameEngine.preview(paths, cols, ext)
        assert results[0].new_name == "a"
        assert results[0].segments[-1] == ".jpg"

    def test_regex_error_returned_as_global(self):
        paths = [Path("a.jpg"), Path("b.jpg")]
        col = RenameColumn(NameSource(), PostProcess(find="[invalid", replace="x", find_regex=True))
        ext = RenameColumn(ExtSource())
        results, global_errors = RenameEngine.preview(paths, [col], ext)
        assert any("regex" in e for e in global_errors)
        assert not results[0].errors
        assert not results[1].errors

    @pytest.mark.parametrize("replace", [r"\2", r"\g<missing>"])
    def test_bad_regex_replacement_is_a_regex_error(self, replace):
        col = RenameColumn(NameSource(), PostProcess(find="(a)", replace=replace, find_regex=True))
        results, global_errors = RenameEngine.preview([Path("a.jpg")], [col], RenameColumn(ExtSource()))
        assert len(global_errors) == 1 and global_errors[0].startswith("regex")
        assert results[0].new_name == "a.jpg"

    def test_too_large_repeat_count_is_a_regex_error(self):
        col = RenameColumn(NameSource(), PostProcess(find="a{99999999999}", replace="x", find_regex=True))
        results, global_errors = RenameEngine.preview([Path("a.jpg")], [col], RenameColumn(ExtSource()))
        assert len(global_errors) == 1 and global_errors[0].startswith("regex")
        assert results[0].new_name == "a.jpg"

    def test_valid_regex_no_global_error(self):
        paths = [Path("a.jpg")]
        col = RenameColumn(NameSource(), PostProcess(find=r"\w+", replace="x", find_regex=True))
        ext = RenameColumn(ExtSource())
        results, global_errors = RenameEngine.preview(paths, [col], ext)
        assert not global_errors
        assert not results[0].errors
        assert results[0].new_name == "x.jpg"


@pytest.fixture(params=["exists", "folder_scan"])
def lookup(request, monkeypatch):
    from wafer.builtins.batch_renamer import engine

    monkeypatch.setattr(engine, "SCAN_FOLDER_FROM", 1 if request.param == "folder_scan" else 10**9)


@pytest.mark.usefixtures("lookup")
class TestCheckFiles:
    def _preview(self, paths, name):
        col = RenameColumn(FixedSource(text=name))
        results, _ = RenameEngine.preview(paths, [col], RenameColumn(ExtSource()))
        RenameEngine.check_files(paths, results)
        return results

    def test_existing_file_outside_the_batch_is_a_conflict(self, tmp_path):
        (tmp_path / "a.png").write_text("A")
        (tmp_path / "b.png").write_text("B")
        results = self._preview([tmp_path / "a.png"], "b")
        assert results[0].conflict

    def test_case_only_rename_is_not_a_conflict(self, tmp_path):
        (tmp_path / "Photo.png").write_text("A")
        results = self._preview([tmp_path / "Photo.png"], "photo")
        assert not results[0].conflict
        assert not results[0].missing

    def test_missing_file_is_flagged(self, tmp_path):
        (tmp_path / "a.png").write_text("A")
        results = self._preview([tmp_path / "a.png", tmp_path / "gone.png"], "x")
        assert [r.missing for r in results] == [False, True]


def _seg(**kw):
    return SegmentInfo(**{"index": 0, "total": 5, "original_path": Path("/test/photo.jpg"), "stem": "photo", "ext": "jpg", **kw})


class TestExtSource:
    def test_keep(self):
        assert ExtSource("keep").evaluate(_seg()) == ".jpg"

    def test_keep_no_ext(self):
        assert ExtSource("keep").evaluate(_seg(ext="")) == ""

    def test_remove(self):
        assert ExtSource("remove").evaluate(_seg()) == ""

    def test_custom(self):
        assert ExtSource("custom", "png").evaluate(_seg()) == ".png"

    def test_custom_empty(self):
        assert ExtSource("custom", "").evaluate(_seg()) == ""

    def test_custom_ignores_leading_dots(self):
        assert ExtSource("custom", ".png").evaluate(_seg()) == ".png"
        assert ExtSource("custom", "..png").evaluate(_seg()) == ".png"
        assert ExtSource("custom", ".").evaluate(_seg()) == ""

    def test_settings_roundtrip(self):
        s = ExtSource("custom", "webp")
        data = s.settings()
        s2 = ExtSource()
        s2.load_settings(data)
        assert s2.mode == "custom"
        assert s2.custom == "webp"


def test_a_cancelled_preview_stops(tmp_path):
    from wafer.builtins.batch_renamer.engine import PreviewCancelled

    paths = [tmp_path / f"{i}.png" for i in range(3)]
    with pytest.raises(PreviewCancelled):
        RenameEngine.preview(paths, [RenameColumn(NameSource())], RenameColumn(ExtSource()), cancelled=lambda: True)
    with pytest.raises(PreviewCancelled):
        RenameEngine.check_files(paths, [RenameResult(p.name, [], p.name) for p in paths], cancelled=lambda: True)
