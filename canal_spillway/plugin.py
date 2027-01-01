# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QMenu
from qgis.core import QgsApplication, QgsProcessingProvider

from .algs.tools import SizeCanals, SizeCulvert, SizeSpillway

HERE = os.path.dirname(__file__)
ICON = os.path.join(HERE, "icon.svg")
TITLE = "Canal and Spillway Sizing"
PROVIDER = "canalspillway"
ALGS = [SizeCanals, SizeSpillway, SizeCulvert]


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


class CanalPlugin:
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
        act.triggered.connect(lambda _=False: self.open("size_canals", {
            "CANALS": os.path.join(demo, "practice.gpkg") + "|layername=canals", "AREA": os.path.join(demo, "practice.gpkg") + "|layername=swamp"}))
        act = self.menu.addAction("Try tool 2 on practice data (made up)…")
        act.triggered.connect(lambda _=False: self.open("size_spillway", {"SITE": os.path.join(demo, "practice_site.json")}))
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
