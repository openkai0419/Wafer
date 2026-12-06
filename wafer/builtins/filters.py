from __future__ import annotations

from functools import partial

from ..constants import VIRTUAL_PATH_SEPARATOR
from ..core.common.paths import child_prefix
from ..core.db.db_utils import build_like_condition
from ..core.db.query import ALL_FILES_SQL, key_file_conditions, key_file_queries, parse_keywords, path_prefix_condition
from ..core.db.schema import SOURCE_ID
from ..plugin.query.base import BaseFilterPlugin
from ..core.profiling import profiler


def _normalize_text_inputs(params):
    keys = params.get("keys") or []
    if isinstance(keys, str):
        keys = [keys]
    else:
        keys = list(keys)
    include, exclude = parse_keywords(
        params.get("keywords"),
        params.get("keyword_separator"),
        params.get("trim_keywords", True),
    )
    return keys, include, exclude


def _keyword_conditions(column, keywords, keyword_mode, query_mode):
    if not keywords:
        return [], []
    condition, params = build_like_condition(column, keywords, keyword_mode, query_mode)
    return [f"({condition})"], params


def _lacks_required_keys(params):
    return params.get("require_keys", True) and not _normalize_text_inputs(params)[0]


def _text_parts(params, key_parts):
    keys, include_kw, exclude_kw = _normalize_text_inputs(params)
    query_mode = params.get("query_mode", "LIKE")
    include = key_parts(keys, partial(_keyword_conditions, keywords=include_kw, keyword_mode=params.get("keyword_mode", "OR"), query_mode=query_mode))
    exclude = key_parts(keys, partial(_keyword_conditions, keywords=exclude_kw, keyword_mode="OR", query_mode=query_mode)) if exclude_kw else ([], [])
    return include, exclude


class TextFilter(BaseFilterPlugin):
    NAME = "text"
    DISPLAY_NAME = "Text"

    @classmethod
    def create_widget(cls, parent=None):
        from ..plugin.query.widgets import TextFilterWidget

        return TextFilterWidget(parent)

    @classmethod
    def read_params(cls, widget):
        return widget.read_params()

    @classmethod
    def write_params(cls, widget, params):
        widget.write_params(params)

    @classmethod
    def inheritable_params(cls, params):
        return {k: params[k] for k in ("keys", "query_mode", "keyword_mode", "keyword_separator", "trim_keywords") if k in params}

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        if _lacks_required_keys(params):
            return "SELECT id FROM files WHERE 0", []
        (parts, include_params), (exclude_parts, exclude_params) = _text_parts(params, key_file_queries)
        if not parts:
            return None, []
        if parts == [ALL_FILES_SQL] and not exclude_parts:
            return ALL_FILES_SQL, []
        subquery = " UNION ALL ".join(parts)
        if exclude_parts:
            subquery = f"SELECT sq.id FROM ({subquery}) AS sq WHERE sq.id NOT IN ({' UNION '.join(exclude_parts)})"
        return f"SELECT DISTINCT id FROM ({subquery})", [*include_params, *exclude_params]

    @classmethod
    @profiler.profile
    def build_file_condition(cls, params, normalize_path, files_alias="f"):
        if _lacks_required_keys(params):
            return "0", []
        (parts, include_params), (exclude_parts, exclude_params) = _text_parts(params, partial(key_file_conditions, files_alias=files_alias))
        if not parts:
            return None, []
        condition = f"({' OR '.join(parts)})"
        if exclude_parts:
            condition = f"{condition} AND ({' OR '.join(exclude_parts)}) IS NOT 1"
        return condition, [*include_params, *exclude_params]


class DirectoryFilter(BaseFilterPlugin):
    NAME = "directory"
    QUERY_SCOPE = "global"

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        condition, bind = cls.build_file_condition(params, normalize_path)
        if condition is None:
            return None, []
        return f"SELECT f.id FROM files AS f WHERE {condition}", bind

    @classmethod
    @profiler.profile
    def build_file_condition(cls, params, normalize_path, files_alias="f"):
        column = f"{files_alias}.path"
        directories = params.get("directories")
        if not directories:
            return None, []
        include_subfolders = params.get("include_subfolders", True)
        clauses, bind = [], []
        for d in directories:
            if not isinstance(d, str) or not d:
                continue
            prefix = child_prefix(normalize_path(d))
            clause, clause_bind = path_prefix_condition(column, prefix)
            if not include_subfolders:
                rest = f"(substr({column}, ?) || '{VIRTUAL_PATH_SEPARATOR}/')"
                clause = f"({clause} AND instr({rest}, '/') > instr({rest}, '{VIRTUAL_PATH_SEPARATOR}'))"
                clause_bind.extend([len(prefix) + 1, len(prefix) + 1])
            clauses.append(clause)
            bind.extend(clause_bind)
        if not clauses:
            return None, []
        return f"({' OR '.join(clauses)})", bind


class ContainedFilesFilter(BaseFilterPlugin):
    NAME = "contained_files"
    DISPLAY_NAME = "Contained Files"
    QUERY_SCOPE = "global"
    INTERNAL_FILTER = True

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        if params.get("include", True):
            return None, []
        return "SELECT id FROM files WHERE source_extension IS NULL", []


class SourceChildrenFilter(BaseFilterPlugin):
    NAME = "source_children"
    INTERNAL_FILTER = True

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        source = params.get("source")
        if not isinstance(source, str) or not source:
            return None, []
        normalized = normalize_path(source)
        condition, bind = path_prefix_condition("path", f"{normalized}{VIRTUAL_PATH_SEPARATOR}")
        return f"SELECT id FROM files WHERE source_id = {SOURCE_ID} AND {condition}", [normalized, *bind]
