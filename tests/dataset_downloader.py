"""
Dataset downloader for visual debugging and stress testing.

Downloads/generates sample files from permissive-license sources.
Files are tracked by manifest.json for idempotent downloads and clean removal.

Every real file is pinned by URL, SHA-256 and size; a mismatch is discarded. Photos are resized by
Commons, so the SHA-1 and license of their original are checked instead.

Sources:
  Images    -- Lorem Picsum (Unsplash License, free for any use)
  Animated  -- Programmatically generated GIF / APNG / animated WebP
  Videos    -- Blender Sintel trailer (CC BY 3.0) and ffmpeg-generated variants
  Audio     -- LibriVox (PD), Wikimedia Commons (CC0 / CC BY / CC BY-SA), Sintel soundtrack,
               LibriSpeech dev-clean (CC BY 4.0, large only), and ffmpeg-generated tones
  Archives  -- Generated zip files built from the local samples
  Photos    -- Wikimedia Commons, Category:Images from Unsplash (CC0), listed in sample_photos.json, and CC0 videos
               listed there too, fetched as Commons' 1080p version and cut by ffmpeg to a few seconds for the wiki
  COCO      -- Manual download detection (.sample/coco/), local large-scale testing only: each photo has its
               own Flickr license, so screenshots and help pages use the Commons photos

Presets:
  minimal   -- Quick setup for CI / fast iteration (30 images, 2 videos, 5 animated, generated videos, audio, archives)
  standard  -- Normal development (200 images, 4 videos, 30 animated, photos, generated videos, audio, archives)
  large     -- Comprehensive visual testing (993 images, 4 videos, 100 animated, photos, generated videos, audio + LibriSpeech, archives)

Usage:
    python tests/dataset_downloader.py download [--preset standard] [--images N] [--videos N] [--animated N] [--no-photos] [--no-generated-video] [--no-audio] [--no-archive]
    python tests/dataset_downloader.py clean   [--dest PATH]
    python tests/dataset_downloader.py status  [--dest PATH]
"""

import argparse
import hashlib
import io
import json
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, NamedTuple
from urllib.parse import quote, urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wafer.core.common.atomic_file import write_text_atomic
from wafer.core.common.downloader import safe_download
from wafer.core.platform.process import run_external

DEFAULT_DEST = PROJECT_ROOT / ".sample"
MANIFEST_NAME = "manifest.json"
PARTIAL_SUFFIX = ".part"

ALLOWED_HOSTS = (
    "picsum.photos",
    "download.blender.org",
    "archive.org",
    "commons.wikimedia.org",
    "thumb.wikimedia.org",
    "upload.wikimedia.org",
    "www.openslr.org",
)
USER_AGENT = "wafer-sample-downloader/1.0 (https://github.com/openkai0419/Wafer)"
RATE_LIMIT_CODES = (429, 503)
RATE_LIMIT_RETRIES = 3
RATE_LIMIT_DEFAULT_WAIT = 5
RATE_LIMIT_MAX_WAIT = 60

PRESETS = {
    "minimal": {"images": 30, "videos": 2, "animated": 5, "photos": False, "generated_video": True, "audio": True, "archive": True, "librispeech": False},
    "standard": {"images": 200, "videos": 4, "animated": 30, "photos": True, "generated_video": True, "audio": True, "archive": True, "librispeech": False},
    "large": {"images": 993, "videos": 4, "animated": 100, "photos": True, "generated_video": True, "audio": True, "archive": True, "librispeech": True},
}


class PinnedFile(NamedTuple):
    name: str
    url: str
    sha256: str
    size: int
    license: str
    credit: str
    type: str


class CommonsPhoto(NamedTuple):
    name: str
    title: str
    page_id: int
    sha1: str
    credit: str

    @property
    def category(self) -> str:
        return PurePosixPath(self.name).parent.name

    @property
    def page_url(self) -> str:
        return "https://commons.wikimedia.org/wiki/" + quote(self.title.replace(" ", "_"), safe=":/(),")


COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_BATCH = 50
PHOTO_LIST = Path(__file__).with_name("sample_photos.json")
PHOTO_WIDTH = 1920
PHOTO_MAX_BYTES = 8 * 1024 * 1024
VIDEO_SUFFIX = ".mp4"
VIDEO_TRANSCODE = "1080p.vp9.webm"
VIDEO_WIDTH = 1920
VIDEO_MAX_BYTES = 200 * 1024 * 1024
CLIP_START_SECONDS = 20
CLIP_SECONDS = 6

_IMAGE_SIZES = [
    (640, 480),
    (800, 600),
    (1024, 768),
    (1280, 720),
    (1920, 1080),
    (2560, 1440),
]

_IMAGE_FORMATS = ["jpg", "webp", "png"]

_SINTEL = "https://download.blender.org/durian/trailer/"
_SINTEL_CREDIT = "Blender Foundation | durian.blender.org"

VIDEO_FILES = (
    PinnedFile("video/sintel_trailer-480p.mp4", _SINTEL + "sintel_trailer-480p.mp4", "b670602fa00934ca27c4351bb0efe7ea7a07fae57284e44226025eeed7c51254", 4372373, "CC BY 3.0", _SINTEL_CREDIT, "video"),
    PinnedFile(
        "video/Sintel_Trailer.480p.DivX_Plus_HD.mkv",
        _SINTEL + "Sintel_Trailer.480p.DivX_Plus_HD.mkv",
        "8331fbd17c0b552a6b2c590275e0ec0b0c7dcaac0e35ce8dfbd29094564a6c85",
        7420639,
        "CC BY 3.0",
        _SINTEL_CREDIT,
        "video",
    ),
    PinnedFile("video/sintel_trailer-720p.mp4", _SINTEL + "sintel_trailer-720p.mp4", "cb0fe73fc0a7d543459996c0cdab730997e6eac1013d3ede18796f777cb7f273", 7608204, "CC BY 3.0", _SINTEL_CREDIT, "video"),
    PinnedFile(
        "video/sintel_trailer-1080p.mp4", _SINTEL + "sintel_trailer-1080p.mp4", "34bbd52a4b89fdf63c8ace50b268da26653a59508288100cd3c23de276db7931", 14621544, "CC BY 3.0", _SINTEL_CREDIT, "video"
    ),
)

_LIBRIVOX = "https://archive.org/download/ss076_1812_librivox/"
_LIBRIVOX_CREDIT = "LibriVox | Short Story Collection Vol 076 | archive.org/details/ss076_1812_librivox"
_COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"

