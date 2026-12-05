import hashlib
import http.server
import io
import json
import os
import threading
import urllib.request
from unittest import mock

import pytest

from wafer.core.common import downloader as dl
from wafer.core.common.paths import is_staging_file


HELLO = b"hello world"
HELLO_SHA = hashlib.sha256(HELLO).hexdigest()


def _leftovers(folder):
    return [p for p in folder.iterdir() if is_staging_file(p)]


class TestValidateUrl:
    def test_https_allowed_exact_host(self):
        assert dl.validate_url("https://example.com/a", ("example.com",))

    def test_https_allowed_subdomain(self):
        assert dl.validate_url("https://api.example.com/x", ("example.com",))

    def test_http_rejected(self):
        with pytest.raises(ValueError, match="Insecure URL scheme"):
            dl.validate_url("http://example.com/x", ("example.com",))

    def test_no_hostname_rejected(self):
        with pytest.raises(ValueError, match="no hostname"):
            dl.validate_url("https:///path", ("example.com",))

    def test_untrusted_host_rejected(self):
        with pytest.raises(ValueError, match="Untrusted host"):
            dl.validate_url("https://evil.com/x", ("example.com",))


class TestSafeDownload:
    def _patch_urlopen(self, monkeypatch, payload: bytes):
        monkeypatch.setattr(dl.urllib.request, "urlopen", lambda req, timeout=None: _FakeResp(payload))

    def test_success_writes_file(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, HELLO)
        dest = str(tmp_path / "out.bin")
        dl.safe_download("https://example.com/x", dest, allowed_hosts=("example.com",))
        assert open(dest, "rb").read() == HELLO
        assert not _leftovers(tmp_path)

    def test_sha256_match(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, HELLO)
        dest = str(tmp_path / "out.bin")
        dl.safe_download("https://example.com/x", dest, allowed_hosts=("example.com",), expected_sha256=HELLO_SHA)
        assert os.path.isfile(dest)

    def test_sha256_mismatch_raises_and_cleans(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, HELLO)
        dest = str(tmp_path / "out.bin")
        with pytest.raises(RuntimeError, match="SHA256 mismatch"):
            dl.safe_download("https://example.com/x", dest, allowed_hosts=("example.com",), expected_sha256="0" * 64)
        assert not os.path.exists(dest)
        assert not _leftovers(tmp_path)

    def test_on_progress_reports_done_and_total(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, HELLO)
        progress = []
        dl.safe_download("https://example.com/x", str(tmp_path / "out.bin"), allowed_hosts=("example.com",), on_progress=lambda done, total: progress.append((done, total)))
        assert progress[-1] == (len(HELLO), len(HELLO))

    def test_user_agent_header_sent(self, tmp_path, monkeypatch):
        captured = {}

        def fake(req, timeout=None):
            captured["headers"] = dict(req.headers)
            return _FakeResp(HELLO)

        monkeypatch.setattr(dl.urllib.request, "urlopen", fake)
        dl.safe_download("https://example.com/x", str(tmp_path / "out.bin"), allowed_hosts=("example.com",), user_agent="ua-test")
        assert captured["headers"].get("User-agent") == "ua-test"

    def test_download_failure_cleans_tmp(self, tmp_path, monkeypatch):
        class FailingResp(_FakeResp):
            def read(self, n=-1):
                data = super().read(n)
                if not data:
                    raise IOError("network down")
                return data

        monkeypatch.setattr(dl.urllib.request, "urlopen", lambda req, timeout=None: FailingResp(b"partial"))
        dest = str(tmp_path / "out.bin")
        with pytest.raises(IOError):
            dl.safe_download("https://example.com/x", dest, allowed_hosts=("example.com",))
        assert not _leftovers(tmp_path)

    def test_disallowed_host_rejected(self, tmp_path, monkeypatch):
        called = []
        monkeypatch.setattr(dl.urllib.request, "urlopen", lambda *a, **k: called.append(a))
        with pytest.raises(ValueError):
            dl.safe_download("https://evil.com/x", str(tmp_path / "x"), allowed_hosts=("example.com",))
        assert called == []

    def test_redirect_handler_rejects_disallowed_host(self):
        handler = dl.HostCheckingRedirectHandler(("example.com",))
        req = urllib.request.Request("https://example.com/x")
        with pytest.raises(ValueError, match="Untrusted host"):
            handler.redirect_request(req, None, 302, "Found", {}, "https://evil.com/y")

    def test_redirect_handler_rejects_http_downgrade(self):
        handler = dl.HostCheckingRedirectHandler(("example.com",))
        req = urllib.request.Request("https://example.com/x")
        with pytest.raises(ValueError, match="Insecure URL scheme"):
            handler.redirect_request(req, None, 302, "Found", {}, "http://cdn.example.com/y")

    def test_redirect_handler_allows_subdomain(self):
        handler = dl.HostCheckingRedirectHandler(("example.com",))
        req = urllib.request.Request("https://example.com/x")
        assert handler.redirect_request(req, None, 302, "Found", {}, "https://cdn.example.com/y").full_url == "https://cdn.example.com/y"

    def test_check_redirects_uses_checking_opener(self, tmp_path, monkeypatch):
        seen = {}

        class FakeOpener:
            def open(self, req, timeout=None):
                return _FakeResp(HELLO)

        def fake_build_opener(*handlers):
            seen["handlers"] = handlers
            return FakeOpener()

        monkeypatch.setattr(dl.urllib.request, "build_opener", fake_build_opener)
        dl.safe_download("https://example.com/x", str(tmp_path / "out.bin"), allowed_hosts=("example.com",), check_redirects=True)
        assert any(isinstance(h, dl.HostCheckingRedirectHandler) for h in seen["handlers"])

    def test_default_does_not_check_redirects(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, HELLO)
        monkeypatch.setattr(dl.urllib.request, "build_opener", lambda *a: pytest.fail("opener built"))
        dl.safe_download("https://example.com/x", str(tmp_path / "out.bin"), allowed_hosts=("example.com",))

    def test_check_redirects_requires_allowed_hosts(self, tmp_path):
        with pytest.raises(ValueError):
            dl.safe_download("https://example.com/x", str(tmp_path / "out.bin"), check_redirects=True)

    def test_max_bytes_exceeded_aborts_and_cleans(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, b"x" * 1000)
        dest = str(tmp_path / "out.bin")
        with pytest.raises(RuntimeError, match="exceeds 999 bytes"):
            dl.safe_download("https://example.com/x", dest, allowed_hosts=("example.com",), max_bytes=999)
        assert not os.path.exists(dest)
        assert not _leftovers(tmp_path)

    def test_max_bytes_exact_size_passes(self, tmp_path, monkeypatch):
        self._patch_urlopen(monkeypatch, b"x" * 1000)
        dl.safe_download("https://example.com/x", str(tmp_path / "out.bin"), allowed_hosts=("example.com",), max_bytes=1000)


