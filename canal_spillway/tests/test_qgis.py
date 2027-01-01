# -*- coding: utf-8 -*-
"""Runs every tool in QGIS. Needs a Python that can import qgis."""
import json, os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))
from qgis.core import *
from qgis.PyQt.QtWidgets import QMenu, QMainWindow
app = QgsApplication([], True); app.initQgis()
sys.path.append(os.path.join(QgsApplication.pkgDataPath(), "python", "plugins"))
import processing
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
name = os.path.basename(HERE); pk = import_module(name); hy = import_module(name + ".core.hydro")


class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def mainWindow(self): return self.w


plug = pk.classFactory(Iface()); plug.initGui()
print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
OUT = os.environ.get("CS_OUT") or tempfile.mkdtemp(); os.makedirs(OUT, exist_ok=True)
D = os.path.join(HERE, "demo") + os.sep
G = D + "practice.gpkg|layername="


class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t)
    def reportError(self, t, f=False): pass


def run(alg, tag="", **k):
    print("==", alg, tag)
    a = QgsApplication.processingRegistry().algorithmById("canalspillway:" + alg)
    for o in a.destinationParameterDefinitions():
        k.setdefault(o.name(), os.path.join(OUT, "%s%s_%s.%s" % (alg, tag, o.name(), "html" if o.name() == "REPORT" else "gpkg")))
    return processing.run("canalspillway:" + alg, k, feedback=FB())


def refused(alg, **k):
    try: run(alg, "_bad", **k)
    except QgsProcessingException as e: print("     refused:", str(e)[:120]); return
    raise SystemExit("accepted %s" % k)


def rows(path): return [dict(zip(f.fields().names(), f.attributes()), g=QgsGeometry(f.geometry())) for f in QgsVectorLayer(path, "x").getFeatures()]


def mem(kind, crs, geoms, fields="", attrs=None):
    v = QgsVectorLayer("%s?crs=%s%s" % (kind, crs, fields), "m", "memory"); fs = []
    for i, w in enumerate(geoms):
        f = QgsFeature(v.fields()); f.setGeometry(QgsGeometry.fromWkt(w)); f.setAttributes(attrs[i] if attrs else []); fs.append(f)
    v.dataProvider().addFeatures(fs); v.updateExtents(); return v


# Practice data: land adds up, and the main drain carries all of it
r = run("size_canals", CANALS=G + "canals", AREA=G + "swamp"); q = rows(r["OUT"]); src = rows(G + "canals")
area = sum(f["g"].area() for f in rows(G + "swamp")) / 1e4
assert len(q) == len(src)
m = [x for x in q if x["purpose"] == "main drain"]
print("    area %.3f ha; served by main drain %s" % (area, [x["land_ha"] for x in m]))
assert abs(sum(x["land_ha"] for x in m) - area) < .02 * area
assert abs(sum(x["flow_ls"] for x in m) - area * 1000 * 100 / 8640) < .02 * area * 1000 * 100 / 8640
for x in q:
    s = next(y for y in src if y["canal"] == x["canal"])
    assert x["depth_cm"] >= x["water_cm"] + 19.4 and x["top_cm"] == round(x["bottom_cm"] + 2 * x["side"] * x["depth_cm"], 0)
    assert abs(x["length_m"] - s["length_m"]) < .2 and x["g"].constGet().is3D()
    assert "shallow" in x["advice"] or x["depth_cm"] >= s["depth_cm"] - 1
# Hill water goes into the main drain only
h = run("size_canals", "_hill", CANALS=G + "canals", AREA=G + "swamp", SITE=D + "practice_site.json", YEARS=0, VALUE=0); w = rows(h["OUT"])
fl = json.load(open(D + "practice_site.json"))["flows"][0]["low_m3s"] * 1000
assert abs(max(x["flow_ls"] for x in w) - max(x["flow_ls"] for x in q) - fl) < 1
assert sum(x["flow_ls"] > y["flow_ls"] + .1 for x, y in zip(sorted(w, key=lambda x: x["canal"]), sorted(q, key=lambda x: x["canal"]))) == 1

# A plain hand case: 200 x 100 m, one main drain down the middle at 0.1%, two field drains at 0.2%, metres and feet
P = QgsCoordinateReferenceSystem("EPSG:32629")
def case(k, crs):
    f = lambda t: ", ".join("%.6f %.6f %.6f" % tuple(v / (k if j < 2 else 1) for j, v in enumerate(p)) for p in t)
    lines = [f([(200, 50, 9.2), (0, 50, 9.0)]), f([(150, 100, 9.6), (150, 50, 9.5)]), f([(50, 0, 9.6), (50, 50, 9.5)])]
    c = mem("LineStringZ", crs, ["LineStringZ(%s)" % t for t in lines], "&field=canal:integer&field=purpose:string&field=depth_cm:double", [[1, "main drain", 80], [2, "drain", 50], [3, "drain", 50]])
    a = mem("Polygon", crs, ["Polygon((0 0, %f 0, %f %f, 0 %f, 0 0))" % (200 / k, 200 / k, 100 / k, 100 / k)])
    return c, a
