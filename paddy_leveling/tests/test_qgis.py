# -*- coding: utf-8 -*-
"""Runs every tool on the practice data. Needs a Python that can import qgis."""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))
from qgis.core import *
from qgis.PyQt.QtWidgets import QMenu, QMainWindow
app = QgsApplication([], True); app.initQgis()
for q in (os.path.join(QgsApplication.pkgDataPath(), "python", "plugins"),):
    sys.path.append(q)
import processing
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
pk = import_module(os.path.basename(HERE))


class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def setActiveLayer(self, l): pass
    def zoomToActiveLayer(self): pass
    def mainWindow(self): return self.w


iface = Iface(); plug = pk.classFactory(iface); plug.initGui()
print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
plug.demo()
assert all(l.isValid() for l in QgsProject.instance().mapLayers().values())
OUT = os.environ.get("LDD_OUT") or tempfile.mkdtemp()
os.makedirs(OUT, exist_ok=True)
D = os.path.join(HERE, "demo") + os.sep


class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t)
    def reportError(self, t, f=False): raise AssertionError(t)


def run(alg, tag="", **k):
    print("==", alg, tag)
    a = QgsApplication.processingRegistry().algorithmById("paddyleveling:" + alg)
    for o in a.destinationParameterDefinitions():
        ext = {"rasterDestination": "tif", "fileDestination": "html"}.get(o.type(), "gpkg")
        k.setdefault(o.name(), os.path.join(OUT, "%s%s_%s.%s" % (alg, tag, o.name(), ext)))
    if a.parameterDefinition("CELL") and not tag.startswith("_default"):
        k.setdefault("CELL", 0.5 if alg == "paddy_level" else 1)     # finer than the default
    return processing.run("paddyleveling:" + alg, k, feedback=FB())


def feats(p): return list(QgsVectorLayer(p, "x", "ogr").getFeatures())


A, DR = D + "paddy.gpkg|layername=swamp", D + "paddy.gpkg|layername=drain"
g = run("grid_survey", POINTS=D + "paddy.gpkg|layername=survey_points", Z="elev", AREA=A)
assert len(feats(g["CHECK"])) >= 1 and g["TYPICAL_ERROR"] < 0.04
# The other methods, the disagreement map, and triangles without SciPy
P3 = dict(POINTS=D + "paddy.gpkg|layername=survey_points", Z="elev", AREA=A)
a = QgsApplication.processingRegistry().algorithmById("paddyleveling:grid_survey")
assert a.parameterDefinition("TENSION").defaultValue() == 0 and a.parameterDefinition("METHOD").defaultValue() == 0
import numpy as np
from osgeo import gdal
def arr(q): v = gdal.Open(q).ReadAsArray().astype(float); v[v < -9000] = np.nan; return v
base = arr(g["DEM"])
for k, tag in ((1, "_natural"), (2, "_curvature")):
    h = run("grid_survey", tag, METHOD=k, **P3)
    assert (np.isfinite(arr(h["DEM"])) == np.isfinite(base)).all() and np.nanmedian(abs(arr(h["DEM"]) - base)) < 0.02
    assert len(feats(h["CHECK"])) == len(feats(g["CHECK"])) and h["TYPICAL_ERROR"] < 0.04
# Leaving out points that disagree with their neighbors
odd = feats(g["CHECK"]); assert g["LEFT_OUT"] == 0 and {f["used"] for f in odd} == {"yes"}
for k, tag in ((0, "_skip"), (1, "_skip_natural"), (2, "_skip_curvature")):
    s = run("grid_survey", tag, METHOD=k, SKIP_ODD=True, **P3)
    c = feats(s["CHECK"]); no = [f for f in c if f["used"] == "no"]
    assert len(c) == len(odd) and len(no) == s["LEFT_OUT"] == 1 and abs(no[0]["differs_by"]) > 0.5
    d = arr(s["DEM"]) - arr(OUT + "/grid_survey%s_DEM.tif" % ("", "_natural", "_curvature")[k])
    ds = gdal.Open(s["DEM"]); t = ds.GetGeoTransform(); q = no[0].geometry().asPoint()
    r0, c0 = int((q.y() - t[3]) / t[5]), int((q.x() - t[0]) / t[1])
    print("      change at the point %.2f m" % d[r0, c0]); assert d[r0, c0] < -0.2 and (np.isfinite(d) == np.isfinite(base)).all()
    far = np.hypot(*(np.indices(d.shape) - np.array([r0, c0])[:, None, None])) > 60
    assert np.nanmax(abs(d[far])) < 0.005
