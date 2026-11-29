from __future__ import annotations

import gc
import hashlib
import threading
import time
from abc import abstractmethod
from collections import Counter, OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, ClassVar

from ...core.logs import AppLogger
from ..imageloader.handler import image_loader_resolver
from .base import BaseSingletonCollector, CollectorResult

if TYPE_CHECKING:
    from PIL import Image

    from ..config import PluginConfig


INFERENCE_PAUSE_AFTER = 5


class EngineUnavailable(RuntimeError):
    pass


class BaseInferenceCollector(BaseSingletonCollector):
    CACHE_MAX: int = 5000
    ENGINE_IDLE_TIMEOUT: float = 30.0
    ENGINE_RETRY_INTERVAL: float = 300.0
    KEEP_ACTIVE_ENGINE: bool = True
    RELEASE_AFTER_USE_DELAY: float = 1.0
    MODEL_KEY: str = "model"
    DEFAULT_MODEL: str = ""

    plugin_config: ClassVar[PluginConfig]

    def __init__(self):
        self._engines: dict[str, Any] = {}
        self._last_used: dict[str, float] = {}
        self._in_use: Counter[str] = Counter()
        self._engine_lock = threading.Lock()
        self._release_timer: threading.Timer | None = None
        self._idle_timer: threading.Timer | None = None
        self._hash_cache: OrderedDict[str, dict] = OrderedDict()
        self._pixel_cache: OrderedDict[str, dict] = OrderedDict()
        self._settings = self.plugin_config.load()
        self.engine_failed_at: dict[str, float] = {}
        self.stopping = threading.Event()

    @abstractmethod
    def load_engine(self, model: str) -> Any: ...

    @abstractmethod
    def infer(self, engine, thumb: Image.Image, model: str) -> dict: ...

    @abstractmethod
    def preview(self, engine, thumb: Image.Image, settings: dict) -> dict: ...

    @abstractmethod
    def device_info(self) -> dict: ...

    def after_engines_unloaded(self) -> None:
        pass

    def release_unloaded_memory(self):
        gc.collect()
        try:
            self.after_engines_unloaded()
        except Exception as e:
            AppLogger.warning(f"{self.NAME} after_engines_unloaded failed", exc=e)

    @property
    def model(self) -> str:
        return self._settings.get(self.MODEL_KEY) or self.DEFAULT_MODEL

    def engine(self, model: str):
        with self._engine_lock:
            self._last_used[model] = time.monotonic()
            engine = self._engines.get(model)
            if engine is None:
                engine = self._engines[model] = self.load_engine_or_raise(model)
            if self._idle_timer is None:
                self._start_idle_timer(self.ENGINE_IDLE_TIMEOUT)
        return engine

    @contextmanager
    def engine_in_use(self, model: str) -> Iterator[Any]:
        engine = self.engine(model)
        with self._engine_lock:
            self._in_use[model] += 1
        try:
            yield engine
        finally:
            with self._engine_lock:
                self._in_use[model] -= 1
                self._last_used[model] = time.monotonic()
                if not self._in_use[model] and self._engines.get(model) is not engine and self._release_timer is None and not self.stopping.is_set():
                    self._release_timer = threading.Timer(self.RELEASE_AFTER_USE_DELAY, self.release_after_use)
                    self._release_timer.daemon = True
                    self._release_timer.start()

    def release_after_use(self):
        with self._engine_lock:
            self._release_timer = None
        if not self.stopping.is_set():
            self.release_unloaded_memory()

    def load_engine_or_raise(self, model: str):
        if self.stopping.is_set():
            raise EngineUnavailable(f"{self.NAME} engine is not loaded while stopping")
        failed_at = self.engine_failed_at.get(model)
        if failed_at is not None and time.monotonic() - failed_at < self.ENGINE_RETRY_INTERVAL:
            raise EngineUnavailable(f"{self.NAME} engine '{model}' failed to load recently")
        keep = self.model if self.KEEP_ACTIVE_ENGINE else None
        replaced = [m for m in self._engines if m != keep]
        for loaded in replaced:
            del self._engines[loaded]
            AppLogger.debug(f"{self.NAME} engine '{loaded}' unloaded for '{model}'")
        if replaced:
            self.release_unloaded_memory()
        try:
            engine = self.load_engine(model)
        except Exception as e:
            self.engine_failed_at[model] = time.monotonic()
            AppLogger.error(f"{self.NAME} engine '{model}' failed to load; files are collected again and loading is retried in {self.ENGINE_RETRY_INTERVAL:.0f}s", exc=e)
            raise EngineUnavailable(str(e)) from e
        self.engine_failed_at.pop(model, None)
        return engine

    def _start_idle_timer(self, delay: float):
        self._idle_timer = threading.Timer(delay, self.unload_idle_engines)
        self._idle_timer.daemon = True
        self._idle_timer.start()

    def unload_idle_engines(self):
        now = time.monotonic()
        with self._engine_lock:
            self._idle_timer = None
            idle = [m for m in self._engines if not self._in_use[m] and now - self._last_used.get(m, 0.0) >= self.ENGINE_IDLE_TIMEOUT]
            for model in idle:
                del self._engines[model]
            if self._engines:
                oldest = min(now if self._in_use[m] else self._last_used.get(m, now) for m in self._engines)
                self._start_idle_timer(oldest + self.ENGINE_IDLE_TIMEOUT - now)
        for model in idle:
            AppLogger.debug(f"{self.NAME} engine '{model}' unloaded (idle timeout)")
        if idle:
            self.release_unloaded_memory()

    def unload_engines(self, keep: str | None = None):
        with self._engine_lock:
            unloaded = [m for m in self._engines if m != keep]
            for model in unloaded:
                del self._engines[model]
            if not self._engines and self._idle_timer is not None:
                self._idle_timer.cancel()
                self._idle_timer = None
        if unloaded:
            self.release_unloaded_memory()

    def cache_put(self, cache: OrderedDict, key: str, value: dict):
        cache[key] = value
        if len(cache) > self.CACHE_MAX:
            cache.popitem(last=False)

    def on_notify(self, payload=None) -> None:
        old_model = self.model
        self._settings = self.plugin_config.load()
        self.engine_failed_at.clear()
        self._hash_cache.clear()
        self._pixel_cache.clear()
        if self.model != old_model:
            self.unload_engines(keep=self.model)
        AppLogger.debug(f"{self.NAME} settings reloaded (caches cleared): {self._settings}")

    def shutdown(self):
        self.stopping.set()
        with self._engine_lock:
            if self._release_timer is not None:
                self._release_timer.cancel()
                self._release_timer = None
        self.unload_engines()
        self._hash_cache.clear()
        self._pixel_cache.clear()

    def on_request(self, action, payload, msg):
        if action == f"{self.NAME}.preview":
            return self._handle_preview(payload)
        if action == f"{self.NAME}.device_info":
            return self.device_info()
        return None

    def _handle_preview(self, payload):
        path = payload.get("path", "")
        settings = payload.get("settings", {})
        if not path:
            return {"error": "no_path"}
        model = settings.get(self.MODEL_KEY) or self.model
        with self.engine_in_use(model) as engine:
            thumb = image_loader_resolver.load_pil(path, size=engine.input_size)
            if thumb is None:
                return {"error": "thumbnail_failed"}
            started = time.perf_counter()
            try:
                result = self.preview(engine, thumb, settings)
            except Exception as e:
                AppLogger.warning(f"{self.NAME} '{model}' preview failed: {path}", exc=e)
                return {"error": str(e)}
        return {**result, "path": path, "model": model, "elapsed_ms": round((time.perf_counter() - started) * 1000)}

    def cached_tags(self, file_hash: str | None) -> dict | None:
        if not file_hash or file_hash not in self._hash_cache:
            return None
        self._hash_cache.move_to_end(file_hash)
        return self._hash_cache[file_hash]

    def load_thumb(self, path: str, engine) -> Image.Image | None:
        return image_loader_resolver.load_pil(path, size=engine.input_size)

    @staticmethod
    def pixel_key(thumb: Image.Image) -> str:
        return hashlib.sha256(thumb.tobytes(), usedforsecurity=False).hexdigest()[:16]

    def pixel_tags(self, pixel_hash: str) -> dict | None:
        tags = self._pixel_cache.get(pixel_hash)
        if tags is not None:
            self._pixel_cache.move_to_end(pixel_hash)
        return tags

    def infer_or_none(self, engine, thumb: Image.Image, model: str, path: str) -> dict | None:
        try:
            return self.infer(engine, thumb, model)
        except Exception as e:
            if not self.stopping.is_set():
                AppLogger.warning(f"{self.NAME} '{model}' inference failed; collected again later: {path}", exc=e)
            return None

    def inference_failed(self, path: str) -> CollectorResult | None:
        if self.stopping.is_set():
            return None
        return self.retry_later(path, pause_after=INFERENCE_PAUSE_AFTER)

    def remember(self, file_hash: str | None, pixel_hash: str, tags: dict) -> None:
        self.cache_put(self._pixel_cache, pixel_hash, tags)
        if file_hash:
            self.cache_put(self._hash_cache, file_hash, tags)

    def process(self, path: str, file_info: tuple) -> CollectorResult | None:
        file_hash = file_info[2] if len(file_info) >= 3 else None
        tags = self.cached_tags(file_hash)
        if tags is not None:
            return CollectorResult(source=path, status=True, tags=tags)

        model = self.model
        try:
            with self.engine_in_use(model) as engine:
                return self.collect(path, file_hash, engine, model)
        except EngineUnavailable as e:
            AppLogger.debug(f"{self.NAME} engine is unavailable; collected again later: {path}: {e}")
            return None

    def collect(self, path: str, file_hash: str | None, engine, model: str) -> CollectorResult | None:
        thumb = self.load_thumb(path, engine)
        if thumb is None:
            return CollectorResult(source=path, status=False)

        pixel_hash = self.pixel_key(thumb)
        tags = self.pixel_tags(pixel_hash)
        if tags is None:
            tags = self.infer_or_none(engine, thumb, model, path)
            if tags is None:
                return self.inference_failed(path)
        self.remember(file_hash, pixel_hash, tags)
        return CollectorResult(source=path, status=True, tags=tags)
