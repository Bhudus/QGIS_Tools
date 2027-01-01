# -*- coding: utf-8 -*-
"""Runs every tool in QGIS. Needs a Python that can import qgis."""
import json, os, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))
from qgis.core import *
from qgis.PyQt.QtWidgets import QMenu, QMainWindow
app = QgsApplication([], True); app.initQgis()
sys.path.append(os.path.join(QgsApplication.pkgDataPath(), "python", "plugins"))
import numpy as np, processing
from osgeo import gdal, osr
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
name = os.path.basename(HERE); pk = import_module(name); dem = import_module(name + ".core.dem")


class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def mainWindow(self): return self.w


plug = pk.classFactory(Iface()); plug.initGui()
print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
OUT = os.environ.get("VC_OUT") or tempfile.mkdtemp(); os.makedirs(OUT, exist_ok=True)
D = os.path.join(HERE, "demo") + os.sep
EXT = {"REPORT": "html", "FLOWS": "csv", "SITE": "json", "SITE_OUT": "json", "OUTPUT": "tif"}


def text(p):
    with open(p, encoding="utf-8") as f: return f.read()


class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t)
    def reportError(self, t, f=False): pass


def run(alg, tag="", **k):
    print("==", alg, tag)
    a = QgsApplication.processingRegistry().algorithmById("valleycatchment:" + alg)
    for o in a.destinationParameterDefinitions():
        k.setdefault(o.name(), os.path.join(OUT, "%s%s_%s.%s" % (alg, tag, o.name(), EXT.get(o.name(), "gpkg"))))
    return processing.run("valleycatchment:" + alg, k, feedback=FB())


def refused(alg, **k):
    try: run(alg, "_bad", **k)
    except QgsProcessingException as e: print("     refused:", str(e)[:110]); return
    raise SystemExit("accepted %s" % k)


# Tool 1 against a stand-in server with two of the four tiles; the others are open sea
TILES = {}
def tile(lat, lon):
    n = 1200; p = os.path.join(OUT, "t.tif"); d = gdal.GetDriverByName("GTiff").Create(p, n, n, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE"])
    s = osr.SpatialReference(); s.ImportFromEPSG(4326); d.SetProjection(s.ExportToWkt()); d.SetGeoTransform((lon, 1 / 1200, 0, lat + 1, 0, -1 / 1200))
    y, x = np.mgrid[0:n, 0:n]; d.GetRasterBand(1).WriteArray((1000 * ((lon + 13) + (x + .5) / n)).astype(np.float32)); d = None
    with open(p, "rb") as f: return f.read()
class Srv(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        k = self.path.strip("/").split("/")[0]; ok = k in TILES
        self.send_response(200 if ok else 404); self.end_headers(); self.wfile.write(TILES[k] if ok and self.path.endswith("DEM.tif") else b"x")
T = "Copernicus_DSM_COG_10_%s_00_%s_00_DEM"
assert dem.tile_names(-12.3, 7.6, -11.7, 8.2)[0] == "%s/%s.tif" % ((T % ("N07", "W013"),) * 2)
assert [t.split("/")[0] for t in dem.tile_names(-.5, -.5, .5, .5)] == [T % k for k in (("S01", "W001"), ("S01", "E000"), ("N00", "W001"), ("N00", "E000"))]
TILES[T % ("N07", "W013")] = tile(7, -13); TILES[T % ("N07", "W012")] = tile(7, -12)
sv = HTTPServer(("127.0.0.1", 0), Srv); threading.Thread(target=sv.serve_forever, daemon=True).start(); dem.BASE = "http://127.0.0.1:%d/" % sv.server_port
r = run("get_elevation", EXTENT="-12.1,-11.9,7.9,8.05 [EPSG:4326]")
lay = QgsRasterLayer(r["OUTPUT"]); assert lay.crs().authid().startswith("EPSG:326") and lay.rasterUnitsPerPixelX() == 30, lay.crs().authid()
tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), lay.crs(), QgsProject.instance())
for lon, want in ((-12.05, 950), (-11.95, 1050)):
    v, ok = lay.dataProvider().sample(tr.transform(lon, 7.95), 1); assert ok and abs(v - want) < 1.5, v
assert not lay.dataProvider().sample(tr.transform(-12, 8.03), 1)[1]            # sea stays empty
refused("get_elevation", EXTENT="-20,-19.9,3,3.1 [EPSG:4326]"); refused("get_elevation", EXTENT="-13,-11,7,9 [EPSG:4326]")

# Tool 2 on the practice valley
P = dict(DEM=D + "practice_valley.tif", NAME="Practice valley, made up")
c = run("catchment", OUTLET="796485,898475 [EPSG:32628]", SNAP=150, **P)
v = QgsVectorLayer(c["CATCHMENT"]); f = next(v.getFeatures()); A = f["area_km2"]
assert v.featureCount() == 1 and abs(f.geometry().area() / 1e6 - A) < .002 * A and f.geometry().isGeosValid()
o = next(QgsVectorLayer(c["POINT"]).getFeatures()).geometry(); assert f.geometry().buffer(31, 2).contains(o)
site = json.loads(text(c["SITE"])); q = QgsVectorLayer(c["STREAMS"]); assert q.featureCount() == len(site["streams"]) > 2
assert max(g["drains_km2"] for g in q.getFeatures()) <= A
back = QgsGeometry.fromPolygonXY([[QgsPointXY(*x) for x in site["outline"][0]]]); t2 = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), v.crs(), QgsProject.instance()); back.transform(t2)
assert abs(back.area() / 1e6 - A) < .03 * A and abs(site["lat"] - 8.12) < .05 and abs(site["lon"] + 12.31) < .05, (site["lat"], site["lon"])
# The same ground in degrees gives nearly the same catchment
g = os.path.join(OUT, "deg.tif"); gdal.Warp(g, D + "practice_valley.tif", dstSRS="EPSG:4326", dstNodata=-9999, resampleAlg="bilinear")
c2 = run("catchment", "_deg", DEM=g, OUTLET="796485,898475 [EPSG:32628]", SNAP=150, STREAMS_IN=c["STREAMS"]); print("     ", A, c2["AREA_KM2"]); assert abs(c2["AREA_KM2"] - A) < .06 * A
refused("catchment", OUTLET="700000,898800 [EPSG:32628]", **P); refused("catchment", OUTLET="796200,896300 [EPSG:32628]", SNAP=900, **P)

# Tool 3
S = dict(SITE=c["SITE"], STORMS=D + "practice_storms.csv", MONTHS=D + "practice_months.csv")
r = run("design_flow", **S); h = text(r["REPORT"]); assert "Water through the year" in h and ">nan" not in h
s2 = json.loads(text(r["SITE_OUT"])); assert len(s2["flows"]) == 6 and len(s2["monthly_m3"]["average"]) == 12 and s2["outline"]
assert len(text(r["FLOWS"]).splitlines()) == 7
r2 = run("design_flow", "_cn", SITE=c["SITE"], STORMS=S["STORMS"], CN=85, WET=1, SHAPE=2, BOTTOM=1); assert "Water through" not in text(r2["REPORT"])
refused("design_flow", FOREST=90, **S); refused("design_flow", SITE=D + "practice_storms.csv", STORMS=S["STORMS"]); refused("design_flow", SITE=c["SITE"], STORMS=S["MONTHS"])
plug.unload(); assert QgsApplication.processingRegistry().providerById("valleycatchment") is None
print("QGIS: all tools ran")
