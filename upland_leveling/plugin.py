# -*- coding: utf-8 -*-
import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QMenu
from qgis.core import (QgsApplication, QgsProcessingProvider, QgsProject,
                       QgsRasterLayer, QgsVectorLayer)

from .algs.common import color_file
from .algs.survey import GridSurvey, Stakeout, CheckFinished
from .algs.upland import UplandDiagnose, UplandDesign

HERE = os.path.dirname(__file__)
ICON = os.path.join(HERE, "icon.svg")
TITLE = "Upland Drainage and Leveling"
PROVIDER = "uplandleveling"
TILE_DRAINAGE_MENU = "&Tile Drainage"  # submenu shared by the QGIS_Tools drainage plugins
ALGS = [GridSurvey, UplandDiagnose, UplandDesign,
        Stakeout, CheckFinished]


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


class LevelingPlugin:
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
        group = None
        for a in ALGS:
            alg = a()
            if group is not None and alg.group() != group:
                self.menu.addSeparator()
            group = alg.group()
            act = self.menu.addAction("%s: %s" % (group[3:], alg.displayName()))
            act.triggered.connect(
                lambda _=False, n=alg.name(): self.open(n))
        self.menu.addSeparator()
        act = self.menu.addAction("Load practice field")
        act.triggered.connect(lambda _=False: self.demo())
        self.iface.pluginMenu().addMenu(self.menu)
        entry = self.menu.menuAction()       # the same submenu in each place
        self.iface.addPluginToRasterMenu(TILE_DRAINAGE_MENU, entry)
        self.iface.addPluginToVectorMenu(TILE_DRAINAGE_MENU, entry)

    def unload(self):
        if self.menu is not None:
            entry = self.menu.menuAction()
            self.iface.removePluginRasterMenu(TILE_DRAINAGE_MENU, entry)
            self.iface.removePluginVectorMenu(TILE_DRAINAGE_MENU, entry)
            self.iface.pluginMenu().removeAction(self.menu.menuAction())
            self.menu.deleteLater()
            self.menu = None
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    def open(self, name):
        import processing
        processing.execAlgorithmDialog(PROVIDER + ":" + name)

    def demo(self):
        base = os.path.join(HERE, "demo", "upland")
        layers = [QgsRasterLayer(base + "_dem.tif", "Practice DEM")]
        for n in ['field', 'ditch', 'survey_points']:
            layers.append(QgsVectorLayer(
                "%s.gpkg|layername=%s" % (base, n),
                "Practice " + n.replace("_", " "), "ogr"))
        color_file(layers[0], base + "_dem.tif")
        QgsProject.instance().addMapLayers(layers)
        self.iface.setActiveLayer(layers[0])
        self.iface.zoomToActiveLayer()
