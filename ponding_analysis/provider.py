import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import PondingAnalysisAlgorithm


class PondingAnalysisProvider(QgsProcessingProvider):
    def id(self):
        return "pondinganalysis"

    def name(self):
        return "Ponding Analysis"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def loadAlgorithms(self):
        self.addAlgorithm(PondingAnalysisAlgorithm())
