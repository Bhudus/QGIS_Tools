# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtGui import QIcon
from qgis.core import QgsProcessingProvider

from .flownet_algorithm import FlowNetAlgorithm


class FlowNetProvider(QgsProcessingProvider):
    def loadAlgorithms(self):
        self.addAlgorithm(FlowNetAlgorithm())

    def id(self):
        return 'flownet'

    def name(self):
        return 'Flow net'

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), 'icon.svg'))

    def longName(self):
        return self.name()
