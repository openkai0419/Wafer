import pytest

from wafer.core.db.file_db import FileDB
from test_support.db_rows import file_rows, meta_rows, source_rows, status_rows, tag_rows


class CollectionDB:
    def __init__(self, writer: FileDB):
        self.writer = writer

    def add_source(self, source: str, file_hash: str):
        self.writer.upsert_sources([(source, file_hash, 1, 1.0, None, None)], [(source, source, None, 1.0, None)])

    def dispatch(self, source: str, plugin: str):
        self.writer.insert_pending([source], [plugin])
        self.writer.mark_dispatched([source], plugin)

    def status(self, source: str, plugin: str) -> str | None:
        return next((status for _, name, status, _ in status_rows(self.writer.conn, source) if name == plugin), None)

    def meta(self, path: str) -> dict[str, str]:
        return {key: value for _, key, value, *_ in meta_rows(self.writer.conn, path)}

    def file_paths(self, source: str) -> set[str]:
        return {path for path, file_source, *_ in file_rows(self.writer.conn) if file_source == source}

    def source_hash(self, source: str) -> str | None:
        return next((file_hash for name, file_hash, *_ in source_rows(self.writer.conn) if name == source), None)

    def tags(self, file_hash: str) -> dict[str, str]:
        return {key: value for _, key, value, *_ in tag_rows(self.writer.conn, file_hash)}


@pytest.fixture
def collection_db(tmp_path):
    writer = FileDB(tmp_path / "test.db")
    writer.start()
    writer.initialize_database()
    yield CollectionDB(writer)
    writer.close()
