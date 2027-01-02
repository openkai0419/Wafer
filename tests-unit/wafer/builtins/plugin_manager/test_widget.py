import os
from unittest.mock import MagicMock
from PySide6 import QtCore, QtWidgets

from wafer.plugin.registry import BasePlugin, PluginBase
from wafer.plugin.badges import ExtensionBadge
from wafer.plugin.installer import InstallState
from wafer.builtins.plugin_manager.badge_texts import HEAVY_BADGE_TOOLTIP, HEAVY_INSTALL_TITLE


class TestExtensionsTab:
    def test_collect_enabled_returns_checked(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "my_ext").mkdir(parents=True)
        (ext_dir / "my_ext" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.INSTALLED,
        )

        class FakePlugin(BasePlugin):
            NAME = "fake_p"
            EXTENSIONS = (".fake",)
            PRIORITY = 1

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("grid", FakePlugin)]),
        )
        from wafer.qt.common.dispatcher import Dispatcher

        dispatcher = Dispatcher()
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({"grid:FakePlugin": True}, dispatcher)
        qtbot.waitUntil(lambda: "my_ext" in tab._cards and len(tab._cards["my_ext"]._rows) > 0, timeout=3000)
        result = tab.collect_enabled()
        assert "grid:FakePlugin" in result

    def test_needs_setup_shows_button(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "uninstalled").mkdir(parents=True)
        (ext_dir / "uninstalled" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.NOT_INSTALLED,
        )
        from wafer.qt.common.dispatcher import Dispatcher

        dispatcher = Dispatcher()
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({}, dispatcher)
        qtbot.waitUntil(lambda: "uninstalled" in tab._cards, timeout=3000)
        card = tab._cards["uninstalled"]
        assert card._status_btn.isEnabled()
        assert card._status_btn.text() == "Install"
        assert len(card._rows) == 0

    def test_default_enabled_none_uses_attribute(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.INSTALLED,
        )

        class EnabledPlugin(BasePlugin):
            NAME = "enabled_p"
            EXTENSIONS = (".e",)
            PRIORITY = 1
            DEFAULT_ENABLED = True

        class DisabledPlugin(BasePlugin):
            NAME = "disabled_p"
            EXTENSIONS = (".d",)
            PRIORITY = 1
            DEFAULT_ENABLED = False

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("grid", EnabledPlugin), ("grid", DisabledPlugin)]),
        )
        from wafer.qt.common.dispatcher import Dispatcher

        dispatcher = Dispatcher()
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab(None, dispatcher)
        qtbot.waitUntil(lambda: "ext1" in tab._cards and len(tab._cards["ext1"]._rows) > 0, timeout=3000)

        enabled = tab.collect_enabled()
        assert "grid:EnabledPlugin" in enabled
        assert "grid:DisabledPlugin" not in enabled

    def test_enabled_changed_signal(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.INSTALLED,
        )

        class FP(BasePlugin):
            NAME = "fp"
            EXTENSIONS = (".fp",)
            PRIORITY = 1

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("viewer", FP)]),
        )
        from wafer.qt.common.dispatcher import Dispatcher

        dispatcher = Dispatcher()
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({"viewer:FP": True}, dispatcher)
        qtbot.waitUntil(lambda: "ext1" in tab._cards and len(tab._cards["ext1"]._rows) > 0, timeout=3000)

        signals = []
        tab.enabled_changed.connect(lambda: signals.append(True))
        row, _, _ = tab._cards["ext1"]._rows[0]
        row.checkbox.setChecked(False)
        assert len(signals) >= 1

    def test_collect_enabled_overrides_returns_default_diff_only(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.INSTALLED,
        )

        class EnabledPlugin(BasePlugin):
            NAME = "enabled_p"
            EXTENSIONS = (".e",)
            PRIORITY = 1
            DEFAULT_ENABLED = True

        class DisabledPlugin(BasePlugin):
            NAME = "disabled_p"
            EXTENSIONS = (".d",)
            PRIORITY = 1
            DEFAULT_ENABLED = False

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("grid", EnabledPlugin), ("grid", DisabledPlugin)]),
        )
        from wafer.qt.common.dispatcher import Dispatcher
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({}, Dispatcher())
        qtbot.waitUntil(lambda: "ext1" in tab._cards and len(tab._cards["ext1"]._rows) == 2, timeout=3000)

        assert tab.collect_enabled_overrides() == {}

        rows = {qualified: row for row, qualified, _ in tab._cards["ext1"]._rows}
        rows["grid:EnabledPlugin"].checkbox.setChecked(False)
        rows["grid:DisabledPlugin"].checkbox.setChecked(True)

        assert tab.collect_enabled_overrides() == {
            "grid:DisabledPlugin": True,
            "grid:EnabledPlugin": False,
        }

    def test_collect_enabled_plugins_by_type(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.INSTALLED,
        )

        class ViewerP(BasePlugin):
            NAME = "vp"
            EXTENSIONS = (".v",)
            PRIORITY = 1

        class GridP(BasePlugin):
            NAME = "gp"
            EXTENSIONS = (".g",)
            PRIORITY = 2

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("viewer", ViewerP), ("grid", GridP)]),
        )
        from wafer.qt.common.dispatcher import Dispatcher

        dispatcher = Dispatcher()
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({"viewer:ViewerP": True, "grid:GridP": True}, dispatcher)
        qtbot.waitUntil(lambda: "ext1" in tab._cards and len(tab._cards["ext1"]._rows) > 0, timeout=3000)

        viewers = tab.collect_enabled_plugins("viewer")
        grids = tab.collect_enabled_plugins("grid")
        assert ViewerP in viewers
        assert GridP in grids
        assert len(viewers) == 1
        assert len(grids) == 1

    def test_card_groups_rows_by_kind_keeping_discovery_order_within_a_kind(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: str(ext_dir))
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.resolve_install_state", lambda folder: InstallState.INSTALLED)
        from wafer.plugin.kinds import PLUGIN_KINDS

        first_kind, last_kind = list(PLUGIN_KINDS)[0], list(PLUGIN_KINDS)[-1]
        made = {}
        for name in ("LastA", "First", "LastB", "Unknown"):
            made[name] = type(name, (BasePlugin,), {"NAME": name.lower()})
        discovered = [(last_kind, made["LastA"]), ("not_a_kind", made["Unknown"]), (first_kind, made["First"]), (last_kind, made["LastB"])]
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension", staticmethod(lambda folder: discovered))
        from wafer.qt.common.dispatcher import Dispatcher
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({}, Dispatcher())
        qtbot.waitUntil(lambda: "ext1" in tab._cards and len(tab._cards["ext1"]._rows) == 4, timeout=3000)

        shown = [cls for _row, _name, cls in tab._cards["ext1"]._rows]
        assert shown == [made["First"], made["LastA"], made["LastB"], made["Unknown"]]

    def test_discover_shows_installed_when_setup_complete(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.NO_DEPS,
        )

        class NoPostPlugin(BasePlugin):
            NAME = "nop"
            EXTENSIONS = (".np",)
            PRIORITY = 1

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("grid", NoPostPlugin)]),
        )

        from wafer.qt.common.dispatcher import Dispatcher

        dispatcher = Dispatcher()
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({}, dispatcher)

        qtbot.waitUntil(lambda: "ext1" in tab._cards and len(tab._cards["ext1"]._rows) > 0, timeout=3000)
        card = tab._cards["ext1"]
        assert card._status_btn.text() == "No Dependencies"

    def test_install_enqueues_and_marks_restart_required(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        (ext_dir / "ext1" / "requirements.txt").write_text("some-pkg\n")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.NOT_INSTALLED,
        )
        from wafer.qt.common.dispatcher import Dispatcher
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab
        from wafer.plugin import installer_queue

        tab = ExtensionsTab({}, Dispatcher())
        qtbot.waitUntil(lambda: "ext1" in tab._cards, timeout=3000)
        tab._install_extension(tab._cards["ext1"])
        assert "ext1" in installer_queue.queued_names(str(ext_dir))

    def test_heavy_install_uses_no_icon_confirmation(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "wd14").mkdir(parents=True)
        (ext_dir / "wd14" / "__init__.py").write_text("")
        (ext_dir / "wd14" / "requirements.txt").write_text("some-pkg\n")
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(ext_dir),
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
            lambda folder: InstallState.NOT_INSTALLED,
        )
        from wafer.qt.common.dispatcher import Dispatcher
        from wafer.builtins.plugin_manager.extensions_tab import ExtensionsTab

        tab = ExtensionsTab({}, Dispatcher())
        qtbot.waitUntil(lambda: "wd14" in tab._cards, timeout=3000)
        card = tab._cards["wd14"]
        card.badge = ExtensionBadge.HEAVY

        captured = {}

        def fake_exec(message_box):
            captured["title"] = message_box.windowTitle()
            captured["text"] = message_box.text()
            captured["icon"] = message_box.icon()
            return QtWidgets.QMessageBox.Cancel

        monkeypatch.setattr(QtWidgets.QMessageBox, "exec", fake_exec)

        tab._install_extension(card)

        assert captured["title"] == HEAVY_INSTALL_TITLE
        assert captured["icon"] == QtWidgets.QMessageBox.NoIcon
        assert HEAVY_BADGE_TOOLTIP in captured["text"]


