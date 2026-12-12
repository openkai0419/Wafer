import threading
import time
from collections.abc import Iterable, Mapping

from ....core.logs import AppLogger

FILES_CHANGED_ROLES = ("viewer", "tray")
FINISH_DELAY = 2.0
STALL_SECONDS = 600.0
STALL_CHECK_INTERVAL = 60.0


class ProgressTicket:
    def __init__(self, aggregator, name, total=0, deadline=None):
        self._aggregator = aggregator
        self.name = name
        self.deadline = deadline
        self.total = total
        self.done = 0
        self.closed = False

    def add(self, n):
        self._aggregator._add(self, n)

    def advance(self, n):
        self._aggregator._advance(self, n)

    def split(self, n, name=None):
        return self._aggregator._split(self, n, name)

    def close(self):
        self._aggregator._close(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()


class ProgressAggregator:
    def __init__(self, db_name, node):
        self.db_name = db_name
        self._node = node
        self._lock = threading.RLock()
        self._done = 0
        self._total = 0
        self._open = []
        self._timer = None
        self._pending_names = set()
        self._pending = {}
        self._pending_generations = {}
        self._last_change = time.monotonic()
        self._run_started = None
        self._stall_warned = False
        self._stall_watch_stop = threading.Event()
        self._stall_watch = None

    def start_stall_watch(self):
        self._stall_watch = threading.Thread(target=self._watch_stalls, name="progress-stall-watch", daemon=True)
        self._stall_watch.start()

    def stop(self):
        self._stall_watch_stop.set()
        if self._stall_watch is not None:
            self._stall_watch.join(timeout=5.0)
            self._stall_watch = None

    def _watch_stalls(self):
        while not self._stall_watch_stop.wait(STALL_CHECK_INTERVAL):
            self.warn_if_stalled()

    @property
    def done(self):
        with self._lock:
            return self._done

    @property
    def total(self):
        with self._lock:
            return self._total

    def open(self, name, total=0):
        with self._lock:
            ticket = ProgressTicket(self, name, max(0, total))
            if self._run_started is None:
                self._run_started = time.monotonic()
            self._cancel_timer()
            self._open.append(ticket)
            self._total += ticket.total
            if ticket.total:
                self._changed()
            return ticket

    def track_pending(self, status_names: Iterable[str]):
        with self._lock:
            self._pending_names.update(status_names)

    def add_pending(self, counts: Mapping[str, int]):
        with self._lock:
            for status_name, n in counts.items():
                if status_name not in self._pending_names or n <= 0:
                    continue
                self._pending_generations[status_name] = self._pending_generations.get(status_name, 0) + 1
                ticket = self._pending.get(status_name)
                if ticket is None or ticket.closed:
                    self._pending[status_name] = self.open(f"pending:{status_name}", n)
                else:
                    ticket.add(n)

    def take_pending(self, status_name, n):
        with self._lock:
            ticket = self._pending.get(status_name)
            batch_name = f"batch:{status_name}"
            if ticket is None or ticket.closed:
                return self.open(batch_name, n)
            return ticket.split(n, name=batch_name)

    def pending_generation(self, status_name) -> int:
        with self._lock:
            return self._pending_generations.get(status_name, 0)

    def close_pending(self, status_name, generation):
        with self._lock:
            if self._pending_generations.get(status_name, 0) != generation:
                return
            ticket = self._pending.pop(status_name, None)
            if ticket is not None:
                ticket.close()

    def report(self):
        with self._lock:
            self._send_unless_finished_looking()

    def warn_if_stalled(self, now=None):
        with self._lock:
            now = time.monotonic() if now is None else now
            if not self._open or self._stall_warned:
                return
            if now - self._last_change < STALL_SECONDS:
                return
            if any(t.deadline is not None and t.deadline > now for t in self._open):
                return
            self._stall_warned = True
            names = ", ".join(t.name for t in self._open)
            AppLogger.warning(f"[progress stalled] Indexing progress has not moved for {STALL_SECONDS / 60:.0f} min (open: {names}). If it stays stuck, use Restart Tray.")

    def _add(self, ticket, n):
        with self._lock:
            if ticket.closed or n <= 0:
                return
            ticket.total += n
            self._total += n
            self._changed()

    def _advance(self, ticket, n):
        with self._lock:
            if ticket.closed:
                return
            n = min(n, ticket.total - ticket.done)
            if n <= 0:
                return
            ticket.done += n
            self._done += n
            self._changed()

    def _split(self, parent, n, name):
        with self._lock:
            n = max(0, n)
            name = parent.name if name is None else name
            if parent.closed:
                return self.open(name, n)
            moved = min(n, parent.total - parent.done)
            parent.total -= moved
            child = ProgressTicket(self, name, n, parent.deadline)
            self._open.append(child)
            self._total += n - moved
            if n != moved:
                self._changed()
            return child

    def _close(self, ticket):
        with self._lock:
            if ticket.closed:
                return
            ticket.closed = True
            remaining = ticket.total - ticket.done
            ticket.done = ticket.total
            self._done += remaining
            self._open.remove(ticket)
            if self._open:
                if remaining:
                    self._changed()
            else:
                self._start_timer()

    def _start_timer(self):
        timer = threading.Timer(FINISH_DELAY, self._finish, args=())
        timer.args = (timer, time.monotonic())
        timer.daemon = True
        self._timer = timer
        timer.start()

    def _cancel_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _finish(self, timer, ended):
        with self._lock:
            if self._timer is not timer or self._open:
                return
            self._timer = None
            if self._total:
                AppLogger.info(f"[Progress] Indexing finished: {self._total} items in {ended - self._run_started:.1f}s")
            self._run_started = None
            self._done = self._total
            self._send_progress()
            self._done = 0
            self._total = 0
            self._pending.clear()
            self._last_change = time.monotonic()
            self._stall_warned = False

    def _changed(self):
        self._last_change = time.monotonic()
        self._stall_warned = False
        self._send_unless_finished_looking()

    def _send_unless_finished_looking(self):
        if self._open and self._done >= self._total:
            return
        self._send_progress()

    def send_event(self, topic, value=""):
        try:
            self._node.send(topic, value, db=self.db_name, coalesce=True)
        except Exception as e:
            AppLogger.warning(f"[notify {topic} failed] {e}")

    def send_files_changed(self, modified=(), removed=(), created=()):
        changes = {"modified": list(modified), "removed": list(removed), "created": list(created)}
        if not any(changes.values()):
            return
        try:
            for role in FILES_CHANGED_ROLES:
                self._node.send("files.changed", changes, dst=role, db=self.db_name)
        except Exception as e:
            AppLogger.warning(f"[notify files.changed failed] {e}")

    def send_folders_changed(self, paths):
        paths = list(paths)
        if not paths:
            return
        try:
            self._node.send("folderchanged", {"paths": paths}, dst="ALL", db=self.db_name)
        except Exception as e:
            AppLogger.warning(f"[notify folderchanged failed] {e}")

    def _send_progress(self):
        try:
            self._node.send("progress", {"done": self._done, "total": self._total}, db=self.db_name, coalesce=True)
        except Exception as e:
            AppLogger.warning(f"[progress notify failed] {e}")
