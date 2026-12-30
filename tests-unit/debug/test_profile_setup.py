import os
import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PIL import Image

import wafer.core.common.paths as paths
from debug import profile_setup
from debug.profile_setup import (
    EMPTY_INDEX,
    IndexState,
    build_template,
    ensure_profile,
    forget_profile,
    launch_process,
    main,
    main_root_of,
    profile_name_for,
    sample_db_setup,
    sample_index_state,
    schema_hash,
    stop_profile,
    wait_indexed,
)
from test_support.old_schema import create_old_schema
from wafer.core.common.paths import normalize_path, profile_data_root, scratch_root
from wafer.core.db.file_db import FileDB
from wafer.core.db.path_scope import compile_ignore_patterns, path_in_scope
from wafer.core.db.setting_db import SettingDB
from wafer.core.platform.process import AppProcess
from wafer.core.platform.process_lock import file_lock


def make_checkout(path: Path) -> Path:
    (path / "wafer" / "core" / "db").mkdir(parents=True)
    (path / "main.py").write_text("", encoding="utf-8")
    (path / "wafer" / "core" / "db" / "schema.py").write_text('TABLES = ("CREATE TABLE a (x TEXT)",)\n', encoding="utf-8")
    (path / "wafer" / "core" / "db" / "setting_db.py").write_text('SQL = "CREATE TABLE b (y TEXT)"\n', encoding="utf-8")
    return path


def make_sample(root: Path, val_count: int = 30) -> Path:
    for folder in ("archive", "audio", "coco/train2017", "coco/unlabeled2017", "coco/val2017"):
        (root / folder).mkdir(parents=True)
    for i in range(val_count):
        Image.new("RGB", (8, 8), (i * 5 % 256, 0, 0)).save(root / "coco" / "val2017" / f"{i:012d}.jpg")
    Image.new("RGB", (8, 8)).save(root / "coco" / "train2017" / "000000000001.jpg")
    (root / "coco" / "val2017.zip").write_bytes(b"zip")
    Image.new("RGB", (8, 8)).save(root / "elephant.gif")
    return root


class _FakePlatformDirs:
    base = ""

    def __init__(self, appname=None):
        self.user_data_dir = _FakePlatformDirs.base
        self.user_config_dir = _FakePlatformDirs.base


@pytest.fixture(autouse=True)
def tooling_root(tmp_path, monkeypatch):
    root = tmp_path / "Repo"
    monkeypatch.setattr(profile_setup, "get_app_root_dir", lambda: root)
    return root


@pytest.fixture
def app_data(tmp_path, monkeypatch):
    base = tmp_path / "appdata"
    base.mkdir()
    monkeypatch.setattr(_FakePlatformDirs, "base", str(base))
    monkeypatch.setattr(paths, "PlatformDirs", _FakePlatformDirs)
    return base


@pytest.fixture
def sample(tmp_path, monkeypatch):
    root = make_sample(tmp_path / "sample")
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(root))
    return root


def test_profile_name_for_checkout(tmp_path):
    main_root = make_checkout(tmp_path / "Repo")
    wt = make_checkout(main_root / ".claude" / "worktrees" / "fm-v2")
    assert profile_name_for(main_root) == "debug-main"
    assert profile_name_for(Path(str(wt).upper() + "\\")) == "debug-fm-v2"
    with pytest.raises(ValueError):
        profile_name_for(wt / "wafer")
    with pytest.raises(ValueError):
        profile_name_for(tmp_path / "elsewhere")
    with pytest.raises(ValueError):
        profile_name_for(make_checkout(main_root / ".claude" / "worktrees" / "a.b"))


def test_main_root_of_worktree_and_nested_worktree(tmp_path):
    main_root = make_checkout(tmp_path / "Repo")
    wt = make_checkout(main_root / ".claude" / "worktrees" / "task")
    nested = make_checkout(wt / ".claude" / "worktrees" / "inner")
    assert os.path.normcase(main_root_of(wt)) == os.path.normcase(os.path.realpath(main_root))
    assert os.path.normcase(main_root_of(main_root)) == os.path.normcase(os.path.realpath(main_root))
    with pytest.raises(ValueError):
        main_root_of(nested)
    with pytest.raises(ValueError):
        profile_name_for(nested)
    plain = main_root / ".claude" / "worktrees" / "plain"
    plain.mkdir()
    with pytest.raises(ValueError):
        profile_name_for(plain)


def test_main_root_of_refuses_a_clone_the_tools_do_not_run_from(tmp_path):
    make_checkout(tmp_path / "Repo")
    other = make_checkout(tmp_path / "Other")
    other_wt = make_checkout(other / ".claude" / "worktrees" / "task")
    for checkout in (other, other_wt):
        with pytest.raises(ValueError, match="not the Wafer checkout the debug tools run from"):
            main_root_of(checkout)
        with pytest.raises(ValueError, match="not the Wafer checkout the debug tools run from"):
            profile_name_for(checkout)


