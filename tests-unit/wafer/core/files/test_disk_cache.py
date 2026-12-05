from __future__ import annotations

import os
import time

import pytest

from wafer.core.files.disk_cache import TOUCH_INTERVAL_SECONDS, DiskCache


def _writer(content: bytes):
    def produce(out_path: str) -> bool:
        with open(out_path, "wb") as f:
            f.write(content)
        return True

    return produce


def test_get_or_create_writes_and_reuses(tmp_path):
    cache = DiskCache(tmp_path, size_limit_bytes=1024)
    calls = {"n": 0}

    def produce(out_path: str) -> bool:
        calls["n"] += 1
        with open(out_path, "wb") as f:
            f.write(b"data")
        return True

    p1 = cache.get_or_create("k", produce, ".bin")
    p2 = cache.get_or_create("k", produce, ".bin")
    assert p1 == p2
    assert p1 is not None and p1.read_bytes() == b"data"
    assert calls["n"] == 1


def test_failed_producer_returns_none_and_no_file(tmp_path):
    cache = DiskCache(tmp_path, size_limit_bytes=1024)
    result = cache.get_or_create("k", lambda _p: False, ".bin")
    assert result is None
    assert not cache.path_for("k", ".bin").exists()
    assert not any(tmp_path.rglob("*.tmp"))


def test_sweep_evicts_over_size_cap(tmp_path):
    cache = DiskCache(tmp_path, size_limit_bytes=250)
    for i in range(5):
        path = cache.get_or_create(f"k{i}", _writer(b"x" * 100), ".bin")
        os.utime(path, (1000 + i, 1000 + i))
    removed = cache.sweep()
    assert removed >= 1
    total = sum(p.stat().st_size for p in tmp_path.rglob("*.bin"))
    assert total <= 250


def test_sweep_evicts_the_least_recently_used_first(tmp_path):
    cache = DiskCache(tmp_path, size_limit_bytes=250)
    paths = [cache.get_or_create(f"k{i}", _writer(b"x" * 100), ".bin") for i in range(4)]
    for age, path in zip((4, 1, 3, 2), paths):
        os.utime(path, (10_000 - age, 10_000 - age))
    assert cache.sweep() == 2
    assert [p.exists() for p in paths] == [False, True, False, True]


def test_sweep_keeps_everything_under_the_cap_and_ignores_unfinished_files(tmp_path):
    cache = DiskCache(tmp_path, size_limit_bytes=10 * 1024)
    path = cache.get_or_create("k", _writer(b"data"), ".bin")
    unfinished = path.parent / "x.tmp"
    unfinished.write_bytes(b"y" * 20 * 1024)
    assert cache.sweep() == 0
    assert path.exists() and unfinished.exists()


def test_a_hit_refreshes_the_last_use_only_once_it_is_old(tmp_path):
    cache = DiskCache(tmp_path, size_limit_bytes=1024)
    path = cache.get_or_create("k", _writer(b"data"), ".bin")
    recent = time.time() - TOUCH_INTERVAL_SECONDS / 2
    os.utime(path, (recent, recent))
    cache.get_or_create("k", _writer(b"other"), ".bin")
    assert path.stat().st_mtime == pytest.approx(recent)

    old = time.time() - TOUCH_INTERVAL_SECONDS * 2
    os.utime(path, (old, old))
    cache.get_or_create("k", _writer(b"other"), ".bin")
    assert path.stat().st_mtime > time.time() - 60
    assert path.read_bytes() == b"data"
