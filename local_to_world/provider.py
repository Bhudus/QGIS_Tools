import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import LocalToWorldAlgorithm


class LocalToWorldProvider(QgsProcessingProvider):
    def id(self):
        return "localtoworld"

    def name(self):
        return "Local to world coordinates"

    def longName(self):
        return "Local to world coordinates"

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.svg"))

    def loadAlgorithms(self):
        self.addAlgorithm(LocalToWorldAlgorithm())
