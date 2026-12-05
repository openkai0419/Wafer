import os
import re
import shutil
import stat

import pytest

from wafer.core.common import atomic_file
from wafer.core.common.atomic_file import discard_staged, staged_path, staging_path, write_bytes_atomic, write_text_atomic
from wafer.core.common.paths import is_staging_file

STAGING_TAIL = re.compile(r"\.[0-9a-f]{8}\.wafer-partial")


def utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def test_each_staging_name_is_unique_and_ignored_by_the_indexer(tmp_path):
    names = {staging_path(tmp_path / "a.png").name for _ in range(50)}
    assert len(names) == 50
    assert all(name.startswith("a.png.") and is_staging_file(name) for name in names)


@pytest.mark.parametrize(
    "name",
    [
        "a" * 228 + ".png",
        "a" * 229 + ".png",
        "a" * 251 + ".png",
        "a" + "\U0001F600" * 127,
        "あ" * 100 + "\U0001F600" * 77,
    ],
    ids=["232", "233", "255", "emoji_odd", "kana_and_emoji"],
)
def test_a_long_name_is_cut_so_the_staging_name_fits_ntfs(tmp_path, name):
    assert utf16_units(name) <= 255
    names = {staging_path(tmp_path / name).name for _ in range(20)}
    assert len(names) == 20
    for staged in names:
        assert utf16_units(staged) <= 255
        assert is_staging_file(staged)
        tail = STAGING_TAIL.search(staged)
        assert tail is not None and tail.end() == len(staged)
        prefix = staged[: tail.start()]
        assert name.startswith(prefix)
        assert prefix == name or utf16_units(prefix) >= 255 - 23 - 1


def test_a_name_that_fits_is_kept_whole(tmp_path):
    name = "a" * 228 + ".png"
    staged = staging_path(tmp_path / name).name
    assert staged.startswith(name + ".")
    assert utf16_units(staged) == 255


def test_a_file_with_a_250_character_name_is_copied_through_its_staging_name(tmp_path):
    source = tmp_path / "src.bin"
    source.write_bytes(b"data")
    target = tmp_path / "dst" / ("b" * 246 + ".bin")
    target.parent.mkdir()
    with staged_path(target, overwrite=False) as staged:
        shutil.copy2(source, staged)
    assert target.read_bytes() == b"data"
    assert os.listdir(target.parent) == [target.name]


def test_discard_staged_removes_a_read_only_file(tmp_path):
    staged = staging_path(tmp_path / "a.bin")
    staged.write_bytes(b"half")
    os.chmod(staged, stat.S_IREAD)
    discard_staged(staged)
    assert os.listdir(tmp_path) == []


def test_a_failed_overwrite_of_a_read_only_file_leaves_no_staging_file(tmp_path, monkeypatch):
    monkeypatch.setattr(atomic_file, "_IN_USE_TIMEOUT", 0.0)
    source = tmp_path / "src" / "a.bin"
    source.parent.mkdir()
    source.write_bytes(b"new")
    os.chmod(source, stat.S_IREAD)
    target = tmp_path / "dst" / "a.bin"
    target.parent.mkdir()
    target.write_bytes(b"old")
    os.chmod(target, stat.S_IREAD)
    with pytest.raises(PermissionError), staged_path(target) as staged:
        shutil.copy2(source, staged)
    assert target.read_bytes() == b"old"
    assert os.listdir(target.parent) == ["a.bin"]


def test_the_file_appears_under_its_name_only_once_written(tmp_path):
    path = tmp_path / "a.bin"
    with staged_path(path) as staged:
        staged.write_bytes(b"data")
        assert not path.exists()
    assert path.read_bytes() == b"data"
    assert os.listdir(tmp_path) == ["a.bin"]


def test_a_writer_that_leaves_nothing_publishes_nothing(tmp_path):
    with staged_path(tmp_path / "a.bin"):
        pass
    assert os.listdir(tmp_path) == []


def test_a_failed_write_leaves_neither_file(tmp_path):
    path = tmp_path / "a.bin"
    path.write_bytes(b"old")
    with pytest.raises(RuntimeError), staged_path(path) as staged:
        staged.write_bytes(b"half")
        raise RuntimeError("stopped")
    assert path.read_bytes() == b"old"
    assert os.listdir(tmp_path) == ["a.bin"]


def test_without_overwrite_a_file_that_appeared_meanwhile_is_kept(tmp_path):
    path = tmp_path / "a.bin"
    with pytest.raises(FileExistsError), staged_path(path, overwrite=False) as staged:
        staged.write_bytes(b"new")
        path.write_bytes(b"someone else's")
    assert path.read_bytes() == b"someone else's"
    assert os.listdir(tmp_path) == ["a.bin"]


def test_write_bytes_atomic_replaces_the_file(tmp_path):
    path = tmp_path / "sub" / "a.bin"
    write_bytes_atomic(path, b"one")
    write_bytes_atomic(path, b"two")
    assert path.read_bytes() == b"two"
    assert os.listdir(path.parent) == ["a.bin"]


def test_writes_the_file_and_creates_its_folder(tmp_path):
    path = tmp_path / "new" / "a.txt"
    write_text_atomic(path, "hello")
    assert path.read_text(encoding="utf-8") == "hello"
    assert os.listdir(path.parent) == ["a.txt"]


def test_retries_replace_while_the_target_is_held(tmp_path, monkeypatch):
    path = tmp_path / "a.txt"
    path.write_text("old", encoding="utf-8")
    real_replace = os.replace
    calls = []

    def flaky_replace(src, dst):
        calls.append(src)
        if len(calls) < 3:
            raise PermissionError("in use")
        real_replace(src, dst)

    monkeypatch.setattr(atomic_file.os, "replace", flaky_replace)
    write_text_atomic(path, "new")

    assert len(calls) == 3
    assert path.read_text(encoding="utf-8") == "new"
    assert os.listdir(tmp_path) == ["a.txt"]


def test_gives_up_on_replace_and_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "a.txt"
    path.write_text("old", encoding="utf-8")

    def held(src, dst):
        raise PermissionError("in use")

    monkeypatch.setattr(atomic_file.os, "replace", held)
    monkeypatch.setattr(atomic_file, "_IN_USE_TIMEOUT", 0.0)
    with pytest.raises(PermissionError):
        write_text_atomic(path, "new")

    assert path.read_text(encoding="utf-8") == "old"
    assert os.listdir(tmp_path) == ["a.txt"]
