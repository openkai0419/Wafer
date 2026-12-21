import builtins
import errno
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import pytest
from PIL import Image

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
    assert calls == [{"allowed_hosts": dd.ALLOWED_HOSTS, "check_redirects": True, "expected_sha256": DATA_SHA, "max_bytes": len(DATA), "user_agent": dd.USER_AGENT}]
    assert new == [{"path": "audio/real/a.mp3", "source": PINNED.url, "license": "PD", "type": "audio", "sha256": DATA_SHA, "credit": "LibriVox"}]


def test_fetch_pinned_skips_existing_matching_file(tmp_path, monkeypatch):
    (tmp_path / "audio/real").mkdir(parents=True)
    (tmp_path / "audio/real/a.mp3").write_bytes(DATA)
    monkeypatch.setattr(dd, "safe_download", lambda *a, **k: pytest.fail("downloaded again"))
    new = []
    assert dd.fetch_pinned(tmp_path, PINNED, new) == tmp_path / "audio/real/a.mp3"
    assert [e["path"] for e in new] == ["audio/real/a.mp3"]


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


def too_many_requests(retry_after):
    return urllib.error.HTTPError("https://upload.wikimedia.org/x", 429, "Too many requests", {"Retry-After": retry_after}, None)


def test_fetch_pinned_retries_after_429(tmp_path, monkeypatch):
    attempts = []
    waits = []

    def flaky(url, dest, **kwargs):
        attempts.append(url)
        if len(attempts) < 3:
            raise too_many_requests("2")
        write_data(url, dest)

    monkeypatch.setattr(dd, "safe_download", flaky)
    monkeypatch.setattr(dd.time, "sleep", waits.append)
    assert dd.fetch_pinned(tmp_path, PINNED, []) is not None
    assert len(attempts) == 3
    assert waits == [2, 2]


def test_fetch_pinned_gives_up_after_repeated_429(tmp_path, monkeypatch, capsys):
    def always_429(url, dest, **kwargs):
        raise too_many_requests("1")

    monkeypatch.setattr(dd, "safe_download", always_429)
    monkeypatch.setattr(dd.time, "sleep", lambda s: None)
    assert dd.fetch_pinned(tmp_path, PINNED, []) is None
    assert "429" in capsys.readouterr().out


PHOTOS = [
    dd.CommonsPhoto("photos/animals/Fox.jpg", "File:Fox (Unsplash).jpg", 11, "a" * 40, "Ann"),
    dd.CommonsPhoto("photos/sea/Wave.jpg", "File:Wave (Unsplash).jpg", 22, "b" * 40, "Bob"),
]


def photo_info(photo, **changes):
    return {"sha1": photo.sha1, "thumburl": f"https://thumb.wikimedia.org/{photo.page_id}", "thumbwidth": 24, "extmetadata": {"License": {"value": "cc0"}}} | changes


@pytest.fixture
def commons(monkeypatch):
    """Serves PHOTOS; tests change `infos` (API answer) and `bodies` (downloaded bytes)."""
    image = io.BytesIO()
    Image.new("RGB", (24, 16), (10, 120, 200)).save(image, "JPEG")

    class Commons:
        infos = {p.page_id: photo_info(p) for p in PHOTOS}
        bodies = {f"https://thumb.wikimedia.org/{p.page_id}": image.getvalue() for p in PHOTOS}
        downloads: list[str] = []

    server = Commons()
    server.downloads = []

    def download(url, dest, **kwargs):
        server.downloads.append(url)
        Path(dest).write_bytes(server.bodies[url])

    monkeypatch.setattr(dd, "load_photo_list", lambda: PHOTOS)
    monkeypatch.setattr(dd, "_fetch_photo_info", lambda batch: {p.page_id: server.infos[p.page_id] for p in batch if p.page_id in server.infos})
    monkeypatch.setattr(dd, "safe_download", download)
    return server


def test_photos_are_listed_with_their_page_author_and_category(tmp_path, commons):
    dd.cmd_download(tmp_path, {"photos": True})
    entries = {e["path"]: e for e in dd.load_manifest(tmp_path)["files"]}
    assert set(entries) == {p.name for p in PHOTOS}
    fox = entries["photos/animals/Fox.jpg"]
    assert fox["source"] == "https://commons.wikimedia.org/wiki/File:Fox_(Unsplash).jpg"
    assert (fox["license"], fox["credit"], fox["category"], fox["type"]) == ("CC0 1.0", "Ann", "animals", "image")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", fox["fetched_at"])
    dd.cmd_clean(tmp_path)
    assert not tmp_path.exists()


def test_photos_already_there_are_kept_with_their_date(tmp_path, commons):
    dd.download_photos(tmp_path, [])
    os.utime(tmp_path / PHOTOS[0].name, (1_700_000_000, 1_700_000_000))
    commons.downloads.clear()
    dd.download_photos(tmp_path, again := [])
    assert commons.downloads == []
    assert {e["path"]: e["fetched_at"] for e in again}[PHOTOS[0].name] == "2023-11-14"


@pytest.mark.parametrize(
    ("info", "reason"),
    [
        (None, "no longer on Commons"),
        (photo_info(PHOTOS[0], sha1="c" * 40), "replaced by another picture"),
        (photo_info(PHOTOS[0], extmetadata={"License": {"value": "cc-by-4.0"}}), "no longer CC0"),
        (photo_info(PHOTOS[0], extmetadata={}), "no longer CC0"),
    ],
)
def test_photo_whose_original_changed_is_skipped(tmp_path, commons, capsys, info, reason):
    commons.infos = {p.page_id: photo_info(p) for p in PHOTOS[1:]} | ({11: info} if info else {})
    dd.download_photos(tmp_path, new := [])
    assert [e["path"] for e in new] == [PHOTOS[1].name]
    assert reason in capsys.readouterr().out
    assert not (tmp_path / PHOTOS[0].name).exists()


