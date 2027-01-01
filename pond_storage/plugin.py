# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QMenu
from qgis.core import QgsApplication, QgsProcessingProvider

from .algs.tools import BundStorage, DugPond, Lasting

HERE = os.path.dirname(__file__)
ICON = os.path.join(HERE, "icon.svg")
TITLE = "Pond and Bund Storage"
PROVIDER = "pondstorage"
ALGS = [BundStorage, DugPond, Lasting]


class Provider(QgsProcessingProvider):
    def id(self):
        return PROVIDER

    def name(self):
        return TITLE

    def icon(self):
        return QIcon(ICON)

    def loadAlgorithms(self):
        for a in ALGS:
            self.addAlgorithm(a())


class PondPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.menu = None

    def initProcessing(self):
        self.provider = Provider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        self.menu = QMenu(TITLE)
        self.menu.setIcon(QIcon(ICON))
        for a in ALGS:
            act = self.menu.addAction(a.TITLE + "…")
            act.triggered.connect(lambda _=False, n=a.NAME: self.open(n))
        self.menu.addSeparator()
        demo = os.path.join(HERE, "demo")
        act = self.menu.addAction("Try tool 1 on practice data (made up)…")
        act.triggered.connect(lambda _=False: self.open("bund_storage", {"DEM": os.path.join(demo, "practice_valley.tif"), "BUND": os.path.join(demo, "practice_bund.gpkg")}))
        act = self.menu.addAction("Try tool 3 on practice data (made up)…")
        act.triggered.connect(lambda _=False: self.open("lasting", {
            "CURVE": os.path.join(demo, "practice_storage.csv"), "WEATHER": os.path.join(demo, "practice_weather.csv"),
            "HA": 5}))
        self.iface.pluginMenu().addMenu(self.menu)

    def unload(self):
        if self.menu is not None:
            self.iface.pluginMenu().removeAction(self.menu.menuAction())
            self.menu.deleteLater()
            self.menu = None
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    def open(self, name, params=None):
        import processing
        processing.execAlgorithmDialog(PROVIDER + ":" + name, params or {})