def test_tools_run_from_a_worktree_accept_its_main_checkout_and_sibling_worktrees(tmp_path, tooling_root, monkeypatch):
    main_root = make_checkout(tooling_root)
    own = make_checkout(main_root / ".claude" / "worktrees" / "own")
    sibling = make_checkout(main_root / ".claude" / "worktrees" / "sibling")
    monkeypatch.setattr(profile_setup, "get_app_root_dir", lambda: own)

    assert profile_name_for(main_root) == "debug-main"
    assert profile_name_for(own) == "debug-own"
    assert profile_name_for(sibling) == "debug-sibling"
    with pytest.raises(ValueError, match="not the Wafer checkout the debug tools run from"):
        profile_name_for(make_checkout(tmp_path / "Other"))


def test_schema_hash_changes_only_with_table_definitions(tmp_path):
    checkout = make_checkout(tmp_path / "Repo")
    schema = checkout / "wafer" / "core" / "db" / "schema.py"
    setting_db = checkout / "wafer" / "core" / "db" / "setting_db.py"
    first = schema_hash(checkout)
    assert len(first) == 12 and all(c in "0123456789abcdef" for c in first)

    schema.write_text('import os\n\nTABLES = ("CREATE TABLE a (x TEXT)",)\n\n\ndef f():\n    return "SELECT 1"\n', encoding="utf-8")
    assert schema_hash(checkout) == first

    schema.write_text('TABLES = ("CREATE TABLE a (x TEXT, z INTEGER)",)\n', encoding="utf-8")
    second = schema_hash(checkout)
    assert second != first

    setting_db.write_text('SQL = "CREATE TABLE b (y TEXT, w TEXT)"\n', encoding="utf-8")
    assert schema_hash(checkout) not in (first, second)


def test_sample_db_setup_registers_only_sample(tmp_path, sample):
    root = tmp_path / "profile"
    sample_db_setup(root)

    source_folders, ignores, patterns = SettingDB(str(root / "dirs" / "sample.db")).get_all_folder_settings()
    assert source_folders == [normalize_path(sample)]
    assert ignores == [normalize_path(sample / "coco" / "train2017"), normalize_path(sample / "coco" / "unlabeled2017"), normalize_path(sample / "audio" / "real" / "librispeech")]
    pattern_re = compile_ignore_patterns(patterns)

    def in_scope(path):
        return path_in_scope(normalize_path(path), source_folders, ignores, pattern_re)

    assert in_scope(sample / "coco" / "val2017" / "000000000000.jpg")
    assert in_scope(sample / "elephant.gif")
    assert not in_scope(sample / "coco" / "train2017" / "000000000001.jpg")
    assert not in_scope(sample / "coco" / "unlabeled2017" / "x.jpg")
    assert not in_scope(sample / "coco" / "val2017.zip")
    assert not in_scope(sample / "audio" / "real" / "librispeech" / "x.flac")
    assert in_scope(sample / "audio" / "real" / "a.mp3")
    assert not in_scope(tmp_path / "elsewhere.jpg")


def _fake_template(template: Path):
    sample_db_setup(template)
    (template / "data").mkdir()
    (template / "data" / "sample.db").write_bytes(b"db")
    (template / "settings.ini").write_text("from-template", encoding="utf-8")


def test_ensure_profile_copies_template_and_prepares_scratch(tmp_path, monkeypatch, app_data, sample):
    main_root = make_checkout(tmp_path / "Repo")
    wt = make_checkout(main_root / ".claude" / "worktrees" / "t1")
    builds = []

    def fake_build(checkout, *, on_progress):
        target = profile_setup.template_dir(schema_hash(checkout))
        _fake_template(target)
        builds.append(checkout)
        return target

    stops = []
    monkeypatch.setattr(profile_setup, "build_template", fake_build)
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: stops.append(profile))
    progress = []

    assert ensure_profile(wt, fresh=False, on_progress=progress.append) == "debug-t1"
    root = profile_data_root("debug-t1")
    assert root == app_data / "Wafer-debug" / "debug-t1"
    assert (root / "settings.ini").read_text(encoding="utf-8") == "from-template"
    assert (root / "data" / "sample.db").read_bytes() == b"db"
    scratch = scratch_root("debug-t1")
    expected = sorted(p.name for p in (sample / "coco" / "val2017").iterdir())[:24]
    assert sorted(p.name for p in scratch.iterdir()) == expected
    source_folders = SettingDB(str(root / "dirs" / "sample.db")).get_all_source_folders()
    assert source_folders == [normalize_path(sample), normalize_path(scratch)]
    assert len(builds) == 1 and progress

    (root / "settings.ini").write_text("changed", encoding="utf-8")
    assert ensure_profile(wt, fresh=False, on_progress=progress.append) == "debug-t1"
    assert (root / "settings.ini").read_text(encoding="utf-8") == "changed"
    assert len(builds) == 1

    assert ensure_profile(wt, fresh=True, on_progress=progress.append) == "debug-t1"
    assert (root / "settings.ini").read_text(encoding="utf-8") == "from-template"
    assert len(list(scratch.iterdir())) == 24
    assert SettingDB(str(root / "dirs" / "sample.db")).get_all_source_folders() == [normalize_path(sample), normalize_path(scratch)]
    assert len(builds) == 1
    assert stops == ["debug-t1"]


