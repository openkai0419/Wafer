from unittest.mock import patch

from extensions.ffmpeg.collector import FfmpegCollectorPlugin
from test_support.file_lock import held_exclusively

SAMPLE_PROBE_RESULT = {
    "format": {
        "duration": "10.0",
        "bit_rate": "1000000",
        "format_name": "mov,mp4",
        "tags": {"encoder": "test"},
    },
    "streams": [
        {
            "codec_type": "video",
            "codec_name": "h264",
            "width": 640,
            "height": 480,
            "r_frame_rate": "24/1",
            "pix_fmt": "yuv420p",
        }
    ],
}


class TestFfmpegCollectorPlugin:
    def test_resolve_ffprobe_no_download(self):
        plugin = FfmpegCollectorPlugin()
        with patch("extensions.ffmpeg._downloader.get_ffprobe_path", return_value=None):
            result = plugin._resolve_ffprobe()
        assert result is None

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_success(self, mock_resolve):
        mock_resolve.return_value = "/fake/ffprobe.exe"

        with patch("extensions.ffmpeg.parser.probe", return_value=SAMPLE_PROBE_RESULT):
            plugin = FfmpegCollectorPlugin()
            result = plugin.process("/test/video.mp4", (1.0, 1000))

        assert result.status is True
        assert result.source == "/test/video.mp4"
        assert result.meta_info["VideoCodec"] == "h264"
        assert result.meta_info["Width"] == "640"
        assert result.meta_info["Height"] == "480"
        assert result.meta_info["Duration"] == "10.0"
        assert abs(result.aspect - (640 / 480)) < 0.001

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_without_ffprobe_is_collected_again(self, mock_resolve):
        mock_resolve.return_value = None

        plugin = FfmpegCollectorPlugin()
        assert plugin.process("/test/video.mp4", (1.0, 1000)) is None

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_timeout_is_collected_again(self, mock_resolve):
        import subprocess

        mock_resolve.return_value = "/fake/ffprobe.exe"
        with patch("extensions.ffmpeg.parser.run_external", side_effect=subprocess.TimeoutExpired("ffprobe", 30)):
            assert FfmpegCollectorPlugin().process("/test/video.mp4", (1.0, 1000)) is None

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_fails_on_the_fifth_timeout(self, mock_resolve):
        import subprocess

        mock_resolve.return_value = "/fake/ffprobe.exe"
        plugin = FfmpegCollectorPlugin()
        with patch("extensions.ffmpeg.parser.run_external", side_effect=subprocess.TimeoutExpired("ffprobe", 30)):
            results = [plugin.process("/test/video.mp4", (1.0, 1000)) for _ in range(5)]
        assert results[:4] == [None] * 4
        assert (results[4].source, results[4].status) == ("/test/video.mp4", False)

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_file_in_use_is_collected_again(self, mock_resolve, tmp_path):
        mock_resolve.return_value = "/fake/ffprobe.exe"
        path = tmp_path / "held.mp4"
        path.write_bytes(b"video")
        with patch("extensions.ffmpeg.parser.probe", return_value=None), held_exclusively(path):
            assert FfmpegCollectorPlugin().process(str(path), (1.0, 1000)) is None

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_ffprobe_that_cannot_start_is_collected_again(self, mock_resolve):
        mock_resolve.return_value = "/fake/ffprobe.exe"
        with patch("extensions.ffmpeg.parser.run_external", side_effect=FileNotFoundError(2, "The system cannot find the file specified")):
            plugin = FfmpegCollectorPlugin()
            assert plugin.process("/test/video.mp4", (1.0, 1000)) is None
        assert plugin._ffprobe_path is None

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_probe_failure(self, mock_resolve):
        mock_resolve.return_value = "/fake/ffprobe.exe"

        with patch("extensions.ffmpeg.parser.probe", return_value=None):
            plugin = FfmpegCollectorPlugin()
            result = plugin.process("/test/video.mp4", (1.0, 1000))

        assert result.status is False

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_flatten_failure_warns_and_fails(self, mock_resolve, monkeypatch):
        from extensions.ffmpeg import collector as collector_module

        mock_resolve.return_value = "/fake/ffprobe.exe"
        warnings = []
        monkeypatch.setattr(collector_module.AppLogger, "warning", lambda text, *, exc=None: warnings.append((text, exc)))
        broken = {"format": {"tags": "not a dict"}}
        with patch("extensions.ffmpeg.parser.probe", return_value=broken):
            result = FfmpegCollectorPlugin().process("/test/broken.mp4", (1.0, 1000))
        assert (result.source, result.status) == ("/test/broken.mp4", False)
        assert len(warnings) == 1
        assert "/test/broken.mp4" in warnings[0][0] and warnings[0][1] is not None

    @patch("extensions.ffmpeg.collector.FfmpegCollectorPlugin._resolve_ffprobe")
    def test_process_without_metadata_is_logged_and_not_collected_again(self, mock_resolve, monkeypatch):
        from extensions.ffmpeg import collector as collector_module

        mock_resolve.return_value = "/fake/ffprobe.exe"
        infos = []
        monkeypatch.setattr(collector_module.AppLogger, "info", infos.append)
        with patch("extensions.ffmpeg.parser.probe", return_value={"format": {}, "streams": []}):
            result = FfmpegCollectorPlugin().process("/test/empty.mp4", (1.0, 1000))
        assert (result.source, result.status) == ("/test/empty.mp4", False)
        assert len(infos) == 1 and "/test/empty.mp4" in infos[0]

    def test_on_notify_resets_ffprobe_path(self):
        plugin = FfmpegCollectorPlugin()
        plugin._ffprobe_path = "/cached/path"
        plugin.on_notify()
        assert plugin._ffprobe_path is None