class _RedirectingHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        port = self.server.server_address[1]
        targets = {"/to-other-host": f"http://localhost:{port}/data", "/to-same-host": f"http://127.0.0.1:{port}/data"}
        if self.path in targets:
            self.send_response(302)
            self.send_header("Location", targets[self.path])
            self.end_headers()
            return
        body = b"x" * 1000
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def local_server(monkeypatch):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RedirectingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    strict = dl.validate_url
    monkeypatch.setattr(dl, "validate_url", lambda url, hosts: strict(url.replace("http://", "https://", 1), hosts) and url)
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


class TestSafeDownloadOverHttp:
    def test_redirect_to_other_host_is_refused(self, tmp_path, local_server):
        dest = tmp_path / "out.bin"
        with pytest.raises(ValueError, match="Untrusted host: localhost"):
            dl.safe_download(f"{local_server}/to-other-host", str(dest), allowed_hosts=("127.0.0.1",), check_redirects=True)
        assert not dest.exists()
        assert not _leftovers(tmp_path)

    def test_redirect_to_other_host_is_followed_by_default(self, tmp_path, local_server):
        dest = tmp_path / "out.bin"
        dl.safe_download(f"{local_server}/to-other-host", str(dest), allowed_hosts=("127.0.0.1",))
        assert dest.stat().st_size == 1000

    def test_redirect_within_allowed_hosts_is_followed(self, tmp_path, local_server):
        dest = tmp_path / "out.bin"
        dl.safe_download(f"{local_server}/to-same-host", str(dest), allowed_hosts=("127.0.0.1",), check_redirects=True)
        assert dest.stat().st_size == 1000

    def test_body_over_max_bytes_is_refused(self, tmp_path, local_server):
        dest = tmp_path / "out.bin"
        with pytest.raises(RuntimeError, match="exceeds 999 bytes"):
            dl.safe_download(f"{local_server}/data", str(dest), allowed_hosts=("127.0.0.1",), check_redirects=True, max_bytes=999)
        assert not dest.exists()
        assert not _leftovers(tmp_path)