def test_ensure_profile_copies_every_image_when_the_sample_has_few(tmp_path, monkeypatch, app_data):
    sample = make_sample(tmp_path / "small", val_count=3)
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(sample))
    checkout = make_checkout(tmp_path / "Repo")

    def fake_build(checkout, *, on_progress):
        target = profile_setup.template_dir(schema_hash(checkout))
        _fake_template(target)
        return target

    monkeypatch.setattr(profile_setup, "build_template", fake_build)
    assert ensure_profile(checkout, fresh=False, on_progress=lambda text: None) == "debug-main"
    assert sorted(p.name for p in scratch_root("debug-main").iterdir()) == ["000000000000.jpg", "000000000001.jpg", "000000000002.jpg", "elephant.gif"]


def _build_fake_template(checkout, *, on_progress):
    target = profile_setup.template_dir(schema_hash(checkout))
    _fake_template(target)
    return target


def test_scratch_images_come_from_the_in_scope_files_of_any_sample(tmp_path, monkeypatch, app_data):
    sample = tmp_path / "other-sample"
    for folder in ("photos/2024", "art", "coco/train2017", "docs"):
        (sample / folder).mkdir(parents=True)
    for name in ("b.png", "a.jpg"):
        Image.new("RGB", (8, 8)).save(sample / "photos" / "2024" / name)
    Image.new("RGB", (8, 8)).save(sample / "art" / "c.webp")
    Image.new("RGB", (8, 8)).save(sample / "art" / "a.jpg")
    Image.new("RGB", (8, 8)).save(sample / "coco" / "train2017" / "ignored.jpg")
    (sample / "docs" / "readme.txt").write_text("x", encoding="utf-8")
    (sample / "coco" / "ignored.zip").write_bytes(b"zip")
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(sample))
    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _build_fake_template)

    assert ensure_profile(checkout, fresh=False, on_progress=lambda text: None) == "debug-main"

    scratch = scratch_root("debug-main")
    assert sorted(p.name for p in scratch.iterdir()) == ["a.jpg", "b.png", "c.webp"]
    assert (scratch / "a.jpg").read_bytes() == (sample / "art" / "a.jpg").read_bytes()


def test_scratch_takes_at_most_the_image_count_in_path_order(tmp_path, monkeypatch, app_data):
    sample = tmp_path / "many"
    for folder in ("x", "y"):
        (sample / folder).mkdir(parents=True)
        for i in range(profile_setup.SCRATCH_IMAGE_COUNT):
            Image.new("RGB", (8, 8)).save(sample / folder / f"{folder}{i:02d}.png")
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(sample))
    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _build_fake_template)

    ensure_profile(checkout, fresh=False, on_progress=lambda text: None)

    assert sorted(p.name for p in scratch_root("debug-main").iterdir()) == [f"x{i:02d}.png" for i in range(profile_setup.SCRATCH_IMAGE_COUNT)]


def test_build_template_copies_the_indexed_profile_without_runtime_state(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    calls = []

    def fake_launch(checkout_arg, profile):
        calls.append(("launch", profile))
        root = profile_data_root(profile)
        assert SettingDB(str(root / "dirs" / "sample.db")).get_all_source_folders() == [normalize_path(sample)]
        for rel in (".temp/x.lock", ".log/1.log", "ipc/broker.json", "data/sample.db", ".cache/thumb.bin"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(rel, encoding="utf-8")
        return 1234

    monkeypatch.setattr(profile_setup, "launch_process", fake_launch)
    monkeypatch.setattr(profile_setup, "wait_indexed", lambda profile, timeout: calls.append(("wait", profile)))
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: calls.append(("stop", profile)))
    progress = []

    template = build_template(checkout, on_progress=progress.append)

    assert template == app_data / "Wafer-debug" / "_template" / schema_hash(checkout)
    assert (template / "data" / "sample.db").is_file()
    assert (template / ".cache" / "thumb.bin").is_file()
    assert (template / "dirs" / "sample.db").is_file()
    for excluded in (".temp", ".log", "ipc"):
        assert not (template / excluded).exists()
    assert not profile_data_root("debug-template-build").exists()
    assert ("launch", "debug-template-build") in calls and ("wait", "debug-template-build") in calls
    assert calls[-1] == ("stop", "debug-template-build")
    assert progress

    calls.clear()
    assert build_template(checkout, on_progress=progress.append) == template
    assert calls == []


def test_build_template_stops_the_build_profile_when_indexing_fails(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    stops = []

    def fail_wait(profile, timeout):
        raise TimeoutError("not indexed")

    monkeypatch.setattr(profile_setup, "launch_process", lambda checkout, profile: 1)
    monkeypatch.setattr(profile_setup, "wait_indexed", fail_wait)
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: stops.append(profile))

    with pytest.raises(TimeoutError):
        build_template(checkout, on_progress=lambda text: None)
    assert stops[-1] == "debug-template-build"
    assert not profile_setup.template_dir(schema_hash(checkout)).exists()


def _no_launch(monkeypatch):
    stops = []
    monkeypatch.setattr(profile_setup, "launch_process", lambda checkout, profile: pytest.fail("launched without a usable sample"))
    monkeypatch.setattr(profile_setup, "wait_indexed", lambda profile, timeout: pytest.fail("waited without a usable sample"))
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: stops.append(profile))
    return stops


def _missing_sample(tmp_path, monkeypatch) -> Path:
    missing = tmp_path / "no-sample"
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(missing))
    return missing


def _empty_sample(tmp_path, monkeypatch) -> Path:
    empty = tmp_path / "empty-sample"
    (empty / "coco" / "train2017").mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(empty / "coco" / "train2017" / "000000000001.jpg")
    (empty / "coco" / "val2017.zip").write_bytes(b"zip")
    monkeypatch.setenv("WAFER_DEBUG_SAMPLE_ROOT", str(empty))
    return empty


