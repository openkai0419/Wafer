from __future__ import annotations

import os
import time

import pytest

from wafer.core.common import atomic_file
from wafer.core.common.atomic_file import staging_path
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


@pytest.mark.parametrize("writes_partly", [False, True])
def test_failed_producer_returns_none_and_leaves_no_file(tmp_path, writes_partly):
    cache = DiskCache(tmp_path, size_limit_bytes=1024)

    def produce(out_path: str) -> bool:
        if writes_partly:
            with open(out_path, "wb") as f:
                f.write(b"half")
        return False

    assert cache.get_or_create("k", produce, ".bin") is None
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


@pytest.mark.parametrize("blocked_by", ["open_handle", "refused_unlink"])
def test_a_failed_producer_never_publishes_a_partial_file_it_cannot_delete(tmp_path, monkeypatch, blocked_by):
    monkeypatch.setattr(atomic_file, "_IN_USE_TIMEOUT", 0.0)
    if blocked_by == "refused_unlink":
        def refuse(path, *args, **kwargs):
            raise PermissionError("held by another program")

        monkeypatch.setattr(atomic_file.os, "unlink", refuse)
    cache = DiskCache(tmp_path, size_limit_bytes=1024)
    handles = []

    def produce(out_path: str) -> bool:
        f = open(out_path, "wb")
        f.write(b"half")
        f.flush()
        if blocked_by == "open_handle":
            handles.append(f)
        else:
            f.close()
        return False

    try:
        assert cache.get_or_create("k", produce, ".bin") is None
        assert not cache.path_for("k", ".bin").exists()
    finally:
        for f in handles:
            f.close()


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
    unfinished = staging_path(path)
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
