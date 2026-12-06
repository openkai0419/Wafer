import asyncio
import json
import os
import re
import struct
import time

import pytest

from wafer.core.db.file_db import FileDB

DB = "testdb"


def jbody(body):
    return json.loads(body)


def test_dbs(client):
    resp, body = client.get("/api/dbs")
    assert resp.status == 200
    assert jbody(body)["dbs"] == [DB]


def test_favicon(client):
    resp, body = client.get("/favicon.ico")
    assert resp.status == 200
    assert resp.content_type in ("image/vnd.microsoft.icon", "image/x-icon")
    assert len(body) > 0


def test_query_all(client):
    resp, body = client.post("/api/query", json={"db": DB})
    assert resp.status == 200
    data = jbody(body)
    assert data["total"] == 5
    assert data["query_id"]


def test_query_unknown_db(client):
    resp, _ = client.post("/api/query", json={"db": "nope"})
    assert resp.status == 404


def test_query_unknown_filter(client):
    resp, _ = client.post("/api/query", json={"db": DB, "filters": [{"name": "nope"}]})
    assert resp.status == 400


def test_query_invalid_json(client):
    resp, _ = client.post("/api/query", data=b"not json", headers={"Content-Type": "application/json"})
    assert resp.status == 400


def test_query_text_filter(client, query):
    qid, total = query(DB, filters=[{"name": "text", "params": {"keys": ["prompt"], "keywords": "cat"}}])
    assert total == 2


def test_query_keys_only(client, query):
    qid, total = query(DB, filters=[{"name": "text", "params": {"keys": ["prompt"], "keywords": "", "require_keys": True}}])
    assert total == 4


def test_query_directory_filter(client, dataset, query):
    qid, total = query(DB, filters=[{"name": "directory", "params": {"directories": [dataset["images"] + "/sub"], "include_subfolders": True}}])
    assert total == 1


def test_items(client, dataset, query):
    qid, total = query(DB, sort="name", ascending=True)
    resp, body = client.get(f"/api/query/{qid}/items?offset=0&limit=2")
    assert resp.status == 200
    items = jbody(body)["items"]
    assert len(items) == 2
    assert items[0]["i"] == 0
    assert items[0]["name"] == "a_cat.png"
    assert items[0]["kind"] == "image"
    assert items[1]["name"] == "b_dog.png"
    resp, body = client.get(f"/api/query/{qid}/items?offset=4&limit=10")
    items = jbody(body)["items"]
    assert len(items) == 1
    assert items[0]["kind"] == "other"


def test_items_invalid_offset(client, query):
    qid, _ = query(DB)
    resp, _ = client.get(f"/api/query/{qid}/items?offset=x")
    assert resp.status == 400


def test_aspects_binary(client, query):
    qid, total = query(DB, sort="name", ascending=True)
    resp, body = client.get(f"/api/query/{qid}/aspects")
    assert resp.status == 200
    assert resp.content_type == "application/octet-stream"
    assert len(body) == total * 4
    values = struct.unpack(f"<{total}f", body)
    assert abs(values[0] - 2.0) < 1e-6
    assert abs(values[1] - 0.5) < 1e-6


def test_query_drops_the_previous_sessions_it_names(client, query):
    old, _ = query(DB)
    kept, _ = query(DB)
    resp, body = client.post("/api/query", json={"db": DB, "previous": [old]})
    assert resp.status == 200
    new = jbody(body)["query_id"]
    assert client.get(f"/api/query/{old}/aspects")[0].status == 404
    assert client.get(f"/api/query/{kept}/aspects")[0].status == 200
    assert client.get(f"/api/query/{new}/aspects")[0].status == 200


def test_query_previous_must_be_a_list_of_ids(client):
    resp, _ = client.post("/api/query", json={"db": DB, "previous": "abc"})
    assert resp.status == 400


def test_query_accepts_every_contained_order(client):
    for order in ("separate", "grouped", "grouped_reversed"):
        resp, body = client.post("/api/query", json={"db": DB, "sort": "random", "contained_order": order})
        assert resp.status == 200
        assert jbody(body)["total"] == 5


