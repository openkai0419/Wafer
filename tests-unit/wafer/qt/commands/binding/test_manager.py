import pytest
import shiboken6
from PySide6 import QtWidgets

from wafer.qt.commands.binding.manager import BindingManager
from wafer.qt.commands.binding.instance_registry import InstanceRegistry
from wafer.qt.commands.binding.mixins import CommandBindingMixin
from wafer.qt.commands.command.context import CommandContext
from wafer.qt.commands.binding.key.store import KeyBindingStore
from wafer.qt.commands.binding.key.sequence import Key
from wafer.qt.commands.command.payload import CommandPayload


class _W(QtWidgets.QWidget, CommandBindingMixin):
    pass


class _WCapture(QtWidgets.QWidget, CommandBindingMixin):
    def __init__(self):
        super().__init__()
        self.captured_shortcuts = None

    def set_shortcut_bindings(self, bindings):
        self.captured_shortcuts = dict(bindings or {})


class _WKeyRoute(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.logical_bindings = None
        self.physical_bindings = None

    def binding_scope(self):
        return "viewer"

    def set_shortcut_bindings(self, bindings):
        self.logical_bindings = dict(bindings or {})

    def set_physical_shortcut_bindings(self, bindings):
        self.physical_bindings = dict(bindings or {})


def test_ctx_can_resolve_widget_by_name(qtbot):
    BindingManager._instance = None
    InstanceRegistry._instance = None
    w1 = _W()
    w2 = _W()
    qtbot.addWidget(w1)
    qtbot.addWidget(w2)

    w1.init_command_binding("folder")
    w2.init_command_binding("viewer")

    ctx = CommandContext.create(w2, w2.binding_scope(), source="test")
    assert ctx.get_instance("folder") is w1
    assert ctx.get_instance("viewer") is w2
    assert ctx.get_instances("folder") == [w1]
    assert ctx.get_instance("missing") is None


def test_ctx_can_get_multiple_widgets_by_same_name(qtbot):
    BindingManager._instance = None
    InstanceRegistry._instance = None
    w1 = _W()
    w2 = _W()
    w3 = _W()
    qtbot.addWidget(w1)
    qtbot.addWidget(w2)
    qtbot.addWidget(w3)

    w1.init_command_binding("same")
    w2.init_command_binding("same")
    w3.init_command_binding("other")

    ctx = CommandContext.create(w3, w3.binding_scope(), source="test")
    xs = ctx.get_instances("same")
    assert set(xs) == {w1, w2}


def test_ctx_can_get_context_only_widget(qtbot):
    BindingManager._instance = None
    InstanceRegistry._instance = None
    anchor = _W()
    w = QtWidgets.QWidget()
    qtbot.addWidget(anchor)
    qtbot.addWidget(w)

    anchor.init_command_binding("anchor")
    InstanceRegistry.instance().register("plain", w)
    ctx = CommandContext.create(anchor, anchor.binding_scope(), source="test")
    assert ctx.get_instance("plain") is w


def test_ctx_filters_deleted_widget(qtbot):
    BindingManager._instance = None
    InstanceRegistry._instance = None
    anchor = _W()
    w = QtWidgets.QWidget()
    qtbot.addWidget(anchor)

    anchor.init_command_binding("anchor")
    InstanceRegistry.instance().register("gone", w)
    shiboken6.delete(w)
    QtWidgets.QApplication.processEvents()

    ctx = CommandContext.create(anchor, anchor.binding_scope(), source="test")
    assert ctx.get_instance("gone") is None
    assert ctx.get_instances("gone") == []


def test_resolve_node_from_tray(qtbot):
    InstanceRegistry._instance = None
    reg = InstanceRegistry.instance()
    mock_tray = _W()
    mock_tray._node = object()
    qtbot.addWidget(mock_tray)
    reg.register("Tray", mock_tray)
    assert reg.resolve_node() is mock_tray._node


def test_resolve_node_none():
    InstanceRegistry._instance = None
    reg = InstanceRegistry.instance()
    assert reg.resolve_node() is None


def test_resolve_node_prefers_mainwindow(qtbot):
    InstanceRegistry._instance = None
    reg = InstanceRegistry.instance()
    mock_w = _W()
    mock_w._node = object()
    mock_tray = _W()
    mock_tray._node = object()
    qtbot.addWidget(mock_w)
    qtbot.addWidget(mock_tray)
    reg.register("MainWindow", mock_w)
    reg.register("Tray", mock_tray)
    assert reg.resolve_node() is mock_w._node


def test_register_applies_current_key_bindings(qtbot):
    store = KeyBindingStore.instance()
    try:
        seq = Key("Control", "A")
        store.set_all({seq: {"*": CommandPayload("dummy")}})
        w = _WCapture()
        qtbot.addWidget(w)
        w.init_command_binding("viewer")
        assert isinstance(w.captured_shortcuts, dict)
        assert seq in w.captured_shortcuts
    finally:
        store.set_all({})


def test_digit_key_bindings_are_logical_keys(qtbot):
    store = KeyBindingStore.instance()
    old = store.get_all()
    one = Key("1")
    two = Key("2")
    payload_one = CommandPayload("mark.toggle", {"name": "temp"})
    payload_two = CommandPayload("mark.toggle", {"name": "temp 2"})
    try:
        store.set_all({one: {"*": payload_one}, two: {"*": payload_two}})
        w = _WKeyRoute()
        qtbot.addWidget(w)

        BindingManager().apply_key_bindings([w])

        assert set(w.logical_bindings or {}) == {one, two}
        assert w.logical_bindings[one].to_dict() == payload_one.to_dict()
        assert w.logical_bindings[two].to_dict() == payload_two.to_dict()
        assert w.physical_bindings == {}
    finally:
        store.set_all(old)


def test_sc_key_bindings_are_physical_keys(qtbot):
    store = KeyBindingStore.instance()
    old = store.get_all()
    sc2 = Key("SC2")
    payload = CommandPayload("mark.toggle", {"name": "temp 2"})
    try:
        store.set_all({sc2: {"*": payload}})
        w = _WKeyRoute()
        qtbot.addWidget(w)

        BindingManager().apply_key_bindings([w])

        assert w.logical_bindings == {}
        assert set(w.physical_bindings or {}) == {("SC2",)}
        assert w.physical_bindings[("SC2",)].to_dict() == payload.to_dict()
    finally:
        store.set_all(old)


def test_removing_the_last_physical_binding_clears_it_on_the_widget(qtbot):
    store = KeyBindingStore.instance()
    old = store.get_all()
    try:
        store.set_all({Key("SC30"): {"*": CommandPayload("mark.toggle")}})
        w = _WKeyRoute()
        qtbot.addWidget(w)
        BindingManager().apply_key_bindings([w])
        assert set(w.physical_bindings) == {("SC30",)}

        store.set_all({})
        BindingManager().apply_key_bindings([w])

        assert w.physical_bindings == {}
        assert w.logical_bindings == {}
    finally:
        store.set_all(old)


def test_a_malformed_user_key_file_still_applies_its_valid_bindings(tmp_path, fresh_bindings, scoped_host):
    from wafer.qt.commands.bridge import Settings

    key_path = tmp_path / "key_bindings.json"
    key_path.write_text(
        '{"items": ['
        '{"key": {"modifier": "Control", "key": "NoSuchKey"}, "scopes": {"*": {"id": "fv.next_file", "args": {}}}},'
        '{"key": "not a key", "scopes": {"*": {"id": "fv.next_file", "args": {}}}},'
        '{"key": {"key": ""}, "scopes": {"*": {"id": "fv.next_file", "args": {}}}},'
        '{"key": {"key": "Q"}, "scopes": {"*": 5, "PinView": {"id": "fv.prev_file", "args": {}}}},'
        '"junk",'
        '{"key": {"modifier": "Control", "key": "Q"}, "scopes": {"*": {"id": "fv.next_file", "args": {}}}}'
        "]}",
        encoding="utf-8",
    )
    Settings.configure(mouse_bindings=tmp_path / "mouse_bindings.json", key_bindings=key_path, command_options=tmp_path / "opts.json")
    early = scoped_host.add("PinView")
    Settings.activate()
    late = scoped_host.add("PinView")
    BindingManager.instance().apply_registered()

    for widget in (early, late):
        ids = sorted(p.id for p in widget.key_bindings.values())
        assert ids.count("fv.next_file") == 2
        assert "fv.prev_file" in ids


def test_scopes_lists_each_live_registered_scope_once_in_name_order(fresh_bindings, scoped_host):
    scoped_host.add("MappingView")
    scoped_host.add("GridView")
    scoped_host.add("MappingView")
    gone = scoped_host.add("GoneView")
    shiboken6.delete(gone)
    assert BindingManager.instance().scopes() == ["GridView", "MappingView"]


def test_save_and_activate_without_configure_are_refused(fresh_bindings):
    with pytest.raises(RuntimeError):
        BindingManager.instance().save()
    with pytest.raises(RuntimeError):
        BindingManager.activate()
