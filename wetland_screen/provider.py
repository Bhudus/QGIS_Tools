import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import WetlandScreenAlgorithm


class WetlandScreenProvider(QgsProcessingProvider):
    def id(self):
        return "wetlandscreen"

    def name(self):
        return "Wetland screen"

    def longName(self):
        return "Wetland and compliance screen"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def loadAlgorithms(self):
        self.addAlgorithm(WetlandScreenAlgorithm())
