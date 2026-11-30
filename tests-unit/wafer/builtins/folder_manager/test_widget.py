import json
import os
import shutil
import threading

import pytest
from PySide6 import QtCore, QtWidgets

from wafer.app.indexer.runtime.progress_aggregator import ProgressAggregator
from wafer.app.viewer.ipc_bridge import UPDATE_TOPICS, ViewerIpcBridge
from wafer.app.viewer.widgets import foldertree as foldertree_module
from wafer.app.viewer.widgets.foldertree import USER_ROLE_PATH
from wafer.builtins.filters import TextFilter
from wafer.builtins.folder_manager import commands as commands_module
from wafer.builtins.folder_manager import view as view_module
from wafer.builtins.folder_manager import widget as widget_module
from wafer.builtins.folder_manager.database import FolderSettings
from wafer.builtins.folder_manager.rules import Condition, HighlightRule
from wafer.builtins.folder_manager.rule_editor import describe_rule
from wafer.builtins.folder_manager.shared_settings import AUTO_SELECT_KEY, COLUMNS_KEY, DATABASE_KEY, RULES_KEY, load_auto_select, load_columns, load_last_database, load_rules, save_last_database
from wafer.builtins.folder_manager.stats import DiskTree, FolderValues
from wafer.builtins.folder_manager.widget import FolderManagerPlugin, FolderManagerWidget
from wafer.core.common.paths import data_db_path, normalize_path, parent_folder
from wafer.core.ipc.message import Message
from wafer.core.store.settings import app_settings
from wafer.plugin.query.handler import filter_registry
from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.bridge import Menu
from wafer.qt.common import rate_limit
from wafer.qt.common.dpi import dpix
from wafer.qt.layout.standalone import _standalone_dialogs as standalone_dialogs, open_standalone

DEFAULT_COLUMNS = {"files": True, "all_files": True, "folders": True, "all_folders": False}
REAL_FINISH = DiskTree.finish
SERVED: dict[str, FolderSettings] = {}
GATES: list[threading.Event] = []


class QueryLog(list):
    sources: list[str] = []


def clear_shared_settings() -> None:
    app_settings.discard()
    for key in (RULES_KEY, COLUMNS_KEY, DATABASE_KEY, AUTO_SELECT_KEY):
        app_settings.settings.remove(key)
    app_settings.settings.sync()


@pytest.fixture(autouse=True)
def clean_shared_settings():
    clear_shared_settings()
    yield
    clear_shared_settings()


@pytest.fixture(autouse=True)
def release_gates():
    yield
    for event in GATES:
        event.set()
    GATES.clear()


def gate() -> threading.Event:
    event = threading.Event()
    GATES.append(event)
    return event


@pytest.fixture(autouse=True)
def served_folders(monkeypatch):
    SERVED.clear()
    reads = []

    def read(name):
        reads.append((name, threading.current_thread()))
        return SERVED.get(name, FolderSettings([], set(), None))

    monkeypatch.setattr(widget_module, "read_folder_settings", read)
    yield reads
    SERVED.clear()


@pytest.fixture
def immediate_save(monkeypatch):
    monkeypatch.setattr(FolderManagerWidget, "save_rules_later", FolderManagerWidget.save_rules_now)
    monkeypatch.setattr(FolderManagerWidget, "save_columns_later", FolderManagerWidget.save_columns_now)


@pytest.fixture
def saved_rules(monkeypatch):
    saved = []
    monkeypatch.setattr(widget_module, "save_rules", lambda rules: saved.append([rule.name for rule in rules]))
    return saved


@pytest.fixture
def saved_columns(monkeypatch):
    saved = []
    monkeypatch.setattr(widget_module, "save_columns", lambda columns: saved.append(dict(columns)))
    return saved


class FakeBridge:
    class Signal:
        def connect(self, slot):
            pass

    def __init__(self):
        self.db_content_updated = self.files_changed = self.folder_changed = self.Signal()


def without_viewer(monkeypatch):
    monkeypatch.setattr(widget_module.ViewerIpcBridge, "instance", staticmethod(lambda: None))
    monkeypatch.setattr(widget_module.ViewerIpcBridge, "updates", staticmethod(lambda: None))


def in_viewer(monkeypatch):
    bridge = FakeBridge()
    monkeypatch.setattr(widget_module.ViewerIpcBridge, "instance", staticmethod(lambda: bridge))
    monkeypatch.setattr(widget_module.ViewerIpcBridge, "updates", staticmethod(lambda: bridge))


class LoopbackNode:
    def __init__(self, role):
        self.role = role
        self.handlers = {}

    def subscribe(self, topic, handler):
        self.handlers[topic] = handler
        return self

    def send(self, topic, payload=None, *, dst="ALL", db=""):
        handler = self.handlers.get(topic)
        if handler is not None and dst in ("ALL", self.role):
            assert handler(Message.build(topic, payload, dst=dst, db=db)) is True

    send_coalesced = send


def indexer_notices(monkeypatch, role="viewer") -> ProgressAggregator:
    node = LoopbackNode(role)
    if role == "viewer":
        bridge = ViewerIpcBridge(node)
        monkeypatch.setattr(widget_module.ViewerIpcBridge, "instance", staticmethod(lambda: bridge))
    else:
        without_viewer(monkeypatch)
        bridge = ViewerIpcBridge(node, topics=UPDATE_TOPICS)
    monkeypatch.setattr(widget_module.ViewerIpcBridge, "updates", staticmethod(lambda: bridge))
    return ProgressAggregator("test", node)


def wait_notices(qtbot) -> None:
    qtbot.wait(0)
    QtCore.QCoreApplication.processEvents()


def drop_move(qtbot, panel, source: str, target: str, monkeypatch) -> None:
    monkeypatch.setattr(foldertree_module, "resolve_drop_operation_with_ui", lambda *args, **kwargs: "move")
    panel.view.load_paths_async([parent_folder(source), target], lambda: None)
    qtbot.waitUntil(lambda: target in panel.model.path_item_map, timeout=5000)
    mime = QtCore.QMimeData()
    mime.setData("application/x-foldertree-paths", source.encode())
    assert panel.model.dropMimeData(mime, QtCore.Qt.MoveAction, -1, 0, panel.model.indexFromItem(panel.model.path_item_map[target]))


@pytest.fixture(autouse=True)
def viewer_bridge(monkeypatch):
    in_viewer(monkeypatch)


def activate(panel):
    QtCore.QCoreApplication.sendEvent(panel, QtCore.QEvent(QtCore.QEvent.WindowActivate))


@pytest.fixture
def committed():
    sent = []
    app_settings.committed.connect(sent.append)
    yield sent
    app_settings.committed.disconnect(sent.append)


@pytest.fixture
def text_filter_registered():
    filter_registry.register(TextFilter)
    return TextFilter


@pytest.fixture
def query_calls(monkeypatch):
    filter_registry.register(TextFilter)
    calls = QueryLog()
    calls.sources = []
    lock = threading.Lock()

    def fake_query_sources(db_path, entries):
        with lock:
            calls.append([params.get("keywords") for _cls, params, _op in entries])
        return list(calls.sources)

    monkeypatch.setattr(widget_module, "query_sources", fake_query_sources)
    monkeypatch.setattr(widget_module, "RULE_EDIT_DELAY_MS", 0)
    return calls


@pytest.fixture
def immediate_flush(monkeypatch):
    monkeypatch.setattr(rate_limit._qt_throttle_manager, "throttle", lambda key, throttle_ms, idle_ms, callback, *args, **kwargs: callback(*args, **kwargs))


def make_folders(base, layout):
    for relative, files in layout.items():
        folder = base / relative if relative else base
        folder.mkdir(parents=True, exist_ok=True)
        for number in range(files):
            (folder / f"f{number}.png").write_bytes(b"x")
    return normalize_path(str(base))


def make_panel(qtbot, width=600, height=500):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.resize(width, height)
    panel.show()
    qtbot.waitExposed(panel)
    return panel


def serve(name, roots, excluded=None, pattern=None):
    SERVED[name] = FolderSettings(list(roots), set(excluded or ()), pattern)


def scanned(panel, roots):
    disk = panel.model.disk
    return list(panel.model.roots or ()) == list(roots) and disk is not None and disk.finished and not panel.scanning


def bind(qtbot, panel, roots):
    serve("test", roots)
    panel.set_database("test")
    qtbot.waitUntil(lambda: scanned(panel, roots), timeout=5000)


@pytest.fixture
def finish_threads(monkeypatch):
    threads = []
    real_finish = DiskTree.finish

    def finish(self):
        threads.append(threading.current_thread())
        real_finish(self)

    monkeypatch.setattr(DiskTree, "finish", finish)
    return threads


def finished_on_main(threads):
    return [thread for thread in threads if thread is threading.main_thread()]


def gated_walk(monkeypatch, gated_roots):
    real_walk = widget_module.walk_disk
    release = gate()
    delivered = gate()

    def walk(roots, excluded, ignore_pattern_re, cancel, on_batch, batch_size=256):
        if list(roots) != gated_roots:
            return real_walk(roots, excluded, ignore_pattern_re, cancel, on_batch, batch_size)

        def deliver_then_wait(batch):
            on_batch(batch)
            delivered.set()
            release.wait(5)

        real_walk(roots, excluded, ignore_pattern_re, cancel, deliver_then_wait, 1)

    monkeypatch.setattr(widget_module, "walk_disk", walk)
    return release, delivered


def fresh_totals(disk):
    fresh = DiskTree(disk.roots)
    for path, (child_dirs, file_count) in disk.nodes.items():
        fresh.add(path, child_dirs, file_count)
    REAL_FINISH(fresh)
    return fresh.totals


def rule_dict(name, color, bars=(), conditions=(("files", ">=", 1),), enabled=True):
    return HighlightRule(name, color, enabled=enabled, bars=list(bars), conditions=[Condition(*c) for c in conditions]).to_dict()


def text_bar(text):
    return {"filter": "text", "params": {"keywords": text}, "op": None, "enabled": True}


def test_a_fresh_panel_starts_with_mixed_and_default_columns(qtbot):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    assert [rule.name for rule in panel.rules] == ["Mixed"]
    assert panel.columns == DEFAULT_COLUMNS
    assert [panel.view.isColumnHidden(column) for column in (1, 2, 3, 4)] == [False, False, False, True]
    assert not hasattr(panel, "save_state") and not hasattr(panel, "restore_state")


