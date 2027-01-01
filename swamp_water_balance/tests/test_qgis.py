# -*- coding: utf-8 -*-
"""Runs the tool in QGIS. Needs a Python that can import qgis."""
import csv, os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(HERE))
from qgis.core import *
from qgis.PyQt.QtWidgets import QMenu, QMainWindow
app = QgsApplication([], True); app.initQgis(); sys.path.append(os.path.join(QgsApplication.pkgDataPath(), "python", "plugins"))
import processing
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def mainWindow(self): return self.w
plug = import_module(os.path.basename(HERE)).classFactory(Iface()); plug.initGui(); print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
OUT = os.environ.get("SW_OUT") or tempfile.mkdtemp(); os.makedirs(OUT, exist_ok=True); D = os.path.join(HERE, "demo") + os.sep
class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t)
    def reportError(self, t, f=False): pass
def run(tag="", **k):
    print("==", tag)
    for o, x in (("REPORT", "html"), ("MONTHS", "csv"), ("PLANTING", "csv")): k.setdefault(o, os.path.join(OUT, "%s%s.%s" % (tag, o, x)))
    return processing.run("swampwater:swamp_balance", k, feedback=FB())
W, S, F = D + "practice_weather.csv", D + "practice_site.json", D + "practice_flows.csv"
a = run("a_", WEATHER=W, SITE=S, HA=8, FLOWS=F); t = open(a["REPORT"], encoding="utf-8").read(); assert "nan" not in t and "Measured flows" in t and len(list(csv.reader(open(a["MONTHS"])))) == 13 and len(list(csv.reader(open(a["PLANTING"])))) == 9 * 24 + 1
b = run("b_", WEATHER=W, SITE=S, HA=8); assert b["SPRING_DAYS"] == 60
c = run("c_", WEATHER=W, KM2=.3879, LAT=8.155307, CN=76, HA=8, CROP=3, WHEN=0, SHARE=10)
# A boundary in metres and in degrees gives the same area; rain on its own works too
g = "Polygon((700000 900000, 700400 900000, 700400 900200, 700000 900200, 700000 900000))"; r = []
v = QgsVectorLayer("Polygon?crs=EPSG:32628", "s", "memory"); f = QgsFeature(); f.setGeometry(QgsGeometry.fromWkt(g)); v.dataProvider().addFeatures([f]); v.updateExtents()
u = processing.run("native:reprojectlayer", dict(INPUT=v, TARGET_CRS="EPSG:4326", OUTPUT="memory:"))["OUTPUT"]
rows = list(csv.DictReader(open(W))); q = os.path.join(OUT, "rain.csv"); open(q, "w").write("date,rain_mm\n" + "".join("%s,%s\n" % (x["date"], x["rain"]) for x in rows))
for i, l in enumerate((v, u)): r.append(run("d%d_" % i, WEATHER=q, SITE=S, AREA=l)["AREA_HA"])
assert abs(r[0] - r[1]) < .01; print("     with plain rain", r, "with weather", b["AREA_HA"])
def refused(**k):
    try: run("bad_", **k)
    except QgsProcessingException as e: print("     refused:", str(e)[:150]); return
    raise SystemExit("accepted %s" % k)
refused(WEATHER=W, HA=8); refused(WEATHER=W, SITE=S); refused(WEATHER=W, SITE=S, HA=50); refused(WEATHER=W, SITE=F, HA=8); refused(WEATHER=F, SITE=S, HA=8); refused(WEATHER=W, SITE=S, HA=8, FLOWS=W)
open(q, "w").write("date,rain_mm\n" + "".join("%s,%s\n" % (x["date"], x["rain"]) for x in rows if x["date"] < "2003" or x["date"] > "2003-09")); refused(WEATHER=q, SITE=S, HA=8)
plug.unload(); print("ALL OK", OUT); sys.stdout.flush(); os._exit(0)
