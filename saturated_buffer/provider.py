import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import SaturatedBufferAlgorithm


class SaturatedBufferProvider(QgsProcessingProvider):
    def id(self):
        return "saturatedbuffer"

    def name(self):
        return "Saturated buffers"

    def longName(self):
        return "Saturated buffers"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))

    def loadAlgorithms(self):
        self.addAlgorithm(SaturatedBufferAlgorithm())
