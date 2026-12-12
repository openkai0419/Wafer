import os

from ...qt.commands.bridge import ActionKit
from ...qt.commands.command.require import require
from ...core.lang.manager import t
from ...core.common.paths import list_setting_db_names, setting_db_path
from ...core.db.setting_db import SettingDB
from ...core.logs import AppLogger
from ...core.platform.path_utils import validate_filename
from ...core.platform.process import AppProcess
from ...qt.common.notifier import Notifier
from ...qt.widgets.dialogs import ConfirmDialog, InputDialog


@require(w="MainWindow")
def next_database(ctx, w):
    _cycle_database(w, 1)


@require(w="MainWindow")
def prev_database(ctx, w):
    _cycle_database(w, -1)


def _cycle_database(w, direction: int):
    names = list_setting_db_names()
    if not names or len(names) <= 1:
        return
    try:
        idx = names.index(w.database_name)
    except ValueError:
        idx = 0
    new_idx = (idx + direction) % len(names)
    w.reload_database(names[new_idx])


@require(w="MainWindow")
def set_database(ctx, w, name: str = ""):
    if not name:
        return
    if name not in list_setting_db_names():
        AppLogger.warning(f"[set_database] database not found: {name}")
        return
    w.reload_database(name)


def create_database(name: str) -> None:
    from ...plugin.settings import PluginSettings

    SettingDB(setting_db_path(name)).set_enabled_collectors(PluginSettings().resolve_default_collectors())
    AppProcess.start_indexer(name)
    AppLogger.info(f"[Database] Created {name}")


def delete_database(node, name: str) -> None:
    node.send_reliable("db.delete", name, dst="indexer", db=name)


def database_name_problem(name: str) -> str | None:
    if not name:
        return "Enter a database name"
    key = name.casefold() if os.name == "nt" else name
    for existing in list_setting_db_names():
        if (existing.casefold() if os.name == "nt" else existing) == key:
            return f"Database already exists: {existing}"
    if issues := validate_filename(name):
        return f"Invalid database name: {', '.join(issues)}"
    return None


@require(w="MainWindow")
def add_database(ctx, w):
    text = InputDialog.get_text(
        t.tr("Enter a name for the new table"),
        title=t.tr("Create New"),
        buttons=(t.tr("Create"), t.tr("Cancel")),
        parent=w,
    )
    if text is None:
        return
    text = text.strip()
    if problem := database_name_problem(text):
        Notifier.warning(problem)
        return
    create_database(text)
    w.database_combo.addItem(text)
    w.database_combo.setCurrentText(text)
    w.reload_database(text)


@require(w="MainWindow")
def remove_database(ctx, w):
    if w.database_combo.count() <= 1:
        return
    ret = ConfirmDialog.ask(
        t.tr_format("Delete table? : {dbname}", dbname=w.database_name),
        title=t.tr("Delete"),
        buttons=(t.tr("Delete"), t.tr("Cancel")),
        parent=w,
    )
    if ret == t.tr("Delete"):
        db_name = w.database_name
        delete_database(w._node, db_name)
        w.database_combo.removeItem(db_name)
        w.reload_database(w.database_combo.currentText())


class DatabaseCommands(ActionKit.MenuBase):
    NAME = ActionKit.MenuPath.WORKSPACE

    @classmethod
    def commands(cls):
        return [
            ":Database",
            ActionKit.Command(path="db.next_database", display="Next Database", func=next_database),
            ActionKit.Command(path="db.prev_database", display="Prev Database", func=prev_database),
            ActionKit.Command(
                path="db.set_database",
                display="Set Database",
                func=set_database,
                params=[ActionKit.Param(name="name", value=list_setting_db_names, required=True)],
            ),
            ActionKit.Command(path="db.add_database", display="Add Database", func=add_database),
            ActionKit.Command(path="db.remove_database", display="Remove Database", func=remove_database),
        ]
