from __future__ import annotations

import re
import struct
import sys
import threading
from pathlib import Path, PureWindowsPath
from typing import Literal
from collections.abc import Callable

from PySide6 import QtCore, QtGui, QtWidgets

from ...core.logs import AppLogger
from ..common.notifier import Notifier
from ..common.dispatcher import CancelToken, Dispatcher
from ..common.thread import utility_pool
from ...core.lang.manager import t
from ...core.store.settings import app_settings
from ...core.common.paths import safe_exists, safe_is_dir
from ...core.common.virtual_paths import is_virtual_path
from ...core.platform.file_operations import (
    CANCELLED,
    AskConflict,
    CutCopy,
    DropPlanItem,
    FileExecutor,
    OperationResult,
    PasteAnswer,
    PasteCancelledError,
    PasteConflict,
    PasteDecision,
    PastePlanItem,
    build_drop_plans,
    count_operation_units,
)


DROP_OPERATION_SETTING_KEY = "file/drop_operation"
DropOperation = Literal["copy", "move", "ask"]

_paste_dispatcher = Dispatcher(utility_pool)
_paste_running = threading.Event()


def normalize_drop_operation(value: object, default: Literal["copy", "move"] = "copy") -> Literal["copy", "move"]:
    v = str(value or "").lower()
    if v in ("copy", "move"):
        return v  # type: ignore[return-value]
    return default if default in ("copy", "move") else "copy"


def get_saved_drop_operation(default: Literal["copy", "move"] = "copy") -> Literal["copy", "move"]:
    return normalize_drop_operation(app_settings.get(DROP_OPERATION_SETTING_KEY, default), default)


def save_drop_operation(op: str) -> Literal["copy", "move"]:
    resolved = normalize_drop_operation(op)
    app_settings.save_immediate(DROP_OPERATION_SETTING_KEY, resolved)
    return resolved


def resolve_drop_operation_with_ui(op: DropOperation, *, parent: object | None = None, message: str | None = None) -> Literal["copy", "move"] | None:
    if op in ("copy", "move"):
        return op
    if op != "ask":
        raise ValueError(f"Invalid op: {op}")
    from ..widgets.dialogs import DropOperationDialog

    default = get_saved_drop_operation()
    selected = DropOperationDialog.ask(message or t("Choose drop operation."), default=default, parent=parent)
    if selected is None:
        return None
    return save_drop_operation(selected)