@pytest.mark.parametrize(("make", "message"), [(_missing_sample, "is missing"), (_empty_sample, "has no files")])
def test_build_template_refuses_an_unusable_sample_before_launching(tmp_path, monkeypatch, app_data, make, message):
    checkout = make_checkout(tmp_path / "Repo")
    sample = make(tmp_path, monkeypatch)
    stops = _no_launch(monkeypatch)

    with pytest.raises(profile_setup.SampleUnavailable, match=message) as exc:
        build_template(checkout, on_progress=lambda text: None)
    assert str(sample) in str(exc.value)
    assert "worktree.py repair" in str(exc.value)
    assert stops == []
    assert not profile_setup.template_dir(schema_hash(checkout)).exists()
    assert not profile_data_root("debug-template-build").exists()


@pytest.mark.parametrize(("make", "message"), [(_missing_sample, "is missing"), (_empty_sample, "has no files")])
def test_ensure_profile_refuses_an_unusable_sample_before_creating_anything(tmp_path, monkeypatch, app_data, make, message):
    checkout = make_checkout(tmp_path / "Repo")
    _write_template(profile_setup.template_dir(schema_hash(checkout)))
    make(tmp_path, monkeypatch)
    stops = _no_launch(monkeypatch)
    monkeypatch.setattr(profile_setup, "build_template", lambda c, *, on_progress: pytest.fail("built without a usable sample"))

    with pytest.raises(profile_setup.SampleUnavailable, match=message):
        ensure_profile(checkout, fresh=False, on_progress=lambda text: None)
    assert stops == []
    assert not profile_data_root("debug-main").exists()


def test_sample_root_that_cannot_be_listed_is_refused(tmp_path, monkeypatch, app_data, sample):
    real_scandir = os.scandir

    def denied(path):
        if Path(path) == sample:
            raise PermissionError(13, "Access is denied", str(path))
        return real_scandir(path)

    monkeypatch.setattr(profile_setup.os, "scandir", denied)
    with pytest.raises(profile_setup.SampleUnavailable, match="cannot be listed"):
        profile_setup.require_sample()


def test_wait_indexed_refuses_a_sample_that_went_missing(tmp_path, monkeypatch, app_data, sample, fast_wait):
    sample_db_setup(profile_data_root(PROFILE))
    _missing_sample(tmp_path, monkeypatch)
    with pytest.raises(profile_setup.SampleUnavailable, match="is missing"):
        wait_indexed(PROFILE, timeout=5.0)


PROFILE = "debug-x"
SAMPLE_IN_SCOPE = 31


def _sample_sources(sample: Path) -> list[str]:
    files = [*(sample / "coco" / "val2017").iterdir(), sample / "elephant.gif"]
    return sorted(normalize_path(path) for path in files)


def _sample_db_path() -> Path:
    path = profile_data_root(PROFILE) / "data" / "sample.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _make_file_db(sources: list[str], rows: list[tuple[str, str, str]]):
    db = FileDB(_sample_db_path())
    db.start()
    try:
        db.initialize_database()
        db.upsert_sources([(source, f"hash:{source}", 1, 0.0, None, None) for source in sources], [])
        db.upsert_results([], [], [], [(*row, None) for row in rows])
    finally:
        db.close()


def _rows(sources: list[str], *statuses: str) -> list[tuple[str, str, str]]:
    return [(source, collector, status) for source in sources for collector, status in zip(("color", "exiftool"), statuses)]


@pytest.fixture
def fast_wait(monkeypatch):
    monkeypatch.setattr(profile_setup, "INDEX_SETTLE_SECONDS", 0.3)
    monkeypatch.setattr(profile_setup, "INDEX_POLL_SECONDS", 0.05)
    monkeypatch.setattr(AppProcess, "list_profile_processes", classmethod(lambda cls, profile: [object()]))


@pytest.fixture
def build_profile(app_data, sample):
    sample_db_setup(profile_data_root(PROFILE))
    return _sample_sources(sample)


def test_expected_source_count_follows_the_sample_scope(app_data, sample, build_profile):
    settings = profile_data_root(PROFILE) / "dirs" / "sample.db"
    assert len(build_profile) == SAMPLE_IN_SCOPE
    assert profile_setup.expected_source_count(settings) == SAMPLE_IN_SCOPE

    scratch = scratch_root(PROFILE)
    scratch.mkdir(parents=True)
    for i in range(3):
        Image.new("RGB", (8, 8)).save(scratch / f"{i}.png")
    SettingDB(str(settings)).add_source_folder(str(scratch))
    assert profile_setup.expected_source_count(settings) == SAMPLE_IN_SCOPE + 3


def test_expected_source_count_agrees_with_the_scanner(app_data, sample, build_profile):
    from wafer.app.indexer.scanner import DirectoryScanner

    settings = profile_data_root(PROFILE) / "dirs" / "sample.db"
    SettingDB(str(settings)).add_ignore_folder(str(sample / "COCO" / "VAL2017"))
    source_folders, ignores, patterns = SettingDB(str(settings)).get_all_folder_settings()
    scanner = DirectoryScanner(app_data / "unused.db", MagicMock(), MagicMock(), MagicMock(), None)
    scanner.set_exclusions(ignores, patterns)
    scanned = {path for folder in source_folders for path, _ in scanner._scan_directory(folder)}

    assert profile_setup.expected_source_count(settings) == len(scanned)


