import os
from collections.abc import Iterable

from ..common.paths import resolve_temp_path
from ..logs import AppLogger
from .process_lock import file_lock
from .window_lock import WindowLock, WindowOwner

CLAIM_LOCK_NAME = "workspaces.claim.lock"


def lock_path(slot_id: str) -> str:
    return os.path.join(resolve_temp_path("workspaces"), f"{slot_id}.lock")


class WorkspaceLock(WindowLock):
    slot_id: str
    first_window: bool

    @classmethod
    def acquire(cls, slot_id: str, other_slot_ids: Iterable[str] = ()) -> "WorkspaceLock | None":
        """Hold the Workspace for this process; `first_window` is True when none of the other Workspaces was open."""
        with file_lock(resolve_temp_path(CLAIM_LOCK_NAME)):
            first_window = not cls.open_slot_ids(slot for slot in other_slot_ids if slot != slot_id)
            lock = cls.acquire_path(lock_path(slot_id))
        if lock is not None:
            lock.slot_id = slot_id
            lock.first_window = first_window
        return lock

    @staticmethod
    def read_owner(slot_id: str) -> WindowOwner | None:
        return WindowLock.read_owner_at(lock_path(slot_id))

    @staticmethod
    def open_slot_ids(slot_ids: Iterable[str]) -> list[str]:
        return [slot_id for slot_id in slot_ids if WindowLock.is_held_at(lock_path(slot_id))]

    @staticmethod
    def delete_file_if_unused(slot_id: str) -> bool:
        path = lock_path(slot_id)
        if not os.path.exists(path):
            return False
        probe = WindowLock.acquire_path(path)
        if probe is None:
            AppLogger.debug(f"WorkspaceLock: kept the lock file of open workspace {slot_id}")
            return False
        probe.release()
        try:
            os.remove(path)
        except OSError as exc:
            AppLogger.warning(f"WorkspaceLock: could not delete the lock file of workspace {slot_id}", exc=exc)
            return False
        return True