def test_query_without_contained_order_is_separate(client):
    _, plain = client.post("/api/query", json={"db": DB})
    _, separate = client.post("/api/query", json={"db": DB, "contained_order": "separate"})
    assert jbody(plain)["total"] == jbody(separate)["total"]


def test_query_rejects_unknown_contained_order(client):
    resp, _ = client.post("/api/query", json={"db": DB, "contained_order": "bogus"})
    assert resp.status == 400
    assert resp.reason == "contained_order must be one of separate, grouped, grouped_reversed"


def test_query_session_not_found(client):
    resp, _ = client.get("/api/query/deadbeef/items")
    assert resp.status == 404


def test_meta(client, dataset):
    path = dataset["files"][0][0]
    resp, body = client.get("/api/meta", params={"db": DB, "path": path})
    assert resp.status == 200
    data = jbody(body)
    assert data["meta"]["prompt"]["value"] == "a cat picture"
    assert data["tags"]["animal"]["value"] == "cat"
    file_section = dict(data["file"])
    assert file_section["name"] == "a_cat.png"
    assert file_section["path"] == path
    assert file_section["aspect_ratio"] == "2:1"
    source = dict(data["source"])
    assert source["file_hash"] == "hash0"
    assert source["source"] == path
    assert source["size"].endswith(f"({os.path.getsize(path):,} bytes)")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", source["modified"])
    assert "created" not in source and "collected" not in source
    assert data["collectors"] == []


def test_meta_virtual_path(client, dataset):
    resp, body = client.get("/api/meta", params={"db": DB, "path": dataset["virtual"]})
    assert resp.status == 200
    source = dict(jbody(body)["source"])
    assert source["source"] == dataset["zip_source"]
    assert source["file_hash"] == "hashzip"
    assert " bytes)" in source["size"]


def test_meta_collectors(client, dataset):
    path = dataset["files"][1][0]
    db = FileDB(dataset["root"] / "data" / f"{DB}.db")
    db.start()
    try:
        db.upsert_results([], [], [], [(path, "wd14", "ok", time.time() + 60), (path, "exiftool", "fail", None)])
    finally:
        db.close()
    resp, body = client.get("/api/meta", params={"db": DB, "path": path})
    assert resp.status == 200
    assert jbody(body)["collectors"] == [["exiftool", "fail"], ["wd14", "ok"]]


def test_meta_unknown_path(client):
    resp, body = client.get("/api/meta", params={"db": DB, "path": "C:/nope.png"})
    assert resp.status == 200
    data = jbody(body)
    assert data["file"] == [] and data["source"] == [] and data["meta"] == {} and data["tags"] == {}


def test_folders_roots(client, dataset):
    resp, body = client.get("/api/folders", params={"db": DB})
    assert resp.status == 200
    assert jbody(body)["folders"] == [{"path": dataset["images"], "has_children": True}]


def test_folders_children(client, dataset):
    resp, body = client.get("/api/folders", params={"db": DB, "path": dataset["images"]})
    assert resp.status == 200
    assert jbody(body)["folders"] == [{"path": dataset["images"] + "/sub", "has_children": False}]


def folder_settings(monkeypatch, tmp_path, roots, ignore_folders=(), ignore_patterns=()):
    from wafer.core.common.paths import normalize_path
    from wafer.core.db.setting_db import SettingDB

    setting = SettingDB(str(tmp_path / "setting.db"))
    for root in roots:
        setting.add_parent_folder(normalize_path(str(root)))
    for folder in ignore_folders:
        setting.add_ignore_folder(normalize_path(str(folder)))
    for pattern in ignore_patterns:
        setting.add_ignore_pattern(pattern)
    monkeypatch.setattr("wafer.app.webui.backend.api.setting_db_path", lambda name: str(tmp_path / "setting.db"))


