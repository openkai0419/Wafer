from __future__ import annotations

from ...constants import VIRTUAL_PATH_SEPARATOR
from ...core.common.formatting import natural_key
from ...core.common.virtual_paths import source_path
from ...core.profiling import profiler
from ...core.db.schema import schema_columns
from ...core.db.query import _kv_sort_join, ALL_FILES_SQL, SYSTEM_FILE_HASH_KEY, STANDARD_KEYS_FILES, STANDARD_KEYS_SOURCES, key_ids_sql, where_clause

FILES_WITH_SOURCES = "files AS f JOIN sources AS s ON s.id = f.source_id"
CONTAINED_SEPARATE = "separate"
CONTAINED_GROUPED = "grouped"
CONTAINED_GROUPED_REVERSED = "grouped_reversed"
CONTAINED_ORDERS = (CONTAINED_SEPARATE, CONTAINED_GROUPED, CONTAINED_GROUPED_REVERSED)


def normalize_contained_order(value) -> str:
    return value if value in CONTAINED_ORDERS else CONTAINED_SEPARATE


SET_OPERATORS = {"AND": "INTERSECT", "OR": "UNION", "NOT": "EXCEPT"}


def group_contained(paths, sources, aspects, reverse_inside):
    members = {}
    for i, (path, source) in enumerate(zip(paths, sources)):
        if path != source:
            members.setdefault(source, []).append(i)
    if not members:
        return paths, sources, aspects

    with_archive = {source for path, source in zip(paths, sources) if path == source and source in members}
    blocks = {}
    anchors = {}
    for source, indices in members.items():
        offset = len(source) + len(VIRTUAL_PATH_SEPARATOR)
        indices.sort(key=lambda i: (natural_key(name := paths[i][offset:]), name))
        if source not in with_archive:
            anchors[indices[0]] = source
        blocks[source] = indices[::-1] if reverse_inside else indices

    order = []
    for i, (path, source) in enumerate(zip(paths, sources)):
        if path == source:
            order.append(i)
            order.extend(blocks.get(source, ()))
        elif i in anchors:
            order.extend(blocks[anchors[i]])
    return [paths[i] for i in order], [sources[i] for i in order], [aspects[i] for i in order]