def test_a_new_panel_reads_the_shared_rules_and_columns(qtbot):
    app_settings.save_immediate(RULES_KEY, [rule_dict("Cats", "#D85A30", bars=[text_bar("cat")])])
    app_settings.save_immediate(COLUMNS_KEY, {"files": False, "all_folders": True})
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    assert [rule.name for rule in panel.rules] == ["Cats"]
    assert panel.view.isColumnHidden(1) and not panel.view.isColumnHidden(4)


def test_rule_edits_are_saved_to_shared_settings(qtbot, immediate_save):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)

    panel.add_rule_button.click()
    assert [rule.name for rule in load_rules()] == ["Mixed", "Rule 1"]

    panel.rules[1].name = "Renamed"
    panel.rule_list.rows[1].emit_edited()
    assert [rule.name for rule in load_rules()] == ["Mixed", "Renamed"]

    panel.rule_list.move_rule(1, 0)
    assert [rule.name for rule in load_rules()] == ["Renamed", "Mixed"]

    panel.rule_list.rows[0].remove_button.click()
    assert [rule.name for rule in load_rules()] == ["Mixed"]

    panel.toggle_column("all_folders")
    assert load_columns()["all_folders"] is True and not panel.view.isColumnHidden(4)


def test_rule_edits_are_saved_once_after_a_pause(qtbot, monkeypatch, saved_rules):
    monkeypatch.setattr(widget_module, "SAVE_DELAY_MS", 0)
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    for _ in range(3):
        panel.rule_list.rows[0].emit_edited()
    assert saved_rules == []
    qtbot.waitUntil(lambda: saved_rules == [["Mixed"]], timeout=2000)
    QtCore.QCoreApplication.processEvents()
    assert saved_rules == [["Mixed"]]


def test_an_edit_right_before_closing_the_window_is_saved(qtbot, saved_rules, saved_columns):
    from wafer.qt.layout.standalone import open_standalone

    panel = open_standalone(FolderManagerWidget, "Folder Manager", "folder_manager_close_test")
    qtbot.waitExposed(panel)
    panel.add_rule_button.click()
    panel.toggle_column("all_folders")
    assert saved_rules == [] and saved_columns == []

    panel.window().close()

    assert saved_rules == [["Mixed", "Rule 1"]]
    assert saved_columns and saved_columns[-1]["all_folders"] is True


def test_pending_saves_are_written_when_the_app_quits(qtbot, saved_rules):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.add_rule_button.click()

    QtCore.QCoreApplication.instance().aboutToQuit.emit()

    assert saved_rules == [["Mixed", "Rule 1"]]
    panel.save_pending()
    assert saved_rules == [["Mixed", "Rule 1"]]


def test_a_remote_change_cancels_the_pending_save(qtbot, saved_rules):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.add_rule_button.click()

    app_settings.apply_remote({RULES_KEY: [rule_dict("Remote", "#378ADD")]})
    panel.save_pending()

    assert [rule.name for rule in panel.rules] == ["Remote"]
    assert saved_rules == []


