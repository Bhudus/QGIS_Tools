import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import SepticSoilAlgorithm


class SepticSoilProvider(QgsProcessingProvider):
    def loadAlgorithms(self):
        self.addAlgorithm(SepticSoilAlgorithm())

    def id(self):
        return "ssurgosepticsoil"

    def name(self):
        return "SSURGO septic soil map"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))