sv = import_module(pk.__name__ + ".algs.survey"); keep = sv.natneigh_core.triangulate_scipy
def gone(*_): raise ImportError
sv.natneigh_core.triangulate_scipy = gone
h2 = run("grid_survey", "_geos", METHOD=1, **P3); sv.natneigh_core.triangulate_scipy = keep
assert np.nanmax(abs(arr(h2["DEM"]) - arr(OUT + "/grid_survey_natural_DEM.tif"))) < 1e-3
assert os.path.exists(h2["SPREAD"]) and np.nanmax(arr(h2["SPREAD"])) > 0
l = run("paddy_layout", DEM=g["DEM"], AREA=A, DRAINS=DR)
fs = feats(l["PLOTS"]); tot = sum(f.geometry().area() for f in fs)
sw = feats(A)[0].geometry().area()
print("     plot cover", round(tot / sw, 3)); assert 0.93 < tot / sw < 1.02
for i, x in enumerate(fs):
    for y in fs[i + 1:]:
        assert x.geometry().intersection(y.geometry()).area() < 0.5
w = run("paddy_level", DEM=g["DEM"], PLOTS=l["PLOTS"], DRAINS=DR)
lv = feats(w["OUT"]); assert len(lv) == len(fs) and all(f["level_m"] > 50 for f in lv)
run("paddy_level", "_nodrain", DEM=g["DEM"], PLOTS=l["PLOTS"])
stp = run("stakeout", "_paddy", DEM=g["DEM"], DESIGN=w["DESIGN"], AREA=l["PLOTS"], SPACING=5)
assert stp["COUNT"] > 100
run("check_finished", "_paddy", BUILT=g["DEM"], DESIGN=w["DESIGN"], AREA=l["PLOTS"], TOL=2.5)
c = run("check_finished", "_ok", BUILT=w["DESIGN"], DESIGN=w["DESIGN"], AREA=l["PLOTS"])
assert c["FAILED"] == 0
# Field canals: each purpose, then through layout and leveling
for k, tag in enumerate(("_drain", "_irrigate", "_both")):
    q = run("field_canals", tag, DEM=g["DEM"], AREA=A, MAIN=DR, PURPOSE=k, SPACING=30)
    v = QgsVectorLayer(q["CANALS"], "x", "ogr"); cs = list(v.getFeatures())
    assert v.crs().authid() == "EPSG:32629" and len(cs) == q["COUNT"] > 5
    for f in cs:
        zz = [t.z() for t in f.geometry().vertices()]
        assert max(b - a for a, b in zip(zz, zz[1:])) < 1e-6    # always falls
    for i, a in enumerate(cs):
        for b in cs[i + 1:]:
            if "main" not in a["purpose"] + b["purpose"] and "supply" not in a["purpose"] + b["purpose"]:
                assert not a.geometry().crosses(b.geometry())
    l2 = run("paddy_layout", tag, DEM=g["DEM"], AREA=A, DRAINS=q["CANALS"])
    for f in feats(l2["PLOTS"]):
        for a in cs:
            assert f.geometry().intersection(a.geometry()).length() < 3, (tag, f["plot"], a["canal"])
    w2 = run("paddy_level", tag, DEM=g["DEM"], PLOTS=l2["PLOTS"], DRAINS=q["CANALS"])
    if tag != "_irrigate": assert w2["NO_DRAIN"] == 0