def test_expected_source_count_does_not_walk_ignored_folders(app_data, sample, build_profile, monkeypatch):
    walked = []
    real_scandir = os.scandir

    def recording_scandir(path):
        walked.append(normalize_path(path))
        return real_scandir(path)

    monkeypatch.setattr(profile_setup.os, "scandir", recording_scandir)
    profile_setup.expected_source_count(profile_data_root(PROFILE) / "dirs" / "sample.db")

    assert normalize_path(sample / "coco" / "val2017") in walked
    assert not any("/coco/train2017" in path or "/coco/unlabeled2017" in path for path in walked)


def test_wait_indexed_returns_once_the_whole_sample_is_collected(fast_wait, build_profile):
    _make_file_db(build_profile, _rows(build_profile, "ok", "ok"))
    wait_indexed(PROFILE, timeout=5.0)


def test_wait_indexed_accepts_finished_errors(fast_wait, build_profile):
    _make_file_db(build_profile, _rows(build_profile, "ok", "error"))
    wait_indexed(PROFILE, timeout=5.0)


@pytest.mark.parametrize(
    "state",
    [
        "first_chunk_without_collection",
        "first_chunk_collected",
        "all_sources_without_collection",
        "all_sources_pending",
        "all_sources_dispatched",
        "one_source_without_collection",
        "one_source_missing",
    ],
)
def test_wait_indexed_times_out_until_the_whole_sample_is_collected(fast_wait, build_profile, state):
    first_chunk = build_profile[:10]
    sources, rows = {
        "first_chunk_without_collection": (first_chunk, []),
        "first_chunk_collected": (first_chunk, _rows(first_chunk, "ok", "ok")),
        "all_sources_without_collection": (build_profile, []),
        "all_sources_pending": (build_profile, _rows(build_profile, "ok", "pending")),
        "all_sources_dispatched": (build_profile, _rows(build_profile[:1], "ok", "dispatched") + _rows(build_profile[1:], "ok", "ok")),
        "one_source_without_collection": (build_profile, _rows(build_profile[1:], "ok", "ok")),
        "one_source_missing": (build_profile[1:], _rows(build_profile[1:], "ok", "ok")),
    }[state]
    _make_file_db(sources, rows)
    with pytest.raises(TimeoutError, match=f"{len(sources)} of {SAMPLE_IN_SCOPE} sources"):
        wait_indexed(PROFILE, timeout=0.6)


def test_index_state_counts_sources_and_collection_rows(fast_wait, build_profile):
    _make_file_db(build_profile[:3], _rows(build_profile[:1], "ok", "pending") + _rows(build_profile[1:2], "dispatched", "ok"))
    assert sample_index_state(PROFILE) == IndexState(sources=3, uncollected=1, unfinished=2, rows=4)


def test_index_state_is_empty_until_an_old_database_is_migrated(fast_wait, build_profile):
    con = sqlite3.connect(_sample_db_path())
    create_old_schema(con)
    con.execute("INSERT INTO hash_index (file_hash) VALUES ('h')")
    con.execute("INSERT INTO sources (source, file_hash) VALUES ('a.png', 'h')")
    con.commit()
    con.close()
    assert sample_index_state(PROFILE) == EMPTY_INDEX


def test_wait_indexed_times_out_without_a_database(fast_wait, build_profile):
    with pytest.raises(TimeoutError):
        wait_indexed(PROFILE, timeout=0.3)


def test_wait_indexed_needs_the_sample_settings(app_data, sample, fast_wait):
    with pytest.raises(FileNotFoundError):
        wait_indexed(PROFILE, timeout=0.3)


def test_wait_indexed_fails_when_the_profile_exits(fast_wait, build_profile, monkeypatch):
    monkeypatch.setattr(AppProcess, "list_profile_processes", classmethod(lambda cls, profile: []))
    with pytest.raises(RuntimeError):
        wait_indexed(PROFILE, timeout=5.0)


class _FakeNode:
    instances = []

    def __init__(self, role, db="", *, profile=None):
        self.role, self.profile, self.sent, self.stopped = role, profile, [], False
        _FakeNode.instances.append(self)

    def start(self):
        pass

    def wait_registered(self, timeout=5.0):
        return True

    def send(self, topic, payload=None, *, dst="ALL"):
        self.sent.append((topic, dst))

    def stop(self):
        self.stopped = True


@pytest.fixture
def fake_node(monkeypatch):
    _FakeNode.instances = []
    monkeypatch.setattr(profile_setup, "Node", _FakeNode)
    monkeypatch.setattr(profile_setup, "STOP_POLL_SECONDS", 0.01)
    return _FakeNode


def test_stop_profile_asks_the_tray_to_quit_all(monkeypatch, fake_node):
    listings = iter([[object()], [object()], []])
    monkeypatch.setattr(AppProcess, "list_profile_processes", classmethod(lambda cls, profile: next(listings)))
    terminated = []
    monkeypatch.setattr(AppProcess, "terminate_tree", classmethod(lambda cls, procs, **kw: terminated.append(procs)))

    stop_profile("debug-x", timeout=5.0)

    node = fake_node.instances[0]
    assert (node.role, node.profile) == ("debug", "debug-x")
    assert node.sent == [("app.quit_all", "tray")]
    assert node.stopped
    assert terminated == []


