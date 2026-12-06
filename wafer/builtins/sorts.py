from __future__ import annotations

from random import shuffle

from ..plugin.query.base import BaseSortPlugin
from ..core.common.formatting import natural_key


class NoSort(BaseSortPlugin):
    NAME = "none"


class NaturalPathSort(BaseSortPlugin):
    NAME = "path"
    SORT_COLUMN = "path"

    @classmethod
    def sort_rows(cls, rows, ascending):
        rows.sort(key=lambda r: natural_key(r["path"] or ""), reverse=not ascending)
        return rows


class NaturalNameSort(BaseSortPlugin):
    NAME = "name"
    SORT_COLUMN = "name"

    @classmethod
    def sort_rows(cls, rows, ascending):
        rows.sort(key=lambda r: natural_key(r["name"] or ""), reverse=not ascending)
        return rows


class ModifiedSort(BaseSortPlugin):
    NAME = "modified"
    SORT_COLUMN = "modified"


class CreatedSort(BaseSortPlugin):
    NAME = "created"
    SORT_COLUMN = "created"


class SizeSort(BaseSortPlugin):
    NAME = "size"
    SORT_COLUMN = "size"


class CollectedSort(BaseSortPlugin):
    NAME = "collected"
    SORT_COLUMN = "collected"


class RandomSort(BaseSortPlugin):
    NAME = "random"

    @classmethod
    def sort_rows(cls, rows, ascending):
        shuffle(rows)
        return rows