def test_remote_changes_keep_the_counts_of_unchanged_queries(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    query_calls.sources = [f"{root}/a/f0.png"]
    panel = make_panel(qtbot)
    panel.apply_rules([HighlightRule.from_dict(rule_dict("Dogs", "#1D9E75", bars=[text_bar("dog")])), HighlightRule.from_dict(rule_dict("Cats", "#D85A30", bars=[text_bar("cat")]))])
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 2 and not panel.counting and len(panel.counts) == 2, timeout=5000)
    dogs = panel.counts[id(panel.rules[0])]

    app_settings.apply_remote({RULES_KEY: [rule_dict("Hounds", "#378ADD", bars=[text_bar("dog")]), rule_dict("Cats", "#D85A30", bars=[text_bar("kitten")])]})

    hounds, cats = panel.rules
    assert panel.counts[id(hounds)] is dogs
    assert dict(panel.model.rule_counts[0][1]) == dogs
    qtbot.waitUntil(lambda: len(query_calls) == 3 and not panel.counting and id(cats) in panel.counts, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert query_calls[2] == ["kitten"] and len(query_calls) == 3


def count_dogs_and_cats(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    query_calls.sources = [f"{root}/a/f0.png"]
    app_settings.save_immediate(RULES_KEY, [rule_dict("Dogs", "#1D9E75", bars=[text_bar("dog")]), rule_dict("Cats", "#D85A30", bars=[text_bar("cat")])])
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 2 and not panel.counting and len(panel.counts) == 2, timeout=5000)
    return panel, panel.counts[id(panel.rules[0])]


def changed_cats():
    return [rule_dict("Dogs", "#1D9E75", bars=[text_bar("dog")]), rule_dict("Cats", "#D85A30", bars=[text_bar("kitten")])]


def test_a_hidden_panel_recounts_only_the_changed_rules_when_shown(qtbot, tmp_path, query_calls):
    panel, dogs = count_dogs_and_cats(qtbot, tmp_path, query_calls)
    panel.hide()

    app_settings.apply_remote({RULES_KEY: changed_cats()})
    QtCore.QCoreApplication.processEvents()
    assert len(query_calls) == 2
    panel.show()

    qtbot.waitUntil(lambda: len(query_calls) == 3 and not panel.counting and id(panel.rules[1]) in panel.counts, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert query_calls[2:] == [["kitten"]]
    assert panel.counts[id(panel.rules[0])] is dogs
    panel.close()


def test_a_hidden_panel_still_recounts_everything_after_the_database_changes(qtbot, tmp_path, query_calls):
    panel, _dogs = count_dogs_and_cats(qtbot, tmp_path, query_calls)
    panel.hide()

    app_settings.apply_remote({RULES_KEY: changed_cats()})
    panel.on_db_content_updated("")
    panel.show()

    qtbot.waitUntil(lambda: len(query_calls) == 4 and not panel.counting, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert sorted(query_calls[2:]) == [["dog"], ["kitten"]]
    panel.close()


def test_the_tray_window_keeps_unchanged_counts_when_shown_again(qtbot, tmp_path, monkeypatch, query_calls):
    without_viewer(monkeypatch)
    panel, dogs = count_dogs_and_cats(qtbot, tmp_path, query_calls)
    panel.hide()

    app_settings.save_immediate(RULES_KEY, changed_cats())
    panel.show()

    assert [rule.bars[0]["params"]["keywords"] for rule in panel.rules] == ["dog", "kitten"]
    assert panel.counts[id(panel.rules[0])] is dogs
    qtbot.waitUntil(lambda: len(query_calls) == 3 and not panel.counting and id(panel.rules[1]) in panel.counts, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert query_calls[2:] == [["kitten"]]
    panel.close()


def test_the_tray_window_rereads_shared_settings_when_activated(qtbot, monkeypatch):
    without_viewer(monkeypatch)
    panel = make_panel(qtbot)
    app_settings.save_immediate(RULES_KEY, [rule_dict("FromViewer", "#378ADD")])
    app_settings.save_immediate(COLUMNS_KEY, {"files": False})

    activate(panel)

    assert [rule.name for rule in panel.rules] == ["FromViewer"]
    assert panel.view.isColumnHidden(1)
    rules = list(panel.rules)
    activate(panel)
    assert all(a is b for a, b in zip(panel.rules, rules))
    panel.close()


class CommandContext:
    def __init__(self, instance):
        self.instance = instance

    def get_instance(self, name):
        return self.instance


def write_from_another_process(key, value):
    writer = QtCore.QSettings(str(app_settings.ini_path), QtCore.QSettings.IniFormat)
    writer.setValue(key, json.dumps(value))
    writer.sync()


def bring_to_front(qtbot, window):
    window.raise_()
    window.activateWindow()
    qtbot.waitUntil(lambda: QtWidgets.QApplication.activeWindow() is window, timeout=5000)


def test_the_tray_window_rereads_rules_another_process_saved_when_it_comes_to_the_front(qtbot, monkeypatch):
    without_viewer(monkeypatch)
    other = QtWidgets.QWidget()
    qtbot.addWidget(other)
    other.show()
    panel = open_standalone(FolderManagerWidget, "Folder Manager", "test_folder_manager", (400, 400))
    dialog = panel.window()
    qtbot.addWidget(dialog)
    assert dialog is not panel
    qtbot.waitExposed(dialog)
    bring_to_front(qtbot, other)
    write_from_another_process(RULES_KEY, [rule_dict("FromViewer", "#378ADD")])

    bring_to_front(qtbot, dialog)

    assert [rule.name for rule in panel.rules] == ["FromViewer"]
    panel.add_rule_button.click()
    bring_to_front(qtbot, other)
    assert [rule.name for rule in load_rules()] == ["FromViewer", "Rule 1"]


def test_the_tray_window_saves_its_pending_edit_before_rereading(qtbot, monkeypatch):
    without_viewer(monkeypatch)
    panel = make_panel(qtbot)
    panel.add_rule_button.click()

    activate(panel)

    assert [rule.name for rule in load_rules()] == ["Mixed", "Rule 1"]
    assert [rule.name for rule in panel.rules] == ["Mixed", "Rule 1"]
    panel.close()


def test_a_viewer_panel_does_not_reread_on_activation(qtbot, monkeypatch):
    in_viewer(monkeypatch)
    panel = make_panel(qtbot)
    app_settings.save_immediate(RULES_KEY, [rule_dict("Elsewhere", "#378ADD")])

    activate(panel)

    assert [rule.name for rule in panel.rules] == ["Mixed"]
    panel.close()


def test_remote_rule_changes_are_applied(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1 and not panel.counting, timeout=5000)

    app_settings.apply_remote({RULES_KEY: [rule_dict("Dogs", "#378ADD", bars=[text_bar("dog")])], COLUMNS_KEY: {"files": False, "all_folders": True}})

    assert [rule.name for rule in panel.rules] == ["Dogs"]
    assert [rule.name for rule, _counts in panel.model.rule_counts] == ["Dogs"]
    assert panel.view.isColumnHidden(1) and not panel.view.isColumnHidden(4)
    qtbot.waitUntil(lambda: query_calls[-1:] == [["dog"]] and not panel.counting, timeout=5000)
    assert id(panel.rules[0]) in panel.counts


def test_own_changes_are_not_echoed(qtbot, immediate_save, committed):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)

    panel.add_rule_button.click()
    rules = list(panel.rules)
    QtCore.QCoreApplication.processEvents()
    assert [list(update) for update in committed] == [[RULES_KEY]]
    assert panel.rules == rules and all(a is b for a, b in zip(panel.rules, rules))

    committed.clear()
    app_settings.apply_remote({RULES_KEY: [rule_dict("Remote", "#378ADD")], COLUMNS_KEY: {"files": False}})
    QtCore.QCoreApplication.processEvents()
    assert [rule.name for rule in panel.rules] == ["Remote"]
    assert committed == []


def test_summary_of_an_empty_query_reads_every_file():
    rule = HighlightRule("Mixed", "#000", conditions=[Condition("files", ">=", 1), Condition("folders", ">=", 1)])
    assert describe_rule(rule) == "Every file · Files ≥ 1 and Folders ≥ 1"


def test_summary_of_a_query_that_matches_every_file_reads_every_file(text_filter_registered):
    blank = {"filter": "text", "params": {"keys": ["path"], "keywords": ""}, "op": None, "enabled": True}
    rule = HighlightRule("Blank", "#000", bars=[blank], conditions=[Condition("files", ">=", 1)])
    assert describe_rule(rule) == "Every file · Files ≥ 1"
    rule.bars = [{**blank, "params": {"keys": ["path"], "keywords": "cat"}}]
    assert describe_rule(rule) == 'Text "cat" · Files ≥ 1'


def test_scan_fills_disk_counts(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"": 1, "a": 2, "b": 1, "b/c": 3})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    disk = panel.model.disk
    assert disk.values(root) == FolderValues(1, 7, 2, 3)
    assert disk.values(f"{root}/b") == FolderValues(1, 4, 1, 1)
    assert panel.status_label.isHidden()
    assert panel.model.disk_text(root, 2) == "7"


def test_set_database_reads_its_folder_settings_and_scans(qtbot, tmp_path, query_calls, served_folders):
    root = make_folders(tmp_path / "root", {"": 1, "a": 2, "skip": 4})
    serve("main", [root], excluded=[f"{root}/skip"])
    panel = make_panel(qtbot)

    panel.set_database("main")

    qtbot.waitUntil(lambda: scanned(panel, [root]), timeout=5000)
    assert [name for name, _thread in served_folders] == ["main"]
    assert all(thread is not threading.main_thread() for _name, thread in served_folders)
    assert panel.database_name == "main"
    assert panel.database_path() == data_db_path("main")
    assert panel.view.database_name == "main"
    assert panel.db_box.currentText() == "main"
    assert load_last_database() == "main"
    assert panel.model.disk.values(root) == FolderValues(1, 3, 1, 1)
    qtbot.waitUntil(lambda: len(query_calls) == 1, timeout=5000)


def test_switching_database_discards_the_previous_scan_and_counts(qtbot, tmp_path, monkeypatch, query_calls):
    first = make_folders(tmp_path / "first", {"": 1, "x": 1})
    second = make_folders(tmp_path / "second", {"": 2, "y": 1})
    serve("first", [first])
    serve("second", [second])
    query_calls.sources = [f"{first}/f0.png", f"{second}/f0.png", f"{second}/f1.png"]
    real_walk = widget_module.walk_disk
    real_count = widget_module.count_sources_by_folder
    release = gate()
    walk_started = gate()
    walk_done = gate()
    count_started = gate()
    count_done = gate()

    def slow_walk(roots, excluded, ignore_pattern_re, cancel, on_batch, batch_size=256):
        if list(roots) == [first]:
            walk_started.set()
            release.wait(5)
            on_batch([(first, [f"{first}/x"], 1), (f"{first}/x", [], 1)])
            walk_done.set()
            return
        real_walk(roots, excluded, ignore_pattern_re, cancel, on_batch, batch_size)

    def slow_count(sources, roots, cancel):
        if list(roots) == [first]:
            count_started.set()
            release.wait(5)
            counts = real_count(sources, roots, cancel)
            count_done.set()
            return counts
        return real_count(sources, roots, cancel)

    monkeypatch.setattr(widget_module, "walk_disk", slow_walk)
    monkeypatch.setattr(widget_module, "count_sources_by_folder", slow_count)
    panel = make_panel(qtbot)
    rule = panel.rules[0]
    panel.set_database("first")
    qtbot.waitUntil(lambda: walk_started.is_set() and count_started.is_set(), timeout=5000)

    panel.set_database("second")
    assert panel.model.disk is None and panel.counts == {}

    qtbot.waitUntil(lambda: scanned(panel, [second]) and id(rule) in panel.counts, timeout=5000)
    release.set()
    qtbot.waitUntil(lambda: walk_done.is_set() and count_done.is_set(), timeout=5000)
    QtCore.QCoreApplication.processEvents()
    QtCore.QCoreApplication.processEvents()
    assert set(panel.model.disk.nodes) == {second, f"{second}/y"}
    assert panel.model.disk.values(second) == FolderValues(2, 3, 1, 1)
    assert set(panel.counts[id(rule)]) == {second}
    assert panel.database_name == "second" and load_last_database() == "second"


def test_choosing_a_database_in_the_box_switches_to_it(qtbot, tmp_path, query_calls):
    first = make_folders(tmp_path / "first", {"": 1})
    second = make_folders(tmp_path / "second", {"": 2})
    serve("first", [first])
    serve("second", [second])
    panel = make_panel(qtbot)
    panel.set_database("first")
    qtbot.waitUntil(lambda: scanned(panel, [first]), timeout=5000)
    panel.db_box.addItem("second")

    panel.db_box.setCurrentText("second")

    qtbot.waitUntil(lambda: scanned(panel, [second]), timeout=5000)
    assert panel.database_name == "second"


def test_panel_without_databases_stays_empty(qtbot, monkeypatch, query_calls, served_folders):
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: None)
    monkeypatch.setattr(widget_module, "list_data_db_names", lambda: [])
    panel = FolderManagerPlugin().create_widget()
    qtbot.addWidget(panel)
    panel.show()
    qtbot.waitExposed(panel)

    panel.refresh()
    panel.on_db_content_updated("")
    QtCore.QCoreApplication.processEvents()

    assert panel.database_name == "" and panel.database_path() is None
    assert panel.db_box.currentText() == ""
    assert served_folders == [] and query_calls == []
    assert panel.model.disk is None and not panel.scanning
    assert panel.model.rowCount() == 0
    panel.close()


def test_notifications_follow_the_panel_database(qtbot, tmp_path, query_calls, immediate_flush, served_folders):
    root = make_folders(tmp_path / "root", {"a": 1})
    other = make_folders(tmp_path / "other", {"b": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1 and not panel.counting, timeout=5000)

    panel.on_db_content_updated("some_other_db")
    panel.on_folder_changed("some_other_db", [])
    panel.on_files_changed("some_other_db", {"modified": [f"{root}/a/f0.png"], "removed": []})
    QtCore.QCoreApplication.processEvents()
    assert len(query_calls) == 1 and len(served_folders) == 1 and not panel.stale_parents

    panel.on_db_content_updated("test")
    qtbot.waitUntil(lambda: len(query_calls) == 2, timeout=5000)

    serve("test", [other])
    panel.on_folder_changed("test", [])
    qtbot.waitUntil(lambda: scanned(panel, [other]), timeout=5000)
    assert len(served_folders) == 2


def test_editing_one_rule_recounts_only_that_rule(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"": 1})
    panel = make_panel(qtbot)
    panel.apply_rules([HighlightRule.from_dict(rule_dict("One", "#1D9E75", bars=[text_bar("dog")])), HighlightRule.from_dict(rule_dict("Two", "#D85A30", bars=[text_bar("cat")]))])
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 2, timeout=5000)
    assert sorted(query_calls) == [["cat"], ["dog"]]

    row = panel.rule_list.rows[1]
    row.set_expanded(True)
    row.search.apply_bars([text_bar("bird")])
    qtbot.waitUntil(lambda: len(query_calls) == 3, timeout=5000)
    assert query_calls[2] == ["bird"]
    assert panel.rules[1].bars[0]["params"]["keywords"] == "bird"

    assert not row.search.sortable and not row.search._sort_button.isVisibleTo(row.search)

    panel.rules[0].conditions[0].value = 2
    panel.rule_list.rows[0].emit_edited()
    disabled = panel.rules[1]
    assert id(disabled) in panel.counts
    row.enabled_check.setChecked(False)
    qtbot.waitUntil(lambda: id(disabled) not in panel.counts, timeout=5000)
    assert len(query_calls) == 3