def test_folders_hide_ignore_patterns_and_sort_naturally(client, monkeypatch, tmp_path):
    from wafer.core.common.paths import normalize_path

    base = tmp_path / "tree"
    for name in ("r10", "r2/img10", "r2/img2", "r2/cache_x/deep", "r2/skip"):
        (base / name).mkdir(parents=True)
    folder_settings(monkeypatch, tmp_path, [base / "r10", base / "r2"], [base / "r2" / "skip"], ["*cache*"])
    r2 = normalize_path(str(base / "r2"))

    _, body = client.get("/api/folders", params={"db": DB})
    assert [f["path"] for f in jbody(body)["folders"]] == [r2, normalize_path(str(base / "r10"))]
    assert jbody(body)["folders"][0]["has_children"] is True
    _, body = client.get("/api/folders", params={"db": DB, "path": r2})
    assert [f["path"] for f in jbody(body)["folders"]] == [f"{r2}/img2", f"{r2}/img10"]
    resp, _ = client.get("/api/folders", params={"db": DB, "path": f"{r2}/cache_x"})
    assert resp.status == 403


def test_folders_outside_root(client):
    resp, _ = client.get("/api/folders", params={"db": DB, "path": "C:/Windows"})
    assert resp.status == 403


def test_filters_exclude_internal(client):
    resp, body = client.get("/api/filters")
    names = [f["name"] for f in jbody(body)["filters"]]
    assert "text" in names
    assert "directory" in names
    assert "contained_files" not in names
    assert "source_children" not in names


def test_filters_list_the_builtin_text_filter_first(client):
    from wafer.app.webui.backend.session import QueryService
    from wafer.plugin.query.handler import filter_registry

    QueryService()
    resp, body = client.get("/api/filters")
    assert jbody(body)["filters"][0]["name"] == "text"
    assert filter_registry.is_builtin(filter_registry.get("text"))


def test_keys(client):
    resp, body = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    keys = jbody(body)["keys"]
    assert all(isinstance(k, str) and isinstance(n, int) for k, n in keys)
    names = [k for k, _ in keys]
    assert "prompt" in names
    assert "path" in names
    freqs = [n for _, n in keys]
    assert freqs == sorted(freqs, reverse=True)


def test_keys_unknown_db(client):
    resp, _ = client.get("/api/keys", params={"db": "nope"})
    assert resp.status == 404


def test_keys_missing_db(client):
    resp, _ = client.get("/api/keys")
    assert resp.status == 400


def test_sorts(client):
    resp, body = client.get("/api/sorts")
    sorts = jbody(body)["sorts"]
    assert "name" in sorts
    assert "path" in sorts
    assert "none" in sorts


def test_origin_mismatch_rejected(client):
    resp, _ = client.get("/api/dbs", headers={"Origin": "http://evil.example"})
    assert resp.status == 403


def test_cross_site_fetch_rejected(client):
    resp, _ = client.get("/api/dbs", headers={"Sec-Fetch-Site": "cross-site"})
    assert resp.status == 403


def test_same_origin_allowed(client, app):
    resp, _ = client.get("/api/dbs", headers={"Sec-Fetch-Site": "same-origin"})
    assert resp.status == 200


def test_loopback_host_headers_for_loopback_and_lan():
    from wafer.app.webui.backend.server import loopback_host_headers

    hosts = loopback_host_headers("127.0.0.1", 8787)
    assert hosts is not None
    assert "127.0.0.1:8787" in hosts and "localhost:8787" in hosts
    assert loopback_host_headers("0.0.0.0", 8787) is None


def run_middleware(host, headers=None, loopback_hosts=None, allowed_hosts=()):
    import asyncio

    from aiohttp import web

    from wafer.app.webui.backend.server import ALLOWED_HOSTS, LOOPBACK_HOST_HEADERS, same_origin_middleware

    app = {ALLOWED_HOSTS: allowed_hosts}
    if loopback_hosts is not None:
        app[LOOPBACK_HOST_HEADERS] = loopback_hosts

    class FakeRequest:
        def __init__(self):
            self.app = app
            self.host = host
            self.headers = headers or {}

    async def handler(_req):
        return web.Response()

    return asyncio.new_event_loop().run_until_complete(same_origin_middleware(FakeRequest(), handler))