@pytest.mark.parametrize("damage", [lambda data: data[: len(data) // 2], lambda data: b"<html>error</html>"])
def test_damaged_photo_is_not_kept(tmp_path, commons, capsys, damage):
    url = "https://thumb.wikimedia.org/11"
    commons.bodies = commons.bodies | {url: damage(commons.bodies[url])}
    dd.download_photos(tmp_path, new := [])
    assert [e["path"] for e in new] == [PHOTOS[1].name]
    assert "FAIL (photos/animals/Fox.jpg)" in capsys.readouterr().out
    assert not (tmp_path / PHOTOS[0].name).exists()


def test_photo_details_wait_when_rate_limited(tmp_path, commons, monkeypatch):
    real, waits = dd._fetch_photo_info, []

    def limited_once(batch):
        if not waits:
            raise too_many_requests("7")
        return real(batch)

    monkeypatch.setattr(dd, "_fetch_photo_info", limited_once)
    monkeypatch.setattr(dd.time, "sleep", waits.append)
    dd.download_photos(tmp_path, new := [])
    assert waits == [7] and len(new) == 2


WATERFALL = dd.CommonsPhoto("photos/mountains/Fall.mp4", "File:Fall 2020.webm", 33, "d" * 40, "Leo")
WATERFALL_URL = "https://upload.wikimedia.org/wikipedia/commons/d/da/Fall_2020.webm?utm_source=x"


def test_video_is_cut_from_the_1080p_version_of_its_original(tmp_path, commons, monkeypatch):
    commons.infos = commons.infos | {33: photo_info(WATERFALL, url=WATERFALL_URL, width=3840)}
    transcode = "https://upload.wikimedia.org/wikipedia/commons/transcoded/d/da/Fall_2020.webm/Fall_2020.webm.1080p.vp9.webm"
    commons.bodies = commons.bodies | {transcode: b"webm"}
    cuts = []

    def cut(args, **kwargs):
        cuts.append(args)
        Path(args[-1]).write_bytes(Path(args[args.index("-i") + 1]).read_bytes() + b" cut")

    monkeypatch.setattr(dd, "load_photo_list", lambda: PHOTOS + [WATERFALL])
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(dd, "run_external", cut)
    dd.download_photos(tmp_path, new := [])
    assert transcode in commons.downloads
    assert (tmp_path / WATERFALL.name).read_bytes() == b"webm cut"
    assert {e["path"]: e["type"] for e in new}[WATERFALL.name] == "video"
    assert cuts[0][cuts[0].index("-t") + 1] == str(dd.CLIP_SECONDS)


def test_video_of_1080p_or_less_is_cut_from_its_original(tmp_path, commons, monkeypatch):
    """Commons makes no 1080p version of a video that is no larger."""
    commons.infos = commons.infos | {33: photo_info(WATERFALL, url=WATERFALL_URL, width=1920)}
    commons.bodies = commons.bodies | {WATERFALL_URL: b"original"}
    monkeypatch.setattr(dd, "load_photo_list", lambda: [WATERFALL])
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(dd, "run_external", lambda args, **kwargs: Path(args[-1]).write_bytes(Path(args[args.index("-i") + 1]).read_bytes() + b" cut"))
    dd.download_photos(tmp_path, [])
    assert commons.downloads == [WATERFALL_URL]
    assert (tmp_path / WATERFALL.name).read_bytes() == b"original cut"


def test_video_is_not_fetched_without_ffmpeg(tmp_path, commons, monkeypatch, capsys):
    commons.infos = commons.infos | {33: photo_info(WATERFALL, url=WATERFALL_URL)}
    monkeypatch.setattr(dd, "load_photo_list", lambda: [WATERFALL])
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: None)
    dd.download_photos(tmp_path, new := [])
    assert new == [] and commons.downloads == []
    assert "ffmpeg not found" in capsys.readouterr().out


def test_photo_list_names_are_usable_and_unique():
    photos = dd.load_photo_list()
    assert photos
    assert len({p.name.casefold() for p in photos}) == len({p.page_id for p in photos}) == len(photos)
    for photo in photos:
        assert re.fullmatch(r"photos/[a-z]+/[^/\\\\:*?\"<>|]+\.(jpg|mp4)", photo.name)
        assert re.fullmatch(r"[0-9a-f]{40}", photo.sha1) and photo.credit


def test_download_twice_keeps_one_manifest_entry(tmp_path, monkeypatch):
    video = PINNED._replace(name="video/x.mp4", type="video")
    monkeypatch.setattr(dd, "VIDEO_FILES", (video,))
    monkeypatch.setattr(dd, "safe_download", write_data)
    for _ in range(2):
        dd.cmd_download(tmp_path, {"images": 0, "videos": 1, "animated": 0})
    assert [e["path"] for e in dd.load_manifest(tmp_path)["files"]].count("video/x.mp4") == 1


def interrupt(*args):
    raise KeyboardInterrupt


def test_interrupted_download_keeps_fetched_files_in_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "VIDEO_FILES", (PINNED._replace(name="video/x.mp4", type="video"),))
    monkeypatch.setattr(dd, "safe_download", write_data)
    monkeypatch.setitem(dd._TYPE_HANDLERS, "animated", interrupt)
    with pytest.raises(KeyboardInterrupt):
        dd.cmd_download(tmp_path, {"videos": 1, "animated": 1})
    assert [e["path"] for e in dd.load_manifest(tmp_path)["files"]] == ["video/x.mp4"]


def test_interrupted_manifest_write_keeps_the_previous_manifest(tmp_path, monkeypatch):
    previous = {"files": [{"path": "video/x.mp4"}], "downloaded_at": None, "dest": str(tmp_path)}
    dd._save_manifest(tmp_path, previous)
    real_open = builtins.open

    class InterruptedWrite:
        def __init__(self, file):
            self.file = file

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.file.close()

        def write(self, text):
            self.file.write(text[: len(text) // 2])
            self.file.flush()
            raise KeyboardInterrupt

        def __getattr__(self, name):
            return getattr(self.file, name)

    def interrupting_open(file, mode="r", *args, **kwargs):
        opened = real_open(file, mode, *args, **kwargs)
        return InterruptedWrite(opened) if "w" in mode and Path(file).parent == tmp_path else opened

    monkeypatch.setattr(builtins, "open", interrupting_open)
    with pytest.raises(KeyboardInterrupt):
        dd._save_manifest(tmp_path, {"files": [], "downloaded_at": "now", "dest": str(tmp_path)})
    monkeypatch.setattr(builtins, "open", real_open)
    assert dd.load_manifest(tmp_path) == previous
    assert [p.name for p in tmp_path.iterdir()] == [dd.MANIFEST_NAME]


def test_rerun_lists_files_missing_from_manifest_and_clean_removes_them(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "VIDEO_FILES", (PINNED._replace(name="video/x.mp4", type="video"),))
    monkeypatch.setattr(dd, "safe_download", write_data)
    dd.cmd_download(tmp_path, {"videos": 1})
    (tmp_path / dd.MANIFEST_NAME).unlink()
    monkeypatch.setattr(dd, "safe_download", lambda *a, **k: pytest.fail("downloaded again"))
    dd.cmd_download(tmp_path, {"videos": 1})
    assert [e["path"] for e in dd.load_manifest(tmp_path)["files"]] == ["video/x.mp4"]
    dd.cmd_clean(tmp_path)
    assert not tmp_path.exists()


def test_rerun_counts_only_new_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dd, "VIDEO_FILES", (PINNED._replace(name="video/x.mp4", type="video"),))
    monkeypatch.setattr(dd, "safe_download", write_data)
    dd.cmd_download(tmp_path, {"videos": 1})
    assert "Done. 1 new" in capsys.readouterr().out
    dd.cmd_download(tmp_path, {"videos": 1})
    assert "Done. 0 new" in capsys.readouterr().out


def test_clean_after_failed_fetch_removes_empty_folders(tmp_path, monkeypatch):
    def boom(url, dest, **kwargs):
        raise OSError("network down")

    monkeypatch.setattr(dd, "safe_download", boom)
    dd.cmd_download(tmp_path, {"audio": False, "librispeech": True})
    dd.download_librispeech(tmp_path, [])
    assert (tmp_path / "audio/real/librispeech").is_dir()
    dd.cmd_clean(tmp_path)
    assert not tmp_path.exists()


def test_clean_keeps_folders_the_downloader_does_not_own(tmp_path):
    (tmp_path / "my_photos").mkdir(parents=True)
    dd.cmd_clean(tmp_path)
    assert (tmp_path / "my_photos").is_dir()


def test_interrupted_librispeech_extraction_resumes(tmp_path, monkeypatch):
    def fake_fetch(dest, pinned, new_files):
        path = dest / pinned.name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(path, "w:gz") as tar:
                add_member(tar, "LibriSpeech/a.flac", b"a")
                add_member(tar, "LibriSpeech/b.flac", b"b")
        new_files.append(dd._entry(dest, path, pinned.url, pinned.license, "audio"))
        return path

    real_extract = tarfile.TarFile.extract
    calls = []

    def flaky_extract(self, member, *args, **kwargs):
        calls.append(member.name)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return real_extract(self, member, *args, **kwargs)

    monkeypatch.setattr(dd, "fetch_pinned", fake_fetch)
    monkeypatch.setattr(tarfile.TarFile, "extract", flaky_extract)
    new = []
    with pytest.raises(KeyboardInterrupt):
        dd.download_librispeech(tmp_path, new)
    assert sorted(e["path"] for e in new) == ["audio/real/librispeech/LibriSpeech/a.flac", dd.LIBRISPEECH.name]
    dd._save_manifest(tmp_path, {"files": new})
    monkeypatch.setattr(tarfile.TarFile, "extract", real_extract)
    resumed = []
    dd.download_librispeech(tmp_path, resumed)
    assert sorted(e["path"] for e in resumed) == ["audio/real/librispeech/LibriSpeech/a.flac", "audio/real/librispeech/LibriSpeech/b.flac"]
    assert not (tmp_path / dd.LIBRISPEECH.name).exists()
    assert dd.LIBRISPEECH.name not in {e["path"] for e in dd._record(tmp_path, resumed)["files"]}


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


def test_generated_audio_covers_every_condition():
    v = dd.GENERATED_AUDIO
    assert {x.fmt for x in v} == {"mp3", "flac", "wav", "ogg", "m4a", "opus"}
    assert {x.channels for x in v} == {1, 2, 6}
    assert {x.rate for x in v} == {8000, 44100, 48000, 96000}
    assert {x.seconds for x in v} == {0.1, 3, 600}
    assert {x.tags for x in v} == {"none", "en", "ja"}
    assert {x.cover for x in v} == {True, False}
    assert {x.fmt for x in v if x.cover} == dd.COVER_FORMATS


def test_generated_audio_respects_format_limits():
    for x in dd.GENERATED_AUDIO:
        rates, channels = dd.FORMAT_LIMITS[x.fmt]
        assert x.rate in rates and x.channels in channels
        assert not x.cover or x.fmt in dd.COVER_FORMATS
        assert x.seconds != 600 or (x.fmt, x.channels) == ("mp3", 2)


def test_generated_file_names_are_unique():
    names = [x.file_name for x in dd.GENERATED_AUDIO]
    assert len(names) == len(set(names))
    assert dd.AudioVariant("mp3", 2, 44100, 3, "ja", True).file_name == "gen_mp3_stereo_44k_3s_tag-ja_cover.mp3"
    assert dd.AudioVariant("opus", 6, 8000, 0.1, "none", False).file_name == "gen_opus_5.1_8k_0.1s_tag-none.opus"


def test_ffmpeg_args_carry_japanese_tags_and_cover(tmp_path):
    args = dd.ffmpeg_audio_args("ffmpeg", dd.AudioVariant("mp3", 2, 44100, 3, "ja", True), tmp_path / "c.png", tmp_path / "o.mp3")
    assert any(a.startswith("title=") and any("぀" <= ch <= "ヿ" or "一" <= ch <= "鿿" for ch in a) for a in args)
    assert str(tmp_path / "c.png") in args
    assert args[-1] == str(tmp_path / "o.mp3")


def test_generate_audio_skips_without_ffmpeg(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: None)
    new = []
    dd.generate_audio(tmp_path, new)
    assert "ffmpeg not found" in capsys.readouterr().out
    assert new == []


@pytest.mark.skipif(dd.find_ffmpeg() is None, reason="ffmpeg extension lib not installed")
def test_generate_short_variants_with_real_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(dd, "GENERATED_AUDIO", tuple(x for x in dd.GENERATED_AUDIO if x.seconds == 0.1 or x.cover))
    new = []
    dd.generate_audio(tmp_path, new)
    assert sorted(e["path"] for e in new) == sorted(f"audio/generated/{x.file_name}" for x in dd.GENERATED_AUDIO)
    assert all((tmp_path / e["path"]).stat().st_size > 0 for e in new)
    assert all(e["type"] == "audio" and e["source"] == "generated" for e in new)
    stamps = {e["path"]: (tmp_path / e["path"]).stat().st_mtime_ns for e in new}
    dd.generate_audio(tmp_path, again := [])
    assert {e["path"]: (tmp_path / e["path"]).stat().st_mtime_ns for e in again} == stamps


def test_generated_archives(tmp_path):
    new = []
    dd.generate_archives(tmp_path, new)
    a = tmp_path / "archive"
    with zipfile.ZipFile(a / "stored.zip") as z:
        assert {i.compress_type for i in z.infolist()} == {zipfile.ZIP_STORED}
    with zipfile.ZipFile(a / "deflated.zip") as z:
        assert {i.compress_type for i in z.infolist()} == {zipfile.ZIP_DEFLATED}
        assert z.testzip() is None
    with zipfile.ZipFile(a / "folders_mixed.zip") as z:
        assert any("/" in n for n in z.namelist())
    with zipfile.ZipFile(a / "names_utf8.zip") as z:
        assert all(i.flag_bits & 0x800 for i in z.infolist())
        assert any(not n.isascii() for n in z.namelist())
    with zipfile.ZipFile(a / "names_cp932.zip", metadata_encoding="cp932") as z:
        assert not any(i.flag_bits & 0x800 for i in z.infolist())
        assert "画像/サンプル_01.png" in z.namelist()
    with zipfile.ZipFile(a / "nested.zip") as z:
        assert any(n.endswith(".zip") for n in z.namelist())
    with zipfile.ZipFile(a / "encrypted_flag.zip") as z:
        assert z.infolist() and all(i.flag_bits & 0x1 for i in z.infolist())
    with zipfile.ZipFile(a / "empty.zip") as z:
        assert z.namelist() == []
    with pytest.raises(zipfile.BadZipFile):
        zipfile.ZipFile(a / "truncated.zip")
    with zipfile.ZipFile(a / "many_1000.zip") as z:
        assert len(z.namelist()) == 1000
        assert len({z.read(n) for n in z.namelist()[:50]}) == 50
    assert sorted(e["path"] for e in new) == sorted(f"archive/{n}" for n in dd.ARCHIVE_NAMES)
    assert all(e["type"] == "archive" and e["source"] == "generated" for e in new)


def test_generated_archives_use_local_samples(tmp_path):
    anim = tmp_path / "animated/anim_0000.gif"
    anim.parent.mkdir(parents=True)
    anim.write_bytes(b"GIF89a-local")
    dd._save_manifest(tmp_path, {"files": [dd._entry(tmp_path, anim, "generated", "N/A", "animated")]})
    dd.generate_archives(tmp_path, [])
    with zipfile.ZipFile(tmp_path / "archive/folders_mixed.zip") as z:
        assert b"GIF89a-local" in {z.read(n) for n in z.namelist()}


def test_generated_archives_are_not_rebuilt(tmp_path):
    dd.generate_archives(tmp_path, [])
    stamps = {p.name: p.stat().st_mtime_ns for p in (tmp_path / "archive").iterdir()}
    again = []
    dd.generate_archives(tmp_path, again)
    assert {p.name: p.stat().st_mtime_ns for p in (tmp_path / "archive").iterdir()} == stamps
    assert sorted(e["path"] for e in again) == sorted(f"archive/{n}" for n in dd.ARCHIVE_NAMES)


def test_japanese_named_members_match_their_content(tmp_path):
    files = {"image": "image/p.jpg", "animated": "animated/a.gif", "audio": "audio/generated/g.ogg"}
    contents = {"image": b"\xff\xd8\xff JPEG", "animated": b"GIF89a", "audio": b"OggS audio"}
    entries = []
    for kind, rel in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents[kind])
        entries.append(dd._entry(tmp_path, path, "generated", "N/A", kind))
    dd._save_manifest(tmp_path, {"files": entries})
    dd.generate_archives(tmp_path, [])
    for name in ("names_utf8.zip", "names_cp932.zip"):
        with zipfile.ZipFile(tmp_path / "archive" / name, metadata_encoding=None if name == "names_utf8.zip" else "cp932") as z:
            members = {n: z.read(n) for n in z.namelist()}
        assert members["音声/テスト音声.ogg"] == b"OggS audio"
        assert all(data.startswith(b"\x89PNG") for n, data in members.items() if n.startswith("画像/"))


def test_japanese_named_zip_without_audio_has_no_audio_member(tmp_path):
    dd.generate_archives(tmp_path, [])
    with zipfile.ZipFile(tmp_path / "archive/names_utf8.zip") as z:
        assert sorted(z.namelist()) == ["画像/サンプル_01.png", "画像/サンプル_02.png"]


def test_generated_archives_read_by_zip_extension(tmp_path):
    from extensions.zip.archive import list_entries

    dd.generate_archives(tmp_path, [])
    members = [e.member for e in list_entries(str(tmp_path / "archive" / "names_cp932.zip"))]
    assert "画像/サンプル_01.png" in members


def test_presets_have_audio_archive_flags():
    assert dd.PRESETS["minimal"]["librispeech"] is False
    assert dd.PRESETS["standard"]["librispeech"] is False
    assert dd.PRESETS["large"]["librispeech"] is True
    assert all(dd.PRESETS[p]["audio"] and dd.PRESETS[p]["archive"] and dd.PRESETS[p]["generated_video"] for p in dd.PRESETS)


def test_cmd_download_runs_videos_audio_then_archive(tmp_path, monkeypatch):
    calls = []
    for name in ("generate_videos", "download_real_audio", "download_librispeech", "generate_audio", "generate_archives"):
        monkeypatch.setattr(dd, name, lambda dest, new, name=name: calls.append(name))
    dd.cmd_download(tmp_path, {"images": 0, "videos": 0, "animated": 0, "generated_video": True, "audio": True, "archive": True, "librispeech": False})
    assert calls == ["generate_videos", "download_real_audio", "generate_audio", "generate_archives"]


def test_cli_flags_override_preset(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(dd, "cmd_download", lambda dest, counts: seen.update(counts))
    monkeypatch.setattr(sys, "argv", ["dataset_downloader.py", "--dest", str(tmp_path), "download", "--preset", "minimal", "--no-audio", "--no-generated-video", "--images", "0"])
    dd.main()
    assert seen["audio"] is False and seen["archive"] is True and seen["images"] == 0 and seen["generated_video"] is False


def test_main_prints_non_cp932_names_without_crashing(tmp_path, monkeypatch):
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp932")
    monkeypatch.setattr(sys, "stdout", out)
    dest = tmp_path / "sample_é"
    e = dest / "audio/real/a.flac"
    e.parent.mkdir(parents=True)
    e.write_bytes(b"x")
    dd._save_manifest(dest, {"files": [dd._entry(dest, e, "s", "l", "audio", sha256="0" * 64)]})
    monkeypatch.setattr(sys, "argv", ["dataset_downloader.py", "--dest", str(dest), "status"])
    dd.main()
    sys.stdout.flush()
    assert "audio" in sys.stdout.buffer.getvalue().decode("utf-8")


def test_pinned_tables_are_well_formed():
    assert dd.ALL_PINNED
    for p in dd.ALL_PINNED:
        assert re.fullmatch(r"[0-9a-f]{64}", p.sha256)
        assert p.size > 0
        url = urlparse(p.url)
        assert url.scheme == "https"
        assert any(url.hostname == h or url.hostname.endswith("." + h) for h in dd.ALLOWED_HOSTS)


def _ffprobe(path):
    from extensions.ffmpeg._downloader import get_ffprobe_path

    result = dd.run_external([get_ffprobe_path(), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)], capture_output=True, check=True)
    return json.loads(result.stdout)


def _has_ffprobe():
    from extensions.ffmpeg._downloader import get_ffprobe_path

    return dd.find_ffmpeg() is not None and get_ffprobe_path() is not None


def test_generated_video_covers_every_extension_of_the_video_plugin():
    from extensions.video.grid import VideoGridPlugin

    suffixes = {Path(v.file_name).suffix.lower() for v in dd.GENERATED_VIDEO}
    assert suffixes == set(VideoGridPlugin.EXTENSIONS)


def test_generated_video_table_matches_the_plan():
    names = [v.file_name for v in dd.GENERATED_VIDEO]
    assert len(names) == len(set(names)) == 31
    assert set(dd.BROKEN_VIDEO) == {"broken_truncated.mp4", "broken_empty.mp4", "broken_text.mp4", "broken_mkv_as.mp4"}
    by = {v.file_name: v for v in dd.GENERATED_VIDEO}
    assert by["h264_no_audio.mp4"].audio == () and by["aac_only.mp4"].video == ()
    assert by["h264_flac_2audio_srt.mkv"].audio_tracks == 2 and by["h264_flac_2audio_srt.mkv"].subtitles
    assert (by["h264_4k.mp4"].size, by["h264_10min_160x90.mp4"].seconds, by["h264_120fps.mp4"].fps) == ("3840x2160", 600, 120)
    assert "日本語 名前 #1 100%.mp4" in by and "H264_UPPER.MP4" in by


def test_ffmpeg_video_args_build_inputs_and_tags(tmp_path):
    by = {v.file_name: v for v in dd.GENERATED_VIDEO}
    args = dd.ffmpeg_video_args("ffmpeg", by["h264_tags_ja.mp4"], None, tmp_path / "o.mp4")
    assert "title=テスト動画" in args and args[-1] == str(tmp_path / "o.mp4")
    assert any(a.startswith("testsrc2=") for a in args) and any(a.startswith("sine=") for a in args)
    assert not any(a.startswith("testsrc2=") for a in dd.ffmpeg_video_args("ffmpeg", by["aac_only.mp4"], None, tmp_path / "a.mp4"))
    assert not any(a.startswith("sine=") for a in dd.ffmpeg_video_args("ffmpeg", by["h264_no_audio.mp4"], None, tmp_path / "n.mp4"))
    mkv = dd.ffmpeg_video_args("ffmpeg", by["h264_flac_2audio_srt.mkv"], tmp_path / "s.srt", tmp_path / "m.mkv")
    assert str(tmp_path / "s.srt") in mkv and sum(a.startswith("sine=") for a in mkv) == 2


def test_generate_videos_skips_without_ffmpeg(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: None)
    dd.generate_videos(tmp_path, new := [])
    assert "ffmpeg not found" in capsys.readouterr().out and new == []


def test_failed_variant_leaves_no_file_and_others_continue(tmp_path, monkeypatch, capsys):
    by = {v.file_name: v for v in dd.GENERATED_VIDEO}
    monkeypatch.setattr(dd, "GENERATED_VIDEO", (by["h264_aac.mp4"], by["vp9_opus.webm"]))
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: "ffmpeg")

    def fake_run(args, **kwargs):
        out = Path(args[-1])
        out.write_bytes(b"partial")
        if out.suffix == ".mp4":
            raise RuntimeError("encoder missing")

    monkeypatch.setattr(dd, "run_external", fake_run)
    dd.generate_videos(tmp_path, new := [])
    gen = tmp_path / "video/generated"
    assert not (gen / "h264_aac.mp4").exists() and (gen / "vp9_opus.webm").exists()
    assert "FAIL (h264_aac.mp4)" in capsys.readouterr().out
    assert "video/generated/vp9_opus.webm" in {e["path"] for e in new}