def test_full_scan_totals_are_computed_off_the_main_thread_and_swapped_in(qtbot, tmp_path, query_calls, finish_threads):
    root = make_folders(tmp_path / "root", {"": 1, "a": 2, "a/b": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    assert finish_threads and finished_on_main(finish_threads) == []
    first = panel.model.disk
    swapped = []
    panel.model.stats_changed.connect(lambda: swapped.append(panel.model.disk))

    panel.refresh()
    assert panel.model.disk is first and first.values(root) == FolderValues(1, 4, 1, 2)
    qtbot.waitUntil(lambda: panel.model.disk is not first and not panel.scanning, timeout=5000)
    assert panel.model.disk is not first and panel.model.disk.finished
    assert panel.model.disk.values(root) == FolderValues(1, 4, 1, 2)
    assert finished_on_main(finish_threads) == []
    new = panel.model.disk
    swap = next(n for n, disk in enumerate(swapped) if disk is new)
    assert all(disk is first for disk in swapped[:swap]) and all(disk is new for disk in swapped[swap:])
    qtbot.waitUntil(lambda: first.nodes == {}, timeout=5000)


def test_a_rescan_keeps_the_previous_counts_until_it_ends(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"": 1, "a": 2})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    first = panel.model.disk
    release, delivered = gated_walk(monkeypatch, [root])
    (tmp_path / "root" / "new.png").write_bytes(b"x")

    panel.refresh()
    qtbot.waitUntil(delivered.is_set, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert panel.scanning and panel.model.disk is first
    assert panel.model.disk_text(root, 2) == "3"
    release.set()
    qtbot.waitUntil(lambda: not panel.scanning, timeout=5000)
    assert panel.model.disk.values(root) == FolderValues(2, 4, 1, 1)


def test_the_first_scan_shows_direct_counts_while_walking(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"": 3, "a": 2})
    release, delivered = gated_walk(monkeypatch, [root])
    panel = make_panel(qtbot)
    serve("test", [root])
    panel.set_database("test")
    qtbot.waitUntil(lambda: panel.model.disk is not None and panel.model.disk.values(root) is not None, timeout=5000)
    assert panel.model.disk.values(root) == FolderValues(3, -1, 1, -1)
    release.set()
    qtbot.waitUntil(lambda: not panel.scanning, timeout=5000)
    assert panel.model.disk.values(root) == FolderValues(3, 5, 1, 1)


def test_files_changed_rescans_only_parent_folders(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush, finish_threads):
    root = make_folders(tmp_path / "root", {"a": 1, "b": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1, timeout=5000)
    finish_threads.clear()
    listed = []
    real_list = widget_module.list_folder
    monkeypatch.setattr(widget_module, "list_folder", lambda path, *args: listed.append(path) or real_list(path, *args))
    (tmp_path / "root" / "a" / "new.png").write_bytes(b"x")
    (tmp_path / "root" / "b" / "unreported.png").write_bytes(b"x")

    panel.on_files_changed("", {"modified": [f"{root}/a/new.png"], "removed": []})
    qtbot.waitUntil(lambda: panel.model.disk.values(f"{root}/a").files == 2, timeout=5000)
    assert listed == [f"{root}/a"]
    assert panel.model.disk.finished and finish_threads == []
    assert panel.model.disk.totals == fresh_totals(panel.model.disk)
    assert panel.model.disk.values(root) == FolderValues(0, 3, 2, 2)
    assert panel.model.disk.values(f"{root}/b").files == 1
    qtbot.waitUntil(lambda: len(query_calls) == 2, timeout=5000)


def test_a_file_in_a_new_folder_adds_that_folder(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush, finish_threads):
    root = make_folders(tmp_path / "root", {"a": 1, "b": 1, "b/old": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    disk = panel.model.disk
    walked = []
    real_walk = widget_module.walk_disk
    monkeypatch.setattr(widget_module, "walk_disk", lambda roots, *args: walked.append(list(roots)) or real_walk(roots, *args))
    make_folders(tmp_path / "root" / "a" / "2026-11" / "sub", {"": 2})

    panel.on_files_changed("", {"modified": [f"{root}/a/2026-11/sub/f0.png", f"{root}/a/2026-11/sub/f1.png"], "removed": []})
    qtbot.waitUntil(lambda: disk.values(f"{root}/a/2026-11/sub") is not None and not panel.scanning, timeout=5000)
    assert walked == [[f"{root}/a/2026-11"]]
    assert disk.values(f"{root}/a") == FolderValues(1, 3, 1, 2)
    assert disk.values(root) == FolderValues(0, 5, 2, 5)
    assert disk.finished and finished_on_main(finish_threads) == []
    assert disk.totals == fresh_totals(disk)

    shutil.rmtree(tmp_path / "root" / "b" / "old")
    panel.on_files_changed("", {"modified": [], "removed": [f"{root}/b/old/f0.png"]})
    qtbot.waitUntil(lambda: disk.values(f"{root}/b/old") is None, timeout=5000)
    assert disk.values(f"{root}/b") == FolderValues(1, 1, 0, 0)
    assert disk.totals == fresh_totals(disk) and finished_on_main(finish_threads) == []


def test_parents_on_the_current_drive_root_stay_on_that_drive(qtbot):
    root = os.path.splitdrive(os.getcwd())[0] + "/"
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.model.roots = [root]
    panel.model.disk = DiskTree([root])
    panel.model.disk.add(root, [f"{root}a"], 1)
    panel.model.disk.add(f"{root}a", [], 0)
    panel.model.disk.finish()
    panel.on_files_changed("", {"modified": [f"{root}file.png", f"{root}a/new/deep/f.png"], "removed": []})
    assert panel.stale_parents == {root, f"{root}a/new/deep"}
    assert panel.nearest_known(f"{root}a/new/deep") == f"{root}a"
    assert panel.nearest_known(f"{root}never/listed") == root
    panel.model.disk = DiskTree([root])
    assert panel.nearest_known(f"{root}a/b") is None


def test_updates_during_a_count_queue_one_more_count(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush):
    root = make_folders(tmp_path / "root", {"a": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1 and not panel.counting, timeout=5000)
    started = gate()
    release = gate()
    tokens = []
    real_count = widget_module.count_sources_by_folder

    def slow_count(sources, roots, cancel):
        tokens.append(cancel)
        started.set()
        release.wait(5)
        return real_count(sources, roots, cancel)

    monkeypatch.setattr(widget_module, "count_sources_by_folder", slow_count)
    panel.on_db_content_updated("")
    qtbot.waitUntil(started.is_set, timeout=5000)
    for _ in range(5):
        panel.on_db_content_updated("")
        QtCore.QCoreApplication.processEvents()
    assert len(query_calls) == 2
    assert not tokens[0].is_cancelled()
    release.set()
    qtbot.waitUntil(lambda: len(query_calls) == 3 and not panel.counting, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert len(query_calls) == 3


def test_editing_a_rule_restarts_its_running_count(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1 and not panel.counting, timeout=5000)
    started = gate()
    release = gate()
    tokens = []
    real_count = widget_module.count_sources_by_folder

    def slow_count(sources, roots, cancel):
        tokens.append(cancel)
        if len(tokens) == 1:
            started.set()
            release.wait(5)
        return real_count(sources, roots, cancel)

    monkeypatch.setattr(widget_module, "count_sources_by_folder", slow_count)
    rule = panel.rules[0]
    panel.recount([rule])
    qtbot.waitUntil(started.is_set, timeout=5000)
    rule.bars = [text_bar("cat")]
    panel.recount([rule])
    assert tokens[0].is_cancelled()
    release.set()
    qtbot.waitUntil(lambda: len(tokens) == 2 and not panel.counting, timeout=5000)
    assert id(rule) in panel.counts


def test_a_burst_of_updates_recounts_once_per_interval(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1 and not panel.counting, timeout=5000)
    for _ in range(4):
        panel.on_db_content_updated("")
        qtbot.waitUntil(lambda: not panel.counting, timeout=5000)
        QtCore.QCoreApplication.processEvents()
    assert len(query_calls) == 2


def test_hidden_panel_waits_until_shown(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    serve("test", [root])
    panel.set_database("test")
    qtbot.waitUntil(lambda: panel.model.roots == [root], timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert panel.model.disk is None and query_calls == []
    panel.show()
    qtbot.waitUntil(lambda: panel.model.disk is not None and panel.model.disk.finished and len(query_calls) == 1, timeout=5000)


def test_renaming_a_folder_walks_only_the_renamed_folder(qtbot, tmp_path, monkeypatch, query_calls, finish_threads):
    root = make_folders(tmp_path / "root", {"a": 1, "a/b": 2, "a/b/c": 1, "d": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    disk = panel.model.disk
    walked, listed = [], []
    real_walk = widget_module.walk_disk
    real_list = widget_module.list_folder
    monkeypatch.setattr(widget_module, "walk_disk", lambda roots, *args: walked.append(list(roots)) or real_walk(roots, *args))
    monkeypatch.setattr(widget_module, "list_folder", lambda path, *args: listed.append(path) or real_list(path, *args))
    panel.view.load_paths_async([root], lambda: None)
    qtbot.waitUntil(lambda: f"{root}/a" in panel.model.path_item_map, timeout=5000)

    assert panel.model.setData(panel.model.indexFromItem(panel.model.path_item_map[f"{root}/a"]), "renamed")
    assert (tmp_path / "root" / "renamed").is_dir()
    qtbot.waitUntil(lambda: disk.values(f"{root}/renamed") is not None and not panel.scanning, timeout=5000)
    qtbot.waitUntil(lambda: not disk.orphans, timeout=5000)
    assert listed == [root]
    assert walked == [[f"{root}/renamed"]]
    assert panel.model.disk is disk and disk.finished
    assert disk.values(f"{root}/a") is None and disk.values(f"{root}/a/b/c") is None
    assert disk.values(root) == FolderValues(0, 5, 2, 4)
    assert disk.values(f"{root}/renamed") == FolderValues(1, 4, 1, 2)
    assert disk.totals == fresh_totals(disk)
    assert finished_on_main(finish_threads) == []


def test_a_folder_moved_in_the_panel_updates_both_parents_from_the_watcher_notice(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush, served_folders):
    root = make_folders(tmp_path / "root", {"a/b": 2, "d": 1})
    notices = indexer_notices(monkeypatch)
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    disk = panel.model.disk
    walked = []
    real_walk = widget_module.walk_disk
    monkeypatch.setattr(widget_module, "walk_disk", lambda roots, *args: walked.append(list(roots)) or real_walk(roots, *args))

    drop_move(qtbot, panel, f"{root}/a/b", f"{root}/d", monkeypatch)
    assert (tmp_path / "root" / "d" / "b").is_dir()
    notices.send_folders_changed([f"{root}/a/b", f"{root}/d/b"])

    qtbot.waitUntil(lambda: disk.values(f"{root}/d/b") is not None and not panel.scanning, timeout=5000)
    assert walked == [[f"{root}/d/b"]]
    assert panel.model.disk is disk and len(served_folders) == 1
    assert disk.values(f"{root}/a") == FolderValues(0, 0, 0, 0)
    assert disk.values(f"{root}/d") == FolderValues(1, 3, 1, 1)
    assert disk.totals == fresh_totals(disk)


def test_folder_notices_add_and_remove_rows_and_keep_open_folders(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush):
    root = make_folders(tmp_path / "root", {"a/inner": 1, "b": 1})
    notices = indexer_notices(monkeypatch)
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    panel.view.expand_folders([root, f"{root}/a"])
    qtbot.waitUntil(lambda: f"{root}/a/inner" in panel.model.path_item_map and panel.view.isExpanded(panel.view.item_index(f"{root}/a")), timeout=5000)
    make_folders(tmp_path / "root" / "new", {"": 1})
    shutil.rmtree(tmp_path / "root" / "b")

    notices.send_folders_changed([f"{root}/new", f"{root}/b"])

    qtbot.waitUntil(lambda: f"{root}/new" in panel.model.path_item_map, timeout=5000)
    assert f"{root}/b" not in panel.model.path_item_map
    assert panel.view.isExpanded(panel.view.item_index(f"{root}/a"))


def test_a_hidden_panel_updates_its_rows_when_shown(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush):
    root = make_folders(tmp_path / "root", {"a": 1})
    notices = indexer_notices(monkeypatch)
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    panel.view.expand_folders([root])
    qtbot.waitUntil(lambda: f"{root}/a" in panel.model.path_item_map, timeout=5000)
    panel.hide()
    make_folders(tmp_path / "root" / "new", {"": 1})

    notices.send_folders_changed([f"{root}/new"])
    wait_notices(qtbot)
    assert f"{root}/new" not in panel.model.path_item_map

    panel.show()
    qtbot.waitUntil(lambda: f"{root}/new" in panel.model.path_item_map, timeout=5000)


def test_a_folder_notice_without_paths_reads_the_settings_and_rescans_everything(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush, served_folders):
    root = make_folders(tmp_path / "root", {"a": 1})
    notices = indexer_notices(monkeypatch)
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    walked = []
    real_walk = widget_module.walk_disk
    monkeypatch.setattr(widget_module, "walk_disk", lambda roots, *args: walked.append(list(roots)) or real_walk(roots, *args))

    notices.send_event("folderchanged")

    qtbot.waitUntil(lambda: walked == [[root]] and not panel.scanning, timeout=5000)
    assert len(served_folders) == 2


def test_new_files_from_the_watcher_update_their_folders(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush):
    root = make_folders(tmp_path / "root", {"a": 1, "b": 1})
    notices = indexer_notices(monkeypatch)
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    disk = panel.model.disk
    real_list = widget_module.list_folder
    entered = gate()
    release = gate()

    def list_folder(path, *args):
        if path == f"{root}/a" and not entered.is_set():
            entered.set()
            release.wait(5)
        return real_list(path, *args)

    monkeypatch.setattr(widget_module, "list_folder", list_folder)
    (tmp_path / "root" / "a" / "x.png").write_bytes(b"x")
    (tmp_path / "root" / "b" / "y.png").write_bytes(b"x")

    notices.send_files_changed(created=[f"{root}/a/x.png"])
    qtbot.waitUntil(entered.is_set, timeout=5000)
    notices.send_files_changed(created=[f"{root}/b/y.png"])
    wait_notices(qtbot)
    release.set()
    qtbot.waitUntil(lambda: disk.values(f"{root}/a").files == 2 and disk.values(f"{root}/b").files == 2, timeout=5000)
    assert panel.model.disk is disk


def test_the_tray_panel_follows_the_same_notices(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush, served_folders):
    root = make_folders(tmp_path / "root", {"a": 1})
    notices = indexer_notices(monkeypatch, role="tray")
    panel = make_panel(qtbot)
    assert not panel.follows_viewer
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: len(query_calls) == 1 and not panel.counting, timeout=5000)
    disk = panel.model.disk
    make_folders(tmp_path / "root" / "new", {"": 2})
    (tmp_path / "root" / "a" / "x.png").write_bytes(b"x")

    notices.send_folders_changed([f"{root}/new"])
    notices.send_files_changed(created=[f"{root}/a/x.png"])
    notices.send_event("files.updated")
    notices.send_event("meta.updated")

    qtbot.waitUntil(lambda: disk.values(f"{root}/new") is not None and disk.values(f"{root}/a").files == 2 and not panel.scanning, timeout=5000)
    assert disk.values(root) == FolderValues(0, 4, 2, 2)
    qtbot.waitUntil(lambda: len(query_calls) >= 2, timeout=5000)
    assert len(served_folders) == 1


def test_folder_notices_outside_the_roots_are_ignored(qtbot, tmp_path, monkeypatch, query_calls, immediate_flush):
    root = make_folders(tmp_path / "root", {"a": 1})
    notices = indexer_notices(monkeypatch)
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    disk = panel.model.disk
    notices.send_folders_changed([normalize_path(str(tmp_path / "elsewhere"))])
    wait_notices(qtbot)
    assert panel.model.disk is disk and not panel.scanning and not panel.relisting


def test_closing_the_window_cancels_the_walk_and_the_counts(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"a": 1})
    serve("test", [root])
    release, delivered = gated_walk(monkeypatch, [root])
    walks = []
    gated = widget_module.walk_disk
    monkeypatch.setattr(widget_module, "walk_disk", lambda roots, excluded, pattern, cancel, on_batch, *rest: walks.append(cancel) or gated(roots, excluded, pattern, cancel, on_batch, *rest))
    counting = gate()
    finish_count = gate()

    def slow_query(db_path, entries):
        counting.set()
        finish_count.wait(5)
        return []

    monkeypatch.setattr(widget_module, "query_sources", slow_query)
    panel = open_standalone(FolderManagerWidget, "Folder Manager", "folder_manager_cancel_test")
    qtbot.waitExposed(panel)
    panel.set_database("test")
    qtbot.waitUntil(lambda: delivered.is_set() and counting.is_set(), timeout=5000)
    count_tokens = [slot._token for slot in panel.count_slots.values()]
    assert walks and count_tokens and not any(token.is_cancelled() for token in [*walks, *count_tokens])

    panel.window().close()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)

    assert all(token.is_cancelled() for token in [*walks, *count_tokens])


def test_select_matches_opens_the_tree_to_badged_folders(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"": 1, "a": 1, "a/b": 1, "c": 0})
    query_calls.sources = [f"{root}/f0.png", f"{root}/a/f0.png", f"{root}/a/b/f0.png"]
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: bool(panel.model.badges(root)), timeout=5000)
    expanded = []
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **_: expanded.append(list(folders)))
    panel.select_button.click()
    qtbot.waitUntil(lambda: bool(expanded), timeout=5000)
    assert expanded == [[root]]


def test_select_matches_judges_and_finds_ancestors_off_the_main_thread(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"": 1, "a": 1, "a/b": 1, "a/b/c": 1, "a/b/c/d": 0})
    query_calls.sources = [f"{root}/f0.png", f"{root}/a/f0.png", f"{root}/a/b/f0.png", f"{root}/a/b/c/f0.png"]
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: bool(panel.model.badges(f"{root}/a/b/c")), timeout=5000)
    threads = []
    real_folders_to_open = widget_module.folders_to_open
    monkeypatch.setattr(widget_module, "folders_to_open", lambda *args: threads.append(threading.current_thread()) or real_folders_to_open(*args))
    real_rule_badges = widget_module.rule_badges
    monkeypatch.setattr(widget_module, "rule_badges", lambda *args: threads.append(threading.current_thread()) or real_rule_badges(*args))
    expanded = []
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **_: expanded.append(list(folders)))
    panel.view.hide()
    QtCore.QCoreApplication.processEvents()
    cached = len(panel.model.values_cache)

    panel.select_matches()
    assert expanded == [] and threads == []
    qtbot.waitUntil(lambda: bool(expanded), timeout=5000)
    assert expanded == [[root, f"{root}/a", f"{root}/a/b"]]
    assert threads and threading.main_thread() not in threads
    assert len(panel.model.values_cache) == cached

    panel.select_matches()
    panel.select_matches()
    qtbot.waitUntil(lambda: len(expanded) == 2, timeout=5000)
    QtCore.QCoreApplication.processEvents()
    assert len(expanded) == 2


def test_column_menu_toggles_columns(qtbot):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.set_column_visible("all_folders", True)
    panel.set_column_visible("files", False)
    assert panel.columns == {"files": False, "all_files": True, "folders": True, "all_folders": True}
    assert panel.view.isColumnHidden(1) and not panel.view.isColumnHidden(4)
    assert len([item for item in panel.column_menu_items() if not isinstance(item, str)]) == 4
    assert Menu.session(panel).menu(panel.column_menu_items()).build() is not None


def test_add_and_remove_rule_updates_the_model(qtbot):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.add_rule_button.click()
    assert [rule.name for rule in panel.rules] == ["Mixed", "Rule 1"]
    assert [rule.name for rule, _counts in panel.model.rule_counts] == ["Mixed", "Rule 1"]
    panel.rule_list.move_rule(1, 0)
    assert [rule.name for rule, _counts in panel.model.rule_counts] == ["Rule 1", "Mixed"]
    panel.rule_list.rows[0].remove_button.click()
    assert [rule.name for rule, _counts in panel.model.rule_counts] == ["Mixed"]


def test_bar_stays_one_row_with_the_new_buttons(qtbot):
    panel = make_panel(qtbot)
    assert not hasattr(panel, "expand_button") and not hasattr(panel, "expand_to_matches")
    assert panel.matches_button.isCheckable() and not panel.matches_button.text()
    assert not panel.collapse_button.text()
    bar_widgets = [panel.flow.itemAt(n).widget() for n in range(panel.flow.count())]
    assert bar_widgets.index(panel.matches_button) == bar_widgets.index(panel.select_button) + 1
    assert bar_widgets.index(panel.collapse_button) == bar_widgets.index(panel.matches_button) + 1
    assert bar_widgets.index(panel.auto_select_button) == bar_widgets.index(panel.collapse_button) + 1
    assert panel.auto_select_button.isCheckable() and not panel.auto_select_button.text()
    panel.scanning = True
    panel.update_status()
    row = panel.flow.single_line_size()
    panel.resize(row.width() + dpix(30), 600)
    qtbot.waitUntil(lambda: panel.bar.width() >= row.width(), timeout=2000)
    assert panel.bar.height() <= row.height() + dpix(4)
    used = panel.bar.height() + panel.rules_area.height()
    assert panel.view.height() >= panel.height() - used - dpix(24)
    assert panel.view.width() >= panel.width() - dpix(24)


def test_panel_can_be_made_short(qtbot):
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    assert panel.minimumSizeHint().height() <= dpix(150)


class HostWindow:
    def __init__(self, database_name):
        self.database_name = database_name


def test_plugin_opens_standalone_and_starts_on_the_host_database(qtbot, monkeypatch):
    assert FolderManagerPlugin.STANDALONE_AVAILABLE is True
    assert FolderManagerPlugin.STANDALONE_SIZE == (720, 900)
    assert "save_ui_state" not in vars(FolderManagerPlugin) and "restore_ui_state" not in vars(FolderManagerPlugin)
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: HostWindow("b"))
    monkeypatch.setattr(widget_module, "list_data_db_names", lambda: ["a", "b"])
    save_last_database("a")

    widget = FolderManagerPlugin().create_widget()
    qtbot.addWidget(widget)

    assert widget.database_name == "b"
    assert widget.db_box.currentText() == "b"