class _FakeResp:
    def __init__(self, payload: bytes):
        self._buf = io.BytesIO(payload)
        self.headers = {"Content-Length": str(len(payload))}

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestFetchText:
    def test_success(self, monkeypatch):
        captured = {}

        def fake(req, timeout=None):
            captured["url"] = req.full_url
            captured["headers"] = dict(req.headers)
            return _FakeResp(b"hello")

        monkeypatch.setattr(dl.urllib.request, "urlopen", fake)
        out = dl.fetch_text("https://example.com/x", allowed_hosts=("example.com",), max_bytes=1024, user_agent="ua-test")
        assert out == "hello"
        assert captured["url"] == "https://example.com/x"
        assert captured["headers"].get("User-agent") == "ua-test"

    def test_extra_headers_passed(self, monkeypatch):
        captured = {}

        def fake(req, timeout=None):
            captured["headers"] = dict(req.headers)
            return _FakeResp(b"{}")

        monkeypatch.setattr(dl.urllib.request, "urlopen", fake)
        dl.fetch_text("https://example.com/x", allowed_hosts=("example.com",), max_bytes=64, user_agent="u", extra_headers={"Accept": "application/json"})
        assert captured["headers"].get("Accept") == "application/json"

    def test_max_bytes_exceeded(self, monkeypatch):
        big = b"x" * 100
        monkeypatch.setattr(dl.urllib.request, "urlopen", lambda req, timeout=None: _FakeResp(big))
        with pytest.raises(RuntimeError, match="too large"):
            dl.fetch_text("https://example.com/x", allowed_hosts=("example.com",), max_bytes=10, user_agent="u")


class TestFetchJson:
    def test_parses(self, monkeypatch):
        monkeypatch.setattr(dl.urllib.request, "urlopen", lambda req, timeout=None: _FakeResp(json.dumps({"a": 1}).encode()))
        assert dl.fetch_json("https://example.com/x", allowed_hosts=("example.com",), max_bytes=64, user_agent="u") == {"a": 1}


class TestValidateArchivePath:
    def test_simple_name_ok(self, tmp_path):
        dl.validate_archive_path("file.txt", str(tmp_path))

    def test_nested_ok(self, tmp_path):
        dl.validate_archive_path("sub/file.txt", str(tmp_path))

    def test_dotdot_rejected(self, tmp_path):
        with pytest.raises(ValueError, match="traversal"):
            dl.validate_archive_path("../evil", str(tmp_path))

    def test_absolute_rejected(self, tmp_path):
        with pytest.raises(ValueError, match="traversal"):
            dl.validate_archive_path("C:\\Windows\\evil" if os.name == "nt" else "/etc/passwd", str(tmp_path))


class TestFindSystem7z:
    def test_path_lookup(self, monkeypatch):
        monkeypatch.setattr(dl.shutil, "which", lambda n: "C:/fake/7z.exe" if n == "7z" else None)
        assert dl.find_system_7z() == "7z"

    def test_program_files_lookup(self, monkeypatch, tmp_path):
        monkeypatch.setattr(dl.shutil, "which", lambda n: None)
        pf = tmp_path / "PF"
        (pf / "7-Zip").mkdir(parents=True)
        exe = pf / "7-Zip" / "7z.exe"
        exe.write_bytes(b"")
        monkeypatch.setenv("ProgramFiles", str(pf))
        monkeypatch.setenv("ProgramFiles(x86)", "")
        assert dl.find_system_7z() == str(exe)

    def test_not_found(self, monkeypatch):
        monkeypatch.setattr(dl.shutil, "which", lambda n: None)
        monkeypatch.setenv("ProgramFiles", "")
        monkeypatch.setenv("ProgramFiles(x86)", "")
        assert dl.find_system_7z() is None