class ClipboardFilePaster:
    def __init__(self):
        self.clipboard = QtGui.QGuiApplication.clipboard()

    def _extract_windows_drop_effect(self, md: QtCore.QMimeData) -> str | None:
        if not sys.platform.startswith("win"):
            return None
        keys = [
            "Preferred DropEffect",
            'application/x-qt-windows-mime;value="Preferred DropEffect"',
        ]
        for k in keys:
            if md.hasFormat(k):
                try:
                    data = bytes(md.data(k))
                    (effect,) = struct.unpack("<I", data[:4])
                    return "cut" if effect == 2 else "copy"
                except (TypeError, ValueError, struct.error):
                    continue
        return None

    def _extract_from_special_clipboard(self, md: QtCore.QMimeData, fmt: str) -> CutCopy | None:
        if not md.hasFormat(fmt):
            return None
        try:
            raw = bytes(md.data(fmt)).decode("utf-8", errors="replace")
        except (RuntimeError, UnicodeDecodeError) as e:
            AppLogger.warning(f"clipboard {fmt} decode failed", exc=e)
            return None
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if not lines:
            return None
        action: Literal["copy", "cut"] = "cut" if lines[0].lower() == "cut" else "copy"
        paths = [Path(QtCore.QUrl(ln).toLocalFile()) for ln in lines[1:] if QtCore.QUrl(ln).isLocalFile()]
        return (action, paths) if paths else None

    def _parse_uri_list_text(self, text: str) -> list[Path]:
        paths: list[Path] = []
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            url = QtCore.QUrl(line)
            if url.isLocalFile():
                paths.append(Path(url.toLocalFile()))
        return paths

    def _parse_plain_text_paths(self, text: str) -> list[Path]:
        cand: list[str] = []
        cand.extend([s.strip('"') for s in re.split(r"[\r\n]+", text) if s.strip()])
        cand.extend(re.findall(r'"([^"]+)"', text))
        cand.extend(re.findall(r'(?:(?:[A-Za-z]:)?[\\/][^\s"\'<>|]+)', text))
        paths: list[Path] = []
        for s in cand:
            win = PureWindowsPath(s)
            if win.drive and win.root:
                paths.append(Path(s))
        return list(dict.fromkeys(paths))

    def collect_clipboard_files(self) -> CutCopy | None:
        md = self.clipboard.mimeData()
        if md is None:
            return None

        for fmt in ("x-special/gnome-copied-files", "x-special/nautilus-clipboard"):
            res = self._extract_from_special_clipboard(md, fmt)
            if res:
                return res

        paths: list[Path] = []
        if md.hasUrls():
            paths = [Path(url.toLocalFile()) for url in md.urls() if url.isLocalFile()]
        if not paths and md.hasFormat("text/uri-list"):
            try:
                text = bytes(md.data("text/uri-list")).decode("utf-8", errors="replace")
                paths = self._parse_uri_list_text(text)
            except Exception as e:
                AppLogger.warning("clipboard uri-list decode failed", exc=e)
        if not paths and md.hasText():
            paths = self._parse_plain_text_paths(md.text())

        if not paths:
            return None

        action = self._extract_windows_drop_effect(md) or "copy"
        return (action, paths)

    @staticmethod
    def build_paste_plan(destination_dir: Path | str, extracted: CutCopy) -> list[PastePlanItem]:
        if _reject_virtual_destination(destination_dir, "paste"):
            return []
        dest_dir = Path(destination_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)

        action, paths = extracted
        unique_paths = [src for src in dict.fromkeys(paths) if safe_exists(src)]
        if len(unique_paths) != len(paths):
            AppLogger.warning(f"[paste] missing or duplicate sources dropped: {len(paths)} -> {len(unique_paths)}")
        plan: list[PastePlanItem] = []
        for i, src in enumerate(unique_paths):
            dst_default = dest_dir / src.name
            plan.append(
                PastePlanItem(
                    index=i,
                    src=src,
                    is_dir=safe_is_dir(src),
                    action=action,
                    dst_default=dst_default,
                )
            )
        return plan


def _reject_virtual_destination(destination_dir: Path | str, operation: str) -> bool:
    if is_virtual_path(str(destination_dir)):
        AppLogger.warning(f"[{operation}] virtual destination rejected: {destination_dir} (file ops must target source files)")
        return True
    return False


def _is_virtual_plan_path(path: Path | None) -> bool:
    return bool(path and is_virtual_path(str(path)))


def _virtual_paste_plan_result(item: PastePlanItem) -> OperationResult:
    action = "move" if item.action == "cut" else "copy"
    return OperationResult(action=action, src=str(item.src), dst=str(item.dst_default), status="skipped", error="virtual path rejected")


def _partition_virtual_paste_plans(plans: list[PastePlanItem]) -> tuple[list[tuple[int, PastePlanItem]], dict[int, OperationResult]]:
    accepted: list[tuple[int, PastePlanItem]] = []
    rejected: dict[int, OperationResult] = {}
    for position, item in enumerate(plans):
        if _is_virtual_plan_path(item.src) or _is_virtual_plan_path(item.dst_default):
            rejected[position] = _virtual_paste_plan_result(item)
            continue
        accepted.append((position, item))
    if rejected:
        AppLogger.warning(f"[paste] virtual paths rejected: {len(rejected)} plan(s) (file ops must target source files)")
    return accepted, rejected