def test_plugin_without_host_starts_on_the_last_database(qtbot, monkeypatch):
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: None)
    monkeypatch.setattr(widget_module, "list_data_db_names", lambda: ["a", "b"])
    save_last_database("b")

    widget = FolderManagerPlugin().create_widget()
    qtbot.addWidget(widget)

    assert widget.database_name == "b"


def test_plugin_without_host_or_last_database_starts_on_the_first(qtbot, monkeypatch):
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: None)
    monkeypatch.setattr(widget_module, "list_data_db_names", lambda: ["a", "b"])

    widget = FolderManagerPlugin().create_widget()
    qtbot.addWidget(widget)

    assert widget.database_name == "a"


def test_select_foldertree_is_offered_only_when_the_window_shows_the_panel_database(qtbot, monkeypatch):
    host = HostWindow("main")
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: host)
    panel = FolderManagerWidget()
    qtbot.addWidget(panel)
    panel.set_database("main")
    assert panel.view.window_shows_database()
    host.database_name = "other"
    assert not panel.view.window_shows_database()
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: None)
    assert not panel.view.window_shows_database()


class WindowFolderTree:
    def __init__(self):
        self.selected: list[str] = []

    def get_selected_paths(self):
        return list(self.selected)


class TreeSelections(list):
    tree: WindowFolderTree


