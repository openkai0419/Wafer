from __future__ import annotations

from collections.abc import Callable

from wafer.plugin import BaseFilterPlugin
from wafer.core.db.query import key_ids_sql, placeholders
from wafer.core.profiling import profiler

from ._color import color_param
from .settings import palette_keys


class ColorFilter(BaseFilterPlugin):
    NAME = "color"
    DISPLAY_NAME = "Color"
    DEFAULT_ENABLED = True

    @classmethod
    def create_widget(cls, parent=None):
        from .widget import ColorFilterWidget

        return ColorFilterWidget(parent)

    @classmethod
    def read_params(cls, widget):
        return widget.read_params()

    @classmethod
    def write_params(cls, widget, params):
        widget.write_params(params)

    @classmethod
    def inheritable_params(cls, params):
        return {"mode": params.get("mode", "OR")}

    @staticmethod
    def selected_colors(params) -> tuple[list[dict], bool]:
        colors = [c for c in (color_param(item) for item in params.get("colors") or []) if c is not None]
        return colors, str(params.get("mode") or "OR").upper() == "AND"

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        colors, every = cls.selected_colors(params)
        if not colors:
            return None, []
        parts, bind = [], []
        for color in colors:
            match, match_params = color_match(color, key_name_match)
            parts.append(f"SELECT f.id FROM keys AS k CROSS JOIN tags AS t ON t.key_id = k.id JOIN sources AS s ON s.hash_id = t.hash_id JOIN files AS f ON f.source_id = s.id WHERE {match}")
            bind.extend(match_params)
        op = " INTERSECT " if every else " UNION "
        return f"SELECT DISTINCT id FROM ({op.join(parts)})", bind

    @classmethod
    @profiler.profile
    def build_file_condition(cls, params, normalize_path, files_alias="f"):
        colors, every = cls.selected_colors(params)
        if not colors:
            return None, []
        parts, bind = [], []
        for color in colors:
            match, match_params = color_match(color, key_id_match)
            parts.append(f"EXISTS (SELECT 1 FROM sources AS s JOIN tags AS t ON t.hash_id = s.hash_id WHERE s.id = {files_alias}.source_id AND {match})")
            bind.extend(match_params)
        op = " AND " if every else " OR "
        return f"({op.join(parts)})", bind


def key_name_match(keys: list[str]) -> str:
    return f"k.key IN ({placeholders(keys)})"


def key_id_match(keys: list[str]) -> str:
    return f"t.key_id IN {key_ids_sql(keys)}"


def color_match(color: dict, key_match: Callable[[list[str]], str]) -> tuple[str, list]:
    r, g, b = color["rgb"]
    keys = [f"color.{key}" for key in palette_keys()]
    packed = "CAST(t.value_num AS INTEGER)"
    red = f"(({packed} / 65536) % 256)"
    green = f"(({packed} / 256) % 256)"
    blue = f"({packed} % 256)"
    distance = f"(({red} - ?) * ({red} - ?) + ({green} - ?) * ({green} - ?) + ({blue} - ?) * ({blue} - ?))"
    return f"{key_match(keys)} AND t.value_num IS NOT NULL AND {distance} <= ?", [*keys, r, r, g, g, b, b, color["radius_sq"]]
