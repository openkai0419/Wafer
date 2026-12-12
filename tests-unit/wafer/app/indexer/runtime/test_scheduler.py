import threading
import time
from unittest.mock import MagicMock

import pytest

from wafer.app.indexer.runtime import scheduler as scheduler_module
from wafer.app.indexer.runtime.scheduler import TaskScheduler, PeriodicTask
from wafer.app.indexer.runtime.task import CancelToken, Task, TaskPriority


@pytest.fixture(autouse=True)
def fast_queue_poll(monkeypatch):
    monkeypatch.setattr(scheduler_module, "_QUEUE_POLL_INTERVAL", 0.02)


def wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


@pytest.fixture
def scheduler():
    s = TaskScheduler()
    s.start()
    yield s
    s.stop()


def test_start_and_stop():
    s = TaskScheduler()
    s.start()
    assert s._immediate_thread is not None
    assert s._immediate_thread.is_alive()
    assert s._background_thread is not None
    assert s._background_thread.is_alive()
    s.stop()
    assert not s._immediate_thread.is_alive()
    assert not s._background_thread.is_alive()


def test_submit_and_execute(scheduler):
    done = threading.Event()
    results = []
    scheduler.submit(
        Task.create(
            "test_op",
            run=lambda: results.append("ran"),
            on_complete=done.set,
        )
    )
    assert done.wait(timeout=5.0)
    assert results == ["ran"]


def test_priority_ordering_within_background_lane(scheduler):
    execution_order = []
    lock = threading.Lock()
    barrier = threading.Event()
    blocker_started = threading.Event()

    scheduler.submit(
        Task.create(
            "blocker",
            priority=TaskPriority.SCAN,
            run=lambda: (blocker_started.set(), barrier.wait(5.0)),
        )
    )
    assert blocker_started.wait(timeout=5.0)

    low_done = threading.Event()
    scheduler.submit(
        Task.create(
            "low",
            priority=TaskPriority.MAINTENANCE,
            run=lambda: (lock.acquire(), execution_order.append("low"), lock.release()),
            on_complete=low_done.set,
        )
    )
    done = threading.Event()
    scheduler.submit(
        Task.create(
            "high",
            priority=TaskPriority.SCAN,
            run=lambda: (lock.acquire(), execution_order.append("high"), lock.release()),
            on_complete=done.set,
        )
    )

    barrier.set()
    assert done.wait(timeout=5.0)
    assert low_done.wait(timeout=5.0)

    with lock:
        assert execution_order == ["high", "low"]


def test_on_complete_error_does_not_crash(scheduler):
    done = threading.Event()

    scheduler.submit(
        Task.create(
            "bad_cb",
            run=lambda: None,
            on_complete=lambda: (_ for _ in ()).throw(ValueError("test error")),
        )
    )
    scheduler.submit(
        Task.create(
            "good_cb",
            run=lambda: None,
            on_complete=done.set,
        )
    )
    assert done.wait(timeout=5.0)


def test_cancelled_task_skipped(scheduler):
    from wafer.app.indexer.runtime.task import CancelToken

    ran = []
    done = threading.Event()

    token = CancelToken()
    token.cancel()

    scheduler.submit(
        Task.create(
            "cancelled_op",
            run=lambda: ran.append("should_not_run"),
            cancel_token=token,
        )
    )
    scheduler.submit(
        Task.create(
            "after",
            run=lambda: None,
            on_complete=done.set,
        )
    )
    assert done.wait(timeout=5.0)
    assert ran == []


def test_periodic_task():
    task = PeriodicTask(
        name="test_task",
        interval=1.0,
        create_task=lambda: Task.create("op", run=lambda: None),
    )
    now = time.monotonic()
    task.last_run = now - 2.0
    assert task.should_run(now, idle_duration=0.0)
    task.last_run = now
    assert not task.should_run(now, idle_duration=0.0)


def test_periodic_task_idle_delay():
    task = PeriodicTask(
        name="cleanup",
        interval=1.0,
        create_task=lambda: Task.create("purge", priority=TaskPriority.MAINTENANCE, run=lambda: None),
        idle_delay=300.0,
    )
    now = time.monotonic()
    task.last_run = now - 2.0
    assert not task.should_run(now, idle_duration=60.0)
    assert task.should_run(now, idle_duration=300.0)
    assert task.should_run(now, idle_duration=600.0)