class SearchComposer:
    @profiler.profile
    def execute(self, engine, filter_entries, sort_plugin, ascending, contained_order=CONTAINED_SEPARATE):
        if contained_order not in CONTAINED_ORDERS:
            raise ValueError(f"Unknown contained_order: {contained_order}")
        if not engine._connect_if_needed():
            return [], [], []

        file_sql, file_params = self.compose_file_query(engine, filter_entries)
        post_filters = [(filter_cls, params) for filter_cls, params, _ in filter_entries if filter_cls.has_post_filter()]
        if not post_filters and "sort_rows" not in vars(sort_plugin) and not getattr(sort_plugin, "META_KEY", None):
            result = self._fetch_paths(engine, file_sql, file_params, getattr(sort_plugin, "SORT_COLUMN", None), ascending)
            return self.apply_contained_order(result, contained_order)

        columns = ["path", "source", "aspect_ratio"]
        for filter_cls, _params, _ in filter_entries:
            for col in filter_cls.required_columns():
                if col not in columns:
                    columns.append(col)

        rows = self._fetch(engine, columns, file_sql, file_params, sort_plugin, ascending)

        for filter_cls, params in post_filters:
            rows = filter_cls.post_filter(params, rows)

        result = (
            [r["path"] for r in rows],
            [r["source"] for r in rows],
            [r["aspect_ratio"] or 1.0 for r in rows],
        )
        return self.apply_contained_order(result, contained_order)

    @staticmethod
    def apply_contained_order(result, contained_order):
        if contained_order == CONTAINED_SEPARATE:
            return result
        return group_contained(*result, reverse_inside=contained_order == CONTAINED_GROUPED_REVERSED)

    @profiler.profile
    def list_all_keys(self, engine, filter_entries, sort_by_freq=False):
        if not engine._connect_if_needed():
            return []

        scope_where, scope_params = self.compose_file_scope(engine, filter_entries)
        meta_from = "meta_info AS mi JOIN files AS f ON f.id = mi.file_id" if scope_where else "meta_info AS mi"

        meta_sql = f"SELECT k.key, c.n FROM (SELECT mi.key_id, COUNT(*) AS n FROM {meta_from}{where_clause(scope_where)} GROUP BY mi.key_id) AS c JOIN keys AS k ON k.id = c.key_id WHERE k.key <> ?"
        meta_counts = dict(tuple(r) for r in engine.fetch(meta_sql, [*scope_params, SYSTEM_FILE_HASH_KEY]))
        hash_counts = f"SELECT s.hash_id, COUNT(*) AS n FROM {FILES_WITH_SOURCES}{where_clause(scope_where)} GROUP BY s.hash_id"
        tag_counts_by_id = f"SELECT t.key_id, SUM(c.n) AS n FROM ({hash_counts}) AS c JOIN tags AS t ON t.hash_id = c.hash_id GROUP BY t.key_id"
        tag_sql = f"SELECT k.key, c.n FROM ({tag_counts_by_id}) AS c JOIN keys AS k ON k.id = c.key_id"
        tag_counts = dict(tuple(r) for r in engine.fetch(tag_sql, scope_params))

        counts = {**meta_counts, **tag_counts}
        shared_keys = sorted(meta_counts.keys() & tag_counts.keys())
        if shared_keys:
            key_ids = key_ids_sql(shared_keys)
            meta_files = f"SELECT mi.key_id, mi.file_id AS id FROM {meta_from}{where_clause([*scope_where, f'mi.key_id IN {key_ids}'])}"
            tag_files = f"SELECT t.key_id, f.id FROM {FILES_WITH_SOURCES} JOIN tags AS t ON t.hash_id = s.hash_id{where_clause([*scope_where, f't.key_id IN {key_ids}'])}"
            shared_counts = f"SELECT key_id, COUNT(*) AS n FROM ({meta_files} UNION {tag_files}) GROUP BY key_id"
            shared_sql = f"SELECT k.key, c.n FROM ({shared_counts}) AS c JOIN keys AS k ON k.id = c.key_id"
            counts.update(tuple(r) for r in engine.fetch(shared_sql, [*scope_params, *shared_keys, *scope_params, *shared_keys]))

        std_keys = [k for k in STANDARD_KEYS_FILES if k != "path"]
        std_columns = ["COUNT(*)", *(f'COUNT(f."{k}")' for k in std_keys), *(f'COUNT(s."{k}")' for k in STANDARD_KEYS_SOURCES), "COUNT(s.source)"]
        std_sql = f"SELECT {', '.join(std_columns)} FROM files AS f LEFT JOIN sources AS s ON s.id = f.source_id{where_clause(scope_where)}"
        std_counts = engine.fetch(std_sql, scope_params)[0]
        for key, n in zip(["path", *std_keys, *STANDARD_KEYS_SOURCES, SYSTEM_FILE_HASH_KEY], std_counts):
            if n:
                counts[key] = n

        if sort_by_freq:
            return sorted(counts.items(), key=lambda kv: -kv[1])
        return sorted(counts.items())

    @staticmethod
    def _combine(valid_queries, join=None):
        join = join or SearchComposer._join_file_sets
        if not valid_queries:
            return ALL_FILES_SQL, []
        if len(valid_queries) == 1:
            sql, bind, _op = valid_queries[0]
            return sql, list(bind)

        operands = [(sql, list(bind)) for sql, bind, _op in valid_queries]
        operators = [SearchComposer._normalize_operator(op) for _sql, _bind, op in valid_queries[1:]]

        def has_operator(index, value):
            operator_index = index - 1
            return operator_index < len(operators) and operators[operator_index] == value

        def parse_operand(index):
            return operands[index], index + 1

        def parse_and(index):
            left, index = parse_operand(index)
            while has_operator(index, "AND"):
                right, index = parse_operand(index)
                left = join(left, "AND", right)
            return left, index

        def parse_or(index):
            left, index = parse_and(index)
            while has_operator(index, "OR"):
                right, index = parse_and(index)
                left = join(left, "OR", right)
            return left, index

        def parse_not(index):
            left, index = parse_or(index)
            if has_operator(index, "NOT"):
                right, index = parse_not(index)
                left = join(left, "NOT", right)
            return left, index

        return parse_not(0)[0]

    @staticmethod
    def _normalize_operator(op):
        operator = str(op or "OR").upper()
        return operator if operator in {"AND", "OR", "NOT"} else "OR"

    @staticmethod
    def _join_file_sets(left, operator, right):
        left_sql, left_params = left
        right_sql, right_params = right
        if operator == "AND" and left_sql == ALL_FILES_SQL:
            return right
        if operator == "AND" and right_sql == ALL_FILES_SQL:
            return left
        if operator == "OR" and ALL_FILES_SQL in (left_sql, right_sql):
            return ALL_FILES_SQL, []
        set_operator = SET_OPERATORS[operator]
        sql = f"SELECT id FROM ({left_sql}) AS _left {set_operator} SELECT id FROM ({right_sql}) AS _right"
        return sql, [*left_params, *right_params]

    @staticmethod
    def _join_file_conditions(left, operator, right):
        left_sql, left_params = left
        right_sql, right_params = right
        if operator == "AND" and left_sql == ALL_FILES_SQL:
            return right
        if operator == "AND" and right_sql == ALL_FILES_SQL:
            return left
        if operator == "OR" and ALL_FILES_SQL in (left_sql, right_sql):
            return ALL_FILES_SQL, []
        if operator == "NOT":
            right_sql = "1" if right_sql == ALL_FILES_SQL else right_sql
            left_sql = "1" if left_sql == ALL_FILES_SQL else left_sql
            return f"({left_sql}) AND ({right_sql}) IS NOT 1", [*left_params, *right_params]
        return f"({left_sql}) {operator} ({right_sql})", [*left_params, *right_params]

    @staticmethod
    def _split_entries(engine, filter_entries, files_alias):
        row_entries = []
        conditions = []
        condition_params = []
        for filter_cls, params, op in filter_entries:
            if filter_cls.QUERY_SCOPE != "global":
                row_entries.append((filter_cls, params, op))
                continue
            condition, bind = filter_cls.build_file_condition(params, engine._normalize_path, files_alias)
            if condition is not None:
                conditions.append(condition)
                condition_params.extend(bind)
        return row_entries, conditions, condition_params

    @staticmethod
    def _row_file_set(engine, row_entries):
        queries = []
        for filter_cls, params, op in row_entries:
            sql, bind = filter_cls.build_file_query(params, engine._normalize_path)
            if sql is not None:
                queries.append((sql, bind, op))
        return SearchComposer._combine(queries)

    @staticmethod
    def _row_file_condition(engine, row_entries, files_alias):
        conditions = []
        for filter_cls, params, op in row_entries:
            sql, bind = filter_cls.build_file_query(params, engine._normalize_path)
            if sql is None:
                continue
            if sql != ALL_FILES_SQL:
                condition, condition_bind = filter_cls.build_file_condition(params, engine._normalize_path, files_alias)
                sql, bind = (condition, condition_bind) if condition is not None else (f"{files_alias}.id IN ({sql})", bind)
            conditions.append((sql, bind, op))
        return SearchComposer._combine(conditions, SearchComposer._join_file_conditions)

    @staticmethod
    def _compose(engine, filter_entries, files_alias):
        row_entries, conditions, condition_params = SearchComposer._split_entries(engine, filter_entries, files_alias)
        if not conditions:
            row_sql, row_params = SearchComposer._row_file_set(engine, row_entries)
            return row_sql, row_params, [], []
        row_condition, row_params = SearchComposer._row_file_condition(engine, row_entries, files_alias)
        if row_condition == ALL_FILES_SQL:
            return None, [], conditions, condition_params
        return None, [], [*conditions, f"({row_condition})"], [*condition_params, *row_params]

    @staticmethod
    def compose_file_scope(engine, filter_entries, files_alias="f"):
        row_sql, row_params, conditions, condition_params = SearchComposer._compose(engine, filter_entries, files_alias)
        if row_sql is None:
            return conditions, condition_params
        if row_sql == ALL_FILES_SQL:
            return [], []
        return [f"{files_alias}.id IN ({row_sql})"], row_params

    @staticmethod
    def compose_file_query(engine, filter_entries):
        row_sql, row_params, conditions, condition_params = SearchComposer._compose(engine, filter_entries, "f")
        if row_sql is None:
            return f"SELECT f.id FROM files AS f{where_clause(conditions)}", condition_params
        return row_sql, row_params

    @staticmethod
    @profiler.profile
    def _fetch_paths(engine, file_sql, params, sort_column, ascending):
        tables = "files AS i"
        if sort_column in schema_columns("files"):
            sort_table = "i"
        elif sort_column in schema_columns("hashes"):
            sort_table = "h"
        else:
            sort_table = "s"
        if sort_column and sort_table != "i":
            tables += " JOIN sources AS s ON s.id = i.source_id"
        if sort_column and sort_table == "h":
            tables += " LEFT JOIN hashes AS h ON h.id = s.hash_id"
        if file_sql == ALL_FILES_SQL:
            sql, params = f"SELECT i.path, i.aspect_ratio FROM {tables}", []
        else:
            sql = f"SELECT i.path, i.aspect_ratio FROM {tables} WHERE i.id IN ({file_sql})"
        if sort_column:
            order = "ASC" if ascending else "DESC"
            sql += f" ORDER BY {sort_table}.{sort_column} {order}, i.path {order}"
        cursor = engine.conn.cursor()
        cursor.row_factory = None
        rows = cursor.execute(sql, params).fetchall()
        paths = [r[0] for r in rows]
        return paths, [source_path(p) for p in paths], [r[1] or 1.0 for r in rows]

    @profiler.profile
    def _fetch(self, engine, columns, file_sql, params, sort_plugin, ascending):
        in_result = "" if file_sql == ALL_FILES_SQL else f" WHERE m.id IN ({file_sql})"
        rows_from = f"files_full AS m{in_result}"
        sort_column = getattr(sort_plugin, "SORT_COLUMN", None)
        meta_key = getattr(sort_plugin, "META_KEY", None)
        has_custom_sort = "sort_rows" in vars(sort_plugin)
        cols = list(columns)
        if sort_column and sort_column not in cols:
            cols.append(sort_column)
        col_str = ", ".join(f"m.{c}" for c in cols)
        if sort_column:
            if has_custom_sort:
                rows = list(engine.fetch(f"SELECT {col_str} FROM {rows_from}", params))
                return sort_plugin.sort_rows(rows, ascending)
            order = "ASC" if ascending else "DESC"
            return engine.fetch(f"SELECT {col_str} FROM {rows_from} ORDER BY m.{sort_column} {order}, m.path {order}", params)
        if has_custom_sort:
            if meta_key:
                kv_join, kv_select, _, kv_params = _kv_sort_join(meta_key, engine.conn)
                rows = list(engine.fetch(f"SELECT {col_str}{kv_select} FROM files_full AS m{kv_join}{in_result}", [*kv_params, *params]))
            else:
                rows = list(engine.fetch(f"SELECT {col_str} FROM {rows_from}", params))
            return sort_plugin.sort_rows(rows, ascending)
        if meta_key:
            order = "ASC" if ascending else "DESC"
            kv_join, _, kv_order, kv_params = _kv_sort_join(meta_key, engine.conn)
            return engine.fetch(f"SELECT {col_str} FROM files_full AS m{kv_join}{in_result} ORDER BY {kv_order} {order}, m.path {order}", [*kv_params, *params])
        return engine.fetch(f"SELECT {col_str} FROM {rows_from}", params)