def test_stop_profile_terminates_what_is_left(monkeypatch, fake_node):
    survivor = object()
    monkeypatch.setattr(AppProcess, "list_profile_processes", classmethod(lambda cls, profile: [survivor]))
    terminated = []
    monkeypatch.setattr(AppProcess, "terminate_tree", classmethod(lambda cls, procs, **kw: terminated.append(procs)))

    stop_profile("debug-x", timeout=0.1)

    assert terminated == [[survivor]]


def test_stop_profile_does_nothing_when_nothing_runs(monkeypatch, fake_node):
    monkeypatch.setattr(AppProcess, "list_profile_processes", classmethod(lambda cls, profile: []))
    stop_profile("debug-x")
    assert fake_node.instances == []


def test_stop_profile_rejects_a_non_debug_profile():
    with pytest.raises(ValueError):
        stop_profile("normal")


def test_forget_profile_stops_then_deletes_the_profile(monkeypatch, app_data):
    root = profile_data_root("debug-x")
    (root / "data").mkdir(parents=True)
    other = profile_data_root("debug-y")
    other.mkdir(parents=True)
    events = []
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: events.append((profile, root.exists())))

    forget_profile("debug-x")

    assert events == [("debug-x", True)]
    assert not root.exists()
    assert other.exists()


def test_any_discard_sweeps_every_leftover_trash(monkeypatch, app_data):
    base = profile_setup.debug_profiles_dir()
    leftovers = [
        base / "debug-y.trash-1-2",
        base / "debug-x.partial.trash-3-4",
        base / profile_setup.TEMPLATE_DIR_NAME / "abc.trash-5-6",
        base / profile_setup.TEMPLATE_DIR_NAME / "abc.partial.trash-7-8",
    ]
    for leftover in leftovers:
        (leftover / "data").mkdir(parents=True)
        (leftover / "data" / "a.bin").write_bytes(b"x")
    kept = [base / "debug-y", base / profile_setup.TEMPLATE_DIR_NAME / "abc"]
    for folder in kept:
        folder.mkdir(parents=True)
    (profile_data_root("debug-x") / "data").mkdir(parents=True)
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: None)

    forget_profile("debug-x")

    assert [leftover for leftover in leftovers if leftover.exists()] == []
    assert all(folder.is_dir() for folder in kept)


def test_a_trash_that_cannot_be_deleted_yet_is_only_a_warning(monkeypatch, app_data):
    base = profile_setup.debug_profiles_dir()
    held = base / profile_setup.TEMPLATE_DIR_NAME / "abc.trash-5-6"
    held.mkdir(parents=True)
    (profile_data_root("debug-x") / "data").mkdir(parents=True)
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: None)
    real_rmtree = profile_setup.shutil.rmtree

    def rmtree(path, *args, **kwargs):
        if Path(path) == held:
            raise PermissionError("a file is open in another session")
        return real_rmtree(path, *args, **kwargs)

    warnings = []
    monkeypatch.setattr(profile_setup.shutil, "rmtree", rmtree)
    monkeypatch.setattr(profile_setup.AppLogger, "warning", lambda text, exc=None: warnings.append(text))

    forget_profile("debug-x")

    assert not profile_data_root("debug-x").exists()
    assert held.exists()
    assert len([text for text in warnings if str(held) in text]) == 1


def test_launch_process_runs_the_checkout_main_with_the_profile(tmp_path, monkeypatch):
    checkout = make_checkout(tmp_path / "Repo")
    spawned = {}

    class _Proc:
        pid = 4321

    def fake_spawn(cmd, *, extra_env=None, **popen_kwargs):
        spawned["cmd"], spawned["kwargs"] = cmd, popen_kwargs
        return _Proc()

    monkeypatch.setattr(AppProcess, "spawn", staticmethod(fake_spawn))

    assert launch_process(checkout, "debug-main") == 4321
    cmd = spawned["cmd"]
    assert cmd[0] == AppProcess.base_command()[0]
    assert os.path.isabs(cmd[1]) and os.path.normcase(cmd[1]) == os.path.normcase(os.path.realpath(checkout / "main.py"))
    assert cmd[2:] == ["--profile", "debug-main"]
    assert os.path.normcase(spawned["kwargs"]["cwd"]) == os.path.normcase(os.path.realpath(checkout))


def test_cli_launch_stops_prepares_and_starts_the_profile(tmp_path, monkeypatch):
    checkout = make_checkout(tmp_path / "Repo")
    events = []
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: events.append(("stop", profile)))
    monkeypatch.setattr(profile_setup, "ensure_profile", lambda c, *, fresh, on_progress: events.append(("ensure", fresh)) or "debug-main")
    monkeypatch.setattr(profile_setup, "launch_process", lambda c, profile: events.append(("launch", profile)) or 99)

    assert main(["--profile", "debug-tools", "launch", "--checkout", str(checkout), "--fresh"]) == 0
    assert events == [("stop", "debug-main"), ("ensure", True), ("launch", "debug-main")]