def test_idle_detection():
    s = TaskScheduler()
    s.start()

    triggered = threading.Event()
    s.add_periodic_task(
        PeriodicTask(
            name="idle_check",
            interval=0.0,
            create_task=lambda: Task.create(
                "idle_op",
                priority=TaskPriority.MAINTENANCE,
                run=lambda: None,
                on_complete=triggered.set,
            ),
            idle_delay=0.1,
        )
    )

    s._last_active_time = time.monotonic() - 1.0
    assert triggered.wait(timeout=5.0)
    s.stop()


def test_idle_base_delay_is_applied_before_periodic_idle_delay():
    task = PeriodicTask(
        name="idle_base_check",
        interval=0.0,
        create_task=lambda: Task.create("op", priority=TaskPriority.MAINTENANCE, run=lambda: None),
        idle_delay=60.0,
    )
    s = TaskScheduler()
    s.set_idle_base_delay(1200.0)
    s.add_periodic_task(task)
    s._last_active_time = time.monotonic() - 1259.0
    s._check_periodic_tasks()
    assert s._background_queue.empty()
    s._last_active_time = time.monotonic() - 1261.0
    s._check_periodic_tasks()
    assert not s._background_queue.empty()


def test_is_idle_respects_idle_base_delay():
    s = TaskScheduler()
    s.set_idle_base_delay(1200.0)
    s._last_active_time = time.monotonic() - 1199.0
    assert not s.is_idle()
    s._last_active_time = time.monotonic() - 1201.0
    assert s.is_idle()


def test_is_idle_false_while_task_is_running(scheduler):
    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    scheduler.submit(
        Task.create(
            "blocker",
            priority=TaskPriority.SCAN,
            run=lambda: (started.set(), release.wait(5.0)),
            on_complete=finished.set,
        )
    )

    assert started.wait(timeout=5.0)
    assert not scheduler.is_idle()

    release.set()
    assert finished.wait(timeout=5.0)
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if scheduler.is_idle():
            break
        time.sleep(0.01)
    assert scheduler.is_idle()


def test_cancel_all_cancels_tracked_tokens(scheduler):
    from wafer.app.indexer.runtime.task import CancelToken

    tokens = [CancelToken() for _ in range(3)]
    for i, tok in enumerate(tokens):
        scheduler.submit(Task.create(f"op_{i}", cancel_token=tok, run=lambda: None))
    scheduler.cancel_all()
    for tok in tokens:
        assert tok.is_cancelled


def test_cancel_all_drains_queue(scheduler):
    barrier = threading.Event()
    blocker_started = threading.Event()
    blocker_done = threading.Event()
    scheduler.submit(
        Task.create(
            "blocker",
            priority=TaskPriority.REALTIME,
            run=lambda: (blocker_started.set(), barrier.wait(5.0)),
            on_complete=blocker_done.set,
        )
    )
    assert blocker_started.wait(timeout=5.0)
    for i in range(5):
        scheduler.submit(Task.create(f"pending_{i}", run=lambda: None))
    scheduler.cancel_all()
    barrier.set()
    assert blocker_done.wait(timeout=5.0)
    assert scheduler._immediate_queue.empty()
    assert scheduler._background_queue.empty()


def test_cancel_all_then_submit_new_task(scheduler):
    scheduler.cancel_all()
    done = threading.Event()
    scheduler.submit(Task.create("after_cancel", run=lambda: None, on_complete=done.set))
    assert done.wait(timeout=5.0)


def test_stop_from_task_thread_no_hang():
    s = TaskScheduler()
    s.start()
    done = threading.Event()
    s.submit(Task.create("self_stop", run=lambda: (s.stop(), done.set())))
    assert done.wait(timeout=5.0)
    s._background_thread.join(timeout=2.0)
    assert not s._background_thread.is_alive()


def test_note_activity_restarts_the_idle_clock():
    s = TaskScheduler()
    s._last_active_time = time.monotonic() - 600
    once = PeriodicTask(name="once", interval=0.0, once_per_idle=True, create_task=lambda: Task.create("t", priority=TaskPriority.MAINTENANCE, run=lambda: None))
    once._idle_done = True
    s.add_periodic_task(once)

    s.note_activity()

    assert time.monotonic() - s._last_active_time < 5.0
    assert once._idle_done is False