got = []
for tag, k, crs in (("_m", 1, "EPSG:32629"), ("_ft", 0.3048006096, "EPSG:2264")):
    c, a = case(k, crs); r = run("size_canals", tag, CANALS=c, AREA=a, RAIN=86.4, SOIL=2); o = {x["canal"]: x for x in rows(r["OUT"])}; got.append(o)
    print("   ", [(n, x["land_ha"], x["flow_ls"], x["bottom_cm"], x["depth_cm"], x["dig_m3"]) for n, x in sorted(o.items())])
    assert abs(o[1]["land_ha"] - 2) < .01 and abs(o[1]["flow_ls"] - 20) < .2 and abs(o[2]["land_ha"] - o[3]["land_ha"]) < .01 and abs(o[1]["slope_pct"] - .1) < 1e-3
    b, z, d = o[1]["bottom_cm"] / 100, 1.5, .8
    assert abs(o[1]["dig_m3"] - 200 * d * (b + z * d)) < .5
for n in (1, 2, 3):
    for key in ("land_ha", "flow_ls", "bottom_cm", "depth_cm", "dig_m3", "strip_m"): assert abs(got[0][n][key] - got[1][n][key]) <= .02 * abs(got[0][n][key]) + .02, (n, key)

fc = lambda z: mem("LineStringZ", "EPSG:2264", ["LineStringZ(600 150 %f, 0 150 %f)" % (z * 1.1, z)], "&field=purpose:string&field=fall_cm:double", [["main drain", 100 * z * .1 * .3048006]])
fa = mem("Polygon", "EPSG:2264", ["Polygon((0 0, 600 0, 600 300, 0 300, 0 0))"])
refused("size_canals", CANALS=fc(10), AREA=fa); o = rows(run("size_canals", "_zft", CANALS=fc(10), AREA=fa, VUNITS=1)["OUT"])[0]; assert abs(o["slope_pct"] - 100 / 600) < 1e-3, o

# Supply canal with two field canals, levels are the water surface
sup = mem("LineStringZ", "EPSG:32629", ["LineStringZ(0 100 10.2, 200 100 10)", "LineStringZ(50 100 10.1, 50 0 9.9)", "LineStringZ(150 100 10, 150 0 9.8)"],
          "&field=canal:integer&field=purpose:string", [[1, "supply canal"], [2, "irrigation"], [3, "irrigation"]])
o = {x["canal"]: x for x in rows(run("size_canals", "_supply", CANALS=sup, AREA=case(1, "EPSG:32629")[1], NEED=2)["OUT"])}
assert abs(o[1]["flow_ls"] - 4) < .1 and abs(o[2]["flow_ls"] - 2) < .1, o

# Plain lines drawn uphill over a ground surface
from osgeo import gdal, osr; import numpy as np
t = os.path.join(OUT, "g.tif"); d = gdal.GetDriverByName("GTiff").Create(t, 260, 160, 1, gdal.GDT_Float32); d.SetGeoTransform((-30, 1, 0, 130, 0, -1)); e = osr.SpatialReference(); e.ImportFromEPSG(32629); d.SetProjection(e.ExportToWkt())
d.GetRasterBand(1).WriteArray(np.tile(10 + .03 * np.arange(260), (160, 1)).astype("f4")); d = None
o = rows(run("size_canals", "_plain", CANALS=mem("LineString", "EPSG:32629", ["LineString(0 50, 200 50)"]), AREA=case(1, "EPSG:32629")[1], DEM=t, SOIL=0)["OUT"])[0]
print("   ", o["slope_pct"], o["speed_ms"], o["drops"], o["advice"]); assert abs(o["slope_pct"] - 3) < .05 and o["drops"] > 5 and o["speed_ms"] <= .31
refused("size_canals", CANALS=mem("LineString", "EPSG:32629", ["LineString(0 50, 200 50)"]), AREA=case(1, "EPSG:32629")[1])
refused("size_canals", CANALS=mem("LineString", "EPSG:4326", ["LineString(0 50, 1 50)"]), AREA=case(1, "EPSG:32629")[1])
refused("size_canals", CANALS=mem("LineStringZ", "EPSG:32629", ["LineStringZ(0 50 1, 200 50 1)"], "&field=purpose:string", [["drain"]]), AREA=case(1, "EPSG:32629")[1])

# Spillway and culvert
site = D + "practice_site.json"
for c in range(len(hy.CRESTS)): r = run("size_spillway", "_%d" % c, SITE=site, CREST=c, YEARS=1)
r = run("size_spillway", "_typed", FLOW=500, CREST=3, BUND=1.2); print("   ", {k: v for k, v in r.items() if k != "REPORT"}); assert abs(r["WIDTH_M"] - .9) < 1e-6 and abs(r["FLOOR_BELOW_TOP_M"] - .9) < 1e-6
refused("size_spillway"); refused("size_spillway", SITE=G.split("|")[0])
r = run("size_culvert", SITE=site, YEARS=0, VALUE=0); r = run("size_culvert", "_typed", FLOW=200); print("   ", r["PIPES"], r["SIZE_CM"])
refused("size_culvert")
plug.unload(); print("ALL OK", OUT); sys.stdout.flush(); os._exit(0)