def test_cli_rebuild_template_replaces_the_current_template(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    old = profile_setup.template_dir(schema_hash(checkout))
    (old / "stale").mkdir(parents=True)
    built = []

    def fake_build(c, *, on_progress):
        built.append(old.exists())
        return old

    monkeypatch.setattr(profile_setup, "build_template", fake_build)

    assert main(["--profile", "debug-tools", "rebuild-template", "--checkout", str(checkout)]) == 0
    assert built == [False]


def test_cli_accepts_the_tooling_profile_before_or_after_the_command(tmp_path, monkeypatch):
    checkout = make_checkout(tmp_path / "Repo")
    events = []
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: events.append(profile))
    monkeypatch.setattr(profile_setup, "ensure_profile", lambda c, *, fresh, on_progress: "debug-main")
    monkeypatch.setattr(profile_setup, "launch_process", lambda c, profile: 99)

    assert main(["--profile", "debug-tools", "launch", "--checkout", str(checkout)]) == 0
    assert main(["launch", "--checkout", str(checkout), "--profile", "debug-tools"]) == 0
    assert main(["stop", "debug-main", "--profile", "debug-tools"]) == 0
    assert main(["--profile", "debug-TOOLS", "stop", "debug-main"]) == 0
    assert events == ["debug-main", "debug-main", "debug-main", "debug-main"]
    for argv in (["launch", "--checkout", str(checkout), "--profile", "debug-main"], ["launch", "--checkout", str(checkout)], ["stop", "debug-main"], ["forget", "debug-main"]):
        with pytest.raises(SystemExit) as exc:
            main(argv)
        assert exc.value.code != 0
    assert events == ["debug-main", "debug-main", "debug-main", "debug-main"]
    for argv in (["--prof", "debug-tools", "stop", "debug-main"], ["stop", "debug-main", "--prof", "debug-tools"]):
        with pytest.raises(SystemExit):
            main(argv)
    assert "Required, always debug-tools" in " ".join(profile_setup._parser().format_help().split())


def test_ensure_profile_works_from_the_tooling_profile(tmp_path, monkeypatch, app_data, sample):
    from wafer.core.common.profile import current_profile

    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _fake_build)
    monkeypatch.setattr(sys, "argv", ["-m", "--profile", "debug-tools"])
    current_profile.cache_clear()
    try:
        assert current_profile() == "debug-tools"
        assert ensure_profile(checkout, fresh=False, on_progress=lambda text: None) == "debug-main"
    finally:
        current_profile.cache_clear()
    source_folders = SettingDB(str(profile_data_root("debug-main") / "dirs" / "sample.db")).get_all_source_folders()
    assert normalize_path(scratch_root("debug-main")) in source_folders


def test_cli_reports_an_invalid_checkout(tmp_path):
    assert main(["--profile", "debug-tools", "launch", "--checkout", str(tmp_path / "missing")]) != 0
    assert main(["--profile", "debug-tools", "stop", "normal"]) != 0


@pytest.mark.parametrize("name", ["main", "Main", "template-build", "tools", "Tools"])
def test_profile_name_for_rejects_reserved_worktree_names(tmp_path, name):
    main_root = make_checkout(tmp_path / "Repo")
    wt = make_checkout(main_root / ".claude" / "worktrees" / name)
    with pytest.raises(ValueError, match="reserved"):
        profile_name_for(wt)


def test_sample_db_setup_prunes_ignored_folders_from_the_scan(tmp_path, monkeypatch, sample):
    import wafer.app.indexer.scanner as scanner_module
    from wafer.app.indexer.scanner import DirectoryScanner
    from wafer.core.db.file_db import FileDB

    root = tmp_path / "profile"
    sample_db_setup(root)
    source_folders, ignores, patterns = SettingDB(str(root / "dirs" / "sample.db")).get_all_folder_settings()
    db_path = tmp_path / "file.db"
    db = FileDB(db_path)
    db.start()
    db.initialize_database()
    db.close()
    scanner = DirectoryScanner(db_path, MagicMock(), MagicMock(), MagicMock(), None)
    scanner.set_exclusions(ignores, patterns)
    scanned = []
    real_scandir = os.scandir

    def recording_scandir(path):
        scanned.append(normalize_path(path))
        return real_scandir(path)

    monkeypatch.setattr(scanner_module.os, "scandir", recording_scandir)
    found = {path for path, _ in scanner._scan_directory(source_folders[0])}

    assert normalize_path(sample / "coco") in scanned
    assert not any("/coco/train2017" in path or "/coco/unlabeled2017" in path for path in scanned)
    assert normalize_path(sample / "coco" / "val2017" / "000000000000.jpg") in found
    assert normalize_path(sample / "elephant.gif") in found
    assert normalize_path(sample / "coco" / "val2017.zip") not in found


def _fake_build(checkout, *, on_progress):
    target = profile_setup.template_dir(schema_hash(checkout))
    _fake_template(target)
    return target


def _fail_prepare(profile, staging):
    raise OSError("disk full")