@pytest.mark.parametrize(
    "priority,resets",
    [
        (TaskPriority.DISPATCH, True),
        (TaskPriority.RETRY, False),
    ],
)
def test_idle_timer_reset_by_priority(priority, resets):
    s = TaskScheduler()
    s.start()
    stale = time.monotonic() - 600
    s._last_active_time = stale
    done = threading.Event()
    s.submit(Task.create("op", priority=priority, run=lambda: None, on_complete=done.set))
    assert done.wait(timeout=5.0)
    s.stop()
    if resets:
        assert s._last_active_time > stale
    else:
        assert s._last_active_time == stale


def test_once_per_idle_fires_once_then_suppressed():
    task = PeriodicTask(
        name="once_check",
        interval=0.0,
        idle_delay=0.0,
        once_per_idle=True,
        create_task=lambda: Task.create("op", priority=TaskPriority.MAINTENANCE, run=lambda: None),
    )
    now = time.monotonic()
    assert task.should_run(now, idle_duration=10.0)
    task._idle_done = True
    task.last_run = now - 1.0
    assert not task.should_run(now, idle_duration=10.0)


def test_once_per_idle_resets_on_active_task():
    s = TaskScheduler()
    checks = {"n": 0}
    check_periodic_tasks = s._check_periodic_tasks

    def counting_check():
        check_periodic_tasks()
        checks["n"] += 1

    s._check_periodic_tasks = counting_check
    s.start()

    run_count = {"n": 0}
    s.add_periodic_task(
        PeriodicTask(
            name="once_task",
            interval=0.0,
            idle_delay=0.0,
            once_per_idle=True,
            create_task=lambda: Task.create(
                "maint",
                priority=TaskPriority.MAINTENANCE,
                run=lambda: None,
                on_complete=lambda: run_count.__setitem__("n", run_count["n"] + 1),
            ),
        )
    )

    s._last_active_time = time.monotonic() - 100
    assert wait_until(lambda: run_count["n"] >= 1)
    first_count = run_count["n"]

    checks_after_first = checks["n"]
    assert wait_until(lambda: checks["n"] >= checks_after_first + 20)
    assert run_count["n"] == first_count

    done = threading.Event()
    s.submit(Task.create("work", priority=TaskPriority.SCAN, run=lambda: None, on_complete=done.set))
    assert done.wait(timeout=5.0)

    s._last_active_time = time.monotonic() - 100
    assert wait_until(lambda: run_count["n"] > first_count)

    s.stop()


def run_periodic_once(monkeypatch, run):
    infos, errors = [], []
    monkeypatch.setattr(scheduler_module.AppLogger, "info", staticmethod(infos.append))
    monkeypatch.setattr(scheduler_module.AppLogger, "error", staticmethod(lambda text, exc=None: errors.append(text)))
    done = threading.Event()
    s = TaskScheduler()
    s.add_periodic_task(
        PeriodicTask(
            name="sweep_orphans",
            interval=3600.0,
            create_task=lambda: Task.create("sweep", priority=TaskPriority.MAINTENANCE, run=run, on_complete=done.set),
        )
    )
    s._last_active_time = time.monotonic() - 100
    s.start()
    try:
        assert done.wait(timeout=5.0)
    finally:
        s.stop()
    return infos, errors


def test_periodic_task_logs_one_info_line_when_it_finishes(monkeypatch):
    ran = []
    infos, errors = run_periodic_once(monkeypatch, lambda: ran.append(1))
    assert ran == [1]
    assert len(infos) == 1 and "sweep_orphans" in infos[0]
    assert errors == []


def test_failed_periodic_task_logs_an_error_instead_of_info(monkeypatch):
    def boom():
        raise RuntimeError("boom")

    infos, errors = run_periodic_once(monkeypatch, boom)
    assert infos == []
    assert len(errors) == 1


def test_submitted_task_logs_no_info(monkeypatch, scheduler):
    infos = []
    monkeypatch.setattr(scheduler_module.AppLogger, "info", staticmethod(infos.append))
    done = threading.Event()
    scheduler.submit(Task.create("plain", priority=TaskPriority.MAINTENANCE, run=lambda: None, on_complete=done.set))
    assert done.wait(timeout=5.0)
    assert infos == []


# ── 2-lane specific tests ──────────────────────────────────────


def test_threshold_boundary():
    s = TaskScheduler()
    below = Task.create("user_req", priority=TaskPriority.USER_REQUEST, run=lambda: None)
    at = Task.create("scan", priority=TaskPriority.SCAN, run=lambda: None)
    s.submit(below)
    s.submit(at)
    assert s._immediate_queue.get_nowait() is below
    assert s._background_queue.get_nowait() is at
    assert s._immediate_queue.empty()
    assert s._background_queue.empty()


