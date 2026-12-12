from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from queue import Empty, PriorityQueue
from collections.abc import Callable

from ....core.logs import AppLogger
from .task import CancelToken, Task, TaskPriority

_QUEUE_POLL_INTERVAL = 1.0
_STOP_PRIORITY = 999
_IMMEDIATE_THRESHOLD = TaskPriority.SCAN


@dataclass
class PeriodicTask:
    name: str
    interval: float
    create_task: Callable[[], Task]
    idle_delay: float = 0.0
    once_per_idle: bool = False
    last_run: float = field(default=0.0)
    _idle_done: bool = field(default=False, repr=False)

    def should_run(self, now: float, idle_duration: float) -> bool:
        if idle_duration < self.idle_delay:
            return False
        if self.once_per_idle and self._idle_done:
            return False
        return (now - self.last_run) >= self.interval


def _close_ticket(task: Task, lane: str) -> None:
    if task.ticket is None:
        return
    try:
        task.ticket.close()
    except Exception as e:
        AppLogger.warning(
            f"[Scheduler:{lane}] progress ticket close failed: {task.name}: {e}",
            exc=e,
        )


def _drain_queue(q: PriorityQueue, lane: str) -> None:
    while not q.empty():
        try:
            task = q.get_nowait()
        except Empty:
            break
        _close_ticket(task, lane)


def _logged(name: str, task: Task) -> Task:
    run = task.run

    def timed_run():
        started = time.monotonic()
        run()
        AppLogger.info(f"[Scheduler] Idle task {name} finished in {time.monotonic() - started:.1f}s")

    task.run = timed_run
    return task


def _run_task(task: Task, lane: str) -> None:
    try:
        try:
            task.run()
        except Exception as e:
            AppLogger.error(f"[Scheduler:{lane}] task failed: {task.name}: {e}", exc=e)
        if task.on_complete:
            try:
                task.on_complete()
            except Exception as e:
                AppLogger.warning(
                    f"[Scheduler:{lane}] on_complete failed: {task.name}: {e}",
                    exc=e,
                )
    finally:
        _close_ticket(task, lane)


class TaskScheduler:
    def __init__(self):
        self._immediate_queue: PriorityQueue[Task] = PriorityQueue()
        self._background_queue: PriorityQueue[Task] = PriorityQueue()
        self._stop = threading.Event()
        self._immediate_thread: threading.Thread | None = None
        self._background_thread: threading.Thread | None = None
        self._last_active_time = time.monotonic()
        self._periodic_tasks: list[PeriodicTask] = []
        self._tokens: set[CancelToken] = set()
        self._tokens_lock = threading.Lock()
        self._active_tasks = 0
        self._active_lock = threading.Lock()
        self._idle_base_delay = 0.0

    def set_idle_base_delay(self, seconds: float) -> None:
        self._idle_base_delay = max(0.0, float(seconds))

    def note_activity(self) -> None:
        self._last_active_time = time.monotonic()
        self._reset_once_per_idle_flags()

    def submit(self, task: Task):
        if task.cancel_token:
            with self._tokens_lock:
                self._tokens.add(task.cancel_token)
        if task.priority < _IMMEDIATE_THRESHOLD:
            self._immediate_queue.put(task)
        else:
            self._background_queue.put(task)

    def cancel_all(self):
        with self._tokens_lock:
            for token in self._tokens:
                token.cancel()
            self._tokens.clear()
        _drain_queue(self._immediate_queue, "immediate")
        _drain_queue(self._background_queue, "background")

    def add_periodic_task(self, periodic: PeriodicTask):
        self._periodic_tasks.append(periodic)

    def is_idle(self) -> bool:
        with self._active_lock:
            active_tasks = self._active_tasks
        if active_tasks != 0 or not self._immediate_queue.empty() or not self._background_queue.empty():
            return False
        return (time.monotonic() - self._last_active_time) >= self._idle_base_delay

    def start(self):
        self._immediate_thread = threading.Thread(
            target=self._loop_immediate,
            daemon=True,
        )
        self._background_thread = threading.Thread(
            target=self._loop_background,
            daemon=True,
        )
        self._immediate_thread.start()
        self._background_thread.start()

    def stop(self):
        self._stop.set()
        stop_task = lambda: Task.create(
            "__stop__",
            priority=_STOP_PRIORITY,
            run=lambda: None,
        )
        self._immediate_queue.put(stop_task())
        self._background_queue.put(stop_task())
        for t in (self._immediate_thread, self._background_thread):
            if t and t is not threading.current_thread():
                t.join(timeout=10.0)

    def _loop_immediate(self) -> None:
        while not self._stop.is_set():
            try:
                task = self._immediate_queue.get(timeout=_QUEUE_POLL_INTERVAL)
            except Empty:
                continue
            if task.name == "__stop__":
                break
            if task.cancel_token and task.cancel_token.is_cancelled:
                _close_ticket(task, "immediate")
                continue
            self._task_started()
            try:
                _run_task(task, "immediate")
            finally:
                self._task_finished()
            self.note_activity()

    def _loop_background(self) -> None:
        while not self._stop.is_set():
            self._check_periodic_tasks()
            try:
                task = self._background_queue.get(timeout=_QUEUE_POLL_INTERVAL)
            except Empty:
                continue
            if task.name == "__stop__":
                break
            if task.cancel_token and task.cancel_token.is_cancelled:
                _close_ticket(task, "background")
                continue
            self._task_started()
            try:
                _run_task(task, "background")
            finally:
                self._task_finished()
            if task.priority <= TaskPriority.DISPATCH:
                self.note_activity()

    def _task_started(self) -> None:
        with self._active_lock:
            self._active_tasks += 1

    def _task_finished(self) -> None:
        with self._active_lock:
            self._active_tasks -= 1

    def _reset_once_per_idle_flags(self):
        for periodic in self._periodic_tasks:
            if periodic.once_per_idle:
                periodic._idle_done = False

    def _check_periodic_tasks(self):
        now = time.monotonic()
        idle_duration = max(0.0, now - self._last_active_time - self._idle_base_delay)
        for periodic in self._periodic_tasks:
            if periodic.should_run(now, idle_duration):
                self.submit(_logged(periodic.name, periodic.create_task()))
                periodic.last_run = now
                if periodic.once_per_idle:
                    periodic._idle_done = True
