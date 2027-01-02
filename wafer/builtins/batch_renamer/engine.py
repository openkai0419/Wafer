from __future__ import annotations

import os
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ...core.common.paths import normalize_path
from ...core.lang.manager import t
from ...core.platform.path_utils import validate_filename
from ...plugin.rename.base import BaseRenameSourcePlugin, RenameConfigWidget, SegmentInfo

CHECK_EVERY = 256
SCAN_FOLDER_FROM = 64


class PreviewCancelled(Exception):
    pass


def file_key(path: Path | str) -> str:
    return normalize_path(path)


@lru_cache(maxsize=64)
def compile_pattern(pattern: str) -> re.Pattern | re.error:
    try:
        return re.compile(pattern)
    except re.error as exc:
        return exc
    except OverflowError as exc:
        return re.error(str(exc))


@lru_cache(maxsize=64)
def regex_error(pattern: str, replace: str) -> str | None:
    compiled = compile_pattern(pattern)
    if isinstance(compiled, re.error):
        return str(compiled)
    try:
        compiled.sub(replace, "")
    except (re.error, IndexError) as exc:
        return str(exc)
    return None


@dataclass
class PostProcess:
    trim_start: int | None = None
    trim_end: int | None = None
    find: str = ""
    replace: str = ""
    find_regex: bool = False
    case_mode: str = ""
    prefix: str = ""
    suffix: str = ""

    def regex_error(self) -> str | None:
        return regex_error(self.find, self.replace) if self.find_regex and self.find else None

    def apply(self, text: str) -> str:
        if self.trim_start is not None or self.trim_end is not None:
            text = text[self.trim_start : self.trim_end]
        if self.find:
            text = self._replace(text)
        if self.case_mode == "upper":
            text = text.upper()
        elif self.case_mode == "lower":
            text = text.lower()
        elif self.case_mode == "title":
            text = text.title()
        return self.prefix + text + self.suffix

    def _replace(self, text: str) -> str:
        if not self.find_regex:
            return text.replace(self.find, self.replace)
        if self.regex_error():
            return text
        return compile_pattern(self.find).sub(self.replace, text)


class ExtSource(BaseRenameSourcePlugin):
    NAME = "ext"
    DISPLAY_NAME = ".ext"

    def __init__(self, mode: str = "keep", custom: str = ""):
        self.mode = mode
        self.custom = custom

    def evaluate(self, segment):
        if self.mode == "keep":
            return f".{segment.ext}" if segment.ext else ""
        if self.mode == "remove":
            return ""
        ext = self.custom.lstrip(".")
        return f".{ext}" if ext else ""

    def settings(self):
        return {"mode": self.mode, "custom": self.custom}

    def load_settings(self, settings):
        self.mode = settings.get("mode", "keep")
        self.custom = settings.get("custom", "")

    def create_config_widget(self, parent=None, **context):
        w = RenameConfigWidget(parent)
        w.add_choice("Mode", ["keep", "custom", "remove"], self, "mode")
        w.add_text(self, "custom", t("ext (no dot)"))
        return w


class RenameColumn:
    def __init__(self, source: BaseRenameSourcePlugin, post: PostProcess | None = None, enabled: bool = True):
        self.source = source
        self.post = post or PostProcess()
        self.enabled = enabled
        self.overrides: dict[str, str] = {}

    def evaluate(self, segment: SegmentInfo, key: str) -> str:
        if key in self.overrides:
            return self.overrides[key]
        return self.post.apply(self.source.evaluate(segment))


@dataclass
class RenameResult:
    original: str
    segments: list[str]
    new_name: str
    conflict: bool = False
    errors: list[str] = field(default_factory=list)
    missing: bool = False

    @property
    def has_issue(self) -> bool:
        return bool(self.conflict or self.errors or self.missing)


def _never_cancelled() -> bool:
    return False


class RenameEngine:
    @staticmethod
    def preview(
        paths: list[Path],
        columns: list[RenameColumn],
        ext_column: RenameColumn,
        metadata: dict[str, dict[str, str]] | None = None,
        sequence: list[Path] | None = None,
        cancelled: Callable[[], bool] = _never_cancelled,
    ) -> tuple[list[RenameResult], list[str]]:
        metadata = metadata or {}
        total = len(paths)
        keys = [file_key(p) for p in paths]
        order = {file_key(p): i for i, p in enumerate(sequence)} if sequence is not None else {}
        results: list[RenameResult] = []
        for i, (p, key) in enumerate(zip(paths, keys)):
            if i % CHECK_EVERY == 0 and cancelled():
                raise PreviewCancelled
            segment = SegmentInfo(index=order.get(key, i), total=total, original_path=p, stem=p.stem, ext=p.suffix.lstrip("."), metadata=metadata.get(key, {}))
            segs = [col.evaluate(segment, key) for col in columns]
            ext_part = ext_column.evaluate(segment, key)
            stem = "".join(s for s, col in zip(segs, columns) if col.enabled)
            new_name = stem + (ext_part if ext_column.enabled else "")
            errors = validate_filename(new_name) if stem else ["empty"]
            results.append(RenameResult(original=p.name, segments=[*segs, ext_part], new_name=new_name, errors=errors))
        regex_errors = [f"regex: {error}" for col in [*columns, ext_column] if (error := col.post.regex_error())]
        RenameEngine._mark_duplicates(paths, results)
        return results, regex_errors

    @staticmethod
    def _mark_duplicates(paths: list[Path], results: list[RenameResult]) -> None:
        existing = {str(p).lower() for p in paths}
        seen: dict[str, list[int]] = defaultdict(list)
        for idx, (r, p) in enumerate(zip(results, paths)):
            seen[str(p.parent / r.new_name).lower()].append(idx)
        for full_path, indices in seen.items():
            if len(indices) > 1:
                for idx in indices:
                    results[idx].conflict = True
            elif full_path in existing and results[indices[0]].new_name.lower() != paths[indices[0]].name.lower():
                results[indices[0]].conflict = True

    @staticmethod
    def check_files(paths: list[Path], results: list[RenameResult], cancelled: Callable[[], bool] = _never_cancelled) -> None:
        rows_by_folder: dict[Path, list[int]] = defaultdict(list)
        for i, p in enumerate(paths):
            rows_by_folder[p.parent].append(i)
        for folder, rows in rows_by_folder.items():
            if cancelled():
                raise PreviewCancelled
            exists = _folder_lookup(folder) if len(rows) >= SCAN_FOLDER_FROM else None
            for i in rows:
                p, r = paths[i], results[i]
                if not (exists(p.name) if exists else os.path.exists(p)):
                    r.missing = True
                elif not r.errors and r.new_name.lower() != p.name.lower() and (exists(r.new_name) if exists else os.path.exists(p.parent / r.new_name)):
                    r.conflict = True


def _folder_lookup(folder: Path) -> Callable[[str], bool] | None:
    try:
        with os.scandir(folder) as entries:
            names = {os.path.normcase(entry.name) for entry in entries}
    except FileNotFoundError:
        names = set()
    except OSError:
        return None
    return lambda name: os.path.normcase(name) in names