def test_both_lanes_execute_concurrently(scheduler):
    bg_started = threading.Event()
    bg_release = threading.Event()
    im_done = threading.Event()

    scheduler.submit(
        Task.create(
            "bg_task",
            priority=TaskPriority.SCAN,
            run=lambda: (bg_started.set(), bg_release.wait(10.0)),
        )
    )
    assert bg_started.wait(timeout=5.0)

    scheduler.submit(
        Task.create(
            "im_task",
            priority=TaskPriority.REALTIME,
            run=lambda: None,
            on_complete=im_done.set,
        )
    )
    assert im_done.wait(timeout=3.0)

    bg_release.set()


def test_immediate_lane_resets_idle_timer(scheduler):
    stale = time.monotonic() - 600
    scheduler._last_active_time = stale
    done = threading.Event()
    scheduler.submit(
        Task.create(
            "rt_op",
            priority=TaskPriority.REALTIME,
            run=lambda: None,
            on_complete=done.set,
        )
    )
    assert done.wait(timeout=5.0)
    assert wait_until(lambda: scheduler._last_active_time > stale)


@pytest.mark.parametrize("priority", [TaskPriority.REALTIME, TaskPriority.SCAN])
def test_ticket_closes_after_the_task_runs(scheduler, priority):
    ticket = MagicMock()
    done = threading.Event()
    order = []
    ticket.close.side_effect = lambda: (order.append("close"), done.set())
    scheduler.submit(
        Task.create(
            "ticketed",
            priority=priority,
            run=lambda: order.append("run"),
            on_complete=lambda: order.append("complete"),
            ticket=ticket,
        )
    )
    assert done.wait(timeout=5.0)
    assert order == ["run", "complete", "close"]
    ticket.close.assert_called_once_with()


def test_ticket_closes_after_the_task_raises(scheduler):
    ticket = MagicMock()
    done = threading.Event()
    ticket.close.side_effect = lambda: done.set()

    def boom():
        raise RuntimeError("boom")

    scheduler.submit(Task.create("raising", run=boom, ticket=ticket))
    assert done.wait(timeout=5.0)
    ticket.close.assert_called_once_with()


@pytest.mark.parametrize("priority", [TaskPriority.REALTIME, TaskPriority.SCAN])
def test_ticket_closes_when_the_task_is_skipped_as_cancelled(scheduler, priority):
    ticket = MagicMock()
    done = threading.Event()
    ticket.close.side_effect = lambda: done.set()
    ran = []
    token = CancelToken()
    token.cancel()
    scheduler.submit(
        Task.create(
            "skipped",
            priority=priority,
            run=lambda: ran.append(1),
            cancel_token=token,
            ticket=ticket,
        )
    )
    assert done.wait(timeout=5.0)
    assert ran == []
    ticket.close.assert_called_once_with()


@pytest.mark.parametrize("priority", [TaskPriority.REALTIME, TaskPriority.SCAN])
def test_ticket_closes_when_cancel_all_drains_the_queue(priority):
    s = TaskScheduler()
    s.start()
    try:
        barrier = threading.Event()
        started = threading.Event()
        s.submit(
            Task.create(
                "blocker",
                priority=priority,
                run=lambda: (started.set(), barrier.wait(5.0)),
            )
        )
        assert started.wait(timeout=5.0)
        ran = []
        tickets = [MagicMock() for _ in range(3)]
        for i, ticket in enumerate(tickets):
            s.submit(
                Task.create(
                    f"pending_{i}",
                    priority=priority,
                    run=lambda: ran.append(1),
                    ticket=ticket,
                )
            )
        s.cancel_all()
        for ticket in tickets:
            ticket.close.assert_called_once_with()
        barrier.set()
        assert wait_until(s.is_idle)
        assert ran == []
    finally:
        barrier.set()
        s.stop()


def test_ticket_close_failure_does_not_stop_the_scheduler(scheduler):
    ticket = MagicMock()
    ticket.close.side_effect = RuntimeError("close failed")
    done = threading.Event()
    scheduler.submit(Task.create("bad_close", run=lambda: None, ticket=ticket))
    scheduler.submit(Task.create("after", run=lambda: None, on_complete=done.set))
    assert done.wait(timeout=5.0)
    ticket.close.assert_called_once_with()