def test_disallowed_host_rejected():
    from aiohttp import web

    with pytest.raises(web.HTTPForbidden):
        run_middleware("rebind.evil:80", loopback_hosts=frozenset({"127.0.0.1:1"}))


ALLOWED = ("nas.example.com", "*.home.example.net")


@pytest.mark.parametrize("loopback_hosts", [None, frozenset({"127.0.0.1:8787"})])
@pytest.mark.parametrize("host", ["nas.example.com", "NAS.example.com:8443", "nas.example.com.:8443", "pc.home.example.net", "a.b.home.example.net:80"])
def test_allowed_hosts_are_accepted_on_any_bind(host, loopback_hosts):
    assert run_middleware(host, loopback_hosts=loopback_hosts, allowed_hosts=ALLOWED).status == 200


@pytest.mark.parametrize("loopback_hosts", [None, frozenset({"127.0.0.1:8787"})])
@pytest.mark.parametrize("host", ["home.example.net", "evilhome.example.net", "nas.example.com.evil.org", "example.com", "other.example.org"])
def test_names_outside_allowed_hosts_are_still_rejected(host, loopback_hosts):
    from aiohttp import web

    with pytest.raises(web.HTTPForbidden):
        run_middleware(host, loopback_hosts=loopback_hosts, allowed_hosts=ALLOWED)


def test_rejected_host_is_logged_once(monkeypatch):
    from aiohttp import web

    from wafer.app.webui.backend import server

    logged = []
    monkeypatch.setattr(server, "_warned_hosts", set())
    monkeypatch.setattr(server.AppLogger, "warning", lambda message, **kwargs: logged.append(message))
    for _ in range(3):
        with pytest.raises(web.HTTPForbidden):
            run_middleware("unknown.example.org")
    assert len(logged) == 1 and "unknown.example.org" in logged[0] and "Allowed hosts" in logged[0]


@pytest.mark.parametrize(
    "host",
    ["100.101.102.103:8787", "192.168.1.10:8787", "[fd7a:115c:a1e0::1]:8787", "mypc:8787", "MyPC", "mypc.tail1234.ts.net:8787", "mypc.ts.net", "nas.local:8787", "nas.local.:8787", "nas.home.arpa"],
)
def test_network_bind_accepts_ip_and_private_names(host):
    assert run_middleware(host).status == 200


@pytest.mark.parametrize("host", ["evil.example:8787", "rebind.attacker.com", "100.64.0.1.nip.io:8787", "ts.net.evil.com", "rebind.attacker.com.:8787", "", ".", "[bad:8787"])
def test_network_bind_rejects_public_domain_names(host):
    from aiohttp import web

    with pytest.raises(web.HTTPForbidden):
        run_middleware(host)


def test_null_origin_rejected():
    from aiohttp import web

    with pytest.raises(web.HTTPForbidden):
        run_middleware("127.0.0.1:8787", headers={"Origin": "null"})


def test_matching_origin_allowed():
    assert run_middleware("127.0.0.1:8787", headers={"Origin": "http://127.0.0.1:8787"}).status == 200


def test_query_body_not_object_rejected(client):
    resp, _ = client.post("/api/query", json=["not", "an", "object"])
    assert resp.status == 400


def test_query_sort_not_string_rejected(client):
    resp, _ = client.post("/api/query", json={"db": DB, "sort": []})
    assert resp.status == 400


def test_query_filter_name_not_string_rejected(client):
    resp, _ = client.post("/api/query", json={"db": DB, "filters": [{"name": []}]})
    assert resp.status == 400


def test_folders_unknown_db(client):
    resp, _ = client.get("/api/folders", params={"db": "nope"})
    assert resp.status == 404