@pytest.fixture
def tree_selections(monkeypatch):
    sent = TreeSelections()
    sent.tree = WindowFolderTree()
    real_get_one = InstanceRegistry.get_one
    monkeypatch.setattr(InstanceRegistry, "get_one", lambda self, name: sent.tree if name == "FolderTree" else real_get_one(self, name))
    monkeypatch.setattr(widget_module, "AUTO_SELECT_DELAY_MS", 0)

    def invoke(command_id, extras=None, **kwargs):
        sent.append((command_id, extras))
        sent.tree.selected = list(extras["sources"])

    monkeypatch.setattr(widget_module.Command, "invoke", invoke)
    return sent


def auto_select_panel(qtbot, tmp_path, monkeypatch):
    host = HostWindow("test")
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: host)
    root = make_folders(tmp_path / "root", {"": 0, "a": 1, "b": 1, "c": 1})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    panel.view.expand(panel.view.model_.index(0, 0))
    qtbot.waitUntil(lambda: all(panel.view.item_index(f"{root}/{name}") is not None for name in "abc"), timeout=5000)
    return panel, root, host


def select_rows(panel, paths):
    selection = QtCore.QItemSelection()
    for path in paths:
        index = panel.view.item_index(path)
        selection.select(index, index)
    panel.view.selectionModel().select(selection, QtCore.QItemSelectionModel.ClearAndSelect | QtCore.QItemSelectionModel.Rows)


def wait_auto_select(qtbot, panel):
    qtbot.waitUntil(lambda: not panel.auto_select_timer.isActive(), timeout=2000)
    qtbot.wait(10)


def test_auto_select_waits_200ms_by_default():
    assert widget_module.AUTO_SELECT_DELAY_MS == 200


