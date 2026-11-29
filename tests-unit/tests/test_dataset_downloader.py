import hashlib
import re
from pathlib import Path
from urllib.parse import urlparse

import pytest

from tests import dataset_downloader as dd

DATA = b"sample-bytes"
DATA_SHA = hashlib.sha256(DATA).hexdigest()
PINNED = dd.PinnedFile("audio/real/a.mp3", "https://archive.org/download/x/a.mp3", DATA_SHA, len(DATA), "PD", "LibriVox", "audio")


def write_data(url, dest, **kwargs):
    Path(dest).write_bytes(DATA)


def test_fetch_pinned_passes_pins_to_safe_download(tmp_path, monkeypatch):
    calls = []

    def fake(url, dest, **kwargs):
        calls.append(kwargs)
        write_data(url, dest)

    monkeypatch.setattr(dd, "safe_download", fake)
    new = []
    assert dd.fetch_pinned(tmp_path, PINNED, new) == tmp_path / "audio/real/a.mp3"
    assert calls == [{"allowed_hosts": dd.ALLOWED_HOSTS, "check_redirects": True, "expected_sha256": DATA_SHA, "max_bytes": len(DATA), "user_agent": "wafer-sample-downloader"}]
    assert new == [{"path": "audio/real/a.mp3", "source": PINNED.url, "license": "PD", "type": "audio", "sha256": DATA_SHA, "credit": "LibriVox"}]


def test_fetch_pinned_skips_existing_matching_file(tmp_path, monkeypatch):
    (tmp_path / "audio/real").mkdir(parents=True)
    (tmp_path / "audio/real/a.mp3").write_bytes(DATA)
    monkeypatch.setattr(dd, "safe_download", lambda *a, **k: pytest.fail("downloaded again"))
    new = []
    assert dd.fetch_pinned(tmp_path, PINNED, new) == tmp_path / "audio/real/a.mp3"
    assert new == []


def test_fetch_pinned_replaces_existing_mismatching_file(tmp_path, monkeypatch):
    (tmp_path / "audio/real").mkdir(parents=True)
    (tmp_path / "audio/real/a.mp3").write_bytes(b"corrupt")
    monkeypatch.setattr(dd, "safe_download", write_data)
    assert dd.fetch_pinned(tmp_path, PINNED, []).read_bytes() == DATA


def test_fetch_pinned_failure_returns_none_and_continues(tmp_path, monkeypatch, capsys):
    def boom(url, dest, **kwargs):
        raise RuntimeError("SHA256 mismatch for a.mp3")

    monkeypatch.setattr(dd, "safe_download", boom)
    new = []
    assert dd.fetch_pinned(tmp_path, PINNED, new) is None
    assert new == []
    assert "SHA256 mismatch" in capsys.readouterr().out


def test_download_twice_keeps_one_manifest_entry(tmp_path, monkeypatch):
    video = PINNED._replace(name="video/x.mp4", type="video")
    monkeypatch.setattr(dd, "VIDEO_FILES", (video,))
    monkeypatch.setattr(dd, "safe_download", write_data)
    for _ in range(2):
        dd.cmd_download(tmp_path, {"images": 0, "videos": 1, "animated": 0})
    assert [e["path"] for e in dd.load_manifest(tmp_path)["files"]].count("video/x.mp4") == 1


def test_clean_removes_nested_empty_folders(tmp_path):
    f = tmp_path / "audio/real/librispeech/dev-clean/84/121123/84-121123-0000.flac"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    dd._save_manifest(tmp_path, {"files": [dd._entry(tmp_path, f, "s", "l", "audio", sha256="0" * 64)]})
    dd.cmd_clean(tmp_path)
    assert not tmp_path.exists()


def test_pinned_tables_are_well_formed():
    assert dd.ALL_PINNED
    for p in dd.ALL_PINNED:
        assert re.fullmatch(r"[0-9a-f]{64}", p.sha256)
        assert p.size > 0
        url = urlparse(p.url)
        assert url.scheme == "https"
        assert any(url.hostname == h or url.hostname.endswith("." + h) for h in dd.ALLOWED_HOSTS)
