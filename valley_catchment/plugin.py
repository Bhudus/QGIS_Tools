# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QMenu
from qgis.core import QgsApplication, QgsProcessingProvider

from .algs.tools import Catchment, DesignFlow, GetElevation

HERE = os.path.dirname(__file__)
ICON = os.path.join(HERE, "icon.svg")
TITLE = "Valley Catchment and Design Flow"
PROVIDER = "valleycatchment"
ALGS = [GetElevation, Catchment, DesignFlow]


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


class ValleyPlugin:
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
        act = self.menu.addAction("Try tool 2 on a practice valley (made up)…")
        act.triggered.connect(lambda _=False: self.open("catchment", {
            "DEM": os.path.join(demo, "practice_valley.tif"), "OUTLET": "796485,898475 [EPSG:32628]",
            "NAME": "Practice valley, made up"}))
        act = self.menu.addAction("Try tool 3 on a practice valley (made up)…")
        act.triggered.connect(lambda _=False: self.open("design_flow", {
            "SITE": os.path.join(demo, "practice_site.json"), "STORMS": os.path.join(demo, "practice_storms.csv"),
            "MONTHS": os.path.join(demo, "practice_months.csv")}))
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
