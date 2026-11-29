from __future__ import annotations

import json
import os
import pickle
import threading
import time
import zipfile
from contextlib import closing
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any

import numpy as np

from wafer.core.common.paths import resolve_cache_path, setting_db_path
from wafer.core.db.db_utils import open_readonly
from wafer.core.db.path_values import PathValue
from wafer.core.db.setting_db import SettingDB
from wafer.core.logs import AppLogger

from . import projection
from .encoders import ENCODERS, BaseEncoder, expand_group_keys, feature_input
from .params import Grouping, TrainParams
from .session import KEY_MODEL, OUTPUT_PREFIX, SPACE_COLUMNS, FeatureSpec, MapError, SpaceLayout, WholeSpace

PRESET_KEY = "mapping.preset"
GROUPING_KEY = "mapping.grouping"
PLACE_BATCH = 5000
STATUS_FILE = "status.json"
PATH_SEPARATOR = "\n"


class SpaceLoadError(Exception):
    pass


@dataclass
class Preset:
    features: list[FeatureSpec]
    params: TrainParams
    version: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"features": [f.to_dict() for f in self.features], "params": self.params.to_dict(), "version": self.version}

    @classmethod
    def from_dict(cls, data: Any) -> Preset | None:
        if not isinstance(data, dict) or not isinstance(data.get("features"), list):
            return None
        features = [spec for spec in (FeatureSpec.from_dict(item) for item in data["features"]) if spec is not None]
        try:
            version = int(data.get("version", 0))
        except (TypeError, ValueError) as e:
            AppLogger.warning(f"[Mapping] Ignored invalid saved space version {data.get('version')!r}", exc=e)
            version = 0
        return cls(features, TrainParams.from_dict(data.get("params") or {}), max(version, 0))

    def value_keys(self) -> list[str]:
        keys: list[str] = []
        for feature in self.features:
            keys.extend(expand_group_keys(feature.key) if ENCODERS[feature.encoder].KEY_GROUP else [feature.key])
        return list(dict.fromkeys(keys))

    def trigger_keys(self) -> tuple[str, ...]:
        return ("file_hash", *self.value_keys())


def settings_db(db_name: str) -> SettingDB:
    return SettingDB(setting_db_path(db_name))


def load_preset(db_name: str) -> Preset | None:
    return Preset.from_dict(settings_db(db_name).get_setting(PRESET_KEY))


def save_preset(db_name: str, preset: Preset) -> None:
    settings_db(db_name).set_setting(PRESET_KEY, preset.to_dict())


def load_grouping(db_name: str) -> Grouping:
    saved = settings_db(db_name).get_setting(GROUPING_KEY)
    return Grouping.from_dict(saved) if isinstance(saved, dict) else Grouping()


def save_grouping(db_name: str, grouping: Grouping) -> None:
    settings_db(db_name).set_setting(GROUPING_KEY, grouping.to_dict())


def model_dir(db_name: str) -> Path:
    return Path(resolve_cache_path(f"mapping/{db_name}"))


@dataclass
class SpaceStatus:
    state: str
    version: int
    trained: int = 0
    built_at: float = 0.0
    error: str = ""
    sources_at_training: int = 0


def read_status(directory: Path) -> SpaceStatus:
    try:
        data = json.loads((directory / STATUS_FILE).read_text("utf-8"))
        return SpaceStatus(**{f.name: data[f.name] for f in fields(SpaceStatus) if f.name in data})
    except FileNotFoundError:
        return SpaceStatus("none", 0)
    except (OSError, ValueError, TypeError) as e:
        AppLogger.warning(f"[Mapping] Unreadable space status in {directory}", exc=e)
        return SpaceStatus("none", 0)


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def write_status(directory: Path, status: SpaceStatus) -> None:
    write_atomic(directory / STATUS_FILE, json.dumps(asdict(status)).encode("utf-8"))


def encode_paths(paths: list[str]) -> np.ndarray:
    return np.frombuffer(PATH_SEPARATOR.join(paths).encode("utf-8"), dtype=np.uint8)