REAL_AUDIO_FILES = (
    PinnedFile(
        "audio/real/librivox_four_reformers_64kb.mp3",
        _LIBRIVOX + "ss076_07__64kb.mp3",
        "5c009f55cdb083488e4fbe4066d8dab86eb7226997f476e3214e1ca162a3e2d2",
        757498,
        "Public Domain Mark 1.0",
        "Robert Louis Stevenson, The Four Reformers | " + _LIBRIVOX_CREDIT,
        "audio",
    ),
    PinnedFile(
        "audio/real/librivox_four_reformers.ogg",
        _LIBRIVOX + "ss076_07_.ogg",
        "dfda94b7481105a91646b674863722a8f848578d03524ccd5226208a8d75c26c",
        768385,
        "Public Domain Mark 1.0",
        "Robert Louis Stevenson, The Four Reformers | " + _LIBRIVOX_CREDIT,
        "audio",
    ),
    PinnedFile(
        "audio/real/librivox_two_prisoners_vbr.mp3",
        _LIBRIVOX + "ss076_19_.mp3",
        "dd59644dbdcf566e6b77c188ce32ab8cfb1cea8f0a44a23f5b36fe7e85ad1190",
        1017374,
        "Public Domain Mark 1.0",
        "Carolyn Wells, The Two Prisoners | " + _LIBRIVOX_CREDIT,
        "audio",
    ),
    PinnedFile(
        "audio/real/commons_rm_la_madrazza.flac",
        _COMMONS + "7/77/Rm-sursilv-la_madrazza.flac",
        "11e443bdf965ccf317c528272f312907f0812784f3015dd80829af4656d5489c",
        40177,
        "CC0 1.0",
        "Erwin Ardüser | commons.wikimedia.org/wiki/File:Rm-sursilv-la_madrazza.flac",
        "audio",
    ),
    PinnedFile(
        "audio/real/commons_klokroti.wav",
        _COMMONS + "5/59/Klokroti.wav",
        "dc698732e7d249c257f1dd13865ef7e371d8883f9dd38d0888cd0ee0e169d43f",
        64044,
        "CC BY-SA 4.0",
        "Luce VERGNEAUX | commons.wikimedia.org/wiki/File:Klokroti.wav",
        "audio",
    ),
    PinnedFile(
        "audio/real/commons_de_hukas.ogg",
        _COMMONS + "4/45/De-Hukas.ogg",
        "f8d96b48af16366716633f44949eb52b5cb5727f2c305601ff47a6da45714839",
        17483,
        "CC BY-SA 4.0",
        "Jeuwre | commons.wikimedia.org/wiki/File:De-Hukas.ogg",
        "audio",
    ),
    PinnedFile(
        "audio/real/commons_schumann_quartet_var3.opus",
        _COMMONS + "1/11/Schumann_-_Piano_Quartet_-_III._Var3.opus",
        "6a16ed52c1d01e256e1a72f7b50d3a1bfdd283fcbd1bb44150ef78b075df9938",
        654449,
        "CC BY 3.0",
        "TOWMOO | commons.wikimedia.org/wiki/File:Schumann_-_Piano_Quartet_-_III._Var3.opus",
        "audio",
    ),
    PinnedFile(
        "audio/real/commons_lb_job.mp3",
        _COMMONS + "f/fc/Lb-job1.mp3",
        "6366e6a670ef7ec44de7ade2ea9331ae551036068dfa21da1ff18504cbe1e055",
        49380,
        "CC0 1.0",
        "Lëtzebuerger Online Dictionnaire | commons.wikimedia.org/wiki/File:Lb-job1.mp3",
        "audio",
    ),
)

LIBRISPEECH = PinnedFile(
    "audio/real/librispeech/dev-clean.tar.gz",
    "https://www.openslr.org/resources/12/dev-clean.tar.gz",
    "76f87d090650617fca0cac8f88b9416e0ebf80350acb97b343a85fa903728ab3",
    337926286,
    "CC BY 4.0",
    "LibriSpeech (Panayotov et al.) | openslr.org/12",
    "audio",
)
LIBRISPEECH_DIR = "audio/real/librispeech"
LIBRISPEECH_SUFFIXES = (".flac", ".txt")
OWNED_FOLDERS = ("image", "photos", "video", "animated", "archive", "audio/generated", "video/generated", LIBRISPEECH_DIR, "audio/real", "audio")

ALL_PINNED = VIDEO_FILES + REAL_AUDIO_FILES + (LIBRISPEECH,)

_ANIMATED_SIZES = [
    (160, 120),
    (320, 240),
    (480, 360),
    (640, 480),
]


# ---------------------------------------------------------------------------
# Host validation
# ---------------------------------------------------------------------------


def _is_trusted_host(url: str) -> bool:
    hostname = urlparse(url).hostname
    if not hostname:
        return False
    return any(hostname == s or hostname.endswith("." + s) for s in ALLOWED_HOSTS)


# ---------------------------------------------------------------------------
# Download helper
# ---------------------------------------------------------------------------


def file_sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _download_bytes(url: str, *, timeout: int = 120) -> bytes | None:
    import requests

    if not _is_trusted_host(url):
        return None
    resp = requests.get(url, timeout=timeout, allow_redirects=True)
    if not _is_trusted_host(resp.url):
        return None
    resp.raise_for_status()
    return resp.content


# ---------------------------------------------------------------------------
# Picsum ID fetching
# ---------------------------------------------------------------------------


def _fetch_picsum_ids(dest: Path) -> list[int]:
    cache_path = dest / "_picsum_ids.json"
    if cache_path.exists():
        with open(cache_path, encoding="utf-8") as f:
            cached = json.load(f)
        if cached.get("ids"):
            return cached["ids"]

    import requests

    print("  Fetching available Picsum IDs...")
    ids: list[int] = []
    page = 1
    while True:
        r = requests.get(
            f"https://picsum.photos/v2/list?page={page}&limit=100",
            timeout=30,
        )
        if not _is_trusted_host(r.url):
            break
        data = r.json()
        if not data:
            break
        ids.extend(int(item["id"]) for item in data)
        page += 1

    if ids:
        dest.mkdir(parents=True, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump({"ids": sorted(ids), "fetched_at": datetime.now(timezone.utc).isoformat()}, f)
        print(f"  Found {len(ids)} Picsum IDs (cached)")

    return sorted(ids)


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------


def load_manifest(dest: Path | None = None) -> dict:
    if dest is None:
        dest = DEFAULT_DEST
    path = dest / MANIFEST_NAME
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"files": [], "downloaded_at": None, "dest": str(dest)}


def _save_manifest(dest: Path, manifest: dict):
    write_text_atomic(dest / MANIFEST_NAME, json.dumps(manifest, indent=2, ensure_ascii=False))


def _entry(dest: Path, file_path: Path, source: str, lic: str, ftype: str, *, sha256: str | None = None, credit: str = "") -> dict:
    return {
        "path": file_path.relative_to(dest).as_posix(),
        "source": source,
        "license": lic,
        "type": ftype,
        "sha256": sha256 or file_sha256(file_path),
        "credit": credit,
    }


def _retry_after_seconds(error: urllib.error.HTTPError) -> int:
    value = (error.headers or {}).get("Retry-After", "")
    return min(int(value), RATE_LIMIT_MAX_WAIT) if value.isdigit() else RATE_LIMIT_DEFAULT_WAIT


def retry_rate_limited(name: str, request: Callable):
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            return request()
        except urllib.error.HTTPError as e:
            if e.code not in RATE_LIMIT_CODES or attempt == RATE_LIMIT_RETRIES:
                raise
            wait = _retry_after_seconds(e)
            print(f"  WAIT {wait}s (rate limited): {name}")
            time.sleep(wait)


def _download_file(url: str, path: Path, *, max_bytes: int, expected_sha256: str | None = None) -> None:
    safe_download(url, str(path), allowed_hosts=ALLOWED_HOSTS, check_redirects=True, expected_sha256=expected_sha256, max_bytes=max_bytes, user_agent=USER_AGENT)


def fetch_pinned(dest: Path, pinned: PinnedFile, new_files: list[dict]) -> Path | None:
    path = dest / pinned.name
    if path.exists():
        if file_sha256(path) == pinned.sha256:
            print(f"  EXISTS: {pinned.name}")
            new_files.append(_pinned_entry(dest, path, pinned))
            return path
        print(f"  REPLACE (hash mismatch): {pinned.name}")
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        retry_rate_limited(pinned.name, lambda: _download_file(pinned.url, path, max_bytes=pinned.size, expected_sha256=pinned.sha256))
    except Exception as e:
        print(f"  FAIL ({pinned.name}): {e}")
        return None
    print(f"  {pinned.name}: {pinned.size / (1024 * 1024):.1f} MB")
    new_files.append(_pinned_entry(dest, path, pinned))
    return path


