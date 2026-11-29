from __future__ import annotations

import argparse
import json
import os
import sqlite3
import statistics
import subprocess
import sys
import tarfile
import time
from collections import Counter
from pathlib import Path

import pytest

pytestmark = [pytest.mark.benchmark, pytest.mark.timeout(0)]

REPO_ROOT = Path(__file__).resolve().parents[2]
RESULT_PREFIX = "PEERS_BENCH_RESULT "
DUPLICATE_PARSERS = ["duplicate", "full_hash"]
VARIANTS = ["before", "before+dup", "after", "after+dup"]
ROUNDS = int(os.environ.get("WAFER_PEERS_BENCH_ROUNDS", "4"))
DB_NAME = os.environ.get("WAFER_PEERS_BENCH_DB", "nai")
MANY_FOLDERS = int(os.environ.get("WAFER_PEERS_BENCH_FOLDERS", "1000"))
HASH_UPDATES = int(os.environ.get("WAFER_PEERS_BENCH_HASH_UPDATES", "10000"))
GROUP_SIZE = int(os.environ.get("WAFER_PEERS_BENCH_GROUP", "3000"))
PARSE_BATCH = 600
SCAN_CHUNK = 400
GROUP_HASH = "peers_bench_group_hash"
FAST_PREFIX = "peers_bench_fast_"


def parent_of(source: str) -> str:
    return source.rsplit("/", 1)[0]


def ancestors(folder: str):
    parts = folder.split("/")
    for depth in range(1, len(parts) + 1):
        yield "/".join(parts[:depth])


