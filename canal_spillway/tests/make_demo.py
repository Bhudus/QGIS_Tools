"""Makes the practice data from the made-up practice sites of Paddy leveling and Valley Catchment. Run in a Python
with qgis, with both plugins beside this one."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join("/usr/share/qgis", "python", "plugins")]
from qgis.core import *
app = QgsApplication([], True); app.initQgis()
import json, tempfile, processing
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
class I:
    def pluginMenu(s):
        from qgis.PyQt.QtWidgets import QMenu
        s.m = QMenu(); return s.m
    def mainWindow(s): return None
keep = []
for n in ("paddy_leveling", "valley_catchment"):
    q = import_module(n).classFactory(I()); q.initGui(); keep.append(q)
T = tempfile.mkdtemp(); P = os.path.join(ROOT, "paddy_leveling", "demo", "paddy.gpkg|layername="); V = os.path.join(ROOT, "valley_catchment", "demo", "")
g = processing.run("paddyleveling:grid_survey", dict(POINTS=P + "survey_points", Z="elev", AREA=P + "swamp", CELL=1, SKIP_ODD=True, DEM=T + "/d.tif", ERROR=T + "/e.tif", CHECK=T + "/c.gpkg", SPREAD=T + "/s.tif"))
c = processing.run("paddyleveling:field_canals", dict(DEM=g["DEM"], AREA=P + "swamp", CREATE_MAIN=True, SPACING=30, CELL=1, CANALS=T + "/k.gpkg", REPORT=T + "/r.html"))
out = os.path.join(HERE, "demo", "practice.gpkg")
for i, (src, name) in enumerate(((c["CANALS"], "canals"), (P + "swamp", "swamp"))):
    o = QgsVectorFileWriter.SaveVectorOptions(); o.driverName = "GPKG"; o.layerName = name
    o.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer if i else QgsVectorFileWriter.CreateOrOverwriteFile
    QgsVectorFileWriter.writeAsVectorFormatV3(QgsVectorLayer(src, name), out, QgsCoordinateTransformContext(), o)
k = processing.run("valleycatchment:catchment", dict(DEM=V + "practice_valley.tif", OUTLET=sys.argv[1], SNAP=60, STREAM_HA=5, NAME="Practice bund, made up", CATCHMENT=T + "/a.gpkg", STREAMS=T + "/b.gpkg", POINT=T + "/p.gpkg", SITE=T + "/s.json"))
r = processing.run("valleycatchment:design_flow", dict(SITE=T + "/s.json", STORMS=V + "practice_storms.csv", REPORT=T + "/q.html", FLOWS=T + "/q.csv", SITE_OUT=os.path.join(HERE, "demo", "practice_site.json")))
s = json.load(open(os.path.join(HERE, "demo", "practice_site.json"))); print(k["AREA_KM2"], [(f["years"], f["low_m3s"], f["peak_m3s"], f["high_m3s"]) for f in s["flows"]]); os._exit(0)
