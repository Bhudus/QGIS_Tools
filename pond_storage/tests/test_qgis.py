# -*- coding: utf-8 -*-
"""Runs every tool in QGIS. Needs a Python that can import qgis."""
import csv, os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(HERE))
from qgis.core import *
from qgis.PyQt.QtWidgets import QMenu, QMainWindow
app = QgsApplication([], True); app.initQgis(); sys.path.append(os.path.join(QgsApplication.pkgDataPath(), "python", "plugins"))
import processing
import numpy as np
from osgeo import gdal
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def mainWindow(self): return self.w
plug = import_module(os.path.basename(HERE)).classFactory(Iface()); plug.initGui(); print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
OUT = os.environ.get("PO_OUT") or tempfile.mkdtemp(); os.makedirs(OUT, exist_ok=True); D = os.path.join(HERE, "demo") + os.sep
class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t)
    def reportError(self, t, f=False): pass
EXT = {"REPORT": "html", "POND": "gpkg", "DEPTH": "tif"}
def run(alg, tag="", **k):
    print("==", alg, tag)
    for o in QgsApplication.processingRegistry().algorithmById("pondstorage:" + alg).destinationParameterDefinitions(): k.setdefault(o.name(), os.path.join(OUT, "%s%s_%s.%s" % (alg, tag, o.name(), EXT.get(o.name(), "csv"))))
    return processing.run("pondstorage:" + alg, k, feedback=FB())
def refused(alg, **k):
    try: run(alg, "_bad", **k)
    except QgsProcessingException as e: print("     refused:", str(e)[:140]); return
    raise SystemExit("accepted %s" % k)
def text(r):
    with open(r["REPORT"], encoding="utf-8") as f: return f.read()
def one(path):
    v = QgsVectorLayer(path, "x"); return [QgsFeature(f) for f in v.getFeatures()][0]
Z, L = D + "practice_valley.tif", D + "practice_bund.gpkg"
a = run("bund_storage", DEM=Z, BUND=L); f = one(a["POND"]); d = gdal.Open(a["DEPTH"]); w = d.ReadAsArray(); w = w[w > 0]
assert abs(f.geometry().area() - a["AREA_M2"]) < 1 and abs(w.sum() * 4 - a["VOLUME_M3"]) < 1 and abs(f["volume_m3"] - a["VOLUME_M3"]) < 1 and "nan" not in text(a)
# The same valley in feet, both ways
k = .3048; s = QgsCoordinateReferenceSystem("EPSG:2264"); u = 1200 / 3937.; src = gdal.Open(Z); g = src.GetGeoTransform(); o = gdal.GetDriverByName("GTiff").Create(os.path.join(OUT, "ft.tif"), src.RasterXSize, src.RasterYSize, 1, gdal.GDT_Float64)
o.SetGeoTransform((g[0] / u, g[1] / u, 0, g[3] / u, 0, g[5] / u)); o.SetProjection(s.toWkt()); o.GetRasterBand(1).WriteArray(src.ReadAsArray().astype(float) / u); o = None
LG = one(L).geometry(); v = QgsVectorLayer("LineString?crs=EPSG:2264", "b", "memory"); q = QgsFeature(); q.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(p.x() / u, p.y() / u) for p in LG.asPolyline()])); v.dataProvider().addFeatures([q]); v.updateExtents()
b = run("bund_storage", "_ft", DEM=os.path.join(OUT, "ft.tif"), BUND=v, VUNITS=1); assert all(abs(a[x] / b[x] - 1) < 2e-3 for x in ("VOLUME_M3", "AREA_M2", "SOIL_M3"))
c = run("bund_storage", "_high", DEM=Z, BUND=L, HEIGHT=6); assert "bad" in text(c)
refused("bund_storage", DEM=Z, BUND=L, HEIGHT=.6); refused("bund_storage", DEM=Z, BUND=QgsVectorLayer("LineString?crs=EPSG:32628", "b", "memory"))
v = QgsVectorLayer("LineString?crs=EPSG:32628", "b", "memory"); fs = []
for t in ("LineString(797760 902570, 797762 902505)", "LineString(797790 902570, 797792 902505)"): q = QgsFeature(); q.setGeometry(QgsGeometry.fromWkt(t)); fs.append(q)
v.dataProvider().addFeatures(fs); refused("bund_storage", DEM=Z, BUND=v)
e = run("dug_pond"); refused("dug_pond", L=6, B=6, D=3)
W, T, F = D + "practice_weather.csv", D + "practice_site.json", D + "practice_flows.csv"
r = run("lasting", CURVE=a["CURVE"], WEATHER=W, SITE=T, FLOWS=F); assert "nan" not in text(r) and len(list(csv.reader(open(r["DAILY"])))) == 7306
h = run("lasting", "_no_springs", CURVE=a["CURVE"], WEATHER=W, SITE=T, K=10, CROP=0); assert h["CROP_HA"] < r["CROP_HA"]
i = run("lasting", "_dug", CURVE=e["CURVE"], WEATHER=W, HA=0); i2 = run("lasting", "_dug2", CURVE=e["CURVE"], WEATHER=W, HA=1, OTHER=1, SEEP=1); assert i2["FULL_PCT"] > i["FULL_PCT"]
run("lasting", "_practice", CURVE=D + "practice_storage.csv", WEATHER=W, HA=5)
x = run("lasting", "_wet", CURVE=a["CURVE"], WEATHER=W, HA=5, WHEN=14); assert "needs no watering" in text(x)
refused("lasting", CURVE=W, WEATHER=W, HA=1); refused("lasting", CURVE=e["CURVE"], WEATHER=W); refused("lasting", CURVE=e["CURVE"], WEATHER=F, HA=1)
plug.unload(); print("ALL OK", OUT); sys.stdout.flush(); os._exit(0)