class TestEnsure7zr:
    @pytest.fixture
    def served(self, monkeypatch):
        calls = []

        def fake(req, timeout=None):
            calls.append(req.full_url)
            return _FakeResp(HELLO)

        monkeypatch.setattr(dl.urllib.request, "urlopen", fake)
        return calls

    def test_existing_verified_file_is_reused(self, tmp_path, monkeypatch, served):
        monkeypatch.setattr(dl, "_SEVEN_ZR_SHA256", HELLO_SHA)
        path = tmp_path / "7zr.exe"
        path.write_bytes(HELLO)
        assert dl.ensure_7zr(str(tmp_path)) == str(path)
        assert served == []

    def test_downloads_the_pinned_version(self, tmp_path, monkeypatch, served):
        monkeypatch.setattr(dl, "_SEVEN_ZR_SHA256", HELLO_SHA)
        out = dl.ensure_7zr(str(tmp_path))
        assert out == str(tmp_path / "7zr.exe")
        assert served == [dl._SEVEN_ZR_URL]
        assert dl._SEVEN_ZR_VERSION in dl._SEVEN_ZR_URL

    def test_existing_unverified_file_is_replaced(self, tmp_path, monkeypatch, served):
        monkeypatch.setattr(dl, "_SEVEN_ZR_SHA256", HELLO_SHA)
        path = tmp_path / "7zr.exe"
        path.write_bytes(b"old build")
        dl.ensure_7zr(str(tmp_path))
        assert path.read_bytes() == HELLO

    def test_tampered_download_is_rejected(self, tmp_path, served):
        with pytest.raises(RuntimeError, match="SHA256 mismatch"):
            dl.ensure_7zr(str(tmp_path))
        assert not (tmp_path / "7zr.exe").exists()


def _make_fake_py7zr_module(archive_contents: dict):
    """archive_contents: {name_in_archive: bytes}"""

    class FakeZ:
        def __init__(self, path, mode):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def getnames(self):
            return list(archive_contents.keys())

        def extract(self, target_dir, targets):
            for t in targets:
                full = os.path.join(target_dir, t)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "wb") as f:
                    f.write(archive_contents[t])

    m = mock.MagicMock()
    m.SevenZipFile = FakeZ
    return m


