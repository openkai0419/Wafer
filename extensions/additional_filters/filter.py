from __future__ import annotations

import time
from calendar import monthrange
from datetime import datetime

from wafer.plugin import BaseFilterPlugin
from wafer.core.db.schema import KEY_ID
from wafer.core.profiling import profiler

_KNOWN_DATE_KEYS = frozenset({"modified", "created", "collected"})
_DATE_HINTS = ("date", "time")
_TODAY = "today"

_UNIT_SECONDS = {
    "hours": 3600,
    "days": 86400,
    "weeks": 604800,
}


def is_date_key(key: str) -> bool:
    if key in _KNOWN_DATE_KEYS:
        return True
    lower = key.lower()
    return any(h in lower for h in _DATE_HINTS)


def _resolve_date_value(val: str, end_of_day: bool = False) -> float | None:
    if not val:
        return None
    if val == _TODAY:
        dt = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt.timestamp()
    return _date_str_to_epoch(val, end_of_day=end_of_day)


def _preset_to_epoch(value: float, unit: str, ref_time: float | None = None) -> float:
    base = ref_time if ref_time is not None else time.time()
    if unit == "months":
        dt = datetime.fromtimestamp(base)
        months_back = int(value)
        y = dt.year
        m = dt.month - months_back
        while m <= 0:
            m += 12
            y -= 1
        d = min(dt.day, monthrange(y, m)[1])
        start = datetime(y, m, d, dt.hour, dt.minute, dt.second)
        return start.timestamp()
    if unit == "years":
        dt = datetime.fromtimestamp(base)
        y = dt.year - int(value)
        m = dt.month
        d = min(dt.day, monthrange(y, m)[1])
        start = datetime(y, m, d, dt.hour, dt.minute, dt.second)
        return start.timestamp()
    secs = _UNIT_SECONDS.get(unit, 86400)
    return base - value * secs


def _date_str_to_epoch(date_str: str, end_of_day: bool = False) -> float | None:
    if not date_str:
        return None
    try:
        dt = datetime.strptime(date_str.strip(), "%Y/%m/%d")
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt.timestamp()
    except ValueError:
        return None


def _resolve_preset_ref(ref_str: str) -> float:
    if not ref_str or ref_str == _TODAY:
        return time.time()
    epoch = _date_str_to_epoch(ref_str, end_of_day=True)
    return epoch if epoch is not None else time.time()


class DateRangeFilter(BaseFilterPlugin):
    NAME = "date_range"
    DISPLAY_NAME = "Datetime"
    DEFAULT_ENABLED = True

    @classmethod
    def create_widget(cls, parent=None):
        from .widget import DateRangeWidget

        return DateRangeWidget(parent)

    @classmethod
    def read_params(cls, widget):
        return widget.read_params()

    @classmethod
    def write_params(cls, widget, params):
        widget.write_params(params)

    @classmethod
    def inheritable_params(cls, params):
        return {"target_key": params.get("target_key", "modified")}

    @classmethod
    def bind_key_store(cls, widget, key_store):
        prev = getattr(widget, "_bound_key_store", None)
        if prev is not None:
            prev.updated.disconnect(widget._on_key_store_updated)
        widget._bound_key_store = key_store
        key_store.updated.connect(widget._on_key_store_updated)
        if key_store.data:
            widget._on_key_store_updated(key_store.data)

    @classmethod
    @profiler.profile
    def build_file_query(cls, params, normalize_path):
        date_range = cls._date_range(params)
        if date_range is None:
            return None, []
        range_sql, bounds = date_range
        target_key = params.get("target_key", "modified")
        if target_key in _KNOWN_DATE_KEYS:
            return f"SELECT f.id FROM sources AS s JOIN files AS f ON f.source_id = s.id WHERE s.{target_key} {range_sql}", bounds
        return f"SELECT mi.file_id AS id FROM meta_info AS mi WHERE mi.key_id = {KEY_ID} AND mi.value_num {range_sql}", [target_key, *bounds]

    @classmethod
    @profiler.profile
    def build_file_condition(cls, params, normalize_path, files_alias="f"):
        date_range = cls._date_range(params)
        if date_range is None:
            return None, []
        range_sql, bounds = date_range
        target_key = params.get("target_key", "modified")
        if target_key in _KNOWN_DATE_KEYS:
            return f"(SELECT s.{target_key} FROM sources AS s WHERE s.id = {files_alias}.source_id) {range_sql}", bounds
        meta_match = f"mi.file_id = {files_alias}.id AND mi.key_id = {KEY_ID} AND mi.value_num {range_sql}"
        return f"EXISTS (SELECT 1 FROM meta_info AS mi WHERE {meta_match})", [target_key, *bounds]

    @classmethod
    def _date_range(cls, params) -> tuple[str, list] | None:
        bounds = cls._compute_bounds(params, params.get("mode", "preset"))
        if bounds is None:
            return None
        lo, hi = bounds
        if lo is not None and hi is not None:
            return "BETWEEN ? AND ?", [lo, hi]
        if hi is not None:
            return "<= ?", [hi]
        if lo is not None:
            return ">= ?", [lo]
        return None

    @staticmethod
    def _compute_bounds(params, mode):
        if mode == "preset":
            value = params.get("preset_value", 7)
            try:
                value = float(value)
            except (ValueError, TypeError):
                return None
            if value <= 0:
                return None
            unit = params.get("preset_unit", "days")
            ref = _resolve_preset_ref(params.get("preset_ref", _TODAY))
            return _preset_to_epoch(value, unit, ref_time=ref), ref
        if mode == "range":
            range_from = params.get("range_from", "")
            range_to = params.get("range_to", "")
            epoch_from = _resolve_date_value(range_from, end_of_day=True)
            epoch_to = _resolve_date_value(range_to)
            if epoch_from is not None and epoch_to is not None:
                older, newer = sorted((range_from, range_to), key=_resolve_date_value)
                return _resolve_date_value(older), _resolve_date_value(newer, end_of_day=True)
            if epoch_from is not None:
                return None, epoch_from
            if epoch_to is not None:
                return epoch_to, None
            return None
        return None
