# -*- coding: utf-8 -*-
import os

from qgis.core import QgsApplication
from qgis.PyQt.QtGui import QIcon

try:
    from qgis.PyQt.QtGui import QAction  # Qt6
except ImportError:
    from qgis.PyQt.QtWidgets import QAction  # Qt5

from .provider import SeepageProvider

TILE_DRAINAGE_MENU = "&Tile Drainage"  # submenu shared by the QGIS_Tools drainage plugins
MENU = "&Illinois Drainfield Suitability"
ALG_ID = "ilseepage:seepagebedsuitability"


class SeepageSuitabilityPlugin(object):

    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.action = None

    def initProcessing(self):
        # QGIS calls this itself because metadata.txt has hasProcessingProvider=yes.
        # Guard so a second call can't register a duplicate provider (QGIS would
        # reject and delete it, leaving a dead reference behind).
        if self.provider is not None:
            return
        registry = QgsApplication.processingRegistry()
        stale = registry.providerById("ilseepage")
        if stale is not None:
            try:
                registry.removeProvider(stale)  # left over from an earlier version
            except RuntimeError:
                pass
        provider = SeepageProvider()
        if registry.addProvider(provider):
            self.provider = provider

    def initGui(self):
        self.initProcessing()
        icon = QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))
        self.action = QAction(icon, "Illinois Drainfield Suitability…", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToVectorMenu(TILE_DRAINAGE_MENU, self.action)
        self.iface.addPluginToVectorMenu(MENU, self.action)

    def unload(self):
        if self.action is not None:
            for menu in (TILE_DRAINAGE_MENU, MENU):
                try:
                    self.iface.removePluginVectorMenu(menu, self.action)
                except RuntimeError:
                    pass
            self.action = None
        if self.provider is not None:
            try:
                QgsApplication.processingRegistry().removeProvider(self.provider)
            except RuntimeError:
                pass  # already deleted by QGIS
            self.provider = None

    def run(self, _checked=False):
        import processing
        processing.execAlgorithmDialog(ALG_ID, {})