def _pinned_entry(dest: Path, path: Path, pinned: PinnedFile) -> dict:
    return _entry(dest, path, pinned.url, pinned.license, pinned.type, sha256=pinned.sha256, credit=pinned.credit)


# ---------------------------------------------------------------------------
# Public helpers (for test imports)
# ---------------------------------------------------------------------------


def get_sample_files(dest: Path | None = None, file_type: str | None = None) -> list[Path]:
    if dest is None:
        dest = DEFAULT_DEST
    manifest = load_manifest(dest)
    result = []
    for entry in manifest["files"]:
        if file_type and entry.get("type") != file_type:
            continue
        p = dest / entry["path"]
        if p.exists():
            result.append(p)
    return result


# ---------------------------------------------------------------------------
# Image downloader (Picsum)
# ---------------------------------------------------------------------------


def _download_images(dest: Path, count: int, new_files: list):
    from PIL import Image

    print(f"\n=== Images ({count} files) ===")
    img_dir = dest / "image"
    img_dir.mkdir(parents=True, exist_ok=True)

    all_ids = _fetch_picsum_ids(dest)
    if not all_ids:
        print("  ERROR: Could not fetch Picsum IDs")
        return

    n_sizes = len(_IMAGE_SIZES)
    n_fmts = len(_IMAGE_FORMATS)

    combos: list[tuple[int, tuple[int, int], str]] = []
    for idx, pid in enumerate(all_ids):
        size = _IMAGE_SIZES[idx % n_sizes]
        fmt = _IMAGE_FORMATS[idx % n_fmts]
        combos.append((pid, size, fmt))

    if count > len(all_ids):
        extra_needed = count - len(all_ids)
        used = set((c[0], c[1], c[2]) for c in combos)
        extra_combos: list[tuple[int, tuple[int, int], str]] = []
        for pid in all_ids:
            for size in _IMAGE_SIZES:
                for fmt in _IMAGE_FORMATS:
                    key = (pid, size, fmt)
                    if key not in used:
                        extra_combos.append(key)
        rng = random.Random(42)
        rng.shuffle(extra_combos)
        combos.extend(extra_combos[:extra_needed])

    downloaded = 0
    for pid, (w, h), fmt in combos[:count]:
        stem = f"picsum_{pid}_{w}x{h}"
        url = f"https://picsum.photos/id/{pid}/{w}/{h}"

        file_path = img_dir / f"{stem}.{fmt}"
        if file_path.exists():
            print(f"  EXISTS: {file_path.name}")
            new_files.append(_entry(dest, file_path, "picsum.photos", "Unsplash License", "image"))
            downloaded += 1
            continue
        try:
            raw = _download_bytes(url)
            if raw is None:
                continue
            if fmt == "jpg":
                file_path.write_bytes(raw)
            else:
                img = Image.open(io.BytesIO(raw))
                save_fmt = "PNG" if fmt == "png" else "WEBP"
                save_kw = {"quality": 90} if fmt == "webp" else {}
                img.save(file_path, save_fmt, **save_kw)
            size_mb = file_path.stat().st_size / (1024 * 1024)
            print(f"  {file_path.name}: {size_mb:.1f} MB")
            new_files.append(_entry(dest, file_path, "picsum.photos", "Unsplash License", "image"))
            downloaded += 1
        except Exception as e:
            print(f"  FAIL ({file_path.name}): {e}")

    print(f"  Images completed: {downloaded}/{count}")


# ---------------------------------------------------------------------------
# Photos (Wikimedia Commons, CC0)
# ---------------------------------------------------------------------------


def load_photo_list() -> list[CommonsPhoto]:
    return [CommonsPhoto(**row) for row in json.loads(PHOTO_LIST.read_text(encoding="utf-8"))]


def _fetch_photo_info(photos: list[CommonsPhoto]) -> dict[int, dict]:
    import requests

    params = {
        "action": "query",
        "format": "json",
        "formatversion": 2,
        "pageids": "|".join(str(photo.page_id) for photo in photos),
        "prop": "imageinfo",
        "iiprop": "url|size|sha1|extmetadata",
        "iiurlwidth": PHOTO_WIDTH,
        "iiextmetadatafilter": "License",
    }
    resp = requests.get(COMMONS_API, params=params, headers={"User-Agent": USER_AGENT}, timeout=120)
    if resp.status_code in RATE_LIMIT_CODES:
        raise urllib.error.HTTPError(COMMONS_API, resp.status_code, resp.reason, resp.headers, None)
    resp.raise_for_status()
    return {page["pageid"]: page["imageinfo"][0] for page in resp.json()["query"]["pages"] if page.get("imageinfo")}


def _photo_problem(photo: CommonsPhoto, info: dict | None) -> str | None:
    if info is None:
        return "no longer on Commons"
    if info["sha1"] != photo.sha1:
        return "replaced by another picture on Commons"
    if info["extmetadata"].get("License", {}).get("value") != "cc0":
        return "no longer CC0"
    return None


def _fetch_photo(path: Path, info: dict) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    retry_rate_limited(path.name, lambda: _download_file(info["thumburl"], path, max_bytes=PHOTO_MAX_BYTES))
    try:
        with Image.open(path) as image:
            image.load()
            if image.width != info["thumbwidth"]:
                raise ValueError(f"{image.width}px wide instead of {info['thumbwidth']}px")
    except Exception:
        path.unlink()
        raise


def transcode_url(original: str) -> str:
    """Commons' 1080p version of a video: the 4K originals are gigabytes, and the wiki needs a few seconds."""
    head, _, tail = original.split("?", 1)[0].partition("/wikipedia/commons/")
    return f"{head}/wikipedia/commons/transcoded/{tail}/{PurePosixPath(tail).name}.{VIDEO_TRANSCODE}"


def video_url(info: dict) -> str:
    """The original when it is no larger than 1080p (Commons makes no 1080p version of it), else the 1080p version."""
    return info["url"] if info["width"] <= VIDEO_WIDTH else transcode_url(info["url"])


def clip_start(duration: float | None) -> float:
    """Where the clip is cut from: CLIP_START_SECONDS in, earlier in a video too short for that (from its start when it is
    shorter than a clip)."""
    return CLIP_START_SECONDS if duration is None else max(0, min(CLIP_START_SECONDS, duration - CLIP_SECONDS))


def clip_args(ffmpeg: str, source: Path, out: Path, start: float = CLIP_START_SECONDS) -> list[str]:
    return [
        ffmpeg, "-v", "error", "-y", "-ss", f"{start:g}", "-i", str(source), "-t", str(CLIP_SECONDS), "-an",
        "-vf", "scale='min(1920,iw)':-2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-movflags", "+faststart", str(out),
    ]  # fmt: skip


def _fetch_video(path: Path, info: dict) -> None:
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        raise RuntimeError("ffmpeg not found (install the ffmpeg extension)")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wafer-sample-") as work:
        source, clip = Path(work) / "source", Path(work) / path.name
        retry_rate_limited(path.name, lambda: _download_file(video_url(info), source, max_bytes=VIDEO_MAX_BYTES))
        run_external(clip_args(ffmpeg, source, clip, clip_start(info.get("duration"))), timeout=600, capture_output=True, check=True)
        shutil.move(clip, path)


def _photo_entry(dest: Path, photo: CommonsPhoto) -> dict:
    path = dest / photo.name
    fetched_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat()
    kind = "video" if photo.name.endswith(VIDEO_SUFFIX) else "image"
    return _entry(dest, path, photo.page_url, "CC0 1.0", kind, credit=photo.credit) | {"category": photo.category, "fetched_at": fetched_at}


