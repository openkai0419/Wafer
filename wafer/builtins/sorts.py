from __future__ import annotations

from random import shuffle

from ..plugin.query.base import BaseSortPlugin
from ..core.common.formatting import natural_key


class NoSort(BaseSortPlugin):
    NAME = "none"
    DISPLAY_NAME = "None"


class NaturalPathSort(BaseSortPlugin):
    NAME = "path"
    DISPLAY_NAME = "Path"
    SORT_COLUMN = "path"

    @classmethod
    def sort_rows(cls, rows, ascending):
        rows.sort(key=lambda r: natural_key(r["path"] or ""), reverse=not ascending)
        return rows


class NaturalNameSort(BaseSortPlugin):
    NAME = "name"
    DISPLAY_NAME = "Name"
    SORT_COLUMN = "name"

    @classmethod
    def sort_rows(cls, rows, ascending):
        rows.sort(key=lambda r: natural_key(r["name"] or ""), reverse=not ascending)
        return rows


class ModifiedSort(BaseSortPlugin):
    NAME = "modified"
    DISPLAY_NAME = "Modified"
    SORT_COLUMN = "modified"


class CreatedSort(BaseSortPlugin):
    NAME = "created"
    DISPLAY_NAME = "Created"
    SORT_COLUMN = "created"


class SizeSort(BaseSortPlugin):
    NAME = "size"
    DISPLAY_NAME = "Size"
    SORT_COLUMN = "size"


class CollectedSort(BaseSortPlugin):
    NAME = "collected"
    DISPLAY_NAME = "Collected"
    SORT_COLUMN = "collected"


class RandomSort(BaseSortPlugin):
    NAME = "random"
    DISPLAY_NAME = "Random"

    @classmethod
    def sort_rows(cls, rows, ascending):
        shuffle(rows)
        return rows
