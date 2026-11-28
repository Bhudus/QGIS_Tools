"""Main plugin class for Tile Angle."""
import os

from qgis.core import Qgis, QgsApplication
from qgis.PyQt.QtGui import QIcon, QGuiApplication
from qgis.PyQt.QtWidgets import QAction

from .angle_tool import LineAngleMapTool
from .provider import LineAngleProvider
from .two_point_tool import TwoPointAngleMapTool

TILE_DRAINAGE_MENU = "&Tile Drainage"  # submenu shared by the QGIS_Tools drainage plugins

MENU = "&Tile Angle"


class LineAnglePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.plugin_dir = os.path.dirname(__file__)
        self.action = None
        self.tool = None
        self.two_point_action = None
        self.two_point_tool = None
        self.provider = None

    def initProcessing(self):
        if self.provider is None:
            self.provider = LineAngleProvider()
            QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()

        # Tool 1: click an existing line segment
        self.action = QAction(
            QIcon(os.path.join(self.plugin_dir, "icon.png")),
            "Tile Angle – Pick Segment", self.iface.mainWindow(),
        )
        self.action.setCheckable(True)
        self.action.setToolTip(
            "Tile Angle: click a line segment to get its azimuth (degrees clockwise "
            "from north) and lateral direction (0-180) for Tile Drainage Layout"
        )
        self.action.triggered.connect(self.activate)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu(MENU, self.action)
        self.iface.addPluginToVectorMenu(TILE_DRAINAGE_MENU, self.action)

        self.tool = LineAngleMapTool(self.canvas)
        self.tool.setAction(self.action)
        self.tool.angleMeasured.connect(self.show_angle)
        self.tool.message.connect(self.show_warning)

        # Tool 2: click two points
        self.two_point_action = QAction(
            QIcon(os.path.join(self.plugin_dir, "icon_two_points.png")),
            "Tile Angle – Two Points", self.iface.mainWindow(),
        )
        self.two_point_action.setCheckable(True)
        self.two_point_action.setToolTip(
            "Tile Angle: click a start point and an end point to get the azimuth and "
            "lateral direction of the line between them (snapping supported)"
        )
        self.two_point_action.triggered.connect(self.activate_two_point)
        self.iface.addToolBarIcon(self.two_point_action)
        self.iface.addPluginToMenu(MENU, self.two_point_action)
        self.iface.addPluginToVectorMenu(TILE_DRAINAGE_MENU, self.two_point_action)

        self.two_point_tool = TwoPointAngleMapTool(self.canvas)
        self.two_point_tool.setAction(self.two_point_action)
        self.two_point_tool.angleMeasured.connect(self.show_two_point_angle)
        self.two_point_tool.liveAngle.connect(self.show_live_angle)
        self.two_point_tool.message.connect(self.show_info)

    def unload(self):
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
        for tool in (self.tool, self.two_point_tool):
            if tool is not None and self.canvas.mapTool() is tool:
                self.canvas.unsetMapTool(tool)
        for action in (self.action, self.two_point_action):
            if action is not None:
                self.iface.removePluginMenu(MENU, action)
                self.iface.removePluginVectorMenu(TILE_DRAINAGE_MENU, action)
                self.iface.removeToolBarIcon(action)
        self.iface.mainWindow().statusBar().clearMessage()
        self.tool = self.two_point_tool = None
        self.action = self.two_point_action = None

    # ------------------------------------------------------------- activation
    def activate(self, checked=True):
        self.canvas.setMapTool(self.tool)
        self.iface.messageBar().pushMessage(
            "Tile Angle", "Click on a line segment to measure its direction.",
            level=Qgis.Info, duration=4,
        )

    def activate_two_point(self, checked=True):
        self.canvas.setMapTool(self.two_point_tool)
        self.iface.messageBar().pushMessage(
            "Tile Angle",
            "Click the start point, then the end point. Right-click or Esc cancels.",
            level=Qgis.Info, duration=4,
        )

    # ---------------------------------------------------------------- output
    def _report(self, azimuth, direction, p1, p2, source):
        """azimuth: 0-360 clockwise from north; direction: the same line ignoring
        direction, 0-180, as Tile Drainage Layout's lateral direction."""
        text = (
            f"Lateral direction {direction:.2f}°  (azimuth {azimuth:.2f}°)  — {source} "
            f"({p1.x():.3f}, {p1.y():.3f}) → ({p2.x():.3f}, {p2.y():.3f})"
        )
        QGuiApplication.clipboard().setText(f"{direction:.2f}")
        self.iface.messageBar().pushMessage(
            "Tile Angle",
            text + "  [lateral direction copied: paste it into Tile Drainage Layout]",
            level=Qgis.Success, duration=0,
        )

    def show_angle(self, angle, undirected, p1, p2, layer_name):
        self._report(angle, undirected, p1, p2, f"layer '{layer_name}', segment")

    def show_two_point_angle(self, angle, undirected, p1, p2):
        self._report(angle, undirected, p1, p2, "points")

    def show_live_angle(self, text):
        bar = self.iface.mainWindow().statusBar()
        if text:
            bar.showMessage(text)
        else:
            bar.clearMessage()

    def show_info(self, msg):
        self.iface.messageBar().pushMessage("Tile Angle", msg, level=Qgis.Info, duration=3)

    def show_warning(self, msg):
        self.iface.messageBar().pushMessage("Tile Angle", msg, level=Qgis.Warning, duration=3)