def _merge_paste_plan_results(
    total: int,
    accepted: list[tuple[int, PastePlanItem]],
    accepted_results: list[OperationResult],
    rejected: dict[int, OperationResult],
) -> list[OperationResult]:
    merged: list[OperationResult | None] = [None] * total
    for (position, _), result in zip(accepted, accepted_results):
        merged[position] = result
    for position, result in rejected.items():
        merged[position] = result
    return [result for result in merged if result is not None]


def _confirm_action(message: str, parent: object | None) -> bool:
    pw = parent if isinstance(parent, QtWidgets.QWidget) else QtWidgets.QApplication.activeWindow()
    return (
        QtWidgets.QMessageBox.question(
            pw,
            t("Confirm"),
            message,
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
        )
        == QtWidgets.QMessageBox.Yes
    )


def _check_overwrite_mode(overwrite_mode: str) -> None:
    if overwrite_mode not in ("ask", "overwrite", "skip", "rename"):
        raise ValueError(f"Invalid overwrite_mode: {overwrite_mode}")


def _precheck_with_ui(
    plans: list[PastePlanItem] | list[DropPlanItem],
    *,
    op: str,
    overwrite_mode: str,
    parent: object | None,
) -> dict[int, PasteDecision]:
    from .conflict_resolver import precheck_paste_plans_with_ui

    return precheck_paste_plans_with_ui(plans=plans, overwrite_mode=overwrite_mode, parent=parent, op=op)


def _conflict_asker(
    plans: list[PastePlanItem] | list[DropPlanItem],
    *,
    op: str,
    overwrite_mode: str,
    parent: object | None,
    folder_message: str,
) -> AskConflict:
    from .conflict_resolver import ConflictAsker

    return ConflictAsker(op=op, overwrite_mode=overwrite_mode, parent=parent, item_count=len(plans), folder_message=folder_message)


def _asked_on_main_thread(ask: AskConflict) -> AskConflict:
    def ask_from_worker(conflict: PasteConflict) -> PasteAnswer:
        done = threading.Event()
        outcome: dict[str, object] = {}

        def run():
            try:
                outcome["answer"] = ask(conflict)
            except BaseException as e:
                outcome["error"] = e
            finally:
                done.set()

        _paste_dispatcher.invoke(run)
        done.wait()
        if "error" in outcome:
            raise outcome["error"]
        return outcome["answer"]

    return ask_from_worker


class _OperationProgressDialog(QtWidgets.QProgressDialog):
    def __init__(self, label: str, parent: QtWidgets.QWidget | None):
        super().__init__(label, t("Cancel"), 0, 0, parent)
        self.canceled.disconnect(self.cancel)
        self.setWindowModality(QtCore.Qt.WindowModal)
        self.setMinimumDuration(0)
        self.setAutoReset(False)
        self.setAutoClose(False)

    def closeEvent(self, event):
        event.ignore()
        self.canceled.emit()


