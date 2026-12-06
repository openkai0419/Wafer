import sqlite3
from collections import Counter

from wafer.plugin import BaseParserPlugin, ParserResult
from wafer.core.common.hashes import HASH_FAILED
from wafer.core.db.path_values import read_in_chunks

TAG = "has_duplicate"
SAME_NAME = "has_same_name"


def file_name(source: str) -> str:
    return source.rsplit("/", 1)[-1].casefold()


class DuplicateParser(BaseParserPlugin):
    NAME = "duplicate"
    DISPLAY_NAME = "Duplicate"
    PRIORITY = 90
    DEFAULT_ENABLED = False
    TRIGGER_KEYS = ("file_hash",)
    BATCH_SIZE = 600
    MAX_WORKERS = 1

    @classmethod
    def peers(cls, cursor: sqlite3.Cursor, sources: list[str]) -> list[str]:
        placeholders = ",".join("?" * len(sources))
        rows = cursor.execute(
            f"SELECT DISTINCT peer.source FROM sources AS own JOIN sources AS peer ON peer.hash_id = own.hash_id "
            f"WHERE own.source IN ({placeholders}) AND own.hash_id NOT IN (SELECT id FROM hashes WHERE file_hash = ?)",
            [*sources, HASH_FAILED],
        )
        return [row[0] for row in rows]

    def process(self, path: str, file_info: tuple, metadata: dict) -> ParserResult:
        return self.process_batch([path], {path: file_info}, {path: metadata})[-1]

    def process_batch(self, paths: list[str], file_info: dict[str, tuple], metadata: dict[str, dict]) -> list[ParserResult]:
        hashes = {path: self.valid_hash(file_info[path]) for path in paths}
        members = self.read_db(lambda conn: self.read_members(conn, list(dict.fromkeys(h for h in hashes.values() if h))))
        names = {file_hash: Counter(file_name(source) for source in sources) for file_hash, sources in members.items()}
        member_sets = {file_hash: set(sources) for file_hash, sources in members.items()}
        results = []
        for path in paths:
            file_hash = hashes[path]
            if not file_hash:
                results.append(ParserResult(source=path, status=None, delete_meta_keys=[f"{self.NAME}.{SAME_NAME}"]))
                results.append(ParserResult(source=path, status=False))
                continue
            shared = len(members.get(file_hash, ())) > 1
            own = path in member_sets.get(file_hash, ())
            same_name = names.get(file_hash, Counter())[file_name(path)] > own
            results.append(
                ParserResult(
                    source=path,
                    status=True,
                    tags={TAG: "1"} if shared else None,
                    delete_tag_keys=None if shared else [f"{self.NAME}.{TAG}"],
                    meta_info={SAME_NAME: "1"} if same_name else None,
                    delete_meta_keys=None if same_name else [f"{self.NAME}.{SAME_NAME}"],
                )
            )
        return results

    @staticmethod
    def valid_hash(file_info: tuple) -> str | None:
        file_hash = file_info[2] if len(file_info) > 2 else None
        return None if not file_hash or file_hash == HASH_FAILED else file_hash

    @staticmethod
    def read_members(conn, hashes: list[str]) -> dict[str, list[str]]:
        members: dict[str, list[str]] = {}

        def read(conn, chunk, placeholders):
            for file_hash, source in conn.execute(f"SELECT h.file_hash, s.source FROM hashes AS h JOIN sources AS s ON s.hash_id = h.id WHERE h.file_hash IN ({placeholders})", chunk):
                members.setdefault(file_hash, []).append(source)

        read_in_chunks(conn, hashes, read)
        return members
