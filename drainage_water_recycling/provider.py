import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import DrainageWaterRecyclingAlgorithm


class DrainageWaterRecyclingProvider(QgsProcessingProvider):
    def id(self):
        return "drainagewaterrecycling"

    def name(self):
        return "Drainage water recycling"

    def longName(self):
        return "Drainage water recycling"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def loadAlgorithms(self):
        self.addAlgorithm(DrainageWaterRecyclingAlgorithm())