def test_auto_select_sends_every_selected_folder_to_the_foldertree(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    panel.set_auto_select_tree(True)
    select_rows(panel, [f"{root}/a", f"{root}/b"])
    qtbot.waitUntil(lambda: tree_selections == [("file.select_path", {"sources": [f"{root}/a", f"{root}/b"]})], timeout=2000)


def test_auto_select_follows_select_matches(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    panel.set_auto_select_tree(True)
    panel.view.select_folders([f"{root}/a", f"{root}/c"])
    qtbot.waitUntil(lambda: tree_selections == [("file.select_path", {"sources": [f"{root}/a", f"{root}/c"]})], timeout=2000)


def test_auto_select_stays_quiet_when_off_for_another_database_or_without_a_selection(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    select_rows(panel, [f"{root}/a"])
    wait_auto_select(qtbot, panel)
    assert tree_selections == []

    host.database_name = "other"
    panel.set_auto_select_tree(True)
    select_rows(panel, [f"{root}/b"])
    wait_auto_select(qtbot, panel)
    assert tree_selections == []

    host.database_name = "test"
    select_rows(panel, [f"{root}/c"])
    qtbot.waitUntil(lambda: len(tree_selections) == 1, timeout=2000)
    panel.view.clearSelection()
    wait_auto_select(qtbot, panel)
    assert tree_selections == [("file.select_path", {"sources": [f"{root}/c"]})]


def test_auto_select_sends_only_what_the_foldertree_does_not_already_show(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    panel.set_auto_select_tree(True)
    select_rows(panel, [f"{root}/a"])
    qtbot.waitUntil(lambda: len(tree_selections) == 1, timeout=2000)
    panel.view.clearSelection()
    select_rows(panel, [f"{root}/a"])
    wait_auto_select(qtbot, panel)
    assert len(tree_selections) == 1

    tree_selections.tree.selected = [f"{root}/c"]
    panel.view.clearSelection()
    select_rows(panel, [f"{root}/a"])
    qtbot.waitUntil(lambda: len(tree_selections) == 2, timeout=2000)

    tree_selections.tree.selected = [f"{root}/b", f"{root}/a"]
    select_rows(panel, [f"{root}/a", f"{root}/b"])
    assert panel.view.get_selected_paths() == [f"{root}/a", f"{root}/b"]
    wait_auto_select(qtbot, panel)
    assert len(tree_selections) == 2


def test_reloading_the_tree_does_not_resend_reordered_folders(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    panel.set_auto_select_tree(True)
    select_rows(panel, [f"{root}/a", f"{root}/b"])
    qtbot.waitUntil(lambda: len(tree_selections) == 1, timeout=2000)
    tree_selections.tree.selected = [f"{root}/b", f"{root}/a"]
    reselected = []
    panel.view.selectionModel().selectionChanged.connect(lambda *_: reselected.append(tuple(panel.view.get_selected_paths())))

    panel.view.reload_tree()
    qtbot.waitUntil(lambda: bool(reselected) and set(reselected[-1]) == {f"{root}/a", f"{root}/b"}, timeout=5000)
    wait_auto_select(qtbot, panel)
    assert len(tree_selections) == 1


def test_auto_select_does_nothing_without_a_window_foldertree(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    monkeypatch.setattr(InstanceRegistry, "get_one", lambda self, name: None)
    panel.set_auto_select_tree(True)
    select_rows(panel, [f"{root}/a"])
    wait_auto_select(qtbot, panel)
    assert tree_selections == []


def test_turning_auto_select_on_sends_the_current_selection_and_saves_it(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    select_rows(panel, [f"{root}/c"])
    panel.set_auto_select_tree(True)
    qtbot.waitUntil(lambda: tree_selections == [("file.select_path", {"sources": [f"{root}/c"]})], timeout=2000)
    assert load_auto_select() is True
    assert panel.auto_select_button.isChecked()

    panel.auto_select_button.click()
    assert panel.auto_select_tree is False and load_auto_select() is False
    tree_selections.tree.selected = []
    panel.auto_select_button.click()
    qtbot.waitUntil(lambda: len(tree_selections) == 2, timeout=2000)


def test_auto_select_follows_another_window_without_saving_or_sending(qtbot, tmp_path, monkeypatch, tree_selections):
    panel, root, _host = auto_select_panel(qtbot, tmp_path, monkeypatch)
    select_rows(panel, [f"{root}/b"])
    saved = []
    monkeypatch.setattr(widget_module, "save_auto_select", saved.append)
    write_from_another_process(AUTO_SELECT_KEY, True)
    panel.on_setting_changed(AUTO_SELECT_KEY)
    assert panel.auto_select_tree is True and panel.auto_select_button.isChecked()
    wait_auto_select(qtbot, panel)
    assert tree_selections == []
    write_from_another_process(AUTO_SELECT_KEY, False)
    panel.reload_shared_settings()
    assert panel.auto_select_tree is False and not panel.auto_select_button.isChecked()
    assert saved == []


def test_a_new_panel_starts_with_the_saved_auto_select(qtbot):
    widget_module.save_auto_select(True)
    panel = make_panel(qtbot)
    assert panel.auto_select_tree is True and panel.auto_select_button.isChecked()


def test_the_auto_select_button_is_only_in_the_viewer(qtbot, monkeypatch):
    assert not make_panel(qtbot).auto_select_button.isHidden()
    without_viewer(monkeypatch)
    assert make_panel(qtbot).auto_select_button.isHidden()


def test_select_matches_only_looks_under_the_selected_folders(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"": 0, "a": 1, "a/s": 0, "c": 0, "c/x": 1, "c/x/s": 0})
    query_calls.sources = [f"{root}/a/f0.png", f"{root}/c/x/f0.png"]
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: bool(panel.model.badges(f"{root}/c/x")) and bool(panel.model.badges(f"{root}/a")), timeout=5000)
    expanded = []
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **_: expanded.append(list(folders)))
    monkeypatch.setattr(panel.view, "get_selected_paths", lambda: [f"{root}/c"])

    panel.select_matches()

    qtbot.waitUntil(lambda: bool(expanded), timeout=5000)
    assert expanded == [[root, f"{root}/c"]]


def test_select_matches_selects_every_match_after_expanding(qtbot, tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"": 0, "a": 1, "a/b": 0, "a/b/c": 1, "a/b/c/s": 0, "d": 0})
    query_calls.sources = [f"{root}/a/f0.png", f"{root}/a/b/c/f0.png"]
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: bool(panel.model.badges(f"{root}/a/b/c")), timeout=5000)

    panel.select_button.click()

    qtbot.waitUntil(lambda: sorted(panel.view.get_selected_paths()) == [f"{root}/a", f"{root}/a/b/c"], timeout=5000)


def test_select_matches_without_matches_tells_the_user(qtbot, tmp_path, monkeypatch, query_calls):
    root = make_folders(tmp_path / "root", {"": 0, "a": 0})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    notices = []
    monkeypatch.setattr(widget_module.Notifier, "info", lambda text, *args, **kwargs: notices.append(text))
    expanded = []
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **_: expanded.append(list(folders)))

    panel.select_matches()

    qtbot.waitUntil(lambda: bool(notices), timeout=5000)
    assert expanded == []
    assert notices == ["No matching folders"]


def test_panel_notices_go_to_the_notifier_anchored_on_the_panel(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(widget_module.Notifier, "info", lambda text, source=None: calls.append((text, source)))
    panel = make_panel(qtbot)

    panel.notify("No files")

    assert calls == [("No files", panel)]
    assert not panel.status_label.isVisible()


def test_the_panel_context_routes_notices_to_the_panel(qtbot, tmp_path, query_calls):
    from wafer.qt.commands.bridge import Context

    root = make_folders(tmp_path / "root", {"a": 0})
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    view = panel.view
    ctx = Context.create_menu_context(view, view.binding_scope(), pos=view.visualRect(view.model_.index(0, 0)).center())

    assert view.extend_context(ctx, None, source="menu")["notify"] == panel.notify


def test_panel_registers_itself_for_commands(qtbot):
    panel = make_panel(qtbot)
    assert panel in InstanceRegistry.instance().get_all(widget_module.INSTANCE_NAME)


def row_hidden(view, path):
    index = view.model_.indexFromItem(view.model_.path_item_map[path])
    return view.isRowHidden(index.row(), index.parent())


def is_expanded(view, path):
    item = view.model_.path_item_map.get(path)
    return item is not None and view.isExpanded(view.model_.indexFromItem(item))


def expanded_paths(view):
    return {path for path in view.model_.path_item_map if is_expanded(view, path)}


def hidden_paths(view):
    return {path for path in view.model_.path_item_map if row_hidden(view, path)}


def matches_only_panel(qtbot, tmp_path, query_calls, sources=("a", "c/x")):
    root = make_folders(tmp_path / "root", {"": 0, "a": 1, "a/s": 0, "c": 0, "c/x": 1, "c/x/s": 0, "e": 0})
    query_calls.sources = [f"{root}/{folder}/f0.png" for folder in sources]
    panel = make_panel(qtbot)
    bind(qtbot, panel, [root])
    qtbot.waitUntil(lambda: bool(panel.model.badges(f"{root}/{sources[-1]}")), timeout=5000)
    panel.view.expand_folders([root])
    qtbot.waitUntil(lambda: is_expanded(panel.view, root) and f"{root}/e" in panel.model.path_item_map, timeout=5000)
    return panel, root


def test_matches_only_hides_rows_without_badges_and_keeps_selection(qtbot, tmp_path, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    view.select_folders([f"{root}/e", f"{root}/a"])
    current = view.current_path()
    items = dict(view.model_.path_item_map)

    panel.matches_button.click()

    assert panel.matches_only and panel.matches_button.isChecked()
    qtbot.waitUntil(lambda: row_hidden(view, f"{root}/e"), timeout=5000)
    qtbot.waitUntil(lambda: f"{root}/c/x" in view.model_.path_item_map and is_expanded(view, f"{root}/c"), timeout=5000)
    assert not any(row_hidden(view, path) for path in (root, f"{root}/a", f"{root}/c", f"{root}/c/x"))
    assert sorted(view.get_selected_paths()) == [f"{root}/a", f"{root}/e"]
    assert view.current_path() == current
    assert all(view.model_.path_item_map[path] is item for path, item in items.items())


def test_matches_only_off_restores_every_row(qtbot, tmp_path, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: f"{root}/c/x" in view.model_.path_item_map and row_hidden(view, f"{root}/e"), timeout=5000)
    view.expand_folders([f"{root}/c/x"])
    qtbot.waitUntil(lambda: f"{root}/c/x/s" in view.model_.path_item_map, timeout=5000)
    assert row_hidden(view, f"{root}/c/x/s")
    view.select_folders([f"{root}/c/x/s"])
    expanded = expanded_paths(view)

    panel.set_matches_only(False)

    assert not panel.matches_only and not panel.matches_button.isChecked()
    assert hidden_paths(view) == set()
    assert expanded_paths(view) == expanded
    assert view.get_selected_paths() == [f"{root}/c/x/s"]

    panel.set_matches_only(True)

    assert hidden_paths(view) == {f"{root}/e", f"{root}/c/x/s"}
    assert expanded_paths(view) == expanded
    panel.set_matches_only(False)
    assert hidden_paths(view) == set()


def test_matches_only_follows_new_counts(qtbot, tmp_path, monkeypatch, query_calls):
    monkeypatch.setattr(widget_module, "MATCHES_REFRESH_MS", 0)
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls, sources=("a",))
    view = panel.view
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: row_hidden(view, f"{root}/c"), timeout=5000)

    query_calls.sources = [f"{root}/a/f0.png", f"{root}/c/x/f0.png"]
    panel.recount(panel.rules)

    qtbot.waitUntil(lambda: not row_hidden(view, f"{root}/c"), timeout=5000)
    qtbot.waitUntil(lambda: f"{root}/c/x" in view.model_.path_item_map and is_expanded(view, f"{root}/c"), timeout=5000)
    assert not row_hidden(view, f"{root}/c/x") and row_hidden(view, f"{root}/e")


def test_collapse_all_stops_expanding_and_collapses(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    opened = []
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **_: opened.append(list(folders)))
    panel.select_matches()

    panel.collapse_button.click()

    assert not is_expanded(panel.view, root)
    for _ in range(20):
        QtCore.QCoreApplication.processEvents()
    assert opened == []


def settle(rounds=50):
    for _ in range(rounds):
        QtCore.QCoreApplication.processEvents()


def matches_shown(panel):
    return panel.found_matches is not None and panel.found_version == panel.matches_version and not panel.filtering and not panel.filter_timer.isActive()


def placeholder_hidden(view, path):
    index = view.model_.indexFromItem(view.model_.path_item_map[path])
    assert view.model_.rowCount(index) == 1 and not view.model_.index(0, 0, index).data(USER_ROLE_PATH)
    return view.isRowHidden(0, index)


def test_matches_only_does_not_cancel_a_running_select(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    monkeypatch.setattr(view_module, "EXPAND_RECURSIVE_BATCH_SIZE", 1)
    real_expand = view.expand_folders
    calls = []

    def expand_then_toggle(folders, on_complete=None, **kwargs):
        calls.append(kwargs.get("channel", "expand"))
        real_expand(folders, on_complete=on_complete, **kwargs)
        if calls == ["expand"]:
            panel.set_matches_only(True)

    monkeypatch.setattr(view, "expand_folders", expand_then_toggle)

    panel.select_matches()

    qtbot.waitUntil(lambda: sorted(view.get_selected_paths()) == [f"{root}/a", f"{root}/c/x"], timeout=5000)
    assert calls[0] == "expand" and widget_module.MATCHES_ONLY_CHANNEL in calls


def test_matches_only_does_not_reopen_folders_after_an_expand_interrupts_it(qtbot, tmp_path, monkeypatch, query_calls):
    monkeypatch.setattr(widget_module, "MATCHES_REFRESH_MS", 0)
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    real_show = panel.show_matches

    def show_then_expand(found):
        real_show(found)
        view.expand_folders([root])

    monkeypatch.setattr(panel, "show_matches", show_then_expand)
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: matches_shown(panel) and is_expanded(view, f"{root}/c"), timeout=5000)
    settle()
    view.collapse(view.model_.indexFromItem(view.model_.path_item_map[f"{root}/c"]))
    version = panel.matches_version

    panel.recount(panel.rules)

    qtbot.waitUntil(lambda: panel.found_version > version and matches_shown(panel), timeout=5000)
    settle()
    assert not is_expanded(view, f"{root}/c")


def test_collapse_all_during_the_first_matches_only_scan_keeps_the_tree_closed(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    opened = []
    monkeypatch.setattr(view, "expand_folders", lambda folders, **_: opened.append(list(folders)))
    panel.set_matches_only(True)

    panel.collapse_button.click()

    qtbot.waitUntil(lambda: matches_shown(panel), timeout=5000)
    assert opened == []
    assert not is_expanded(view, root) and row_hidden(view, f"{root}/e")


def test_matched_folders_with_unloaded_children_show_no_arrow(qtbot, tmp_path, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    assert not placeholder_hidden(view, f"{root}/a")

    panel.set_matches_only(True)

    qtbot.waitUntil(lambda: f"{root}/c/x" in view.model_.path_item_map, timeout=5000)
    qtbot.waitUntil(lambda: placeholder_hidden(view, f"{root}/a") and placeholder_hidden(view, f"{root}/c/x"), timeout=5000)
    panel.set_matches_only(False)
    assert not placeholder_hidden(view, f"{root}/a") and not placeholder_hidden(view, f"{root}/c/x")


def test_switching_database_forgets_the_previous_matches(qtbot, tmp_path, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: matches_shown(panel), timeout=5000)
    panel.set_matches_only(False)
    other = make_folders(tmp_path / "other", {"": 0, "b": 0})
    serve("other", [other])

    panel.set_database("other")

    assert panel.found_matches is None
    qtbot.waitUntil(lambda: scanned(panel, [other]), timeout=5000)
    panel.set_matches_only(True)
    assert not row_hidden(panel.view, other)


def track_loads(monkeypatch, view):
    loads = []
    done = []
    real_load = view.load_paths_async

    def load(paths, on_loaded, **kwargs):
        loads.append(list(paths))
        real_load(paths, lambda: (done.append(paths), on_loaded()), **kwargs)

    monkeypatch.setattr(view, "load_paths_async", load)
    return loads, lambda: len(done) == len(loads)


def stop_right_after_matches_open(monkeypatch, panel, stop):
    monkeypatch.setattr(view_module, "EXPAND_RECURSIVE_BATCH_SIZE", 1)
    real_show = panel.show_matches
    opened = []

    def show_then_stop(found):
        real_show(found)
        opened.append(found.folders)
        stop()

    monkeypatch.setattr(panel, "show_matches", show_then_stop)
    return opened


def test_turning_matches_only_off_stops_opening_its_folders(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    loads, loaded = track_loads(monkeypatch, view)
    opened = stop_right_after_matches_open(monkeypatch, panel, lambda: panel.set_matches_only(False))

    panel.set_matches_only(True)

    qtbot.waitUntil(lambda: bool(opened) and loaded(), timeout=5000)
    settle()
    assert loaded()
    assert opened == [[root, f"{root}/c"]]
    assert not is_expanded(view, f"{root}/c")


def test_switching_database_stops_opening_the_previous_folders(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    other = make_folders(tmp_path / "other", {"": 0, "b": 0})
    serve("other", [other])
    loads, loaded = track_loads(monkeypatch, view)
    opened = stop_right_after_matches_open(monkeypatch, panel, lambda: panel.set_database("other"))

    panel.set_matches_only(True)

    qtbot.waitUntil(lambda: bool(opened) and scanned(panel, [other]) and loaded(), timeout=5000)
    settle()
    assert not any(path.startswith(f"{root}/") for paths in loads for path in paths)


def test_a_matches_scan_of_the_previous_database_is_dropped(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    other = make_folders(tmp_path / "other", {"": 0, "b": 0})
    serve("other", [other])
    release = gate()
    started = gate()
    real_folders_to_open = widget_module.folders_to_open

    def held_folders_to_open(paths, roots):
        started.set()
        release.wait(5)
        return real_folders_to_open(paths, roots)

    monkeypatch.setattr(widget_module, "folders_to_open", held_folders_to_open)
    delivered = []
    real_scanned = panel.on_filter_scanned
    monkeypatch.setattr(panel, "on_filter_scanned", lambda version, collapses, found: (delivered.append(found), real_scanned(version, collapses, found)))
    panel.set_matches_only(True)
    qtbot.waitUntil(started.is_set, timeout=5000)

    panel.set_database("other")

    assert not panel.filtering
    release.set()
    qtbot.waitUntil(lambda: scanned(panel, [other]) and matches_shown(panel), timeout=5000)
    settle()
    assert not any(path.startswith(root) for found in delivered for path in found.visible)


def rename_folder(view, path, new_name):
    item = view.model_.path_item_map[path]
    new_path = normalize_path(os.path.join(os.path.dirname(path), new_name))
    os.rename(path, new_path)
    item.setText(new_name)
    view.model_._update_item_path_recursive(item, path, new_path)
    return new_path


def test_a_folder_renamed_while_matches_only_is_on_shows_its_arrow_again_when_off(qtbot, tmp_path, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: placeholder_hidden(view, f"{root}/a"), timeout=5000)
    renamed = rename_folder(view, f"{root}/a", "a2")

    panel.set_matches_only(False)

    assert not placeholder_hidden(view, renamed)


def test_a_hidden_folder_under_a_renamed_folder_shows_again_when_off(qtbot, tmp_path, query_calls):
    (tmp_path / "root" / "c" / "y").mkdir(parents=True)
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    view = panel.view
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: f"{root}/c/y" in view.model_.path_item_map and row_hidden(view, f"{root}/c/y"), timeout=5000)
    renamed = rename_folder(view, f"{root}/c", "c2")

    panel.set_matches_only(False)

    assert not row_hidden(view, f"{renamed}/y")


def judged_paths(monkeypatch):
    judged = []
    real_rule_badges = widget_module.rule_badges

    def rule_badges(rule_counts, path, values):
        judged.append(path)
        return real_rule_badges(rule_counts, path, values)

    monkeypatch.setattr(widget_module, "rule_badges", rule_badges)
    return judged


def test_matches_only_judges_only_counted_folders_when_every_rule_needs_files(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    judged = judged_paths(monkeypatch)

    panel.set_matches_only(True)

    qtbot.waitUntil(lambda: matches_shown(panel), timeout=5000)
    assert sorted(panel.found_matches.matches) == [f"{root}/a", f"{root}/c/x"]
    assert sorted(judged) == [f"{root}/a", f"{root}/c/x"]


def test_matches_only_judges_every_folder_when_a_rule_can_match_without_files(qtbot, tmp_path, monkeypatch, query_calls):
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    panel.apply_rules([HighlightRule.from_dict(rule_dict("Empty", "#378ADD", conditions=(("files", "==", 0), ("folders", "==", 0))))])
    judged = judged_paths(monkeypatch)

    panel.set_matches_only(True)

    qtbot.waitUntil(lambda: matches_shown(panel), timeout=5000)
    assert f"{root}/e" in panel.found_matches.matches
    assert f"{root}/e" in judged


def test_matches_only_waits_for_a_full_scan_to_end_before_judging_again(qtbot, tmp_path, monkeypatch, query_calls):
    monkeypatch.setattr(widget_module, "MATCHES_REFRESH_MS", 0)
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: matches_shown(panel), timeout=5000)
    scans = []
    real_scan = panel.scan_matches
    monkeypatch.setattr(panel, "scan_matches", lambda *args: (scans.append(panel.scanning), real_scan(*args)))
    release, delivered = gated_walk(monkeypatch, [root])

    panel.refresh()

    qtbot.waitUntil(delivered.is_set, timeout=5000)
    qtbot.waitUntil(lambda: panel.scanned > 0, timeout=5000)
    for _ in range(3):
        panel.refresh_stats()
        settle()
    assert scans == []
    release.set()
    qtbot.waitUntil(lambda: scanned(panel, [root]) and matches_shown(panel), timeout=5000)
    settle()
    assert scans == [False]


def expand_layout(tmp_path, query_calls):
    root = make_folders(tmp_path / "root", {"": 0, "a": 1, "a/s": 0, "c": 0, "c/x": 1, "c/x/s": 0, "e": 0})
    query_calls.sources = [f"{root}/a/f0.png", f"{root}/c/x/f0.png"]
    serve("test", [root])
    return root


def test_select_without_a_database_answers_at_once(qtbot, monkeypatch):
    notices = []
    monkeypatch.setattr(widget_module.Notifier, "info", lambda text, *args, **kwargs: notices.append(text))
    panel = make_panel(qtbot)

    panel.select_matches()

    qtbot.waitUntil(lambda: notices == ["No matching folders"], timeout=5000)
    assert panel.pending_select is False


def test_select_before_the_panel_is_ready_runs_once_it_is(qtbot, tmp_path, monkeypatch, query_calls):
    root = expand_layout(tmp_path, query_calls)
    notices = []
    monkeypatch.setattr(widget_module.Notifier, "info", lambda text, *args, **kwargs: notices.append(text))
    panel = make_panel(qtbot)
    expanded = []
    real_expand = panel.view.expand_folders
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **kwargs: (expanded.append(kwargs.get("channel", "expand")), real_expand(folders, **kwargs)))
    panel.set_database("test")

    panel.select_matches()
    panel.select_matches()

    assert panel.status_label.isVisible() and panel.status_label.text().startswith("Scanning")
    qtbot.waitUntil(lambda: sorted(panel.view.get_selected_paths()) == [f"{root}/a", f"{root}/c/x"], timeout=5000)
    settle()
    assert expanded == ["expand"]
    assert notices == []
    assert not panel.status_label.isVisible()


def test_select_from_the_viewer_menu_with_the_panel_closed_selects_the_matches(qtbot, tmp_path, monkeypatch, query_calls):
    root = expand_layout(tmp_path, query_calls)
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: HostWindow("test"))
    monkeypatch.setattr(widget_module, "list_data_db_names", lambda: ["other", "test"])
    opened = []

    def show_panel(name="", *, toggle=True):
        widget = FolderManagerPlugin().create_widget()
        qtbot.addWidget(widget)
        widget.show()
        opened.append(widget)
        return widget

    monkeypatch.setattr(commands_module, "show_panel", show_panel)

    commands_module.select_matches(CommandContext(None))

    panel = opened[0]
    qtbot.waitUntil(lambda: sorted(panel.view.get_selected_paths()) == [f"{root}/a", f"{root}/c/x"], timeout=5000)


def test_select_from_the_tray_menu_opens_the_window_and_selects_the_matches(qtbot, tmp_path, monkeypatch, query_calls):
    without_viewer(monkeypatch)
    root = expand_layout(tmp_path, query_calls)
    monkeypatch.setattr(InstanceRegistry, "get_one", lambda self, name: None)
    monkeypatch.setattr(InstanceRegistry, "get_host_window", lambda self: None)
    monkeypatch.setattr(widget_module, "list_data_db_names", lambda: ["test"])

    commands_module.select_matches(CommandContext(None))

    panel = standalone_dialogs["folder_manager"].content_widget
    qtbot.addWidget(panel.window())
    qtbot.waitUntil(lambda: sorted(panel.view.get_selected_paths()) == [f"{root}/a", f"{root}/c/x"], timeout=5000)


def test_matches_only_keeps_following_after_a_judge_fails(qtbot, tmp_path, monkeypatch, query_calls):
    monkeypatch.setattr(widget_module, "MATCHES_REFRESH_MS", 0)
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    real_find_matches = widget_module.find_matches
    failures = []

    def fail_once(*args):
        if not failures:
            failures.append(True)
            raise RuntimeError("judge failed")
        return real_find_matches(*args)

    monkeypatch.setattr(widget_module, "find_matches", fail_once)
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: bool(failures) and not panel.filtering, timeout=5000)

    panel.recount(panel.rules)

    qtbot.waitUntil(lambda: matches_shown(panel), timeout=5000)
    assert sorted(panel.found_matches.matches) == [f"{root}/a", f"{root}/c/x"]


def test_an_unchanged_judge_hands_the_view_no_row_work(qtbot, tmp_path, monkeypatch, query_calls):
    monkeypatch.setattr(widget_module, "MATCHES_REFRESH_MS", 0)
    panel, root = matches_only_panel(qtbot, tmp_path, query_calls)
    panel.set_matches_only(True)
    qtbot.waitUntil(lambda: matches_shown(panel) and not panel.view.filter_running, timeout=5000)
    version = panel.found_version
    jobs = []
    monkeypatch.setattr(panel.view, "run_row_filter", jobs.append)

    panel.recount(panel.rules)

    qtbot.waitUntil(lambda: panel.found_version > version and matches_shown(panel), timeout=5000)
    assert jobs == []
    assert panel.view.row_filter is panel.found_matches.visible


def test_collapse_all_drops_a_waiting_select(qtbot, tmp_path, monkeypatch, query_calls):
    expand_layout(tmp_path, query_calls)
    panel = make_panel(qtbot)
    expanded = []
    monkeypatch.setattr(panel.view, "expand_folders", lambda folders, **kwargs: expanded.append(list(folders)))
    panel.set_database("test")
    panel.select_matches()

    panel.collapse_all()

    assert panel.pending_select is False
    qtbot.waitUntil(lambda: panel.model.disk is not None and panel.model.disk.finished and not panel.scanning and not panel.counting, timeout=5000)
    settle()
    assert expanded == []


def test_bar_uses_the_funnel_and_collapse_all_icons(qtbot, monkeypatch):
    keys = []
    real_tool_button = widget_module.tool_button
    monkeypatch.setattr(widget_module, "tool_button", lambda icon, *args: keys.append(icon) or real_tool_button(icon, *args))
    make_panel(qtbot)
    assert {"filter", "collapse_all"} <= set(keys)
    assert "query" not in keys and "chevron_right" not in keys
