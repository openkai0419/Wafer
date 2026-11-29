import concurrent.futures

from ...core.logs import AppLogger
from ...plugin.collector.base import BaseCollector, CollectorResult
from ...plugin.collector.handler import collector_resolver
from ..worker_lifecycle import PluginWorker


def result_dicts(results) -> list[dict]:
    flat = []
    for item in results or ():
        flat.extend(item if isinstance(item, list) else [item])
    return [r.to_dict() if isinstance(r, CollectorResult) else r for r in flat if r is not None]


class CollectorWorker(PluginWorker):
    KIND = "collector"
    BATCH_TOPIC = "collect.batch"
    RESULT_TOPIC = "collect.result"
    PLUGIN_BASE = BaseCollector
    resolver = collector_resolver
    result_dicts = staticmethod(result_dicts)

    def __init__(self, db_name: str, plugin_name: str):
        super().__init__(db_name, plugin_name)
        self._request_executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="collector-request")
        self._node.subscribe("service.request", self._on_service_request)

    def stop(self):
        self._request_executor.shutdown(wait=True, cancel_futures=True)
        super().stop()

    def process_path(self, path, file_info, metadata) -> list[dict]:
        return result_dicts([self._plugin.process(path, file_info)])

    def process_paths(self, paths, file_info, metadata) -> list[dict]:
        return result_dicts(self._plugin.process_batch(paths, file_info))

    def _on_service_request(self, msg) -> bool:
        try:
            self._request_executor.submit(self._answer_request, msg)
        except RuntimeError as e:
            AppLogger.warning(f"[Collector] request refused while stopping: {self.plugin_name}", exc=e)
            self._node.enqueue(msg.reply({"error": str(e)}))
        return True

    def _answer_request(self, msg):
        payload = msg.payload if isinstance(msg.payload, dict) else {}
        action = payload.get("action", "")
        try:
            result = self._plugin.on_request(action, payload, msg)
        except Exception as e:
            AppLogger.warning(f"[Collector] on_request failed: {action}", exc=e)
            result = {"error": str(e)}
        self._node.enqueue(msg.reply(result))


run_collector = CollectorWorker.run
