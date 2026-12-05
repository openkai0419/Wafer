import pytest

from wafer.core.db.file_db import FileDB


class CollectionDB:
    def __init__(self, writer: FileDB):
        self.writer = writer

    def add_source(self, source: str, file_hash: str):
        self.writer.upsert_sources([(source, file_hash, 1, 1.0, None, None)], [(source, source, None, 1.0, None)])

    def dispatch(self, source: str, plugin: str):
        self.writer.insert_pending([source], [plugin])
        self.writer.mark_dispatched([source], plugin)

    def status(self, source: str, plugin: str) -> str | None:
        row = self._query("SELECT status FROM collection_status WHERE source = ? AND collector = ?", source, plugin)
        return row[0][0] if row else None

    def meta(self, path: str) -> dict[str, str]:
        return dict(self._query("SELECT key, value FROM meta_info WHERE path = ?", path))

    def tags(self, file_hash: str) -> dict[str, str]:
        return dict(self._query("SELECT key, value FROM tags WHERE file_hash = ?", file_hash))

    def _query(self, sql: str, *params) -> list[tuple]:
        return self.writer.conn.execute(sql, params).fetchall()


@pytest.fixture
def collection_db(tmp_path):
    writer = FileDB(tmp_path / "test.db")
    writer.start()
    writer.initialize_database()
    yield CollectionDB(writer)
    writer.close()
