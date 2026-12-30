import subprocess

from wafer.plugin import BaseCollectorPlugin, CollectorResult
from wafer.core.logs import AppLogger

POST_INSTALL_VERSION = "1"
IN_USE_PAUSE_AFTER = 5


class FfmpegCollectorPlugin(BaseCollectorPlugin):
    NAME = "ffmpeg"
    EXTENSIONS = (
        ".mp4",
        ".mkv",
        ".webm",
        ".avi",
        ".mov",
        ".wmv",
        ".flv",
        ".ts",
        ".m4v",
        ".mpg",
        ".mpeg",
        ".mp3",
        ".flac",
        ".wav",
        ".ogg",
        ".m4a",
        ".aac",
        ".wma",
        ".opus",
    )
    PRIORITY = 100
    DEFAULT_ENABLED = True
    BATCH_SIZE = 600
    MAX_WORKERS = 2
    MAX_TIMEOUT = 600.0

    @classmethod
    def post_install(cls, plugin_dir, on_progress=None, is_cancelled=None, on_log=None):
        from ._downloader import ensure_ffmpeg

        ensure_ffmpeg(version=POST_INSTALL_VERSION)

    def __init__(self):
        super().__init__()
        self._ffprobe_path: str | None = None

    def on_notify(self, payload=None) -> None:
        self._ffprobe_path = None

    def _resolve_ffprobe(self) -> str | None:
        if self._ffprobe_path:
            return self._ffprobe_path
        from ._downloader import get_ffprobe_path

        self._ffprobe_path = get_ffprobe_path()
        return self._ffprobe_path

    def process(self, path: str, file_info: tuple) -> CollectorResult | None:
        ffprobe = self._resolve_ffprobe()
        if ffprobe is None:
            return None

        from .parser import probe, flatten

        try:
            data = probe(path, ffprobe)
        except subprocess.TimeoutExpired as e:
            AppLogger.warning(f"[ffmpeg] ffprobe timed out; collected again later: {path}", exc=e)
            return self.retry_later(path, fail_after=5)
        except OSError as e:
            AppLogger.warning(f"[ffmpeg] ffprobe could not run; collected again later: {path}", exc=e)
            self._ffprobe_path = None
            return None
        if data is None:
            return self.fail_unless_in_use(path, pause_after=IN_USE_PAUSE_AFTER)

        try:
            meta, aspect = flatten(data)
            if not meta:
                AppLogger.info(f"[ffmpeg] No metadata, not collected again: {path}")
                return CollectorResult(source=path, status=False)
            return CollectorResult(
                source=path,
                status=True,
                aspect=aspect,
                meta_info=meta,
            )
        except Exception as e:
            AppLogger.warning(f"[ffmpeg] Flatten failed: {path}", exc=e)
            return CollectorResult(source=path, status=False)