def select_targets(master: Path) -> dict:
    conn = sqlite3.connect(f"file:{master}?mode=ro", uri=True)
    try:
        sources = [row[0] for row in conn.execute("SELECT source FROM sources ORDER BY source")]
    finally:
        conn.close()
    folder_counts = Counter(folder for source in sources for folder in ancestors(parent_of(source)))
    big_folder = max((f for f, n in folder_counts.items() if 10_000 <= n <= len(sources) // 2), key=lambda f: (folder_counts[f], f))
    direct = Counter(parent_of(source) for source in sources)
    leaves = sorted(f for f in direct if folder_counts[f] == direct[f])
    small_folders = sorted(leaves, key=lambda f: (direct[f], f))[:MANY_FOLDERS]
    in_big = [source for source in sources if source.startswith(big_folder + "/")]
    group = in_big[-GROUP_SIZE:]
    return {
        "big_folder": big_folder,
        "big_folder_sources": len(in_big),
        "small_folders": small_folders,
        "small_folder_sources": sum(direct[f] for f in small_folders),
        "hash_updates": in_big[:HASH_UPDATES],
        "group": group,
        "added": f"{parent_of(group[0])}/peers_bench_added.png",
    }


def header_counter(path: Path) -> bytes:
    with open(path, "rb") as f:
        return f.read(100)[24:28]


def discard_wal(path: Path):
    for suffix in ("-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)


def remove_db(path: Path):
    path.unlink(missing_ok=True)
    discard_wal(path)


def run_driver(root: Path, scenario: str, variant: str, workdir: Path, extra: list[str] = ()) -> dict:
    master = workdir / f"{DB_NAME}.db"
    counter = header_counter(master)
    cmd = [sys.executable, str(Path(__file__).resolve()), "--root", str(root), "--scenario", scenario, "--variant", variant, "--workdir", str(workdir), *extra]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    discard_wal(master)
    remove_db(workdir / "fresh.db")
    assert header_counter(master) == counter, "the benchmark wrote into the master copy"
    lines = [line for line in proc.stdout.splitlines() if line.startswith(RESULT_PREFIX)]
    assert proc.returncode == 0 and lines, f"{scenario}/{variant} failed:\n{proc.stdout[-3000:]}\n{proc.stderr[-5000:]}"
    if proc.stderr.strip() and "--cprofile" in extra:
        print(proc.stderr)
    return json.loads(lines[-1][len(RESULT_PREFIX) :])


def interleaved(base_root: Path, workdir: Path, scenario: str) -> dict[str, list[dict]]:
    roots = {"before": base_root, "after": REPO_ROOT}
    run_driver(roots["after"], scenario, "after+dup", workdir)
    results: dict[str, list[dict]] = {variant: [] for variant in VARIANTS}
    for round_index in range(ROUNDS):
        order = VARIANTS if round_index % 2 == 0 else list(reversed(VARIANTS))
        for variant in order:
            results[variant].append(run_driver(roots[variant.split("+")[0]], scenario, variant, workdir))
    return results


def summarize(scenario: str, results: dict[str, list[dict]]) -> dict[str, dict]:
    summary = {}
    for variant, runs in results.items():
        summary[variant] = {
            "wall": statistics.median(r["wall"] for r in runs),
            "cpu": statistics.median(r["cpu"] for r in runs),
            "walls": [round(r["wall"], 3) for r in runs],
            "pending": runs[-1]["pending"],
            "finder": runs[-1]["finder"],
            "peak_mb": max(r.get("peak_mb", 0.0) for r in runs),
            "detail": runs[-1].get("detail", {}),
        }
    off = summary["after"]["wall"] / summary["before"]["wall"]
    on = summary["after+dup"]["wall"] / summary["before+dup"]["wall"]
    print(f"\n[peers] {scenario}: after/before disabled={off:.2f} enabled={on:.2f}")
    print("| variant | wall median s | cpu median s | walls | pending | finder calls/peers | peak MB |")
    print("|---|---|---|---|---|---|---|")
    for variant, s in summary.items():
        print(f"| {variant} | {s['wall']:.3f} | {s['cpu']:.3f} | {s['walls']} | {s['pending']} | {s['finder']} | {s['peak_mb']:.0f} |")
    print(f"detail: {summary['after+dup']['detail']}")
    return summary


@pytest.fixture(scope="module")
def bench_env(tmp_path_factory):
    from test_support.app_data import REAL_APP_DATA_DIR

    source_db = REAL_APP_DATA_DIR / "data" / f"{DB_NAME}.db"
    if not source_db.exists():
        pytest.skip(f"{source_db} not found")
    workdir = Path(os.environ.get("WAFER_PEERS_BENCH_DIR") or tmp_path_factory.mktemp("peers_bench"))
    workdir.mkdir(parents=True, exist_ok=True)
    master = workdir / f"{DB_NAME}.db"
    if not master.exists():
        src = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True)
        dst = sqlite3.connect(master)
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=WAL")
        finally:
            dst.close()
            src.close()
    discard_wal(master)
    base_root = Path(os.environ.get("WAFER_PEERS_BENCH_BASE") or workdir / "bench_base")
    if not (base_root / "wafer").exists():
        base_sha = subprocess.run(["git", "merge-base", "HEAD", "main_develop"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.strip()
        archive = workdir / "bench_base.tar"
        subprocess.run(["git", "archive", "--format=tar", "-o", str(archive), base_sha, "wafer", "extensions"], cwd=REPO_ROOT, check=True)
        with tarfile.open(archive) as tar:
            tar.extractall(base_root, filter="data")
        archive.unlink()
    targets_file = workdir / "targets.json"
    if not targets_file.exists():
        targets_file.write_text(json.dumps(select_targets(master), ensure_ascii=False), encoding="utf-8")
    targets = json.loads(targets_file.read_text(encoding="utf-8"))
    print(f"\n[peers] db={DB_NAME} big_folder={targets['big_folder_sources']} small_folders={len(targets['small_folders'])}/{targets['small_folder_sources']} group={len(targets['group'])}")
    return base_root, workdir


def test_register_all_sources(bench_env):
    summary = summarize("register", interleaved(*bench_env, "register"))
    assert sum(summary["after+dup"]["pending"].values()) > 0


def test_delete_one_big_folder(bench_env):
    summary = summarize("delete_big_folder", interleaved(*bench_env, "delete_big_folder"))
    assert summary["after+dup"]["finder"][0] > 0


def test_delete_many_small_folders(bench_env):
    summary = summarize("delete_small_folders", interleaved(*bench_env, "delete_small_folders"))
    assert summary["after+dup"]["finder"][0] > 0


def test_full_hash_flush(bench_env):
    summary = summarize("full_hash_flush", interleaved(*bench_env, "full_hash_flush"))
    assert summary["after+dup"]["pending"].get("duplicate", 0) > 0


@pytest.mark.parametrize("scenario", ["group_add", "group_delete", "group_parse"])
def test_large_same_hash_group(bench_env, scenario):
    summary = summarize(scenario, interleaved(*bench_env, scenario))
    if scenario != "group_parse":
        assert summary["after+dup"]["pending"].get("duplicate", 0) >= GROUP_SIZE - 1


class Driver:
    def __init__(self, args):
        self.args = args
        self.after = args.variant.startswith("after")
        self.enabled = args.variant.endswith("+dup")
        self.workdir = Path(args.workdir)
        self.master = self.workdir / f"{DB_NAME}.db"
        self.targets = json.loads((self.workdir / "targets.json").read_text(encoding="utf-8"))
        self.finder_calls = 0
        self.finder_peers = 0
        self.detail: dict = {}

    def parsers(self, scenario: str) -> list[str]:
        if self.enabled:
            return DUPLICATE_PARSERS
        return ["full_hash"] if scenario == "full_hash_flush" else []

    def open(self, path: Path, scenario: str, fresh: bool = False):
        from wafer.core.db.file_db import FileDB

        db = FileDB(path)
        db.start()
        db.conn.execute("PRAGMA wal_autocheckpoint=0")
        if fresh:
            db.initialize_database()
        if self.after:
            from wafer.plugin.parser.handler import parser_resolver
            from extensions.duplicate.duplicate import DuplicateParser
            from extensions.duplicate.full_hash import FullHashParser

            parser_resolver.registry.register(DuplicateParser)
            parser_resolver.registry.register(FullHashParser)
            finder = parser_resolver.peer_finder(self.parsers(scenario))
            if finder is not None:

                def counted(cursor, sources):
                    found = finder(cursor, sources)
                    self.finder_calls += 1
                    self.finder_peers += sum(len(peers) for peers in found.values())
                    return found

                db.peer_finder = counted
        return db

    def requeue(self, db, returned, scenario: str, hash_writer: str | None = None):
        names = [name for name in self.parsers(scenario) if not (self.after and name == hash_writer)]
        if returned and names:
            db.insert_pending_collection(list(returned), names)

    @staticmethod
    def settle_statuses(db, sources=None):
        with db.conn:
            if sources is None:
                db.conn.execute("UPDATE collection_status SET status = 'ok' WHERE collector IN ('duplicate', 'full_hash') AND status != 'ok'")
            else:
                db.conn.execute(
                    "UPDATE collection_status SET status = 'ok' WHERE collector IN ('duplicate', 'full_hash') AND source IN (SELECT value FROM json_each(?))",
                    (json.dumps(sources),),
                )

    @staticmethod
    def pending(db) -> dict[str, int]:
        rows = db.conn.execute("SELECT collector, COUNT(*) FROM collection_status WHERE status = 'pending' AND collector IN ('duplicate', 'full_hash') GROUP BY collector")
        return dict(rows.fetchall())

    def register(self):
        conn = sqlite3.connect(f"file:{self.master}?mode=ro", uri=True)
        try:
            sources = conn.execute("SELECT source, file_hash, size, modified, created, collected FROM sources ORDER BY source").fetchall()
            files: dict[str, list[tuple]] = {}
            for row in conn.execute("SELECT path, source, name, aspect_ratio, source_extension FROM files"):
                files.setdefault(row[1], []).append(row)
        finally:
            conn.close()
        db = self.open(self.workdir / "fresh.db", "register", fresh=True)
        chunks = [sources[i : i + SCAN_CHUNK] for i in range(0, len(sources), SCAN_CHUNK)]
        image_chunks = [[entry for source in chunk for entry in files.get(source[0], ())] for chunk in chunks]

        def op():
            for chunk, images in zip(chunks, image_chunks):
                db.upsert_basic_sources(chunk, images)
                db.try_checkpoint("PASSIVE")

        self.detail["sources"] = len(sources)
        return db, op

    def delete_trees(self, scenario: str, prefixes: list[str]):
        db = self.open(self.master, scenario)
        self.settle_statuses(db)
        before_count = db.conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]

        def op():
            self.requeue(db, db.delete_sources_by_path_prefixes(prefixes), scenario)

        def after_op():
            self.detail["deleted"] = before_count - db.conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
            self.detail["prefixes"] = len(prefixes)

        return db, op, after_op

    def full_hash_flush(self):
        db = self.open(self.master, "full_hash_flush")
        self.settle_statuses(db)
        chosen = self.targets["hash_updates"]
        with db.conn:
            real = dict(db.conn.execute("SELECT source, file_hash FROM sources WHERE source IN (SELECT value FROM json_each(?))", (json.dumps(chosen),)).fetchall())
            db.conn.executemany("INSERT OR IGNORE INTO hash_index (file_hash) VALUES (?)", [(FAST_PREFIX + h,) for h in set(real.values())])
            db.conn.executemany("UPDATE sources SET file_hash = ? WHERE source = ?", [(FAST_PREFIX + h, s) for s, h in real.items()])
            db.conn.execute(
                "UPDATE collection_status SET status = 'dispatched' WHERE collector = 'full_hash' AND source IN (SELECT value FROM json_each(?))",
                (json.dumps(chosen),),
            )
        updates = [(s, h, "full_hash", FAST_PREFIX + h) if self.after else (s, h) for s, h in real.items()]

        def op():
            self.requeue(db, db.update_source_hashes(updates), "full_hash_flush", hash_writer="full_hash")

        self.detail["updates"] = len(updates)
        return db, op

    def setup_group(self, scenario: str):
        db = self.open(self.master, scenario)
        group = self.targets["group"]
        with db.conn:
            db.conn.execute("INSERT OR IGNORE INTO hash_index (file_hash) VALUES (?)", (GROUP_HASH,))
            db.conn.execute("UPDATE sources SET file_hash = ? WHERE source IN (SELECT value FROM json_each(?))", (GROUP_HASH, json.dumps(group)))
        self.settle_statuses(db, group)
        return db, group

    def group_add(self):
        db, group = self.setup_group("group_add")
        added = self.targets["added"]
        size, modified = db.conn.execute("SELECT size, modified FROM sources WHERE source = ?", (group[0],)).fetchone()

        def op():
            db.upsert_basic_sources([(added, GROUP_HASH, size, modified, None, None)], [(added, added, None, 1.0, ".png")])

        return db, op

    def group_delete(self):
        db, group = self.setup_group("group_delete")

        def op():
            self.requeue(db, db.delete_sources_by_paths([group[1]]), "group_delete")

        return db, op

    def group_parse(self):
        db, group = self.setup_group("group_parse")
        import wafer.core.common.paths as paths
        from extensions.duplicate.duplicate import DuplicateParser

        paths.data_db_path = lambda name: str(self.master)
        parser = DuplicateParser()
        parser.db_name = DB_NAME
        batch = group[:PARSE_BATCH]
        info = {path: (0.0, 0, GROUP_HASH) for path in batch}
        meta = {path: {} for path in batch}
        parser.process_batch(batch[:1], info, meta)

        def op():
            self.detail["results"] = len(parser.process_batch(batch, info, meta))

        return db, op

    def run(self):
        scenario = self.args.scenario
        after_op = None
        if scenario == "register":
            db, op = self.register()
        elif scenario == "delete_big_folder":
            db, op, after_op = self.delete_trees(scenario, [self.targets["big_folder"]])
        elif scenario == "delete_small_folders":
            db, op, after_op = self.delete_trees(scenario, self.targets["small_folders"])
        else:
            db, op = getattr(self, scenario)()
        measure(op, self, db, after_op)


def measure(op, driver: Driver, db, after_op):
    import gc

    import psutil

    process = psutil.Process()
    gc.collect()
    rss = process.memory_info().rss
    if driver.args.tracemalloc:
        import tracemalloc

        tracemalloc.start()
    profiler = None
    if driver.args.cprofile:
        import cProfile

        profiler = cProfile.Profile()
        profiler.enable()
    wall0, cpu0 = time.perf_counter(), time.process_time()
    op()
    wall, cpu = time.perf_counter() - wall0, time.process_time() - cpu0
    if profiler is not None:
        import pstats

        profiler.disable()
        pstats.Stats(profiler, stream=sys.stderr).sort_stats("cumulative").print_stats(25)
    peak_mb = (process.memory_info().peak_wset - rss) / 2**20
    traced_mb = None
    if driver.args.tracemalloc:
        import tracemalloc

        traced_mb = tracemalloc.get_traced_memory()[1] / 2**20
        tracemalloc.stop()
    if after_op is not None:
        after_op()
    result = {
        "wall": wall,
        "cpu": cpu,
        "peak_mb": peak_mb,
        "traced_mb": traced_mb,
        "pending": Driver.pending(db),
        "finder": [driver.finder_calls, driver.finder_peers],
        "detail": driver.detail,
    }
    sys.stdout.write(RESULT_PREFIX + json.dumps(result) + "\n")
    sys.stdout.flush()
    os._exit(0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--variant", required=True, choices=VARIANTS)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--cprofile", action="store_true")
    parser.add_argument("--tracemalloc", action="store_true")
    args = parser.parse_args()
    sys.path[:0] = [args.root, str(REPO_ROOT)]
    from test_support.app_data import isolate_app_data

    isolate_app_data()
    Driver(args).run()


if __name__ == "__main__":
    main()
