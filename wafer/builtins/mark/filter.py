from __future__ import annotations

from ...plugin import BaseFilterPlugin
from ...core.db.query import key_value_file_condition, placeholders
from ...core.profiling import profiler

from .registry import MarkRegistry
from .widget import MarkFilterWidget


def no_value_conditions(_value):
    return [], []


class MarkFilter(BaseFilterPlugin):
    NAME = "mark"
    DISPLAY_NAME = "Mark"
    DEFAULT_ENABLED = True

    @classmethod
    def create_widget(cls, parent=None):
        return MarkFilterWidget(parent)

    @classmethod
    def read_params(cls, widget):
        return widget.read_params()

    @classmethod
    def write_params(cls, widget, params):
        widget.write_params(params)

    @classmethod
    def inheritable_params(cls, params):
        return {k: params[k] for k in ("mode",) if k in params}

    @staticmethod
    def mark_keys(params) -> tuple[list[str], bool]:
        keys = list(dict.fromkeys(MarkRegistry.key(str(mark_id)) for mark_id in params.get("mark_ids") or []))
        return keys, (params.get("mode") or "OR").upper() == "AND" and len(keys) > 1

    @classmethod
    @profiler.profile
    def build_file_condition(cls, params, normalize_path, files_alias="f"):
        keys, every = cls.mark_keys(params)
        if not keys:
            return None, []
        groups = [[key] for key in keys] if every else [keys]
        parts, bind = [], []
        for group in groups:
            arms = [key_value_file_condition(table, no_value_conditions, files_alias, keys=group) for table in ("meta_info", "tags")]
            parts.append(f"({' OR '.join(sql for sql, _ in arms)})")
            bind.extend(p for _, arm_params in arms for p in arm_params)
        return " AND ".join(parts), bind

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        keys, every = cls.mark_keys(params)
        if not keys:
            return None, []
        marks = placeholders(keys)
        base = (
            f"SELECT mi.file_id AS id, mi.key_id AS mark FROM keys AS k JOIN meta_info AS mi ON mi.key_id = k.id WHERE k.key IN ({marks}) "
            f"UNION ALL "
            f"SELECT f.id, t.key_id AS mark FROM keys AS k "
            f"JOIN tags AS t ON t.key_id = k.id "
            f"JOIN sources AS s ON s.hash_id = t.hash_id "
            f"JOIN files AS f ON f.source_id = s.id "
            f"WHERE k.key IN ({marks})"
        )
        base_params = list(keys) + list(keys)
        if every:
            sql = f"SELECT id FROM ({base}) GROUP BY id HAVING COUNT(DISTINCT mark) >= ?"
            return sql, base_params + [len(keys)]
        return f"SELECT DISTINCT id FROM ({base})", base_params