def test_interrupted_ensure_profile_is_rebuilt_by_the_next_launch(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _fake_build)
    real_prepare = profile_setup._prepare_scratch
    monkeypatch.setattr(profile_setup, "_prepare_scratch", _fail_prepare)
    with pytest.raises(OSError):
        ensure_profile(checkout, fresh=False, on_progress=lambda text: None)

    monkeypatch.setattr(profile_setup, "_prepare_scratch", real_prepare)
    assert ensure_profile(checkout, fresh=False, on_progress=lambda text: None) == "debug-main"
    root = profile_data_root("debug-main")
    scratch = scratch_root("debug-main")
    assert len(list(scratch.iterdir())) == 24
    assert SettingDB(str(root / "dirs" / "sample.db")).get_all_source_folders() == [normalize_path(sample), normalize_path(scratch)]


def test_interrupted_fresh_ensure_profile_keeps_the_previous_profile(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _fake_build)
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: None)
    ensure_profile(checkout, fresh=False, on_progress=lambda text: None)
    root = profile_data_root("debug-main")
    (root / "settings.ini").write_text("in use", encoding="utf-8")

    monkeypatch.setattr(profile_setup, "_prepare_scratch", _fail_prepare)
    with pytest.raises(OSError):
        ensure_profile(checkout, fresh=True, on_progress=lambda text: None)

    assert (root / "settings.ini").read_text(encoding="utf-8") == "in use"
    assert len(list(scratch_root("debug-main").iterdir())) == 24
    assert ensure_profile(checkout, fresh=False, on_progress=lambda text: None) == "debug-main"
    assert (root / "settings.ini").read_text(encoding="utf-8") == "in use"


def test_fresh_ensure_profile_keeps_a_profile_it_cannot_move_away(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _fake_build)
    monkeypatch.setattr(profile_setup, "stop_profile", lambda profile, timeout=15.0: None)
    ensure_profile(checkout, fresh=False, on_progress=lambda text: None)
    root = profile_data_root("debug-main")
    (root / "settings.ini").write_text("in use", encoding="utf-8")
    real_rename = Path.rename

    def held_rename(self, target):
        if self == root:
            raise PermissionError("a file in the profile is open")
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", held_rename)
    with pytest.raises(PermissionError):
        ensure_profile(checkout, fresh=True, on_progress=lambda text: None)

    monkeypatch.setattr(Path, "rename", real_rename)
    assert (root / "settings.ini").read_text(encoding="utf-8") == "in use"
    assert ensure_profile(checkout, fresh=False, on_progress=lambda text: None) == "debug-main"
    assert (root / "settings.ini").read_text(encoding="utf-8") == "in use"


def test_ensure_profile_waits_for_another_session_preparing_the_profile(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    monkeypatch.setattr(profile_setup, "build_template", _fake_build)
    monkeypatch.setattr(profile_setup, "PROFILE_LOCK_TIMEOUT", 0.2)
    with file_lock(str(app_data / "Wafer-debug" / "debug-main.lock")):
        with pytest.raises(TimeoutError):
            ensure_profile(checkout, fresh=False, on_progress=lambda text: None)
    assert not profile_data_root("debug-main").exists()


def _write_template(target: Path):
    (target / "data").mkdir(parents=True)
    for name in ("a.bin", "b.bin", "c.bin"):
        (target / "data" / name).write_bytes(b"x")


def test_rebuild_template_never_leaves_a_half_deleted_template(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    target = profile_setup.template_dir(schema_hash(checkout))
    _write_template(target)

    def partial_rmtree(path, *args, **kwargs):
        next(Path(path).rglob("*.bin")).unlink()
        raise PermissionError("a file is open in another session")

    built = []

    def fake_build(c, *, on_progress):
        built.append(target.exists())
        return target

    monkeypatch.setattr(profile_setup, "build_template", fake_build)
    monkeypatch.setattr(profile_setup.shutil, "rmtree", partial_rmtree)

    profile_setup.rebuild_template(checkout, on_progress=lambda text: None)

    assert built == [False]
    assert not target.exists()


def test_rebuild_template_keeps_the_template_it_cannot_move_away(tmp_path, monkeypatch, app_data, sample):
    checkout = make_checkout(tmp_path / "Repo")
    target = profile_setup.template_dir(schema_hash(checkout))
    _write_template(target)
    real_rename = Path.rename

    def held_rename(self, new):
        if self == target:
            raise PermissionError("a file in the template is open")
        return real_rename(self, new)

    def must_not_build(c, *, on_progress):
        raise AssertionError("must not rebuild while the old template is still in place")

    monkeypatch.setattr(Path, "rename", held_rename)
    monkeypatch.setattr(profile_setup, "build_template", must_not_build)

    with pytest.raises(PermissionError):
        profile_setup.rebuild_template(checkout, on_progress=lambda text: None)

    assert sorted(p.name for p in (target / "data").iterdir()) == ["a.bin", "b.bin", "c.bin"]


@pytest.mark.parametrize("make", [_missing_sample, _empty_sample])
def test_rebuild_template_keeps_the_template_when_the_sample_is_unusable(tmp_path, monkeypatch, app_data, make):
    checkout = make_checkout(tmp_path / "Repo")
    target = profile_setup.template_dir(schema_hash(checkout))
    _write_template(target)
    make(tmp_path, monkeypatch)
    monkeypatch.setattr(profile_setup, "build_template", lambda c, *, on_progress: pytest.fail("built without a usable sample"))

    with pytest.raises(profile_setup.SampleUnavailable):
        profile_setup.rebuild_template(checkout, on_progress=lambda text: None)
    assert sorted(p.name for p in (target / "data").iterdir()) == ["a.bin", "b.bin", "c.bin"]