run("field_canals", "_nomain", DEM=g["DEM"], AREA=A, PURPOSE=2, SPACING=40)
# The default cell, 10 m, from survey to leveling
for q in ("grid_survey", "field_canals", "paddy_layout", "paddy_level"):
    assert QgsApplication.processingRegistry().algorithmById("paddyleveling:" + q).parameterDefinition("CELL").defaultValue() == 10
dg = run("grid_survey", "_default", **P3); assert QgsRasterLayer(dg["DEM"], "x").rasterUnitsPerPixelX() == 10
assert run("field_canals", "_default", DEM=dg["DEM"], AREA=A, MAIN=DR, SPACING=30)["COUNT"] > 5
dl = run("paddy_layout", "_default", DEM=dg["DEM"], AREA=A, DRAINS=DR)
assert len(feats(run("paddy_level", "_default", DEM=dg["DEM"], PLOTS=dl["PLOTS"], DRAINS=DR)["OUT"])) == dl["N_PLOTS"]
# Elevation maps load as singleband pseudocolor with the hypsometric ramp
def loaded(alg, out, **k):
    ctx = QgsProcessingContext(); ctx.setProject(QgsProject.instance()); t = "%s/styled_%s_%s.tif" % (OUT, alg, out)
    ctx.addLayerToLoadOnCompletion(t, QgsProcessingContext.LayerDetails("x", QgsProject.instance(), out)); k[out] = t
    a = QgsApplication.processingRegistry().algorithmById("paddyleveling:" + alg)
    for i, o in enumerate(a.destinationParameterDefinitions()): k.setdefault(o.name(), "%s/st%d.%s" % (OUT, i, {"rasterDestination": "tif", "fileDestination": "html"}.get(o.type(), "gpkg")))
    processing.run("paddyleveling:" + alg, k, context=ctx, feedback=FB())
    y = QgsRasterLayer(t, "x"); ctx.layerToLoadOnCompletionDetails(t).postProcessor().postProcessLayer(y, ctx, FB()); return y
def hyps(y, ground):
    r = y.renderer(); s = r.shader().rasterShaderFunction(); c = s.colorRampItemList(); v = arr(ground); v = v[np.isfinite(v)]
    assert r.type() == "singlebandpseudocolor" and c[0].color.name() == "#2f7a3e" and c[-1].color.name() == "#8a5629" and s.sourceColorRamp() is not None
    assert c[0].value == r.classificationMin() < r.classificationMax() == c[-1].value and v.min() - .01 <= c[0].value < c[-1].value <= v.max() + .01, (c[0].value, c[-1].value, v.min(), v.max())
    y.setExtent(y.extent()); st = QgsMapSettings(); st.setLayers([y]); st.setExtent(y.extent()); st.setOutputSize(QSize(700, 500)); j = QgsMapRendererParallelJob(st); j.start(); j.waitForFinished(); return j.renderedImage()
