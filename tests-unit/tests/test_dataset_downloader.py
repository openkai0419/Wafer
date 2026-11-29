import hashlib
import io
import re
import tarfile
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


ALLOWED_LICENSES = {"Public Domain Mark 1.0", "CC0 1.0", "CC BY 4.0", "CC BY-SA 4.0", "CC BY-SA 3.0", "CC BY-SA 2.0", "CC BY 3.0"}


def test_real_audio_covers_formats():
    exts = {Path(p.name).suffix for p in dd.REAL_AUDIO_FILES}
    assert {".mp3", ".ogg", ".flac", ".wav", ".opus"} <= exts
    assert all(p.name.startswith("audio/real/") and p.type == "audio" for p in dd.REAL_AUDIO_FILES)
    assert all(p.name.isascii() for p in dd.REAL_AUDIO_FILES)
    assert all(p.license in ALLOWED_LICENSES for p in dd.REAL_AUDIO_FILES)
    assert all(p.size < 10 * 1024 * 1024 for p in dd.REAL_AUDIO_FILES if "wikimedia" in p.url)


def test_blender_audio_skipped_without_ffmpeg(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: None)
    monkeypatch.setattr(dd, "fetch_pinned", lambda *a, **k: None)
    dd.download_real_audio(tmp_path, [])
    assert "ffmpeg not found" in capsys.readouterr().out
    assert not (tmp_path / "audio/real/sintel_trailer.m4a").exists()


@pytest.mark.skipif(dd.find_ffmpeg() is None, reason="ffmpeg extension lib not installed")
def test_extract_blender_audio_copies_aac_track(tmp_path, monkeypatch):
    sintel = next(p for p in dd.VIDEO_FILES if p.name.endswith("sintel_trailer-480p.mp4"))
    source = tmp_path / sintel.name
    source.parent.mkdir(parents=True)
    dd.run_external([dd.find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.5", "-f", "lavfi", "-i", "color=size=16x16:duration=0.5", "-c:a", "aac", "-c:v", "mpeg4", str(source)], timeout=60, check=True)
    monkeypatch.setattr(dd, "fetch_pinned", lambda dest, pinned, new_files: source)
    new = []
    dd.extract_blender_audio(tmp_path, dd.find_ffmpeg(), new)
    out = tmp_path / "audio/real/sintel_trailer.m4a"
    assert out.stat().st_size > 0
    assert new == [dd._entry(tmp_path, out, sintel.url, "CC BY 3.0", "audio", credit=sintel.credit)]


def add_member(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def add_symlink(tar, name, target):
    info = tarfile.TarInfo(name)
    info.type = tarfile.SYMTYPE
    info.linkname = target
    tar.addfile(info)


def test_extract_audio_members_keeps_only_safe_audio(tmp_path):
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        add_member(tar, "LibriSpeech/dev-clean/1/2/1-2-0000.flac", b"f")
        add_member(tar, "LibriSpeech/dev-clean/1/2/1-2.trans.txt", b"t")
        add_member(tar, "LibriSpeech/LICENSE.TXT", b"l")
        add_member(tar, "LibriSpeech/run.exe", b"x")
        add_member(tar, "../escape.flac", b"x")
        add_member(tar, "/abs.flac", b"x")
        add_symlink(tar, "LibriSpeech/link.flac", "../../outside.flac")
    target = tmp_path / "out"
    expected = ["LibriSpeech/LICENSE.TXT", "LibriSpeech/dev-clean/1/2/1-2-0000.flac", "LibriSpeech/dev-clean/1/2/1-2.trans.txt"]
    extracted = dd.extract_audio_members(archive, target)
    assert sorted(p.relative_to(target).as_posix() for p in extracted) == expected
    assert not (tmp_path / "escape.flac").exists()
    assert sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()) == expected


def test_extract_audio_members_refuses_without_data_filter(tmp_path, monkeypatch):
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        add_member(tar, "a.flac", b"f")
    monkeypatch.delattr(tarfile, "data_filter")
    with pytest.raises(RuntimeError, match="3.11.4"):
        dd.extract_audio_members(archive, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_download_librispeech_extracts_lists_and_removes_archive(tmp_path, monkeypatch):
    def fake_fetch(dest, pinned, new_files):
        path = dest / pinned.name
        path.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(path, "w:gz") as tar:
            add_member(tar, "LibriSpeech/dev-clean/1/2/1-2-0000.flac", b"f")
        new_files.append(dd._entry(dest, path, pinned.url, pinned.license, "audio", sha256="0" * 64))
        return path

    monkeypatch.setattr(dd, "fetch_pinned", fake_fetch)
    new = []
    dd.download_librispeech(tmp_path, new)
    assert [e["path"] for e in new] == ["audio/real/librispeech/LibriSpeech/dev-clean/1/2/1-2-0000.flac"]
    assert new[0]["license"] == "CC BY 4.0"
    assert not (tmp_path / dd.LIBRISPEECH.name).exists()
    monkeypatch.setattr(dd, "fetch_pinned", lambda *a, **k: pytest.fail("fetched again"))
    dd._save_manifest(tmp_path, {"files": new})
    dd.download_librispeech(tmp_path, [])


def test_pinned_tables_are_well_formed():
    assert dd.ALL_PINNED
    for p in dd.ALL_PINNED:
        assert re.fullmatch(r"[0-9a-f]{64}", p.sha256)
        assert p.size > 0
        url = urlparse(p.url)
        assert url.scheme == "https"
        assert any(url.hostname == h or url.hostname.endswith("." + h) for h in dd.ALLOWED_HOSTS)
