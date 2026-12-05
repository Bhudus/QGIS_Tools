import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithms import DownloadNaip, FindTileLines, FitScan, PlaceScan, TraceScan


class ExistingTileProvider(QgsProcessingProvider):
    def id(self):
        return "existingtile"

    def name(self):
        return "Existing tile finder"

    def longName(self):
        return "Existing tile finder: imagery and scanned tile maps"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def loadAlgorithms(self):
        for a in (DownloadNaip(), FindTileLines(), PlaceScan(), FitScan(), TraceScan()):
            self.addAlgorithm(a)