def decode_paths(blob: np.ndarray) -> list[str]:
    text = blob.tobytes().decode("utf-8")
    return text.split(PATH_SEPARATOR) if text else []


def count_placed(db_path: str, preset: Preset) -> int:
    with closing(open_readonly(db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM meta_info WHERE key = ? AND value_num = ?", (KEY_MODEL, preset.version)).fetchone()[0]


_model_lock = threading.Lock()
_model_cache: dict[str, tuple[tuple[int, int], SpaceModel | None]] = {}


def space_model(db_name: str, preset: Preset) -> SpaceModel | None:
    directory = model_dir(db_name)
    try:
        stamp = (directory / f"model-v{preset.version}.npz").stat().st_mtime_ns
    except OSError:
        return None
    key = (preset.version, stamp)
    with _model_lock:
        cached = _model_cache.get(db_name)
        if cached is not None and cached[0] == key:
            return cached[1]
        started = time.perf_counter()
        try:
            model = SpaceModel.load(directory, preset)
        except SpaceLoadError as e:
            AppLogger.warning(f"[Mapping] Cannot read the space model of {db_name}; retrain from the Settings tab", exc=e)
            model = None
        if model is not None:
            AppLogger.debug(f"[Mapping] Loaded space v{preset.version} of {db_name} ({len(model.paths)} files) in {time.perf_counter() - started:.1f}s")
        _model_cache.clear()
        _model_cache[db_name] = (key, model)
        return model


def forget_space_models() -> None:
    with _model_lock:
        _model_cache.clear()


def valued_paths(values: dict[str, dict[str, PathValue]], keys: list[str]) -> list[str]:
    return sorted(path for path, entry in values.items() if any(key in entry for key in keys))


def input_key(item):
    return tuple(item) if isinstance(item, list) else item


def encode_once(encoder: BaseEncoder, reducer: projection.BlockReducer, inputs: list, known: dict) -> np.ndarray:
    keys = [input_key(item) for item in inputs]
    missing = {key: item for key, item in zip(keys, inputs) if key not in known}
    if missing:
        known.update(zip(missing, reducer.transform(encoder.transform(list(missing.values())))))
    return np.stack([known[key] for key in keys])


def embed_space(matrix: np.ndarray, params: TrainParams, cancelled, init: np.ndarray | None = None, epochs: int = projection.LAYOUT_EPOCHS) -> np.ndarray:
    neighbors = projection.nearest_neighbors(matrix, params.resolved_neighbors(len(matrix)), params.seed)
    if cancelled():
        raise MapError("Cancelled")
    display = projection.embed(matrix, neighbors, params.min_dist, params.seed, init=None if init is None else init[:, :2], epochs=epochs)
    if cancelled():
        raise MapError("Cancelled")
    grouping = projection.embed(matrix, neighbors, projection.GROUPING_MIN_DIST, params.seed, projection.GROUPING_DIMS, init=None if init is None else init[:, 2:], epochs=epochs)
    return np.hstack([display, grouping])


class SpaceModel:
    def __init__(self, preset, encoders, reducers, scales, paths, matrix, coords, built_at):
        self.preset = preset
        self.version = preset.version
        self.encoders: list[BaseEncoder] = encoders
        self.reducers: list[projection.BlockReducer] = reducers
        self.scales: list[projection.BlockScale] = scales
        self.paths: list[str] = paths
        self.index = {path: i for i, path in enumerate(paths)}
        self.matrix = matrix
        self.trained = len(matrix)
        self.coords = coords
        self.built_at = built_at
        self.neighbor_index: projection.NeighborIndex | None = None
        self.space: WholeSpace | None = None

    @classmethod
    def fit(cls, preset: Preset, values: dict[str, dict[str, PathValue]], *, cancelled=lambda: False, progress=lambda stage: None) -> SpaceModel:
        params = preset.params.normalized()
        valued = valued_paths(values, preset.value_keys())
        paths = [valued[i] for i in projection.sample_rows(len(valued), params.train_limit, params.seed)]
        encoders, reducers, blocks = [], [], []
        has_value = np.zeros(len(paths), dtype=bool)
        progress("encode")
        for feature in preset.features:
            if cancelled():
                raise MapError("Cancelled")
            encoder_cls = ENCODERS[feature.encoder]
            encoder = encoder_cls(feature.options)
            inputs = [feature_input(values[path], feature.key, encoder_cls) for path in paths]
            raw = encoder.fit_transform(inputs)
            reducer = projection.BlockReducer(encoder.summary_dims(feature.options), params.seed)
            present = encoder.present(inputs)
            blocks.append((feature.label(), reducer.fit_transform(raw), present, feature.weight))
            encoders.append(encoder)
            reducers.append(reducer)
            has_value |= present
        active = np.flatnonzero(has_value)
        if active.size < 3:
            raise MapError("Not enough files have values for the selected keys.")
        combined, stats, scales = projection.combine_blocks([(label, dense[active], present[active], weight) for label, dense, present, weight in blocks], params.seed)
        AppLogger.debug("[Mapping] Key shares: " + " ".join(f"{stat.label}={stat.contribution:.0%} (missing {stat.missing})" for stat in stats))
        progress("layout")
        coords = embed_space(combined, params, cancelled)
        model = cls(preset, encoders, reducers, scales, [paths[i] for i in active], combined.astype(np.float16), coords.astype(np.float32), time.time())
        learned = set(paths)
        model.place_all([path for path in valued if path not in learned], values, cancelled)
        return model

    def place_all(self, paths: list[str], values: dict[str, dict[str, PathValue]], cancelled) -> None:
        placed_paths, placed_coords = [], []
        encoded: list[dict] = [{} for _ in self.encoders]
        for start in range(0, len(paths), PLACE_BATCH):
            if cancelled():
                raise MapError("Cancelled")
            batch = paths[start : start + PLACE_BATCH]
            coords = self.place([values[path] for path in batch], encoded)
            found = np.isfinite(coords).all(axis=1)
            placed_paths += [path for path, ok in zip(batch, found) if ok]
            placed_coords.append(coords[found])
        if placed_paths:
            self.paths = self.paths + placed_paths
            self.index = {path: i for i, path in enumerate(self.paths)}
            self.coords = np.vstack([self.coords, *placed_coords])

    def whole_space(self) -> WholeSpace:
        if self.space is None:
            self.space = WholeSpace(self.paths, self.coords)
        return self.space

    def layout(self, values: dict[str, dict[str, PathValue]]) -> SpaceLayout:
        return SpaceLayout(self.paths, values, self.preset, self)

    def coords_for(self, path: str) -> tuple[float, ...] | None:
        index = self.index.get(path)
        return None if index is None else tuple(float(value) for value in self.coords[index])

    def features(self, entries: list[dict[str, PathValue]], encoded: list[dict] | None = None, cancelled=lambda: False) -> tuple[np.ndarray, np.ndarray]:
        encoded = encoded if encoded is not None else [{} for _ in self.encoders]
        columns = []
        has_value = np.zeros(len(entries), dtype=bool)
        for feature, encoder in zip(self.preset.features, self.encoders):
            encoder_cls = ENCODERS[feature.encoder]
            inputs = [feature_input(entry, feature.key, encoder_cls) for entry in entries]
            present = encoder.present(inputs)
            columns.append((inputs, present))
            has_value |= present
        rows = np.flatnonzero(has_value)
        if rows.size == 0:
            return rows, np.zeros((0, 0), dtype=np.float32)
        parts = []
        for (inputs, present), encoder, reducer, known in zip(columns, self.encoders, self.reducers, encoded):
            valued = [inputs[row] for row in rows.tolist()]
            batches = []
            for begin in range(0, len(valued), PLACE_BATCH):
                if cancelled():
                    raise MapError("Cancelled")
                batches.append(encode_once(encoder, reducer, valued[begin : begin + PLACE_BATCH], known))
            parts.append((np.vstack(batches), present[rows]))
        return rows, projection.apply_block_scales(parts, self.scales)

    def place(self, entries: list[dict[str, PathValue]], encoded: list[dict] | None = None) -> np.ndarray:
        output = np.full((len(entries), SPACE_COLUMNS), np.nan, dtype=np.float32)
        rows, query = self.features(entries, encoded)
        if rows.size == 0:
            return output
        if self.neighbor_index is None:
            self.neighbor_index = projection.NeighborIndex(self.matrix)
        output[rows] = self.neighbor_index.placement(query).apply(self.coords)
        return output

    def relayout(self, entries: list[dict[str, PathValue]], start: np.ndarray, cancelled=lambda: False, progress=lambda stage: None, min_dist: float | None = None) -> np.ndarray:
        params = self.preset.params if min_dist is None else replace(self.preset.params, min_dist=min_dist)
        params = params.normalized()
        output = np.full((len(entries), SPACE_COLUMNS), np.nan, dtype=np.float32)
        progress("encode")
        rows, features = self.features(entries, cancelled=cancelled)
        if rows.size == 0:
            return output
        progress("layout")
        train = projection.sample_rows(rows.size, params.train_limit, params.seed)
        trained = embed_space(features[train], params, cancelled, init=start[rows[train]], epochs=projection.LOCAL_EPOCHS)
        coords = np.empty((rows.size, SPACE_COLUMNS), dtype=np.float32)
        coords[train] = trained
        if cancelled():
            raise MapError("Cancelled")
        if train.size < rows.size:
            rest = np.setdiff1d(np.arange(rows.size), train, assume_unique=True)
            coords[rest] = projection.NeighborIndex(features[train]).placement(features[rest]).apply(trained)
        output[rows] = coords
        return output

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        stem = f"model-v{self.version}"
        state = {"preset": self.preset.to_dict(), "encoders": self.encoders, "reducers": self.reducers, "scales": self.scales, "built_at": self.built_at}
        write_atomic(directory / f"{stem}.pkl", pickle.dumps(state))
        arrays = directory / f"{stem}.npz.tmp"
        with open(arrays, "wb") as handle:
            np.savez(handle, paths=encode_paths(self.paths), matrix=self.matrix, coords=self.coords)
        os.replace(arrays, directory / f"{stem}.npz")
        for stale in directory.glob("model-v*.*"):
            if stale.name.startswith(stem + "."):
                continue
            try:
                stale.unlink(missing_ok=True)
            except OSError as e:
                AppLogger.warning(f"[Mapping] Could not remove old model file {stale}", exc=e)

    @classmethod
    def load(cls, directory: Path, current: Preset) -> SpaceModel | None:
        stem = directory / f"model-v{current.version}"
        if not stem.with_suffix(".pkl").exists() or not stem.with_suffix(".npz").exists():
            return None
        try:
            state = pickle.loads(stem.with_suffix(".pkl").read_bytes())
            preset = Preset.from_dict(state["preset"])
            if preset is None:
                raise ValueError("invalid preset in model")
            if preset.to_dict() != current.to_dict():
                AppLogger.debug(f"[Mapping] The saved space model v{current.version} in {directory} was built from other settings; it will be retrained")
                return None
            with np.load(stem.with_suffix(".npz")) as arrays:
                paths = decode_paths(arrays["paths"])
                matrix, coords = arrays["matrix"], arrays["coords"]
            encoders, reducers, scales = state["encoders"], state["reducers"], state["scales"]
            if len(paths) != len(coords) or not 0 < len(matrix) <= len(coords):
                raise ValueError("model arrays have different row counts")
            if coords.ndim != 2 or coords.shape[1] != SPACE_COLUMNS:
                raise ValueError("model was built with another grouping layout")
            if not len(preset.features) == len(encoders) == len(reducers) == len(scales):
                raise ValueError("model blocks do not match the preset features")
            return cls(preset, encoders, reducers, scales, paths, matrix, coords, float(state["built_at"]))
        except (OSError, zipfile.BadZipFile, pickle.UnpicklingError, EOFError, AttributeError, ImportError, IndexError, KeyError, ValueError, TypeError, MemoryError) as e:
            raise SpaceLoadError(str(e)) from e
