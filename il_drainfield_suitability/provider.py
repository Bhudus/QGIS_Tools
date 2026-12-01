# -*- coding: utf-8 -*-
import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithm import SeepageBedSuitability


class SeepageProvider(QgsProcessingProvider):

    def loadAlgorithms(self):
        self.addAlgorithm(SeepageBedSuitability())

    def id(self):
        return "ilseepage"

    def name(self):
        return "Illinois drainfield suitability"

    def icon(self):
        path = os.path.join(os.path.dirname(__file__), "icon.png")
        return QIcon(path) if os.path.exists(path) else QgsProcessingProvider.icon(self)