def test_broken_videos_without_their_source_are_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dd, "GENERATED_VIDEO", ())
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: "ffmpeg")
    dd.generate_videos(tmp_path, new := [])
    gen = tmp_path / "video/generated"
    assert {p.name for p in gen.iterdir()} == {"broken_empty.mp4", "broken_text.mp4"}
    assert (gen / "broken_empty.mp4").stat().st_size == 0
    out = capsys.readouterr().out
    assert "SKIP broken_truncated.mp4" in out and "SKIP broken_mkv_as.mp4" in out


def test_clean_removes_generated_video_folder(tmp_path):
    f = tmp_path / "video/generated/日本語 名前 #1 100%.mp4"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    dd._save_manifest(tmp_path, {"files": [dd._entry(tmp_path, f, "generated", "N/A", "video")]})
    assert dd.load_manifest(tmp_path)["files"][0]["path"] == "video/generated/日本語 名前 #1 100%.mp4"
    dd.cmd_clean(tmp_path)
    assert not (tmp_path / "video").exists()


@pytest.mark.skipif(not _has_ffprobe(), reason="ffmpeg extension lib not installed")
def test_generate_short_videos_with_real_ffmpeg(tmp_path, monkeypatch):
    keep = {"h264_aac.mp4", "h264_no_audio.mp4", "aac_only.mp4", "h264_rotate90.mp4", "h264_vfr.mp4",
            "vp9_alpha.webm", "h264_moov_at_end.mp4", "h264_flac_2audio_srt.mkv", "日本語 名前 #1 100%.mp4", "h264_1frame.mp4"}
    short = tuple(v._replace(size="64x36", seconds=1) for v in dd.GENERATED_VIDEO if v.file_name in keep)
    monkeypatch.setattr(dd, "GENERATED_VIDEO", short)
    dd.generate_videos(tmp_path, new := [])
    gen = tmp_path / "video/generated"
    assert {e["path"] for e in new} == {f"video/generated/{n}" for n in keep | set(dd.BROKEN_VIDEO)}
    assert all(e["type"] == "video" and e["source"] == "generated" for e in new)
    probe = lambda n: _ffprobe(gen / n)
    kinds = lambda n: sorted(s["codec_type"] for s in probe(n)["streams"])
    assert kinds("h264_aac.mp4") == ["audio", "video"]
    assert kinds("h264_no_audio.mp4") == ["video"] and kinds("aac_only.mp4") == ["audio"]
    assert kinds("h264_flac_2audio_srt.mkv") == ["audio", "audio", "subtitle", "video"]
    assert any("rotation" in sd for sd in probe("h264_rotate90.mp4")["streams"][0].get("side_data_list", []))
    vfr = next(s for s in probe("h264_vfr.mp4")["streams"] if s["codec_type"] == "video")
    assert vfr["r_frame_rate"] != vfr["avg_frame_rate"]
    alpha = probe("vp9_alpha.webm")["streams"][0]
    assert alpha["tags"].get("alpha_mode", alpha["tags"].get("ALPHA_MODE")) == "1"
    assert int(next(s for s in probe("h264_1frame.mp4")["streams"] if s["codec_type"] == "video")["nb_frames"]) == 1
    base, at_end = (gen / "h264_aac.mp4").read_bytes(), (gen / "h264_moov_at_end.mp4").read_bytes()
    assert base.find(b"moov") < base.find(b"mdat") and at_end.find(b"moov") > at_end.find(b"mdat")
    assert (gen / "broken_truncated.mp4").read_bytes() == at_end[: len(at_end) // 2]
    assert (gen / "broken_mkv_as.mp4").read_bytes() == (gen / "h264_flac_2audio_srt.mkv").read_bytes()
    stamps = {p.name: p.stat().st_mtime_ns for p in gen.iterdir()}
    dd.generate_videos(tmp_path, [])
    assert {p.name: p.stat().st_mtime_ns for p in gen.iterdir()} == stamps


VIDEO_CODEC_BY_NAME = {
    "hevc_aac.mp4": "hevc", "hevc_10bit.mp4": "hevc", "av1_aac.mp4": "av1", "vp9_opus.webm": "vp9", "vp9_alpha.webm": "vp9",
    "vp8_vorbis.webm": "vp8", "prores_pcm.mov": "prores", "xvid_mp3.avi": "mpeg4", "wmv8_wma2.wmv": "wmv2", "flv1_mp3.flv": "flv1",
    "mpeg1_mp2.mpg": "mpeg1video", "mpeg2_mp2.mpeg": "mpeg2video",
}


EXPECTED_VIDEO_GEOMETRY = {
    "prores_pcm.mov": (320, 240, 2),
    "h264_portrait_360x640.mp4": (360, 640, 5),
    "h264_642x362.mp4": (642, 362, 5),
    "h264_4k.mp4": (3840, 2160, 3),
    "h264_120fps.mp4": (640, 360, 2),
    "h264_10min_160x90.mp4": (160, 90, 600),
    "h264_1frame.mp4": (640, 360, 0),
}


def _video_stream(path):
    return next(s for s in _ffprobe(path)["streams"] if s["codec_type"] == "video")


@pytest.mark.slow
@pytest.mark.timeout(1800)
@pytest.mark.skipif(not _has_ffprobe(), reason="ffmpeg extension lib not installed")
def test_generate_every_video_with_real_ffmpeg(tmp_path):
    dd.generate_videos(tmp_path, new := [])
    gen = tmp_path / "video/generated"
    assert len(new) == len(dd.GENERATED_VIDEO) + len(dd.BROKEN_VIDEO)
    for v in dd.GENERATED_VIDEO:
        kinds = {s["codec_type"]: s for s in _ffprobe(gen / v.file_name)["streams"]}
        assert ("video" in kinds) == bool(v.video), v.file_name
        assert ("audio" in kinds) == bool(v.audio), v.file_name
        if v.video:
            assert kinds["video"]["codec_name"] == VIDEO_CODEC_BY_NAME.get(v.file_name, "h264"), v.file_name
    assert _video_stream(gen / "hevc_10bit.mp4")["pix_fmt"] == "yuv420p10le"
    assert _video_stream(gen / "h264_10bit.mp4")["pix_fmt"] == "yuv420p10le"
    big = _video_stream(gen / "h264_4k.mp4")
    assert (big["width"], big["height"]) == (3840, 2160)
    assert 599 <= float(_ffprobe(gen / "h264_10min_160x90.mp4")["format"]["duration"]) <= 601
    for name in dd.BROKEN_VIDEO.keys() | {v.file_name for v in dd.GENERATED_VIDEO}:
        assert (gen / name).exists(), name
    for v in dd.GENERATED_VIDEO:
        width, height, seconds = EXPECTED_VIDEO_GEOMETRY.get(v.file_name, (640, 360, 5))
        info = _ffprobe(gen / v.file_name)
        if v.video:
            stream = next(s for s in info["streams"] if s["codec_type"] == "video")
            assert (stream["width"], stream["height"]) == (width, height), v.file_name
        assert abs(float(info["format"]["duration"]) - seconds) <= 0.2, v.file_name
    assert sum(p.stat().st_size for p in gen.iterdir()) <= 30 * 1024 * 1024


@pytest.fixture
def work_root(tmp_path, monkeypatch):
    root = tmp_path / "work"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    monkeypatch.setattr(dd, "find_ffmpeg", lambda: "ffmpeg")
    return root


def _only_variant(monkeypatch, table_name, file_name):
    table = dd.GENERATED_VIDEO if table_name == "GENERATED_VIDEO" else dd.GENERATED_AUDIO
    monkeypatch.setattr(dd, table_name, tuple(v for v in table if v.file_name == file_name))
    if table_name == "GENERATED_VIDEO":
        monkeypatch.setattr(dd, "BROKEN_VIDEO", {})


@pytest.mark.parametrize("generate, table_name, folder, file_name", [
    (dd.generate_videos, "GENERATED_VIDEO", "video/generated", "h264_aac.mp4"),
    (dd.generate_audio, "GENERATED_AUDIO", "audio/generated", "gen_mp3_stereo_44k_3s_tag-ja_cover.mp3"),
])
def test_interrupted_generation_leaves_no_final_file(tmp_path, monkeypatch, work_root, generate, table_name, folder, file_name):
    _only_variant(monkeypatch, table_name, file_name)

    def interrupted(args, **kwargs):
        Path(args[-1]).write_bytes(b"partial")
        raise KeyboardInterrupt

    monkeypatch.setattr(dd, "run_external", interrupted)
    with pytest.raises(KeyboardInterrupt):
        generate(tmp_path, [])
    assert list((tmp_path / folder).iterdir()) == [] and list(work_root.iterdir()) == []

    monkeypatch.setattr(dd, "run_external", lambda args, **kwargs: Path(args[-1]).write_bytes(b"done"))
    generate(tmp_path, new := [])
    assert (tmp_path / folder / file_name).read_bytes() == b"done" and len(new) == 1
    assert list(work_root.iterdir()) == []


def _interrupt_move_across_drives(tmp_path, monkeypatch):
    _only_variant(monkeypatch, "GENERATED_VIDEO", "h264_aac.mp4")
    monkeypatch.setattr(dd, "run_external", lambda args, **kwargs: Path(args[-1]).write_bytes(b"x" * 4096))

    def cross_drive(src, dst):
        raise OSError(errno.EXDEV, "cross-device link")

    def interrupted_copy(fsrc, fdst, length=0):
        fdst.write(fsrc.read(1024))
        raise KeyboardInterrupt

    real_copy = shutil._copyfileobj_readinto
    monkeypatch.setattr(os, "rename", cross_drive)
    monkeypatch.setattr(shutil, "_copyfileobj_readinto", interrupted_copy)
    with pytest.raises(KeyboardInterrupt):
        dd.generate_videos(tmp_path, [])
    monkeypatch.setattr(shutil, "_copyfileobj_readinto", real_copy)
    assert not (tmp_path / "video/generated/h264_aac.mp4").exists()


def test_move_interrupted_across_drives_is_regenerated(tmp_path, monkeypatch, work_root):
    _interrupt_move_across_drives(tmp_path, monkeypatch)
    monkeypatch.setattr(dd, "run_external", lambda args, **kwargs: Path(args[-1]).write_bytes(b"done"))
    dd.generate_videos(tmp_path, new := [])
    gen = tmp_path / "video/generated"
    assert [p.name for p in gen.iterdir()] == ["h264_aac.mp4"] and (gen / "h264_aac.mp4").read_bytes() == b"done"
    assert [e["path"] for e in new] == ["video/generated/h264_aac.mp4"]


def test_clean_removes_a_move_interrupted_across_drives(tmp_path, monkeypatch, work_root):
    _interrupt_move_across_drives(tmp_path, monkeypatch)
    dd.cmd_clean(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["work"]


def test_failure_reason_is_the_last_stderr_line(tmp_path, monkeypatch, capsys, work_root):
    _only_variant(monkeypatch, "GENERATED_VIDEO", "h264_aac.mp4")

    def failing(args, **kwargs):
        raise subprocess.CalledProcessError(1, ["ffmpeg"], stderr=b"first\n\nUnknown encoder 'x'\n\n")

    monkeypatch.setattr(dd, "run_external", failing)
    dd.generate_videos(tmp_path, new := [])
    assert "FAIL (h264_aac.mp4): Unknown encoder 'x'" in capsys.readouterr().out and new == []


def test_failed_rotation_remux_leaves_nothing(tmp_path, monkeypatch, capsys, work_root):
    _only_variant(monkeypatch, "GENERATED_VIDEO", "h264_rotate90.mp4")
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if "-display_rotation:v:0" in args:
            raise RuntimeError("remux failed")
        Path(args[-1]).write_bytes(b"encoded")

    monkeypatch.setattr(dd, "run_external", run)
    dd.generate_videos(tmp_path, new := [])
    assert len(calls) == 2 and "FAIL (h264_rotate90.mp4): remux failed" in capsys.readouterr().out
    assert new == [] and list((tmp_path / "video/generated").iterdir()) == [] and list(work_root.iterdir()) == []


def test_status_counts_coco_images_beside_the_manifest(tmp_path, monkeypatch, capsys):
    val = tmp_path / "coco" / "val2017"
    val.mkdir(parents=True)
    for name in ("a.jpg", "b.JPG", "notes.txt"):
        (val / name).write_bytes(b"x")
    (tmp_path / "coco" / "val2017.zip").write_bytes(b"zip")
    monkeypatch.setattr(sys, "argv", ["dataset_downloader.py", "--dest", str(tmp_path), "status"])
    dd.main()
    out = capsys.readouterr().out
    assert "Total       : 2 files (0 managed + 2 COCO)" in out
    assert "coco/val2017: 2 files (manual)" in out


@pytest.mark.parametrize(("duration", "start"), [(None, 20), (88.0, 20), (40.96, 20), (14.0, 8), (3.8, 0)])
def test_clip_is_cut_as_far_in_as_the_video_allows(duration, start):
    assert dd.clip_start(duration) == start