from qgis.PyQt.QtCore import QSize
hyps(QgsProject.instance().mapLayersByName("Practice DEM")[0], D + "paddy_dem.tif")
hyps(loaded("grid_survey", "DEM", CELL=1, **P3), g["DEM"]).save(OUT + "/surface.png")
hyps(loaded("paddy_level", "DESIGN", DEM=g["DEM"], PLOTS=l["PLOTS"], DRAINS=DR, CELL=0.5), g["DEM"]).save(OUT + "/design.png")
# Creating the main canal
dm = QgsGeometry.unaryUnion([f.geometry() for f in feats(DR)]); area = feats(A)[0].geometry()
for cell in (1, 10):
    q = run("field_canals", "_made%d" % cell, DEM=g["DEM"], AREA=A, CREATE_MAIN=True, SPACING=30, CELL=cell)
    cs = feats(q["CANALS"]); mn = [f for f in cs if f["purpose"] == "main drain"]; assert len(mn) == 1 and len(cs) > 8
    v = [t for t in mn[0].geometry().vertices()]; off = [dm.distance(QgsGeometry.fromPointXY(QgsPointXY(t.x(), t.y()))) for t in v]
    print("      created drain %.0f m, from the drawn one: middle %.1f m, most %.1f m" % (mn[0]["length_m"], np.median(off), max(off)))
    assert np.median(off) < 5 and max(off) < 15 and mn[0]["length_m"] > 0.7 * dm.length() and v[0].z() > v[-1].z()
    lo = QgsGeometry.fromPointXY(QgsPointXY(v[-1].x(), v[-1].y())); assert QgsGeometry(area.constGet().boundary()).distance(lo) < 1.5
    n = run("field_canals", "_supply%d" % cell, DEM=g["DEM"], AREA=A, CREATE_MAIN=True, PURPOSE=1, SPACING=30, CELL=cell)
    cs = feats(n["CANALS"]); sup = [f.geometry() for f in cs if f["purpose"] == "supply canal"]; fld = [f.geometry() for f in cs if f["purpose"] == "irrigation"]
    assert 1 <= len(sup) <= 4 and all(dm.distance(k) > 15 for k in sup) and len(fld) >= 8
    for i, a1 in enumerate(fld):
        assert not any(a1.crosses(b1) for b1 in fld[i + 1:]) and a1.intersection(area).length() > 0.98 * a1.length()
l3 = run("paddy_layout", "_made", DEM=g["DEM"], AREA=A, DRAINS=OUT + "/field_canals_made1_CANALS.gpkg")
w3 = run("paddy_level", "_made", DEM=g["DEM"], PLOTS=l3["PLOTS"], DRAINS=OUT + "/field_canals_made1_CANALS.gpkg"); assert w3["NO_DRAIN"] == 0
l4 = run("paddy_layout", "_supply", DEM=g["DEM"], AREA=A, DRAINS=OUT + "/field_canals_supply1_CANALS.gpkg")
w4 = run("paddy_level", "_supply", DEM=g["DEM"], PLOTS=l4["PLOTS"], DRAINS=OUT + "/field_canals_supply1_CANALS.gpkg"); print("      plots without water:", w4["NO_WATER"], "of", l4["N_PLOTS"])
# A clicked outlet, in another coordinate system; a drawn canal wins over a created one
c0 = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:32629"), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
box = area.boundingBox(); pt = QgsPointXY(box.xMaximum() - 5, box.center().y() + 10); ll = c0.transform(pt)
q = run("field_canals", "_outlet", DEM=g["DEM"], AREA=A, CREATE_MAIN=True, SPACING=30, OUTLET="%.8f,%.8f [EPSG:4326]" % (ll.x(), ll.y()))
e = [f for f in feats(q["CANALS"]) if f["purpose"] == "main drain"][0].geometry(); assert e.distance(QgsGeometry.fromPointXY(pt)) < 12
q = run("field_canals", "_drawn", DEM=g["DEM"], AREA=A, MAIN=DR, CREATE_MAIN=True, SPACING=30); s0 = run("field_canals", "_drawn0", DEM=g["DEM"], AREA=A, MAIN=DR, SPACING=30)
assert abs(q["DIG_M3"] - s0["DIG_M3"]) < 1e-6
q = run("field_canals", "_madeboth", DEM=g["DEM"], AREA=A, CREATE_MAIN=True, PURPOSE=2, SPACING=30); assert {"main drain", "drain", "irrigation"} == {f["purpose"] for f in feats(q["CANALS"])}
# Clear message for a DEM in degrees
geo = processing.run("gdal:warpreproject", {"INPUT": D + "paddy_dem.tif", "TARGET_CRS": "EPSG:4326", "OUTPUT": OUT + "/geo.tif"})["OUTPUT"]
try:
    run("paddy_layout", "_geo", DEM=geo, AREA=A); raise SystemExit("should have failed")
except QgsProcessingException as x:
    print("     refused:", str(x)[:70])
plug.unload()
print("ALL QGIS TESTS PASSED", flush=True)
os._exit(0)  # some QGIS builds crash while a bare script shuts down
