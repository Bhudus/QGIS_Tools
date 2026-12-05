import os

from qgis.core import QgsApplication
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .provider import ExistingTileProvider

TILE_DRAINAGE_MENU = "&Tile Drainage"  # submenu shared by the QGIS_Tools drainage plugins
PLUGIN_MENU = "&Existing Tile Finder"
TOOLS = [("existingtile:findtilelines", "Find existing tile lines in imagery…"),
         ("existingtile:downloadnaip", "Download NAIP imagery…"),
         ("existingtile:placescan", "Place a scanned tile map…"),
         ("existingtile:fitscan", "Fit a scanned tile map to links…"),
         ("existingtile:tracescan", "Trace tile lines on a scanned map…")]


class ExistingTilePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.actions = []

    def initProcessing(self):
        if self.provider is None:
            self.provider = ExistingTileProvider()
            QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        icon = QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))
        for i, (alg, label) in enumerate(TOOLS):
            a = QAction(icon, label, self.iface.mainWindow())
            a.triggered.connect(lambda checked=False, x=alg: self.run(x))
            self.iface.addPluginToMenu(PLUGIN_MENU, a)
            if i == 0:
                self.iface.addPluginToRasterMenu(TILE_DRAINAGE_MENU, a)
                self.iface.addToolBarIcon(a)
            self.actions.append(a)

    def unload(self):
        for i, a in enumerate(self.actions):
            self.iface.removePluginMenu(PLUGIN_MENU, a)
            if i == 0:
                self.iface.removePluginRasterMenu(TILE_DRAINAGE_MENU, a)
                self.iface.removeToolBarIcon(a)
        self.actions = []
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    def run(self, alg):
        import processing
        processing.execAlgorithmDialog(alg, {})