def _run_with_progress(
    parent: QtWidgets.QWidget | None,
    label: str,
    total: int,
    execute_fn: Callable[..., OperationResult],
    *,
    progress_total_provider: Callable[[Callable[[], bool]], int] | None = None,
    manual_progress: bool = False,
    summarize: bool = True,
) -> list[OperationResult]:
    if total == 0:
        return []

    token = CancelToken()
    results: list[OperationResult] = []
    progress_value = 0
    progress_limit: int | None = None

    dialog = _OperationProgressDialog(label, parent)

    def _on_cancel():
        token.cancel()
        dialog.setLabelText(t("Cancelling..."))

    dialog.canceled.connect(_on_cancel)
    dialog.setValue(0)

    dispatcher = Dispatcher(utility_pool)

    def _set_progress_limit(limit: int):
        nonlocal progress_limit, progress_value
        progress_limit = max(1, int(limit))
        progress_value = min(progress_value, progress_limit)
        dialog.setRange(0, progress_limit)
        dialog.setValue(progress_value)

    def advance(units: int = 1):
        nonlocal progress_value
        if units <= 0:
            return
        progress_value += units
        if progress_limit is not None:
            progress_value = min(progress_value, progress_limit)
        dispatcher.invoke(lambda v=progress_value: dialog.setValue(v))

    def run_step(i: int) -> OperationResult:
        try:
            if manual_progress:
                return execute_fn(i, advance, token.is_cancelled)
            result = execute_fn(i)
            advance()
            return result
        except Exception as e:
            AppLogger.warning(f"{label} item {i} failed", exc=e)
            return OperationResult(action="unknown", src="", dst="", status="error", error=repr(e))

    def bg_task():
        try:
            if progress_total_provider is not None:
                try:
                    progress_total = progress_total_provider(token.is_cancelled)
                except PasteCancelledError:
                    return
                except Exception as e:
                    AppLogger.warning("progress total calculation failed", exc=e)
                    progress_total = total
                if token.is_cancelled():
                    return
                dispatcher.invoke(lambda value=progress_total: _set_progress_limit(value))
            for i in range(total):
                if token.is_cancelled():
                    break
                result = run_step(i)
                results.append(result)
                if result.error == CANCELLED:
                    token.cancel()
                    break
        finally:
            dispatcher.invoke(dialog.accept)

    dispatcher.post(bg_task)
    dialog.exec()
    dialog.deleteLater()

    ok_count = sum(1 for r in results if r.status == "ok")
    failed_count = sum(1 for r in results if r.status == "error")
    if token.is_cancelled():
        Notifier.info(t("Operation cancelled ({count} completed)", count=ok_count))
    elif ok_count and summarize:
        Notifier.info(t("{count} file(s) processed", count=ok_count))
    if failed_count and summarize:
        Notifier.warning(t("{count} item(s) failed. See the log.", count=failed_count))
    return results


def _execute_plans(
    plans: list[PastePlanItem] | list[DropPlanItem],
    decisions: dict[int, PasteDecision],
    parent: QtWidgets.QWidget | None,
    op: str,
    ask_conflict: AskConflict | None = None,
    summarize: bool = True,
) -> list[OperationResult]:
    label = t("Moving files...") if op == "move" else t("Copying files...")
    ask = _asked_on_main_thread(ask_conflict) if ask_conflict is not None else None
    selection = [plan.src for plan in plans if plan.src is not None]
    executor: FileExecutor | None = None

    def step(i: int, advance: Callable[[int], None], is_cancelled: Callable[[], bool]) -> OperationResult:
        nonlocal executor
        if executor is None:
            executor = FileExecutor(progress_callback=advance, cancel_check=is_cancelled, ask_conflict=ask, selection=selection)
        plan = plans[i]
        return executor.execute_one(plan, decisions.get(plan.index))

    def progress_total_provider(is_cancelled: Callable[[], bool]) -> int:
        return sum(count_operation_units(plan.src, plan.dst_default, plan.action, cancel_check=is_cancelled) if plan.src is not None else 1 for plan in plans)

    return _run_with_progress(parent, label, len(plans), step, progress_total_provider=progress_total_provider, manual_progress=True, summarize=summarize)


def _paste_with_ui(
    plans: list[PastePlanItem] | list[DropPlanItem],
    *,
    op: str,
    overwrite_mode: str,
    parent: object | None,
    folder_message: str,
    summarize: bool = True,
) -> list[OperationResult] | None:
    _check_overwrite_mode(overwrite_mode)
    try:
        decisions = _precheck_with_ui(plans, op=op, overwrite_mode=overwrite_mode, parent=parent)
    except PasteCancelledError:
        return None
    ask = _conflict_asker(plans, op=op, overwrite_mode=overwrite_mode, parent=parent, folder_message=folder_message)
    return _execute_plans(plans, decisions, parent, op, ask, summarize)


