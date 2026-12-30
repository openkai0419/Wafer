from __future__ import annotations

import time
from typing import Any

from PySide6 import QtWidgets

from ....core.lang.manager import t
from ....core.logs import AppLogger
from ...common.notifier import Notifier
from ...widgets.toast import DURATION_MS
from .context import CommandContext
from .core import CommandRegistry

NOTICE_SECONDS = DURATION_MS / 1000

noticed_at: dict[str, float] = {}


def execute_or_report(command_id: str, ctx: CommandContext, args: dict[str, Any] | None, source: QtWidgets.QWidget | None = None) -> bool:
    try:
        CommandRegistry.instance().execute(command_id, ctx=ctx, **(args or {}))
    except Exception as e:
        report_command_failure(command_id, e, source=source)
        return False
    return True


def report_command_failure(command_id: str, exc: BaseException, source: QtWidgets.QWidget | None = None, name: str = "") -> None:
    text = t('Failed to run "{name}"', name=name or command_name(command_id))
    now = time.monotonic()
    if command_id in noticed_at and now - noticed_at[command_id] < NOTICE_SECONDS:
        AppLogger.warning(f"{text} — {command_id}", exc=exc)
        return
    noticed_at[command_id] = now
    Notifier.warning(text, source=source, detail=command_id, exc=exc)


def command_name(command_id: str) -> str:
    command = CommandRegistry.instance().get_command(command_id)
    return t(command.meta.display) if command is not None and command.meta.display else command_id
