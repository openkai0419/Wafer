from PySide6 import QtWidgets, QtCore
from ...qt.common.dpi import dpix
from ...qt.theme import ThemeManager
from ...core.lang.manager import t
from ...plugin.registry import order_plugins
from ...plugin.kinds import DISPLAY_ORDER_PLUGIN_KIND_KEYS, ORDERABLE_PLUGIN_KIND_KEYS, PLUGIN_KIND_COMMAND, PRIORITY_PLUGIN_KIND_KEYS, plugin_kind_label


class _ReorderList(QtWidgets.QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.setDefaultDropAction(QtCore.Qt.MoveAction)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.setMinimumHeight(dpix(80))

        hint_style = f"color: {ThemeManager.instance().palette.text_muted}; font-size: {dpix(10)}px; font-weight: bold; background: transparent;"
        self._high_hint = QtWidgets.QLabel("\u25b2 High", self)
        self._high_hint.setStyleSheet(hint_style)
        self._high_hint.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self._low_hint = QtWidgets.QLabel("\u25bc Low", self)
        self._low_hint.setStyleSheet(hint_style)
        self._low_hint.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        m = dpix(6)
        vp = self.viewport().geometry()
        self._high_hint.adjustSize()
        self._low_hint.adjustSize()
        self._high_hint.move(vp.right() - self._high_hint.width() - m, vp.top() + m)
        self._low_hint.move(vp.right() - self._low_hint.width() - m, vp.bottom() - self._low_hint.height() - m)

    def set_plugins(self, plugins: list[type]):
        self.clear()
        for cls in plugins:
            ext_str = ", ".join(cls.EXTENSIONS) if getattr(cls, "EXTENSIONS", None) else ""
            text = f"\u2261  {cls.display_name()}"
            if ext_str:
                text += f"    {ext_str}"
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.UserRole, cls.NAME)
            self.addItem(item)

    def get_order(self) -> list[str]:
        return [self.item(i).data(QtCore.Qt.UserRole) for i in range(self.count())]


REGISTRY_KEYS = list(ORDERABLE_PLUGIN_KIND_KEYS)

_PRIORITY_KEYS = PRIORITY_PLUGIN_KIND_KEYS


class OrderTab(QtWidgets.QWidget):
    @staticmethod
    def _prepare_plugins(key: str, plugins: list[type]) -> list[type]:
        if key != PLUGIN_KIND_COMMAND:
            return plugins
        first_by_name: dict[str, type] = {}
        for cls in plugins:
            first_by_name.setdefault(cls.NAME, cls)
        return list(first_by_name.values())

    def __init__(self, registry_data: dict[str, list[type]], saved_orders: dict[str, list[str]], parent=None):
        super().__init__(parent)
        self._lists: dict[str, _ReorderList] = {}
        self._labels: dict[str, QtWidgets.QLabel] = {}
        self._plugins: dict[str, list[type]] = {}
        self._saved_orders: dict[str, list[str]] = {k: list(v) for k, v in saved_orders.items()}

        self._main_layout = QtWidgets.QVBoxLayout(self)
        self._main_layout.setSpacing(dpix(8))

        desc = QtWidgets.QLabel(t("Drag to reorder · higher = preferred"))
        desc.setStyleSheet(f"color: {ThemeManager.instance().palette.text_muted}; font-size: {dpix(10)}px;")
        self._main_layout.addWidget(desc)

        for key in REGISTRY_KEYS:
            self._add_section(key)
        self.revert(registry_data)

    def _add_section(self, key: str):
        suffix = "Priority" if key in _PRIORITY_KEYS else "Order"
        label = QtWidgets.QLabel(f"{plugin_kind_label(key)} {suffix}")
        label.setObjectName("section_header")
        self._labels[key] = label
        self._main_layout.addWidget(label)
        reorder_list = _ReorderList()
        self._lists[key] = reorder_list
        self._main_layout.addWidget(reorder_list, 1)

    @staticmethod
    def _sorted_by_order(key: str, plugins: list[type], order: list[str]) -> list[type]:
        return order_plugins(plugins, order, display_order=key in DISPLAY_ORDER_PLUGIN_KIND_KEYS, is_builtin=lambda cls: False)

    def _show_plugins(self, registry_data: dict[str, list[type]], orders: dict[str, list[str]]):
        for key in REGISTRY_KEYS:
            plugins = self._prepare_plugins(key, registry_data.get(key, []))
            self._plugins[key] = plugins
            reorder_list = self._lists[key]
            if not plugins:
                reorder_list.clear()
                reorder_list.hide()
                self._labels[key].hide()
                continue
            reorder_list.show()
            self._labels[key].show()
            reorder_list.set_plugins(self._sorted_by_order(key, plugins, orders.get(key, [])))

    def refresh(self, registry_data: dict[str, list[type]]):
        orders = {}
        for key in REGISTRY_KEYS:
            current = self._lists[key].get_order()
            orders[key] = current if current != self.saved_order(key) else self._saved_orders.get(key, [])
        self._show_plugins(registry_data, orders)

    def revert(self, registry_data: dict[str, list[type]]):
        self._show_plugins(registry_data, self._saved_orders)

    def saved_order(self, key: str) -> list[str]:
        return [c.NAME for c in self._sorted_by_order(key, self._plugins.get(key, []), self._saved_orders.get(key, []))]

    def get_orders(self) -> dict[str, list[str]]:
        return {key: lst.get_order() for key, lst in self._lists.items()}

    def changed_orders(self) -> dict[str, list[str]]:
        return {key: order for key, order in self.get_orders().items() if order != self.saved_order(key)}

    def mark_saved(self, orders: dict[str, list[str]]):
        self._saved_orders.update({key: list(order) for key, order in orders.items()})