@pytest.fixture
def key_scan_calls(app, monkeypatch):
    from wafer.app.webui.backend.session import QUERY_SERVICE

    service = app[QUERY_SERVICE]
    original = service.composer.list_all_keys
    calls = []

    def counted(*args):
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(service.composer, "list_all_keys", counted)
    return calls


def test_keys_are_cached_across_requests(client, key_scan_calls):
    resp, first = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    resp, second = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200

    assert jbody(first) == jbody(second)
    assert len(key_scan_calls) == 1


def test_keys_scan_once_for_concurrent_requests(client, key_scan_calls):
    async def both():
        return await asyncio.gather(
            client.raw.get("/api/keys", params={"db": DB}),
            client.raw.get("/api/keys", params={"db": DB}),
        )

    responses = client.loop.run_until_complete(both())
    assert [r.status for r in responses] == [200, 200]
    assert len(key_scan_calls) == 1


def _wait_until(loop, predicate, timeout=5.0):
    async def waiter():
        deadline = time.monotonic() + timeout
        while not predicate():
            assert time.monotonic() < deadline, "timed out waiting for the background key scan"
            await asyncio.sleep(0.01)

    loop.run_until_complete(waiter())


def test_keys_serve_stale_cache_while_refreshing(client, app, monkeypatch):
    from wafer.app.webui.backend.session import QUERY_SERVICE

    service = app[QUERY_SERVICE]
    original = service.composer.list_all_keys
    calls = []

    def counted(*args):
        calls.append(args)
        if len(calls) == 1:
            return original(*args)
        return [("refreshed", 1)]

    monkeypatch.setattr(service.composer, "list_all_keys", counted)

    resp, first = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    assert "prompt" in [k for k, _ in jbody(first)["keys"]]

    service.invalidate_keys(DB)
    resp, stale = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    assert jbody(stale) == jbody(first)

    _wait_until(client.loop, lambda: len(calls) == 2)
    resp, fresh = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    assert jbody(fresh)["keys"] == [["refreshed", 1]]


def test_keys_retry_after_a_failed_refresh(client, app, monkeypatch):
    from wafer.app.webui.backend import session as session_module
    from wafer.app.webui.backend.session import QUERY_SERVICE

    monkeypatch.setattr(session_module, "KEY_SCAN_RETRY_COOLDOWN", 0.05)
    service = app[QUERY_SERVICE]
    original = service.composer.list_all_keys
    calls = []

    def counted(*args):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("scan boom")
        return original(*args)

    monkeypatch.setattr(service.composer, "list_all_keys", counted)

    resp, first = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200

    service.invalidate_keys(DB)
    resp, stale = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    assert jbody(stale) == jbody(first)

    _wait_until(client.loop, lambda: DB in service._key_retry_after)
    assert DB in service._key_stale
    resp, still_stale = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    assert jbody(still_stale) == jbody(first)
    assert len(calls) == 2, "a request inside the retry cooldown must not start another scan"

    _wait_until(client.loop, lambda: time.monotonic() >= service._key_retry_after[DB])
    resp, retried = client.get("/api/keys", params={"db": DB})
    assert resp.status == 200
    assert jbody(retried) == jbody(first)
    _wait_until(client.loop, lambda: len(calls) == 3)


def test_items_carry_the_source_mtime(client, dataset, query):
    qid, _ = query(DB, sort="name", ascending=True)
    resp, body = client.get(f"/api/query/{qid}/items?offset=0&limit=1")
    item = jbody(body)["items"][0]
    assert item["mtime"] == os.stat(item["source"]).st_mtime


def test_folders_check_the_parent_off_the_event_loop(client, dataset, monkeypatch):
    import threading

    from wafer.app.webui.backend import api

    threads = []
    original = api.safe_is_dir

    def recorded(p):
        threads.append(threading.current_thread())
        return original(p)

    monkeypatch.setattr(api, "safe_is_dir", recorded)
    resp, _ = client.get("/api/folders", params={"db": DB, "path": dataset["images"]})
    assert resp.status == 200
    assert threads and threading.main_thread() not in threads
