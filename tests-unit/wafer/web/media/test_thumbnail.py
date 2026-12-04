import io

from PIL import Image

from wafer.web import media


def test_build_thumbnail_downsizes_and_writes_webp(monkeypatch, tmp_path):
    from wafer.plugin.imageloader.handler import image_loader_resolver

    monkeypatch.setattr(image_loader_resolver, "load_pil", lambda path, size: Image.new("RGB", (300, 200)))
    out = tmp_path / "thumb.webp"
    assert media.build_thumbnail("whatever.png", 64, str(out)) is True
    img = Image.open(io.BytesIO(out.read_bytes()))
    assert img.format == "WEBP"
    assert max(img.size) <= 64


def test_build_thumbnail_returns_false_when_undecodable(monkeypatch, tmp_path):
    from wafer.plugin.imageloader.handler import image_loader_resolver

    monkeypatch.setattr(image_loader_resolver, "load_pil", lambda path, size: None)
    out = tmp_path / "thumb.webp"
    assert media.build_thumbnail("whatever.raw", 64, str(out)) is False
    assert not out.exists()


def test_a_missing_image_is_one_warning_line(tmp_path, app_logs):
    path = str(tmp_path / "gone.png")

    assert media.build_thumbnail(path, 64, str(tmp_path / "thumb.webp")) is False
    assert [(level, text.count("\n")) for level, text in app_logs if path in text] == [("warning", 0)]


def test_thumb_cache_singleton_rebinds_on_dir_change(monkeypatch, tmp_path):
    monkeypatch.setattr(media, "_thumb_cache", None)
    monkeypatch.setattr(media, "_thumb_cache_dir", None)

    a = tmp_path / "a"
    monkeypatch.setattr(media, "thumb_cache_dir", lambda: str(a))
    first = media.thumb_cache()
    assert media.thumb_cache() is first

    b = tmp_path / "b"
    monkeypatch.setattr(media, "thumb_cache_dir", lambda: str(b))
    assert media.thumb_cache() is not first


def test_thumb_cache_uses_the_given_limit(monkeypatch, tmp_path):
    monkeypatch.setattr(media, "_thumb_cache", None)
    monkeypatch.setattr(media, "_thumb_cache_dir", None)
    monkeypatch.setattr(media, "_thumb_cache_limit_mb", media.THUMB_CACHE_DEFAULT_MB)
    monkeypatch.setattr(media, "thumb_cache_dir", lambda: str(tmp_path))
    assert media.thumb_cache().size_limit_bytes == media.THUMB_CACHE_DEFAULT_MB * 1024 * 1024
    media.set_thumb_cache_limit(128)
    assert media.thumb_cache().size_limit_bytes == 128 * 1024 * 1024


def test_thumb_cache_dir_is_resolved_once(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(media, "_resolved_thumb_dir", None)
    monkeypatch.setattr(media, "resolve_cache_path", lambda rel: calls.append(rel) or tmp_path / rel)
    first = media.thumb_cache_dir()
    assert media.thumb_cache_dir() == first
    assert len(calls) == 1


def test_set_thumb_cache_limit_resets_the_dir(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(media, "_resolved_thumb_dir", None)
    monkeypatch.setattr(media, "_thumb_cache", None)
    monkeypatch.setattr(media, "_thumb_cache_limit_mb", media.THUMB_CACHE_DEFAULT_MB)
    monkeypatch.setattr(media, "resolve_cache_path", lambda rel: calls.append(rel) or tmp_path / rel)
    media.thumb_cache_dir()
    media.set_thumb_cache_limit(128)
    media.thumb_cache_dir()
    assert len(calls) == 2
