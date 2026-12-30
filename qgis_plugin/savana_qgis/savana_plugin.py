"""Savana QGIS plugin: toolbar, menu and three dock panels.

- Setup: Python environment, Earth Engine project and sign-in, study folder.
- Workflow: the numbered steps of each theme, built from savana's registry.
- AI assistant: GeoAgent with the savana tools.

Docks are created on first use and reused (as in the GeoAI and OpenGeoAgent plugins).
"""

from __future__ import annotations

import importlib
import os

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import QAction, QMenu, QToolBar

TOOLBAR_OBJECT_NAME = "SavanaToolbar"
MENU_TITLE = "&Savana"
PACKAGE = __package__
DOCS_URL = "https://desmond-lartey.github.io/savana"

# key, title, icon file in icons/ (or ""), fallback QGIS icon, module, class
PANELS = [
    ("setup", "Setup (environment, Earth Engine, study folder)", "",
     ":/images/themes/default/mActionOptions.svg", "dialogs.setup_panel", "SetupDockWidget"),
    ("workflow", "Workflow (themes and steps)", "icon.png",
     ":/images/themes/default/mIconRaster.svg", "dialogs.workflow_panel", "WorkflowDockWidget"),
    ("assistant", "AI assistant", "",
     ":/images/themes/default/mActionHelpContents.svg", "dialogs.assistant_panel", "AssistantDockWidget"),
]


class SavanaPlugin:
    """QGIS plugin entry class."""

    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.actions: list = []
        self.menu = None
        self.toolbar = None
        self._docks: dict = {}
        self._dock_actions: dict = {}

    def _icon(self, filename: str, fallback: str) -> QIcon:
        path = os.path.join(self.plugin_dir, "icons", filename)
        return QIcon(path) if filename and os.path.exists(path) else QIcon(fallback)

    def _action(self, icon, text, callback, checkable=False, toolbar=True):
        action = QAction(icon, text, self.iface.mainWindow())
        try:
            action.setMenuRole(QAction.MenuRole.NoRole)
        except AttributeError:
            action.setMenuRole(QAction.NoRole)
        action.triggered.connect(callback)
        action.setCheckable(checkable)
        if toolbar:
            self.toolbar.addAction(action)
        self.menu.addAction(action)
        self.actions.append(action)
        return action

    def initGui(self):  # noqa: N802
        self.menu = QMenu(MENU_TITLE)
        self.iface.mainWindow().menuBar().addMenu(self.menu)
        self.toolbar = QToolBar("Savana Toolbar")
        self.toolbar.setObjectName(TOOLBAR_OBJECT_NAME)
        self.iface.addToolBar(self.toolbar)
        for key, title, icon_file, fallback, _mod, _cls in PANELS:
            self._dock_actions[key] = self._action(self._icon(icon_file, fallback), title,
                                                   lambda checked, k=key: self._toggle(k), checkable=True)
        self.menu.addSeparator()
        self._action(QIcon(":/images/themes/default/mActionHelpContents.svg"), "Documentation and methods",
                     lambda: QDesktopServices.openUrl(QUrl(DOCS_URL)), toolbar=False)

    def unload(self):
        for dock in self._docks.values():
            try:
                self.iface.removeDockWidget(dock)
                dock.deleteLater()
            except Exception:  # noqa: BLE001
                pass
        self._docks.clear()
        for action in self.actions:
            try:
                self.toolbar.removeAction(action)
                self.menu.removeAction(action)
            except Exception:  # noqa: BLE001
                pass
        self.actions.clear()
        if self.toolbar is not None:
            self.toolbar.deleteLater()
            self.toolbar = None
        if self.menu is not None:
            self.menu.deleteLater()
            self.menu = None

    def _toggle(self, key):
        dock = self._docks.get(key)
        if dock is None:
            _k, _t, _i, _f, mod, cls = next(p for p in PANELS if p[0] == key)
            dock = getattr(importlib.import_module(f".{mod}", PACKAGE), cls)(self.iface)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
            self._docks[key] = dock
            dock.visibilityChanged.connect(lambda visible, k=key: self._dock_actions[k].setChecked(visible))
        dock.setVisible(self._dock_actions[key].isChecked())