class TestPluginRowPanelButton:
    def test_panel_row_has_open_button(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow

        class FakePanel(PluginBase):
            NAME = "test_panel"
            DISPLAY_NAME = "Test Panel"
            PRIORITY = 1

        row = _PluginRow("panel", FakePanel, True)
        qtbot.addWidget(row)
        assert row.panel_btn is not None
        assert row.panel_btn.toolTip() == "Open Test Panel"

    def test_non_panel_row_has_no_button(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow

        class FakeGrid(BasePlugin):
            NAME = "test_grid"
            EXTENSIONS = (".g",)
            PRIORITY = 1

        row = _PluginRow("grid", FakeGrid, True)
        qtbot.addWidget(row)
        assert row.panel_btn is None

    def test_kind_badges_use_short_labels_and_fixed_width(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PLUGIN_KIND_BADGE_WIDTH, _PluginRow
        from wafer.plugin.kinds import PLUGIN_KIND_IMAGE_LOADER, PLUGIN_KIND_KEY_VALUE_PANEL, PLUGIN_KIND_PARSER
        from wafer.qt.common.dpi import dpix

        class FakePlugin(BasePlugin):
            NAME = "test_plugin"
            EXTENSIONS = ()
            PRIORITY = 1

        expected = {
            PLUGIN_KIND_IMAGE_LOADER: "Loader",
            PLUGIN_KIND_KEY_VALUE_PANEL: "Data",
            PLUGIN_KIND_PARSER: "Parser",
        }
        widths = set()
        for registry_key, label in expected.items():
            row = _PluginRow(registry_key, FakePlugin, True)
            qtbot.addWidget(row)
            badge = row.findChild(QtWidgets.QLabel, "plugin_kind_badge")
            assert badge.text() == label
            assert badge.text() != registry_key
            assert badge.minimumWidth() == dpix(_PLUGIN_KIND_BADGE_WIDTH)
            assert badge.maximumWidth() == dpix(_PLUGIN_KIND_BADGE_WIDTH)
            widths.add(badge.minimumWidth())
        assert len(widths) == 1

    def test_command_row_names_the_menu_it_fills_with_its_title_in_brackets(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow
        from wafer.qt.commands.command.menu import MenuGroup

        class Grouped(MenuGroup):
            NAME = "Widgets/Clip"
            TITLE = "Grid"

        class Plain(MenuGroup):
            NAME = "Widgets/Clip"

        class SlashedSort(PluginBase):
            NAME = "Widgets/Clip"

        texts = []
        for kind, cls in (("command", Grouped), ("command", Plain), ("sort", SlashedSort)):
            row = _PluginRow(kind, cls, True)
            qtbot.addWidget(row)
            texts.append({label.text() for label in row.findChildren(QtWidgets.QLabel)})
        assert "Widgets › Clip (Grid)" in texts[0]
        assert "Widgets › Clip" in texts[1]
        assert "Widgets/Clip" in texts[2]

    def test_row_shows_the_display_name_the_menus_show(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow

        class Pretty(PluginBase):
            NAME = "pretty_layout"
            DISPLAY_NAME = "Pretty"

        row = _PluginRow("layout", Pretty, True)
        qtbot.addWidget(row)
        texts = {label.text() for label in row.findChildren(QtWidgets.QLabel)}
        assert "Pretty" in texts
        assert "pretty_layout" not in texts

    def test_every_extension_names_its_plugins_of_one_kind_apart(self):
        from wafer.core.common.paths import get_plugin_dir
        from wafer.plugin.loader import PluginLoader
        from wafer.plugin.registry import plugin_title

        root = get_plugin_dir()
        twins = {}
        for name in sorted(os.listdir(root)):
            folder = os.path.join(root, name)
            if not os.path.isfile(os.path.join(folder, "__init__.py")):
                continue
            rows = [(kind, plugin_title(cls)) for kind, cls in PluginLoader.discover_extension(folder)]
            twins.update({(name, *row): rows.count(row) for row in rows if rows.count(row) > 1})
        assert twins == {}

    def test_panel_row_uses_name_when_no_display_name(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow

        class NoDisplayPanel(PluginBase):
            NAME = "bare_panel"
            DISPLAY_NAME = ""
            PRIORITY = 1

        row = _PluginRow("panel", NoDisplayPanel, True)
        qtbot.addWidget(row)
        assert row.panel_btn.toolTip() == "Open bare_panel"

    def test_panel_button_calls_toggle(self, qtbot, monkeypatch):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow
        from wafer.plugin.panel.handler import panel_registry

        class FakePanel(PluginBase):
            NAME = "tp"
            DISPLAY_NAME = "My Panel"
            PRIORITY = 1

        panel_registry.register(FakePanel)
        try:
            row = _PluginRow("panel", FakePanel, True)
            qtbot.addWidget(row)
            assert row.panel_btn.isEnabled()

            toggled = []
            monkeypatch.setattr(
                "wafer.builtins.plugin_manager.extensions_tab._PluginRow._toggle_panel",
                staticmethod(lambda n: toggled.append(n)),
            )
            row.panel_btn.click()
            assert toggled == ["My Panel"]
        finally:
            panel_registry._plugins.pop("tp", None)

    def test_toggle_panel_opens_by_display_name(self, monkeypatch):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow

        calls = []
        monkeypatch.setattr("wafer.builtins.commands.panel.open_panel", lambda ctx=None, name="", *, toggle=True: calls.append((name, toggle)))

        _PluginRow._toggle_panel("My Panel")

        assert calls == [("My Panel", True)]

    def test_panel_button_disabled_when_not_registered(self, qtbot):
        from wafer.builtins.plugin_manager.extensions_tab import _PluginRow

        class UnloadedPanel(PluginBase):
            NAME = "__unloaded_test_panel__"
            DISPLAY_NAME = "Unloaded"
            PRIORITY = 1

        row = _PluginRow("panel", UnloadedPanel, True)
        qtbot.addWidget(row)
        assert row.panel_btn is not None
        assert not row.panel_btn.isEnabled()


class TestOrderTab:
    def test_populate_with_plugin_lists(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugA(BasePlugin):
            NAME = "a"
            EXTENSIONS = (".a",)
            PRIORITY = 10

        class PlugB(BasePlugin):
            NAME = "b"
            EXTENSIONS = (".b",)
            PRIORITY = 20

        tab = OrderTab({"viewer": [PlugB, PlugA], "grid": [PlugA]}, {})
        qtbot.addWidget(tab)

        orders = tab.get_orders()
        assert "b" in orders["viewer"]
        assert "a" in orders["viewer"]

    def test_rows_show_display_names_and_keep_names_as_the_order(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab
        from wafer.qt.commands.command.menu import MenuGroup

        class Pretty(PluginBase):
            NAME = "pretty_layout"
            DISPLAY_NAME = "Pretty"

        class ClipCommands(MenuGroup):
            NAME = "Widgets/Clip"

        tab = OrderTab({"layout": [Pretty], "command": [ClipCommands]}, {})
        qtbot.addWidget(tab)

        texts = {key: [lst.item(i).text() for i in range(lst.count())] for key, lst in tab._lists.items()}
        assert texts["layout"] == ["\u2261  Pretty"]
        assert texts["command"] == ["\u2261  Widgets \u203a Clip"]
        assert tab.get_orders()["layout"] == ["pretty_layout"]
        assert tab.get_orders()["command"] == ["Widgets/Clip"]

    def test_order_from_settings(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugX(BasePlugin):
            NAME = "x"
            EXTENSIONS = ()
            PRIORITY = 10

        class PlugY(BasePlugin):
            NAME = "y"
            EXTENSIONS = ()
            PRIORITY = 5

        tab = OrderTab({"viewer": [PlugX, PlugY]}, {"viewer": ["y", "x"]})
        qtbot.addWidget(tab)

        assert tab.get_orders()["viewer"] == ["y", "x"]

    def test_negative_priority_sorts_after_ordered(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class Builtin(BasePlugin):
            NAME = "builtin"
            EXTENSIONS = ()
            PRIORITY = -100

        class UserPlug(BasePlugin):
            NAME = "user"
            EXTENSIONS = ()
            PRIORITY = 10

        tab = OrderTab({"viewer": [Builtin, UserPlug]}, {"viewer": ["user"]})
        qtbot.addWidget(tab)
        order = tab.get_orders()["viewer"]
        assert order[0] == "user"
        assert order[1] == "builtin"

    def test_refresh_updates_list(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugA(BasePlugin):
            NAME = "a"
            EXTENSIONS = (".a",)
            PRIORITY = 10

        class PlugB(BasePlugin):
            NAME = "b"
            EXTENSIONS = (".b",)
            PRIORITY = 20

        tab = OrderTab({"viewer": [PlugA]}, {})
        qtbot.addWidget(tab)
        assert tab.get_orders()["viewer"] == ["a"]

        tab.refresh({"viewer": [PlugB, PlugA]})
        viewer_order = tab.get_orders()["viewer"]
        assert "a" in viewer_order
        assert "b" in viewer_order
        assert len(viewer_order) == 2

    def test_multiple_registry_types(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class ViewerP(BasePlugin):
            NAME = "vp"
            EXTENSIONS = (".v",)
            PRIORITY = 10

        class FilterP(PluginBase):
            NAME = "fp"
            PRIORITY = 5

        tab = OrderTab({"viewer": [ViewerP], "filter": [FilterP]}, {})
        qtbot.addWidget(tab)
        orders = tab.get_orders()
        assert orders["viewer"] == ["vp"]
        assert orders["filter"] == ["fp"]

    def test_empty_registry_skipped(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugA(BasePlugin):
            NAME = "a"
            EXTENSIONS = ()
            PRIORITY = 10

        tab = OrderTab({"viewer": [PlugA], "filter": []}, {})
        qtbot.addWidget(tab)
        assert tab.get_orders()["viewer"] == ["a"]
        assert tab.get_orders()["filter"] == []

    def test_order_tab_display_kind_without_saved_order_keeps_card_order(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class LayoutA(BasePlugin):
            NAME = "la"
            PRIORITY = 10

        class LayoutB(BasePlugin):
            NAME = "lb"
            PRIORITY = 20

        tab = OrderTab({"layout": [LayoutA, LayoutB]}, {})
        qtbot.addWidget(tab)
        assert tab.get_orders()["layout"] == ["la", "lb"]

    def test_order_tab_display_kind_keeps_card_order_for_plugins_missing_from_saved_order(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class LayoutA(BasePlugin):
            NAME = "la"
            PRIORITY = 10

        class LayoutB(BasePlugin):
            NAME = "lb"
            PRIORITY = 20

        class LayoutC(BasePlugin):
            NAME = "lc"
            PRIORITY = 30

        tab = OrderTab({"layout": [LayoutA, LayoutB, LayoutC]}, {"layout": ["lb"]})
        qtbot.addWidget(tab)
        assert tab.get_orders()["layout"] == ["lb", "la", "lc"]

    def test_order_tab_priority_kind_without_saved_order_sorts_by_priority(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class ViewerA(BasePlugin):
            NAME = "va"
            PRIORITY = 10

        class ViewerB(BasePlugin):
            NAME = "vb"
            PRIORITY = 20

        tab = OrderTab({"viewer": [ViewerA, ViewerB]}, {})
        qtbot.addWidget(tab)
        assert tab.get_orders()["viewer"] == ["vb", "va"]

    def test_order_tab_lists_extension_command_group_sharing_builtin_folder_name(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab
        from wafer.qt.commands.command.menu import MenuGroup

        class SelectionCmd(MenuGroup):
            NAME = "Selection"

            @classmethod
            def commands(cls):
                return []

        tab = OrderTab({"command": [SelectionCmd]}, {})
        qtbot.addWidget(tab)
        assert tab.get_orders()["command"] == ["Selection"]

    def test_order_tab_merges_command_groups_with_the_same_name(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab
        from wafer.qt.commands.command.menu import MenuGroup

        class First(MenuGroup):
            NAME = "Widgets/X"

            @classmethod
            def commands(cls):
                return []

        class Second(MenuGroup):
            NAME = "Widgets/X"

            @classmethod
            def commands(cls):
                return []

        tab = OrderTab({"command": [First, Second]}, {})
        qtbot.addWidget(tab)
        assert tab.get_orders()["command"] == ["Widgets/X"]
        assert tab._plugins["command"] == [First]

    def test_saved_order_survives_revert_after_save(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugA(BasePlugin):
            NAME = "a"
            PRIORITY = 2

        class PlugB(BasePlugin):
            NAME = "b"
            PRIORITY = 1

        tab = OrderTab({"viewer": [PlugA, PlugB]}, {"viewer": ["a", "b"]})
        qtbot.addWidget(tab)
        tab._lists["viewer"].set_plugins([PlugB, PlugA])
        changed = tab.changed_orders()
        assert changed == {"viewer": ["b", "a"]}
        tab.mark_saved(changed)

        tab.revert({"viewer": [PlugA, PlugB]})

        assert tab.get_orders()["viewer"] == ["b", "a"]
        assert tab.changed_orders() == {}

    def test_refresh_keeps_unsaved_reorder_when_plugin_added(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugA(BasePlugin):
            NAME = "a"
            PRIORITY = 3

        class PlugB(BasePlugin):
            NAME = "b"
            PRIORITY = 2

        class PlugC(BasePlugin):
            NAME = "c"
            PRIORITY = 1

        tab = OrderTab({"viewer": [PlugA, PlugB]}, {"viewer": ["a", "b"]})
        qtbot.addWidget(tab)
        tab._lists["viewer"].set_plugins([PlugB, PlugA])

        tab.refresh({"viewer": [PlugA, PlugB, PlugC]})

        assert tab.get_orders()["viewer"] == ["b", "a", "c"]
        assert tab.changed_orders() == {"viewer": ["b", "a", "c"]}

    def test_unsaved_kind_discovered_in_steps_has_no_change(self, qtbot):
        from wafer.builtins.plugin_manager.viewers_tab import OrderTab

        class PlugA(BasePlugin):
            NAME = "a"
            PRIORITY = 1

        class PlugB(BasePlugin):
            NAME = "b"
            PRIORITY = 2

        tab = OrderTab({}, {})
        qtbot.addWidget(tab)
        tab.refresh({"viewer": [PlugB]})
        tab.refresh({"viewer": [PlugA, PlugB]})

        assert tab.changed_orders() == {}


class TestPluginManagerWidget:
    def test_restart_button_runs_restart_all(self, qtbot, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: "/nonexistent",
        )
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        run = MagicMock()
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.Command.run", run)
        widget = PluginManagerWidget()
        qtbot.addWidget(widget)

        qtbot.mouseClick(widget._restart_btn, QtCore.Qt.LeftButton)
        run.assert_called_once_with("win.restart_all")

    def test_retry_shows_the_restart_and_drops_the_old_reason(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        (ext_dir / "ext1").mkdir(parents=True)
        (ext_dir / "ext1" / "__init__.py").write_text("")
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: str(ext_dir))
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.get_plugin_dir", lambda: str(ext_dir))
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.resolve_install_state", lambda folder: InstallState.NOT_INSTALLED)
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget
        from wafer.plugin import failed_installs

        failed_installs.mark_failed(str(ext_dir), "ext1", "pip install failed")
        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        qtbot.waitUntil(lambda: "ext1" in dlg._ext_tab._cards, timeout=3000)
        button = dlg._ext_tab._cards["ext1"]._status_btn
        assert button.toolTip() == "pip install failed"
        assert dlg._restart_label.isHidden()

        button.click()

        assert button.toolTip() == ""
        assert not dlg._restart_label.isHidden()

    def test_has_plugin_changes_detects_enabled_diff(self, qtbot, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: "/nonexistent",
        )
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        dlg._initial_enabled_overrides = {"a": False, "b": True}
        assert not dlg._has_plugin_changes({"a": False, "b": True}, {})
        assert dlg._has_plugin_changes({"a": False, "b": True, "c": False}, {})
        assert dlg._has_plugin_changes({"a": False, "b": True}, {"grid": ["b", "a"]})

    def test_save_without_changes_writes_nothing(self, qtbot, monkeypatch):
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: "/nonexistent")
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.get_plugin_dir", lambda: "/nonexistent")
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        class PlugA(BasePlugin):
            NAME = "a"
            PRIORITY = 1

        class PlugB(BasePlugin):
            NAME = "b"
            PRIORITY = 2

        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        dlg._order_tab.refresh({"viewer": [PlugA]})
        dlg._order_tab.refresh({"viewer": [PlugA, PlugB]})
        notes = []
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.Notifier.info", staticmethod(lambda msg: notes.append(msg)))
        saved = []
        monkeypatch.setattr(dlg._collectors_tab, "save_to_dbs", lambda: saved.append("dbs"))
        monkeypatch.setattr(dlg._settings, "set_priority_order", lambda key, order: saved.append(key))

        dlg._on_save()

        assert saved == []
        assert notes == ["No changes to save"]

    def test_order_tab_lists_extension_selection_group_through_the_widget(self, qtbot, monkeypatch):
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: "/nonexistent")
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.get_plugin_dir", lambda: "/nonexistent")
        from types import SimpleNamespace

        from wafer.builtins.plugin_manager.widget import PluginManagerWidget
        from wafer.qt.commands.command.menu import MenuGroup

        class BuiltinSelection(MenuGroup):
            NAME = "Selection"

            @classmethod
            def commands(cls):
                return []

        class ExtSelection(MenuGroup):
            NAME = "Selection"

            @classmethod
            def commands(cls):
                return []

        monkeypatch.setattr("wafer.plugin.loader.get_command_registry", lambda: SimpleNamespace(list_all=lambda: [BuiltinSelection]))
        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        original = dlg._ext_tab.collect_registration_order_plugins
        monkeypatch.setattr(dlg._ext_tab, "collect_registration_order_plugins", lambda key: [ExtSelection] if key == "command" else original(key))

        dlg._sync_tabs()
        assert dlg._order_tab.get_orders()["command"] == ["Selection"]

        dlg._order_tab.revert({"command": []})
        assert dlg._order_tab.get_orders()["command"] == []
        dlg._initial_enabled_overrides = {"changed": True}
        dlg._on_revert()
        assert dlg._order_tab.get_orders()["command"] == ["Selection"]

    def test_order_tab_lists_unsaved_extensions_in_folder_name_order(self, qtbot, tmp_path, monkeypatch):
        ext_dir = tmp_path / "extensions"
        for name in ("animated", "video", "mapping", "zip"):
            (ext_dir / name).mkdir(parents=True)
            (ext_dir / name / "__init__.py").write_text("")
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: str(ext_dir))
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.get_plugin_dir", lambda: str(ext_dir))
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.resolve_install_state", lambda folder: InstallState.INSTALLED)
        from pathlib import Path
        from types import SimpleNamespace

        from wafer.builtins.plugin_manager.widget import PluginManagerWidget
        from wafer.qt.commands.command.menu import MenuGroup

        def group_of(folder):
            name = Path(folder).name
            return type(f"{name.title()}Commands", (MenuGroup,), {"NAME": f"Widgets/{name}", "DEFAULT_ENABLED": True, "commands": classmethod(lambda cls: [])})

        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension", staticmethod(lambda folder: [("command", group_of(folder))]))
        monkeypatch.setattr("wafer.plugin.loader.get_command_registry", lambda: SimpleNamespace(list_all=lambda: []))
        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        qtbot.waitUntil(lambda: dlg._ext_tab.is_ready() and len(dlg._ext_tab._cards) == 4, timeout=5000)

        assert list(dlg._ext_tab._cards) == ["animated", "video", "mapping", "zip"]
        assert dlg._order_tab.get_orders()["command"] == ["Widgets/animated", "Widgets/mapping", "Widgets/video", "Widgets/zip"]

    def test_send_delete_dispatches_to_node(self, qtbot, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: "/nonexistent",
        )
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        mock_node = MagicMock()
        from wafer.qt.commands.binding.instance_registry import InstanceRegistry

        monkeypatch.setattr(InstanceRegistry.instance(), "resolve_node", lambda: mock_node)
        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        dlg._send_delete([("db1", "exif")], True)
        mock_node.send_reliable.assert_called_once_with(
            "recollect",
            {"mode": "reset", "collector": "exif", "sources": None, "prefixes": None, "keys": None, "delete": True, "re_collect": True},
            dst="indexer",
            db="db1",
        )

    def test_restart_label_hidden_when_no_pending(self, qtbot, monkeypatch):
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: "/nonexistent",
        )
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.widget.get_plugin_dir",
            lambda: "/nonexistent",
        )
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        dlg = PluginManagerWidget()
        qtbot.addWidget(dlg)
        assert dlg._restart_label.isHidden()

    def test_restart_label_shows_scope(self, qtbot, monkeypatch, tmp_path):
        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir",
            lambda: str(tmp_path),
        )
        from wafer.plugin.installer import RestartScope
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        texts = set()
        for scope in (RestartScope.VIEWER, RestartScope.TRAY, RestartScope.ALL):
            monkeypatch.setattr(
                "wafer.builtins.plugin_manager.widget.PluginSettings.needs_restart",
                lambda self, d, scope=scope: scope,
            )
            dlg = PluginManagerWidget()
            qtbot.addWidget(dlg)
            assert not dlg._restart_label.isHidden()
            texts.add(dlg._restart_label.text())
        assert len(texts) == 3


def _make_extensions(tmp_path, monkeypatch, count):
    ext_dir = tmp_path / "extensions"
    for i in range(count):
        folder = ext_dir / f"ext_{i:02d}"
        folder.mkdir(parents=True)
        (folder / "__init__.py").write_text("")
    monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: str(ext_dir))
    monkeypatch.setattr(
        "wafer.builtins.plugin_manager.extensions_tab.resolve_install_state",
        lambda folder: InstallState.NOT_INSTALLED,
    )
    return ext_dir


class TestEnterKeyInStandaloneDialog:
    def test_enter_in_standalone_dialog_saves_instead_of_restarting(self, qtbot, monkeypatch):
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.get_plugin_dir", lambda: "/nonexistent")
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        run = MagicMock()
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.Command.run", run)
        saved = []
        monkeypatch.setattr(PluginManagerWidget, "_on_save", lambda self: saved.append(True))

        dlg = QtWidgets.QDialog()
        layout = QtWidgets.QVBoxLayout(dlg)
        content = PluginManagerWidget()
        layout.addWidget(content)
        qtbot.addWidget(dlg)
        dlg.show()
        qtbot.waitExposed(dlg)

        focus = dlg.focusWidget()
        qtbot.keyClick(focus or dlg, QtCore.Qt.Key_Return)

        assert saved == [True]
        run.assert_not_called()


class TestExtensionCardChunks:
    @staticmethod
    def _hold_timers(monkeypatch):
        class Held(list):
            release = False

        pending = Held()
        real = QtCore.QTimer.singleShot

        def single_shot(ms, fn):
            if pending.release:
                real(ms, fn)
            else:
                pending.append(fn)

        monkeypatch.setattr(QtCore.QTimer, "singleShot", staticmethod(single_shot))
        return pending

    @staticmethod
    def _first_batch(qtbot, tab, pending):
        qtbot.waitUntil(lambda: len(tab._cards) > 0 and bool(pending), timeout=3000)

    def test_extension_cards_are_built_in_chunks(self, qtbot, tmp_path, monkeypatch):
        from wafer.builtins.plugin_manager import extensions_tab
        from wafer.qt.common.dispatcher import Dispatcher

        _make_extensions(tmp_path, monkeypatch, 11)
        pending = self._hold_timers(monkeypatch)
        tab = extensions_tab.ExtensionsTab({}, Dispatcher())
        qtbot.addWidget(tab)
        self._first_batch(qtbot, tab, pending)
        assert len(tab._cards) == extensions_tab.EXTENSION_CARDS_PER_TICK
        pending.release = True
        while pending:
            pending.pop(0)()
        qtbot.waitUntil(lambda: len(tab._cards) == 11, timeout=3000)

    def test_closing_while_cards_are_being_built_does_not_crash(self, qtbot, tmp_path, monkeypatch):
        from wafer.builtins.plugin_manager import extensions_tab
        from wafer.qt.common.dispatcher import Dispatcher

        _make_extensions(tmp_path, monkeypatch, 11)
        pending = self._hold_timers(monkeypatch)
        tab = extensions_tab.ExtensionsTab({}, Dispatcher())
        self._first_batch(qtbot, tab, pending)
        tab.close()
        tab.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        pending.release = True
        while pending:
            pending.pop(0)()

    def test_rebuilding_while_cards_are_being_built_does_not_duplicate(self, qtbot, tmp_path, monkeypatch):
        from wafer.builtins.plugin_manager import extensions_tab
        from wafer.qt.common.dispatcher import Dispatcher

        _make_extensions(tmp_path, monkeypatch, 11)
        pending = self._hold_timers(monkeypatch)
        tab = extensions_tab.ExtensionsTab({}, Dispatcher())
        qtbot.addWidget(tab)
        self._first_batch(qtbot, tab, pending)
        stale = list(pending)
        pending.clear()
        tab._scan_extensions()
        qtbot.waitUntil(lambda: bool(pending), timeout=3000)
        pending.release = True
        current = list(pending)
        pending.clear()
        for fn in stale + current:
            fn()
        qtbot.waitUntil(lambda: len(tab._cards) == 11, timeout=3000)
        in_layout = [tab._cards_layout.itemAt(i).widget() for i in range(tab._cards_layout.count())]
        assert len([w for w in in_layout if isinstance(w, extensions_tab._ExtensionCard)]) == 11


class TestSaveBeforeCardsAreBuilt:
    def test_enter_on_extension_checkbox_saves_instead_of_restarting(self, qtbot, tmp_path, monkeypatch):
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        _make_extensions(tmp_path, monkeypatch, 1)
        monkeypatch.setattr("wafer.builtins.plugin_manager.extensions_tab.resolve_install_state", lambda folder: InstallState.INSTALLED)

        class FP(BasePlugin):
            NAME = "fp"
            EXTENSIONS = (".fp",)
            PRIORITY = 1

        monkeypatch.setattr(
            "wafer.builtins.plugin_manager.extensions_tab.PluginLoader.discover_extension",
            staticmethod(lambda folder: [("grid", FP)]),
        )
        run = MagicMock()
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.Command.run", run)
        saved = []
        monkeypatch.setattr(PluginManagerWidget, "_on_save", lambda self: saved.append(True))
        dlg = QtWidgets.QDialog()
        layout = QtWidgets.QVBoxLayout(dlg)
        content = PluginManagerWidget()
        layout.addWidget(content)
        qtbot.addWidget(dlg)
        dlg.show()
        qtbot.waitExposed(dlg)
        qtbot.waitUntil(lambda: content._ext_tab.is_ready() and bool(content._ext_tab._cards["ext_00"]._rows), timeout=3000)
        checkbox = content._ext_tab._cards["ext_00"]._rows[0][0].checkbox
        checkbox.setFocus()
        qtbot.keyClick(checkbox, QtCore.Qt.Key_Return)
        assert saved == [True]
        run.assert_not_called()

    def test_save_before_cards_are_built_keeps_existing_overrides(self, qtbot, tmp_path, monkeypatch):
        from wafer.builtins.plugin_manager.widget import PluginManagerWidget

        _make_extensions(tmp_path, monkeypatch, 11)
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.get_plugin_dir", lambda: str(tmp_path / "extensions"))
        held = TestExtensionCardChunks._hold_timers(monkeypatch)
        widget = PluginManagerWidget()
        qtbot.addWidget(widget)
        widget._settings.set_enabled_overrides({"grid:Later": False})
        widget._ext_tab._enabled_overrides = {"grid:Later": False}
        widget._initial_enabled_overrides = {"grid:Later": False}
        widget._settings.set_active_folders(["ext_10"])
        qtbot.waitUntil(lambda: len(widget._ext_tab._cards) > 0 and bool(held), timeout=3000)
        assert len(widget._ext_tab._cards) < 11
        assert not widget._ext_tab.is_ready()

        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.ask_restart_all", lambda *a, **k: None)
        notes = []
        monkeypatch.setattr("wafer.builtins.plugin_manager.widget.Notifier.info", staticmethod(lambda msg: notes.append(msg)))
        widget._on_save()

        assert widget._settings.enabled_overrides() == {"grid:Later": False}
        assert widget._settings.active_folders() == ["ext_10"]
        assert widget._ext_tab.collect_enabled_overrides() == {"grid:Later": False}
        assert widget._ext_tab.active_folder_names(["ext_10"]) == ["ext_10"]
        held.release = True