def paste_clipboard_files(
    destination_dir: Path | str,
    *,
    overwrite_mode: str = "ask",
    parent: object | None = None,
    folder_message: str = "Folder with the same name already exists. Proceed?",
) -> None:
    if _reject_virtual_destination(destination_dir, "paste"):
        return
    if _paste_running.is_set():
        Notifier.info(t("A paste is already running."))
        return
    extracted = ClipboardFilePaster().collect_clipboard_files()
    if not extracted:
        return
    _paste_running.set()

    def resolve_and_execute(plans: list[PastePlanItem]):
        try:
            if not plans:
                return
            op = "move" if plans[0].action == "cut" else "copy"
            _paste_with_ui(plans, op=op, overwrite_mode=overwrite_mode, parent=parent, folder_message=folder_message)
        finally:
            _paste_running.clear()

    def build_in_background():
        plans: list[PastePlanItem] = []
        try:
            plans = ClipboardFilePaster.build_paste_plan(destination_dir, extracted)
        except Exception as e:
            AppLogger.warning(f"Paste failed while checking the files to paste into {destination_dir}", exc=e)
        finally:
            _paste_dispatcher.invoke(lambda: resolve_and_execute(plans))

    _paste_dispatcher.post(build_in_background)


def paste_in_progress() -> bool:
    return _paste_running.is_set()


def rename_files_with_ui(renames: list[tuple[Path, Path]], *, parent: object | None = None) -> list[OperationResult]:
    plans = [PastePlanItem(index=i, src=Path(src), is_dir=False, action="cut", dst_default=Path(dst)) for i, (src, dst) in enumerate(renames)]
    return execute_paste_plans_with_ui(plans=plans, overwrite_mode="ask", parent=parent, summarize=False)


def execute_paste_plans_with_ui(
    plans: list[PastePlanItem],
    *,
    overwrite_mode: str = "ask",
    parent: object | None = None,
    folder_message: str = "Folder with the same name already exists. Proceed?",
    confirm_message: str | None = None,
    summarize: bool = True,
) -> list[OperationResult]:
    if not plans:
        return []
    accepted, rejected = _partition_virtual_paste_plans(plans)
    if not accepted:
        return _merge_paste_plan_results(len(plans), accepted, [], rejected)
    if confirm_message and not _confirm_action(confirm_message, parent):
        return []
    accepted_plans = [item for _, item in accepted]
    op = "move" if accepted_plans[0].action == "cut" else "copy"
    accepted_results = _paste_with_ui(accepted_plans, op=op, overwrite_mode=overwrite_mode, parent=parent, folder_message=folder_message, summarize=summarize)
    if accepted_results is None:
        return []
    return _merge_paste_plan_results(len(plans), accepted, accepted_results, rejected)


def drop_files_with_ui(
    parsed_items: list,
    destination_dir: str,
    op: DropOperation,
    *,
    overwrite_mode: str = "ask",
    parent: object | None = None,
    folder_message: str = "Folder with the same name already exists. Proceed?",
    confirm_message: str | None = None,
) -> list[OperationResult]:
    if op not in ("copy", "move", "ask"):
        raise ValueError(f"Invalid op: {op}")
    if overwrite_mode not in ("overwrite", "rename", "skip", "ask"):
        raise ValueError(f"Invalid overwrite_mode: {overwrite_mode}")
    resolved_op = resolve_drop_operation_with_ui(op, parent=parent, message=confirm_message)
    if resolved_op is None:
        return []
    plans = build_drop_plans(parsed_items, destination_dir, resolved_op)
    if not plans:
        return []
    if op != "ask" and confirm_message and not _confirm_action(confirm_message, parent):
        return []
    return _paste_with_ui(plans, op=resolved_op, overwrite_mode=overwrite_mode, parent=parent, folder_message=folder_message) or []