def download_photos(dest: Path, new_files: list[dict]) -> None:
    photos = load_photo_list()
    print(f"\n=== Photos ({len(photos)} files) ===")
    missing = []
    for photo in photos:
        if (dest / photo.name).exists():
            new_files.append(_photo_entry(dest, photo))
        else:
            missing.append(photo)
    print(f"  EXISTS: {len(photos) - len(missing)} photos")
    for start in range(0, len(missing), COMMONS_BATCH):
        batch = missing[start : start + COMMONS_BATCH]
        try:
            infos = retry_rate_limited("photo details", lambda: _fetch_photo_info(batch))
        except Exception as e:
            print(f"  FAIL (photo details): {e}")
            continue
        for photo in batch:
            info = infos.get(photo.page_id)
            problem = _photo_problem(photo, info)
            if problem:
                print(f"  SKIP ({photo.name}): {problem}")
                continue
            fetch = _fetch_video if photo.name.endswith(VIDEO_SUFFIX) else _fetch_photo
            try:
                fetch(dest / photo.name, info)
            except Exception as e:
                print(f"  FAIL ({photo.name}): {e}")
                continue
            print(f"  {photo.name}")
            new_files.append(_photo_entry(dest, photo))
    done = sum((dest / photo.name).exists() for photo in photos)
    print(f"  Photos completed: {done}/{len(photos)}")


# ---------------------------------------------------------------------------
# Video downloader (Blender)
# ---------------------------------------------------------------------------


def _download_videos(dest: Path, count: int, new_files: list):
    chosen = VIDEO_FILES[:count]
    print(f"\n=== Videos ({len(chosen)} files) ===")
    downloaded = sum(fetch_pinned(dest, pinned, new_files) is not None for pinned in chosen)
    print(f"  Videos completed: {downloaded}/{len(chosen)}")


# ---------------------------------------------------------------------------
# Real audio (LibriVox / Wikimedia Commons / Sintel soundtrack)
# ---------------------------------------------------------------------------


def find_ffmpeg() -> str | None:
    from extensions.ffmpeg._downloader import get_ffmpeg_path

    return get_ffmpeg_path()


def extract_blender_audio(dest: Path, ffmpeg: str, new_files: list[dict]) -> None:
    sintel = next(p for p in VIDEO_FILES if p.name.endswith("sintel_trailer-480p.mp4"))
    out = dest / "audio/real/sintel_trailer.m4a"
    if out.exists():
        print(f"  EXISTS: {out.relative_to(dest).as_posix()}")
        new_files.append(_entry(dest, out, sintel.url, sintel.license, "audio", credit=sintel.credit))
        return
    source = fetch_pinned(dest, sintel, new_files)
    if source is None:
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        run_external([ffmpeg, "-v", "error", "-y", "-i", str(source), "-vn", "-c:a", "copy", str(out)], timeout=120, capture_output=True, check=True)
    except Exception as e:
        print(f"  FAIL ({out.name}): {e}")
        out.unlink(missing_ok=True)
        return
    print(f"  {out.relative_to(dest).as_posix()}: extracted")
    new_files.append(_entry(dest, out, sintel.url, sintel.license, "audio", credit=sintel.credit))


def download_real_audio(dest: Path, new_files: list[dict]) -> None:
    print(f"\n=== Real audio ({len(REAL_AUDIO_FILES) + 1} files) ===")
    for pinned in REAL_AUDIO_FILES:
        fetch_pinned(dest, pinned, new_files)
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        print("  SKIP Sintel audio: ffmpeg not found (install the ffmpeg extension)")
        return
    extract_blender_audio(dest, ffmpeg, new_files)