class TestExtract7zMembers:
    def test_py7zr_path_flat_target(self, tmp_path, monkeypatch):
        archive = {"build/bin/ffprobe.exe": b"PROBE", "build/bin/ffmpeg.exe": b"FFMP", "build/readme.txt": b"r"}
        fake_mod = _make_fake_py7zr_module(archive)
        monkeypatch.setitem(__import__("sys").modules, "py7zr", fake_mod)
        target = tmp_path / "lib"
        dl.extract_7z_members(str(tmp_path / "fake.7z"), str(target), ("ffprobe.exe", "ffmpeg.exe"))
        assert (target / "ffprobe.exe").read_bytes() == b"PROBE"
        assert (target / "ffmpeg.exe").read_bytes() == b"FFMP"
        # safety assertion: no subdirs polluted target
        assert sorted(p.name for p in target.iterdir()) == ["ffmpeg.exe", "ffprobe.exe"]

    def test_missing_member_raises(self, tmp_path, monkeypatch):
        archive = {"other.txt": b"x"}
        fake_mod = _make_fake_py7zr_module(archive)
        monkeypatch.setitem(__import__("sys").modules, "py7zr", fake_mod)
        # py7zr will raise FileNotFoundError("No matching members") inside, which is caught
        # and falls back to external 7z. Make external 7z fail predictably:
        monkeypatch.setattr(dl, "find_system_7z", lambda: "fake_7z.exe")

        def fake_run(*a, **k):
            class R:
                pass

            r = R()
            r.returncode = 0
            r.stderr = ""
            return r

        monkeypatch.setattr(dl, "run_external", fake_run)
        with pytest.raises(FileNotFoundError, match="Missing after 7z extraction"):
            dl.extract_7z_members(str(tmp_path / "fake.7z"), str(tmp_path / "out"), ("ffprobe.exe",))

    def test_archive_traversal_rejected(self, tmp_path, monkeypatch):
        archive = {"../evil.exe": b"x"}
        fake_mod = _make_fake_py7zr_module(archive)
        monkeypatch.setitem(__import__("sys").modules, "py7zr", fake_mod)
        # Traversal in py7zr → falls back to external 7z; make 7z absent too
        monkeypatch.setattr(dl, "find_system_7z", lambda: None)
        monkeypatch.setattr(dl, "ensure_7zr", lambda d: (_ for _ in ()).throw(RuntimeError("no 7zr")))
        with pytest.raises(RuntimeError, match="no 7zr"):
            dl.extract_7z_members(str(tmp_path / "fake.7z"), str(tmp_path / "out"), ("evil.exe",))

    def test_external_fallback_when_py7zr_absent(self, tmp_path, monkeypatch):
        import sys

        sys.modules.pop("py7zr", None)
        # Force ImportError by inserting None? Use a finder. Simpler: monkeypatch import via builtins
        real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__

        def fake_import(name, *a, **k):
            if name == "py7zr":
                raise ImportError("not installed")
            return real_import(name, *a, **k)

        monkeypatch.setattr("builtins.__import__", fake_import)
        monkeypatch.setattr(dl, "find_system_7z", lambda: "fake_7z")

        def fake_run(cmd, **k):
            # cmd: [exe, "e", archive, "-o<tmp>", name, "-r", "-y"]
            tmp_arg = cmd[3]
            assert tmp_arg.startswith("-o")
            out_dir = tmp_arg[2:]
            name = cmd[4]
            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, name), "wb") as f:
                f.write(b"DATA")

            class R:
                returncode = 0
                stderr = ""

            return R()

        monkeypatch.setattr(dl, "run_external", fake_run)
        target = tmp_path / "lib"
        dl.extract_7z_members(str(tmp_path / "fake.7z"), str(target), ("ffmpeg.exe",))
        assert (target / "ffmpeg.exe").read_bytes() == b"DATA"


class TestLibVersion:
    def _lib(self, tmp_path, *files: str):
        lib = tmp_path / "lib"
        lib.mkdir()
        paths = []
        for f in files:
            p = lib / f
            p.write_bytes(b"x")
            paths.append(str(p))
        return str(lib), paths

    def test_missing_files_needs_download(self, tmp_path):
        lib = str(tmp_path / "lib")
        assert dl.lib_needs_download(lib, "1", str(tmp_path / "lib" / "a.exe")) is True

    def test_present_no_version_never_downloads(self, tmp_path):
        lib, paths = self._lib(tmp_path, "a.exe")
        assert dl.lib_needs_download(lib, "", *paths) is False

    def test_legacy_no_marker_is_adopted(self, tmp_path):
        lib, paths = self._lib(tmp_path, "a.exe")
        assert dl.lib_needs_download(lib, "1", *paths) is False

    def test_marker_match_skips(self, tmp_path):
        lib, paths = self._lib(tmp_path, "a.exe")
        dl.write_lib_version(lib, "1")
        assert dl.lib_needs_download(lib, "1", *paths) is False

    def test_marker_mismatch_downloads(self, tmp_path):
        lib, paths = self._lib(tmp_path, "a.exe")
        dl.write_lib_version(lib, "1")
        assert dl.lib_needs_download(lib, "2", *paths) is True

    def test_write_then_read_roundtrip(self, tmp_path):
        lib = str(tmp_path / "lib")
        dl.write_lib_version(lib, "3")
        assert dl.read_lib_version(lib) == "3"

    def test_write_empty_is_noop(self, tmp_path):
        lib = str(tmp_path / "lib")
        dl.write_lib_version(lib, "")
        assert dl.read_lib_version(lib) == ""
        assert not os.path.exists(os.path.join(lib, dl._LIB_VERSION_FILE))

    def test_read_missing_returns_empty(self, tmp_path):
        assert dl.read_lib_version(str(tmp_path / "nope")) == ""