def _is_plain_relative(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and ":" not in name


def extract_audio_members(archive: Path, target: Path, extracted: list[Path] | None = None) -> list[Path]:
    if not hasattr(tarfile, "data_filter"):
        raise RuntimeError("Safe tar extraction needs Python 3.11.4 or later")
    extracted = [] if extracted is None else extracted
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.lower().endswith(LIBRISPEECH_SUFFIXES):
                continue
            if not _is_plain_relative(member.name):
                print(f"  SKIP unsafe member: {member.name}")
                continue
            target.mkdir(parents=True, exist_ok=True)
            try:
                tar.extract(member, target, filter="data")
            except tarfile.FilterError as e:
                print(f"  SKIP unsafe member: {member.name} ({e})")
                continue
            extracted.append(target / member.name)
    return extracted


def download_librispeech(dest: Path, new_files: list[dict]) -> None:
    print("\n=== LibriSpeech dev-clean ===")
    prefix = LIBRISPEECH_DIR + "/"
    done = [e for e in load_manifest(dest)["files"] if e["path"].startswith(prefix) and e["path"] != LIBRISPEECH.name and (dest / e["path"]).exists()]
    if done and not (dest / LIBRISPEECH.name).exists():
        print(f"  EXISTS: {LIBRISPEECH_DIR}")
        new_files.extend(done)
        return
    archive = fetch_pinned(dest, LIBRISPEECH, new_files)
    if archive is None:
        return
    extracted: list[Path] = []
    try:
        extract_audio_members(archive, dest / LIBRISPEECH_DIR, extracted)
    finally:
        new_files.extend(_entry(dest, path, LIBRISPEECH.url, LIBRISPEECH.license, "audio", credit=LIBRISPEECH.credit) for path in extracted)
    archive.unlink()
    new_files[:] = [e for e in new_files if e["path"] != LIBRISPEECH.name]
    print(f"  LibriSpeech extracted: {len(extracted)} files")


# ---------------------------------------------------------------------------
# Generated audio (ffmpeg lavfi)
# ---------------------------------------------------------------------------


class AudioVariant(NamedTuple):
    fmt: str
    channels: int
    rate: int
    seconds: float
    tags: str
    cover: bool

    @property
    def file_name(self) -> str:
        layout = {1: "mono", 2: "stereo", 6: "5.1"}[self.channels]
        cover = "_cover" if self.cover else ""
        return f"gen_{self.fmt}_{layout}_{self.rate // 1000}k_{self.seconds:g}s_tag-{self.tags}{cover}.{self.fmt}"


_ALL_RATES = frozenset({8000, 44100, 48000, 96000})
_ALL_CHANNELS = frozenset({1, 2, 6})
FORMAT_LIMITS = {
    "mp3": (frozenset({8000, 44100, 48000}), frozenset({1, 2})),
    "flac": (_ALL_RATES, _ALL_CHANNELS),
    "wav": (_ALL_RATES, _ALL_CHANNELS),
    "ogg": (_ALL_RATES, _ALL_CHANNELS),
    "m4a": (_ALL_RATES, _ALL_CHANNELS),
    "opus": (frozenset({8000, 48000}), _ALL_CHANNELS),
}
COVER_FORMATS = frozenset({"mp3", "flac", "m4a"})
AUDIO_CODECS = {"mp3": "libmp3lame", "flac": "flac", "wav": "pcm_s16le", "ogg": "libvorbis", "m4a": "aac", "opus": "libopus"}
AUDIO_TAGS = {
    "none": {},
    "en": {"title": "Sample Tone", "artist": "Wafer Sample", "album": "Generated"},
    "ja": {"title": "テスト音声", "artist": "ウェーハー", "album": "生成サンプル"},
}

GENERATED_AUDIO = (
    AudioVariant("mp3", 2, 44100, 3, "ja", True),
    AudioVariant("mp3", 1, 8000, 0.1, "none", False),
    AudioVariant("mp3", 2, 48000, 3, "none", False),
    AudioVariant("mp3", 2, 44100, 600, "en", False),
    AudioVariant("flac", 2, 44100, 3, "ja", True),
    AudioVariant("flac", 6, 96000, 3, "en", False),
    AudioVariant("flac", 1, 8000, 0.1, "none", False),
    AudioVariant("wav", 2, 44100, 3, "en", False),
    AudioVariant("wav", 6, 48000, 3, "none", False),
    AudioVariant("wav", 1, 96000, 0.1, "ja", False),
    AudioVariant("ogg", 2, 44100, 3, "ja", False),
    AudioVariant("ogg", 6, 48000, 3, "en", False),
    AudioVariant("ogg", 1, 8000, 0.1, "none", False),
    AudioVariant("m4a", 2, 44100, 3, "ja", True),
    AudioVariant("m4a", 6, 48000, 3, "en", False),
    AudioVariant("m4a", 1, 96000, 0.1, "none", False),
    AudioVariant("opus", 2, 48000, 3, "ja", False),
    AudioVariant("opus", 6, 48000, 3, "en", False),
    AudioVariant("opus", 1, 8000, 0.1, "none", False),
)


def ffmpeg_audio_args(ffmpeg: str, variant: AudioVariant, cover: Path | None, out: Path) -> list[str]:
    args = [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={variant.rate}:duration={variant.seconds:g}"]
    if variant.cover and cover is not None:
        args += ["-i", str(cover), "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v:0", "attached_pic"]
    args += ["-ac", str(variant.channels), "-ar", str(variant.rate), "-c:a", AUDIO_CODECS[variant.fmt]]
    if variant.fmt == "opus" and variant.channels > 2:
        args += ["-mapping_family", "1"]
    if variant.fmt == "mp3":
        args += ["-id3v2_version", "3"]
    for key, value in AUDIO_TAGS[variant.tags].items():
        args += ["-metadata", f"{key}={value}"]
    return args + [str(out)]


def _write_cover(path: Path) -> Path:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (300, 300), (40, 60, 120))
    ImageDraw.Draw(img).ellipse([60, 60, 240, 240], fill=(230, 180, 60))
    img.save(path, "PNG")
    return path


def _failure_reason(error: Exception) -> str:
    if isinstance(error, subprocess.CalledProcessError) and error.stderr:
        stderr = error.stderr.decode("utf-8", errors="replace") if isinstance(error.stderr, bytes) else error.stderr
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        if lines:
            return lines[-1]
    return str(error)


def _generate_with_ffmpeg(dest: Path, out: Path, ftype: str, commands: Callable[[Path], list[list[str]]], timeout: int, new_files: list[dict]) -> None:
    partial = out.with_name(out.name + PARTIAL_SUFFIX)
    partial.unlink(missing_ok=True)
    if out.exists():
        print(f"  EXISTS: {out.name}")
    else:
        with tempfile.TemporaryDirectory(prefix="wafer-sample-") as work:
            try:
                for command in commands(Path(work)):
                    run_external(command, timeout=timeout, capture_output=True, check=True)
            except Exception as e:
                print(f"  FAIL ({out.name}): {_failure_reason(e)}")
                return
            shutil.move(Path(work) / out.name, partial)
        os.replace(partial, out)
        print(f"  {out.name}: {out.stat().st_size / 1024:.0f} KB")
    new_files.append(_entry(dest, out, "generated", "N/A", ftype))


def generate_audio(dest: Path, new_files: list[dict]) -> None:
    print(f"\n=== Generated audio ({len(GENERATED_AUDIO)} files) ===")
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        print("  SKIP audio generation: ffmpeg not found (install the ffmpeg extension)")
        return
    out_dir = dest / "audio/generated"
    out_dir.mkdir(parents=True, exist_ok=True)
    for variant in GENERATED_AUDIO:

        def commands(work: Path, variant=variant) -> list[list[str]]:
            return [ffmpeg_audio_args(ffmpeg, variant, _write_cover(work / "_cover.png") if variant.cover else None, work / variant.file_name)]

        _generate_with_ffmpeg(dest, out_dir / variant.file_name, "audio", commands, 300, new_files)


# ---------------------------------------------------------------------------
# Generated video (ffmpeg lavfi)
# ---------------------------------------------------------------------------


class VideoVariant(NamedTuple):
    file_name: str
    video: tuple[str, ...]
    audio: tuple[str, ...]
    size: str = "640x360"
    fps: int = 30
    seconds: float = 5
    extra: tuple[str, ...] = ()
    audio_tracks: int = 1
    subtitles: bool = False
    video_filter: str = ""
    rotation: int = 0


H264 = ("-c:v", "libx264", "-pix_fmt", "yuv420p")
H264_FAST = H264 + ("-preset", "ultrafast", "-crf", "40")
H264_10BIT = ("-c:v", "libx264", "-pix_fmt", "yuv420p10le")
HEVC = ("-c:v", "libx265", "-pix_fmt", "yuv420p", "-tag:v", "hvc1")
HEVC_10BIT = ("-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1")
AAC = ("-c:a", "aac")
FASTSTART = ("-movflags", "+faststart")
JA_TAGS = ("-metadata", "title=テスト動画", "-metadata", "comment=日本語のコメント")

GENERATED_VIDEO = (
    VideoVariant("h264_aac.mp4", H264, AAC, extra=FASTSTART),
    VideoVariant("hevc_aac.mp4", HEVC, AAC, extra=FASTSTART),
    VideoVariant("av1_aac.mp4", ("-c:v", "libaom-av1", "-cpu-used", "8", "-row-mt", "1", "-pix_fmt", "yuv420p"), AAC, extra=FASTSTART),
    VideoVariant("vp9_opus.webm", ("-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p"), ("-c:a", "libopus")),
    VideoVariant("vp8_vorbis.webm", ("-c:v", "libvpx", "-pix_fmt", "yuv420p"), ("-c:a", "libvorbis")),
    VideoVariant("h264_flac_2audio_srt.mkv", H264, ("-c:a", "flac"), audio_tracks=2, subtitles=True, extra=("-c:s", "srt")),
    VideoVariant("prores_pcm.mov", ("-c:v", "prores_ks"), ("-c:a", "pcm_s16le"), size="320x240", seconds=2),
    VideoVariant("xvid_mp3.avi", ("-c:v", "libxvid"), ("-c:a", "libmp3lame")),
    VideoVariant("wmv8_wma2.wmv", ("-c:v", "wmv2"), ("-c:a", "wmav2")),
    VideoVariant("flv1_mp3.flv", ("-c:v", "flv"), ("-c:a", "libmp3lame", "-ar", "44100")),
    VideoVariant("h264_aac.m4v", H264, AAC),
    VideoVariant("h264_aac.ts", H264, AAC),
    VideoVariant("mpeg1_mp2.mpg", ("-c:v", "mpeg1video"), ("-c:a", "mp2")),
    VideoVariant("mpeg2_mp2.mpeg", ("-c:v", "mpeg2video"), ("-c:a", "mp2")),
    VideoVariant("h264_no_audio.mp4", H264, (), extra=FASTSTART),
    VideoVariant("aac_only.mp4", (), AAC, extra=FASTSTART),
    VideoVariant("h264_rotate90.mp4", H264, AAC, rotation=90),
    VideoVariant("h264_portrait_360x640.mp4", H264, AAC, size="360x640", extra=FASTSTART),
    VideoVariant("hevc_10bit.mp4", HEVC_10BIT, AAC, extra=FASTSTART),
    VideoVariant("h264_10bit.mp4", H264_10BIT, AAC, extra=FASTSTART),
    VideoVariant("vp9_alpha.webm", ("-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0"), (), video_filter="format=yuva420p,colorchannelmixer=aa=0.5"),
    VideoVariant("h264_vfr.mp4", H264, AAC, video_filter="select='lt(t,0.5)+not(mod(n,3))'", extra=("-fps_mode", "vfr")),
    VideoVariant("h264_120fps.mp4", H264, AAC, fps=120, seconds=2, extra=FASTSTART),
    VideoVariant("h264_1frame.mp4", H264, (), extra=("-frames:v", "1") + FASTSTART),
    VideoVariant("h264_10min_160x90.mp4", H264_FAST, ("-c:a", "aac", "-b:a", "32k"), size="160x90", fps=15, seconds=600, extra=FASTSTART),
    VideoVariant("h264_4k.mp4", H264_FAST, AAC, size="3840x2160", seconds=3, extra=FASTSTART),
    VideoVariant("h264_642x362.mp4", H264, AAC, size="642x362", extra=FASTSTART),
    VideoVariant("h264_tags_ja.mp4", H264, AAC, extra=JA_TAGS + FASTSTART),
    VideoVariant("日本語 名前 #1 100%.mp4", H264, AAC, extra=FASTSTART),
    VideoVariant("H264_UPPER.MP4", H264, AAC, extra=FASTSTART),
    VideoVariant("h264_moov_at_end.mp4", H264, AAC),
)

BROKEN_VIDEO: dict[str, tuple[str | None, Callable[[bytes], bytes]]] = {
    "broken_truncated.mp4": ("h264_moov_at_end.mp4", lambda data: data[: len(data) // 2]),
    "broken_empty.mp4": (None, lambda data: b""),
    "broken_text.mp4": (None, lambda data: b"not a video\n"),
    "broken_mkv_as.mp4": ("h264_flac_2audio_srt.mkv", lambda data: data),
}


def ffmpeg_video_args(ffmpeg: str, variant: VideoVariant, subtitle: Path | None, out: Path) -> list[str]:
    args = [ffmpeg, "-v", "error", "-y"]
    inputs = 0
    if variant.video:
        args += ["-f", "lavfi", "-i", f"testsrc2=size={variant.size}:rate={variant.fps}:duration={variant.seconds:g}"]
        inputs += 1
    if variant.audio:
        for track in range(1, variant.audio_tracks + 1):
            args += ["-f", "lavfi", "-i", f"sine=frequency={440 * track}:sample_rate=48000:duration={variant.seconds:g}"]
        inputs += variant.audio_tracks
    if variant.subtitles and subtitle is not None:
        args += ["-i", str(subtitle)]
        inputs += 1
    for index in range(inputs):
        args += ["-map", str(index)]
    if variant.video_filter:
        args += ["-vf", variant.video_filter]
    return args + [*variant.video, *variant.audio, *variant.extra, str(out)]


def _write_subtitle(path: Path) -> Path:
    path.write_text("1\n00:00:00,000 --> 00:00:00,500\nHello\n\n2\n00:00:00,500 --> 00:00:01,000\nこんにちは\n", encoding="utf-8")
    return path


def generate_videos(dest: Path, new_files: list[dict]) -> None:
    print(f"\n=== Generated video ({len(GENERATED_VIDEO) + len(BROKEN_VIDEO)} files) ===")
    ffmpeg = find_ffmpeg()
    if ffmpeg is None:
        print("  SKIP video generation: ffmpeg not found (install the ffmpeg extension)")
        return
    out_dir = dest / "video/generated"
    out_dir.mkdir(parents=True, exist_ok=True)
    for variant in GENERATED_VIDEO:

        def commands(work: Path, variant=variant) -> list[list[str]]:
            subtitle = _write_subtitle(work / "_subtitle.srt") if variant.subtitles else None
            if not variant.rotation:
                return [ffmpeg_video_args(ffmpeg, variant, subtitle, work / variant.file_name)]
            encoded = work / f"_rotation_source{Path(variant.file_name).suffix}"
            remux = [ffmpeg, "-v", "error", "-y", "-display_rotation:v:0", str(variant.rotation), "-i", str(encoded), "-c", "copy", str(work / variant.file_name)]
            return [ffmpeg_video_args(ffmpeg, variant, subtitle, encoded), remux]

        _generate_with_ffmpeg(dest, out_dir / variant.file_name, "video", commands, 600, new_files)
    for name, (source_name, make) in BROKEN_VIDEO.items():
        out = out_dir / name
        if out.exists():
            print(f"  EXISTS: {name}")
        else:
            source = out_dir / source_name if source_name else None
            if source is not None and not source.exists():
                print(f"  SKIP {name}: {source_name} missing")
                continue
            out.write_bytes(make(source.read_bytes() if source else b""))
            print(f"  {name}: {out.stat().st_size / 1024:.0f} KB")
        new_files.append(_entry(dest, out, "generated", "N/A", "video"))


# ---------------------------------------------------------------------------
# Generated zip archives
# ---------------------------------------------------------------------------

ARCHIVE_NAMES = (
    "stored.zip",
    "deflated.zip",
    "folders_mixed.zip",
    "names_utf8.zip",
    "names_cp932.zip",
    "nested.zip",
    "encrypted_flag.zip",
    "empty.zip",
    "truncated.zip",
    "many_1000.zip",
)
_ZIP_DATE = (2024, 1, 1, 0, 0, 0)
_ARCHIVE_SOURCE_LIMIT = 2 * 1024 * 1024


class Cp932ZipInfo(zipfile.ZipInfo):
    def _encodeFilenameFlags(self):
        return self.filename.encode("cp932"), self.flag_bits & ~0x800


def _png_bytes(seed: int, size: int = 64) -> bytes:
    from PIL import Image

    img = Image.new("RGB", (size, size), (seed * 37 % 256, seed * 11 % 256, seed % 256))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _archive_payloads(dest: Path) -> list[tuple[str, str, bytes]]:
    payloads = [("images", f"generated_{i}.png", _png_bytes(i + 1)) for i in range(2)]
    picked: set[str] = set()
    for entry in load_manifest(dest)["files"]:
        kind = entry.get("type")
        if kind not in ("image", "animated", "audio") or kind in picked:
            continue
        if kind == "audio" and entry.get("source") != "generated":
            continue
        path = dest / entry["path"]
        if path.exists() and path.stat().st_size <= _ARCHIVE_SOURCE_LIMIT:
            payloads.append((kind, path.name, path.read_bytes()))
            picked.add(kind)
    return payloads


def _zip_bytes(members: list[tuple[str, bytes]], compression: int = zipfile.ZIP_DEFLATED, info_class=zipfile.ZipInfo) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members:
            zf.writestr(info_class(name, date_time=_ZIP_DATE), data, compress_type=compression)
    return buf.getvalue()


def _set_encrypted_flag(data: bytes) -> bytes:
    out = bytearray(data)
    eocd = out.rfind(b"PK\x05\x06")
    count, _, cd_offset = struct.unpack_from("<HII", out, eocd + 10)
    pos = cd_offset
    for _ in range(count):
        (flags,) = struct.unpack_from("<H", out, pos + 8)
        struct.pack_into("<H", out, pos + 8, flags | 0x1)
        name_len, extra_len, comment_len = struct.unpack_from("<HHH", out, pos + 28)
        (local,) = struct.unpack_from("<I", out, pos + 42)
        (local_flags,) = struct.unpack_from("<H", out, local + 6)
        struct.pack_into("<H", out, local + 6, local_flags | 0x1)
        pos += 46 + name_len + extra_len + comment_len
    return bytes(out)


def _build_archives(payloads: list[tuple[str, str, bytes]]) -> dict[str, bytes]:
    flat = [(name, data) for _, name, data in payloads]
    deflated = _zip_bytes(flat)
    pngs = [data for kind, _, data in payloads if kind == "images"]
    japanese = [(f"画像/サンプル_{i:02d}.png", data) for i, data in enumerate(pngs, 1)]
    japanese += [(f"音声/テスト音声{Path(name).suffix}", data) for kind, name, data in payloads if kind == "audio"]
    return {
        "stored.zip": _zip_bytes(flat, zipfile.ZIP_STORED),
        "deflated.zip": deflated,
        "folders_mixed.zip": _zip_bytes([(f"{kind}/{name}", data) for kind, name, data in payloads]),
        "names_utf8.zip": _zip_bytes(japanese),
        "names_cp932.zip": _zip_bytes(japanese, info_class=Cp932ZipInfo),
        "nested.zip": _zip_bytes([("inner/deflated.zip", deflated), flat[0]]),
        "encrypted_flag.zip": _set_encrypted_flag(deflated),
        "empty.zip": _zip_bytes([]),
        "truncated.zip": deflated[: len(deflated) // 2],
        "many_1000.zip": _zip_bytes([(f"many/{i:04d}.png", _png_bytes(i, 8)) for i in range(1000)], zipfile.ZIP_STORED),
    }


def generate_archives(dest: Path, new_files: list[dict]) -> None:
    print(f"\n=== Archives ({len(ARCHIVE_NAMES)} files, generated) ===")
    out_dir = dest / "archive"
    missing = [name for name in ARCHIVE_NAMES if not (out_dir / name).exists()]
    archives = _build_archives(_archive_payloads(dest)) if missing else {}
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ARCHIVE_NAMES:
        path = out_dir / name
        if name in missing:
            path.write_bytes(archives[name])
            print(f"  {name}: {path.stat().st_size / 1024:.0f} KB")
        else:
            print(f"  EXISTS: {name}")
        new_files.append(_entry(dest, path, "generated", "N/A", "archive"))


# ---------------------------------------------------------------------------
# Animated image generator
# ---------------------------------------------------------------------------


def _generate_animated_gif(path: Path, w: int, h: int, n_frames: int, seed: int):
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    frames: list[Image.Image] = []

    bg_r, bg_g, bg_b = rng.randint(20, 80), rng.randint(20, 80), rng.randint(20, 80)
    shape_colors = [(rng.randint(100, 255), rng.randint(100, 255), rng.randint(100, 255)) for _ in range(3)]
    shapes = []
    for color in shape_colors:
        cx, cy = rng.randint(0, w), rng.randint(0, h)
        dx, dy = rng.randint(-8, 8), rng.randint(-8, 8)
        radius = rng.randint(min(w, h) // 10, min(w, h) // 4)
        shapes.append((cx, cy, dx, dy, radius, color))

    for frame_i in range(n_frames):
        img = Image.new("RGB", (w, h), (bg_r, bg_g, bg_b))
        draw = ImageDraw.Draw(img)
        for j, (cx, cy, dx, dy, radius, color) in enumerate(shapes):
            x = (cx + dx * frame_i) % w
            y = (cy + dy * frame_i) % h
            draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=color)
        frames.append(img)

    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=80,
        loop=0,
        optimize=False,
    )


def _generate_apng(path: Path, w: int, h: int, n_frames: int, seed: int):
    rng = random.Random(seed)

    def _make_frame_rgba(frame_i: int) -> bytes:
        pixels = bytearray(w * h * 4)
        for y_pos in range(h):
            for x_pos in range(w):
                offset = (y_pos * w + x_pos) * 4
                t = frame_i / max(n_frames - 1, 1)
                r_val = int(127 + 127 * math.sin(2 * math.pi * (x_pos / w + t)))
                g_val = int(127 + 127 * math.sin(2 * math.pi * (y_pos / h + t * 0.7)))
                b_val = int(127 + 127 * math.sin(2 * math.pi * ((x_pos + y_pos) / (w + h) + t * 1.3)))
                pixels[offset] = r_val & 0xFF
                pixels[offset + 1] = g_val & 0xFF
                pixels[offset + 2] = b_val & 0xFF
                pixels[offset + 3] = 255
        return bytes(pixels)

    def _make_idat(raw_data: bytes) -> bytes:
        filtered = bytearray()
        stride = w * 4
        for y_pos in range(h):
            filtered.append(0)
            filtered.extend(raw_data[y_pos * stride : (y_pos + 1) * stride])
        return zlib.compress(bytes(filtered))

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        c = chunk_type + data
        crc = zlib.crc32(c) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + c + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    actl_data = struct.pack(">II", n_frames, 0)

    chunks = [sig, _chunk(b"IHDR", ihdr_data), _chunk(b"acTL", actl_data)]

    seq_num = 0
    for i in range(n_frames):
        rgba = _make_frame_rgba(i)
        compressed = _make_idat(rgba)

        fctl_data = struct.pack(">IIIIIHHBB", seq_num, w, h, 0, 0, 80, 1000, 0, 0)
        chunks.append(_chunk(b"fcTL", fctl_data))
        seq_num += 1

        if i == 0:
            chunks.append(_chunk(b"IDAT", compressed))
        else:
            fdat_data = struct.pack(">I", seq_num) + compressed
            chunks.append(_chunk(b"fdAT", fdat_data))
            seq_num += 1

    chunks.append(_chunk(b"IEND", b""))
    path.write_bytes(b"".join(chunks))


def _generate_animated_webp(path: Path, w: int, h: int, n_frames: int, seed: int):
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    frames: list[Image.Image] = []

    for frame_i in range(n_frames):
        img = Image.new("RGBA", (w, h), (0, 0, 0, 255))
        draw = ImageDraw.Draw(img)

        stripe_w = max(w // 6, 1)
        offset = int(frame_i * stripe_w * 0.5) % (stripe_w * 2)

        for x_start in range(-offset, w + stripe_w, stripe_w * 2):
            hue_shift = (seed * 53 + frame_i * 20 + x_start) % 360
            r = int(127 + 127 * math.sin(math.radians(hue_shift)))
            g = int(127 + 127 * math.sin(math.radians(hue_shift + 120)))
            b = int(127 + 127 * math.sin(math.radians(hue_shift + 240)))
            draw.rectangle([x_start, 0, x_start + stripe_w - 1, h - 1], fill=(r, g, b, 255))

        n_circles = rng.randint(2, 5)
        for _ in range(n_circles):
            cx = rng.randint(0, w)
            cy = rng.randint(0, h)
            cr = rng.randint(5, min(w, h) // 3)
            alpha = rng.randint(100, 200)
            color = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255), alpha)
            draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=color)

        frames.append(img)

    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=80,
        loop=0,
        format="WEBP",
    )


def _generate_animated(dest: Path, count: int, new_files: list):
    print(f"\n=== Animated ({count} files, generated) ===")
    anim_dir = dest / "animated"
    anim_dir.mkdir(parents=True, exist_ok=True)

    formats = ["gif", "apng", "webp"]
    frame_counts = [4, 8, 12, 16, 24]
    generated = 0

    for i in range(count):
        fmt = formats[i % len(formats)]
        w, h = _ANIMATED_SIZES[i % len(_ANIMATED_SIZES)]
        n_frames = frame_counts[i % len(frame_counts)]
        seed = i * 7 + 13

        ext = fmt if fmt != "apng" else "png"
        name = f"anim_{i:04d}_{w}x{h}_{n_frames}f.{ext}"
        file_path = anim_dir / name

        if file_path.exists():
            print(f"  EXISTS: {name}")
            new_files.append(_entry(dest, file_path, "generated", "N/A", "animated"))
            generated += 1
            continue

        try:
            if fmt == "gif":
                _generate_animated_gif(file_path, w, h, n_frames, seed)
            elif fmt == "apng":
                _generate_apng(file_path, w, h, n_frames, seed)
            elif fmt == "webp":
                _generate_animated_webp(file_path, w, h, n_frames, seed)

            size_kb = file_path.stat().st_size / 1024
            print(f"  {name}: {size_kb:.0f} KB")
            new_files.append(_entry(dest, file_path, "generated", "N/A", "animated"))
            generated += 1
        except Exception as e:
            print(f"  FAIL ({name}): {e}")

    print(f"  Animated completed: {generated}/{count}")


# ---------------------------------------------------------------------------
# COCO detection (manual download)
# ---------------------------------------------------------------------------


def _detect_coco(dest: Path) -> dict[str, int]:
    coco_dir = dest / "coco"
    result: dict[str, int] = {}
    if not coco_dir.exists():
        return result
    for sub in sorted(coco_dir.iterdir()):
        if sub.is_dir():
            count = sum(1 for f in sub.iterdir() if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png"))
            if count:
                result[sub.name] = count
    return result


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

_TYPE_HANDLERS = {
    "images": _download_images,
    "videos": _download_videos,
    "animated": _generate_animated,
}


def cmd_download(dest: Path, counts: dict[str, int]):
    print(f"Destination : {dest}")
    for t, c in counts.items():
        print(f"  {t:10s}: {c}")

    known = {e["path"] for e in load_manifest(dest)["files"]}
    new_files: list[dict] = []
    try:
        for t in ("images", "videos", "animated"):
            c = counts.get(t, 0)
            if c <= 0:
                continue
            handler = _TYPE_HANDLERS.get(t)
            if handler:
                handler(dest, c, new_files)

        if counts.get("photos"):
            download_photos(dest, new_files)
        if counts.get("generated_video"):
            generate_videos(dest, new_files)
        if counts.get("audio"):
            download_real_audio(dest, new_files)
            if counts.get("librispeech"):
                download_librispeech(dest, new_files)
            generate_audio(dest, new_files)
        _record(dest, new_files)

        if counts.get("archive"):
            generate_archives(dest, new_files)
    finally:
        manifest = _record(dest, new_files)

    added = {e["path"] for e in manifest["files"]} - known
    print(f"\nDone. {len(added)} new, {len(manifest['files'])} total in manifest.")


def _record(dest: Path, new_files: list[dict]) -> dict:
    manifest = load_manifest(dest)
    by_path = {e["path"]: e for e in manifest["files"]}
    by_path.update((f["path"], f) for f in new_files)
    manifest["files"] = [e for e in by_path.values() if (dest / e["path"]).exists()]
    manifest["downloaded_at"] = datetime.now(timezone.utc).isoformat()
    manifest["dest"] = str(dest)
    _save_manifest(dest, manifest)
    return manifest


def cmd_clean(dest: Path):
    manifest = load_manifest(dest)
    removed = 0
    folders = {dest / folder for folder in OWNED_FOLDERS}
    for entry in manifest["files"]:
        p = dest / entry["path"]
        if p.exists():
            p.unlink()
            removed += 1
        folders.update(parent for parent in p.parents if parent != dest and dest in parent.parents)

    for partial in [p for folder in folders for p in folder.glob("*" + PARTIAL_SUFFIX)]:
        partial.unlink()

    for folder in sorted(folders, key=lambda f: len(f.parts), reverse=True):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    for cache in (dest / "_picsum_ids.json",):
        if cache.exists():
            cache.unlink()

    mf = dest / MANIFEST_NAME
    if mf.exists():
        mf.unlink()

    if dest.exists() and not any(dest.iterdir()):
        dest.rmdir()

    print(f"Removed {removed} files from {dest}")


def cmd_status(dest: Path):
    manifest = load_manifest(dest)

    by_type: dict[str, list[tuple[str, int, bool]]] = {}
    total_size = 0
    for entry in manifest["files"]:
        t = entry.get("type", "unknown")
        p = dest / entry["path"]
        exists = p.exists()
        size = p.stat().st_size if exists else 0
        by_type.setdefault(t, []).append((entry["path"], size, exists))
        total_size += size

    print(f"Dataset     : {dest}")
    print(f"Downloaded  : {manifest.get('downloaded_at', 'N/A')}")
    total_files = len(manifest["files"])

    coco = _detect_coco(dest)
    coco_total = sum(coco.values())

    print(f"Total       : {total_files + coco_total} files ({total_files} managed + {coco_total} COCO), {total_size / (1024 * 1024):.1f} MB (managed)")

    for t, files in sorted(by_type.items()):
        t_size = sum(s for _, s, _ in files)
        missing = sum(1 for _, _, e in files if not e)
        line = f"  {t:10s}: {len(files)} files ({t_size / (1024 * 1024):.1f} MB)"
        if missing:
            line += f"  [{missing} missing]"
        print(line)

    if coco:
        for name, count in sorted(coco.items()):
            print(f"  coco/{name}: {count} files (manual)")
    elif not manifest["files"]:
        print(f"No dataset at {dest}")
        print(f"Run: python {Path(__file__).name} download")

    print()
    print("Presets:")
    for name, cfg in PRESETS.items():
        parts = ", ".join(f"{k}={v}" for k, v in cfg.items())
        print(f"  {name:10s}: {parts}")

    if not coco:
        print()
        print("COCO (manual download, local large-scale testing only; never publish its photos):")
        print("  val2017     (5,000 images, ~1GB):   http://images.cocodataset.org/zips/val2017.zip")
        print("  train2017   (118k images, ~18GB):    http://images.cocodataset.org/zips/train2017.zip")
        print("  unlabeled   (123k images, ~19GB):    http://images.cocodataset.org/zips/unlabeled2017.zip")
        print(f"  Extract to: {dest / 'coco' / '<set_name>'}/")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="Dataset downloader for testing")
    parser.add_argument("--dest", default=str(DEFAULT_DEST), help="Download destination (default: .sample/)")
    sub = parser.add_subparsers(dest="command", required=True)

    dl = sub.add_parser("download", help="Download / generate sample files")
    dl.add_argument("--preset", default="standard", choices=PRESETS.keys(), help="Preset configuration (default: standard)")
    dl.add_argument("--images", type=int, default=None, help="Override image count")
    dl.add_argument("--videos", type=int, default=None, help="Override video count")
    dl.add_argument("--animated", type=int, default=None, help="Override animated count")
    dl.add_argument("--photos", action=argparse.BooleanOptionalAction, default=None, help="CC0 photos from Wikimedia Commons (default: preset)")
    dl.add_argument("--generated-video", action=argparse.BooleanOptionalAction, dest="generated_video", default=None, help="ffmpeg-generated videos (default: preset)")
    dl.add_argument("--audio", action=argparse.BooleanOptionalAction, default=None, help="Real and generated audio (default: preset)")
    dl.add_argument("--archive", action=argparse.BooleanOptionalAction, default=None, help="Generated zip archives (default: preset)")

    sub.add_parser("clean", help="Remove all tracked files")
    sub.add_parser("status", help="Show dataset summary")

    args = parser.parse_args()
    dest = Path(args.dest).resolve()

    if args.command == "download":
        counts = dict(PRESETS[args.preset])
        for key in ("images", "videos", "animated", "photos", "generated_video", "audio", "archive"):
            if getattr(args, key) is not None:
                counts[key] = getattr(args, key)
        cmd_download(dest, counts)
    elif args.command == "clean":
        cmd_clean(dest)
    elif args.command == "status":
        cmd_status(dest)


if __name__ == "__main__":
    main()
