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
    def addPluginToRasterMenu(self, n, a): pass
    addPluginToVectorMenu = removePluginRasterMenu = removePluginVectorMenu = addPluginToRasterMenu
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
    a = QgsApplication.processingRegistry().algorithmById("uplandleveling:" + alg)
    for o in a.destinationParameterDefinitions():
        ext = {"rasterDestination": "tif", "fileDestination": "html"}.get(o.type(), "gpkg")
        k.setdefault(o.name(), os.path.join(OUT, "%s%s_%s.%s" % (alg, tag, o.name(), ext)))
    if a.parameterDefinition("CELL") and not tag.startswith("_default"):
        k.setdefault("CELL", 10)                  # finer than the default
    return processing.run("uplandleveling:" + alg, k, feedback=FB())


def feats(p): return list(QgsVectorLayer(p, "x", "ogr").getFeatures())


F, DI = D + "upland.gpkg|layername=field", D + "upland.gpkg|layername=ditch"
U = dict(DEM=D + "upland_dem.tif", FIELD=F, OUTLETS=DI)
r = run("upland_diagnose", **U)
assert r["PONDED_ACRES"] > 0.5 and len(feats(r["PONDS"])) >= 3
s = run("upland_design", "_smooth", COST=3, **U)
assert s["PONDED_ACRES_AFTER"] == 0 and s["CUT_YD3"] > 0
pl = run("upland_design", "_plane", METHOD=1, **U)
assert pl["CUT_YD3"] > s["CUT_YD3"]
run("upland_design", "_edges", DEM=U["DEM"], FIELD=F, EXTRA=500)
# Same field on another projection in feet, with elevation in feet must agree
import processing as pr
ftd = pr.run("gdal:warpreproject", {"INPUT": U["DEM"], "TARGET_CRS": "EPSG:3417", "RESAMPLING": 1, "TARGET_RESOLUTION": 6, "NODATA": -9999, "OUTPUT": OUT + "/sp.tif"})["OUTPUT"]
from osgeo import gdal
ds = gdal.Open(ftd, 1); b = ds.GetRasterBand(1); q = b.ReadAsArray(); q[q > -9000] *= 3937 / 1200; b.WriteArray(q); b = ds = None
sf = run("upland_design", "_feet", DEM=ftd, FIELD=F, OUTLETS=DI, VUNITS=1)
assert abs(sf["CUT_YD3"] / s["CUT_YD3"] - 1) < 0.10, sf["CUT_YD3"] / s["CUT_YD3"]
st = run("stakeout", DEM=U["DEM"], DESIGN=s["DESIGN"], AREA=F)
assert st["COUNT"] > 100
c = run("check_finished", BUILT=s["DESIGN"], DESIGN=s["DESIGN"], AREA=F)
assert c["FAILED"] == 0
assert len(feats(st["STAKES"])) == st["COUNT"] and len(feats(s["ZONES"])) == 1
gs = run("grid_survey", POINTS=D + "upland.gpkg|layername=survey_points", Z="elev", AREA=F)
assert abs(QgsRasterLayer(gs["DEM"], "x").rasterUnitsPerPixelX() - 3.048) < 1e-6
# The other methods, the disagreement map, and triangles without SciPy
P3 = dict(POINTS=D + "upland.gpkg|layername=survey_points", Z="elev", AREA=F)
a = QgsApplication.processingRegistry().algorithmById("uplandleveling:grid_survey")
assert a.parameterDefinition("TENSION").defaultValue() == 0 and a.parameterDefinition("METHOD").defaultValue() == 0
import numpy as np
from osgeo import gdal
def arr(q): v = gdal.Open(q).ReadAsArray().astype(float); v[v < -9000] = np.nan; return v
base = arr(gs["DEM"])
for k, tag in ((1, "_natural"), (2, "_curvature")):
    h = run("grid_survey", tag, METHOD=k, **P3)
    assert (np.isfinite(arr(h["DEM"])) == np.isfinite(base)).all() and np.nanmedian(abs(arr(h["DEM"]) - base)) < 0.02
    assert len(feats(h["CHECK"])) == len(feats(gs["CHECK"])) and h["TYPICAL_ERROR"] < 0.04
# Leaving out points that disagree with their neighbors
odd = feats(gs["CHECK"]); assert gs["LEFT_OUT"] == 0 and {f["used"] for f in odd} == {"yes"}
for k, tag in ((0, "_skip"), (1, "_skip_natural"), (2, "_skip_curvature")):
    sk = run("grid_survey", tag, METHOD=k, SKIP_ODD=True, **P3)
    c = feats(sk["CHECK"]); no = [f for f in c if f["used"] == "no"]
    assert len(c) == len(odd) and 1 <= len(no) == sk["LEFT_OUT"] <= len(odd)
    d = arr(sk["DEM"]) - arr(OUT + "/grid_survey%s_DEM.tif" % ("", "_natural", "_curvature")[k])
    ds = gdal.Open(sk["DEM"]); t = ds.GetGeoTransform(); far = np.isfinite(d)
    assert (far == np.isfinite(base)).all()
    for f in no:                                  # the surface moves away from each wrong point
        q = f.geometry().asPoint(); r0, c0 = int((q.y() - t[3]) / t[5]), int((q.x() - t[0]) / t[1])
        print("      left out: %+.2f m off; surface changes by %+.2f m there" % (f["differs_by"], d[r0, c0])); assert d[r0, c0] * f["differs_by"] < 0
        far &= np.hypot(*(np.indices(d.shape) - np.array([r0, c0])[:, None, None])) > 40
    assert np.nanmax(abs(d[far])) < 0.01
sv = import_module(pk.__name__ + ".algs.survey"); keep = sv.natneigh_core.triangulate_scipy
def gone(*_): raise ImportError
sv.natneigh_core.triangulate_scipy = gone
h2 = run("grid_survey", "_geos", METHOD=1, **P3); sv.natneigh_core.triangulate_scipy = keep
assert np.nanmax(abs(arr(h2["DEM"]) - arr(OUT + "/grid_survey_natural_DEM.tif"))) < 1e-3
assert os.path.exists(h2["SPREAD"]) and np.nanmax(arr(h2["SPREAD"])) > 0
assert run("check_finished", "_bad", BUILT=U["DEM"], DESIGN=s["DESIGN"], AREA=F)["FAILED"] == 1

# The default cell, 32.8 ft = 10 m, from survey to design
for q in ("grid_survey", "upland_diagnose", "upland_design"):
    assert QgsApplication.processingRegistry().algorithmById("uplandleveling:" + q).parameterDefinition("CELL").defaultValue() == 32.8
dg = run("grid_survey", "_default", POINTS=P3["POINTS"], Z="elev", AREA=F)
assert abs(QgsRasterLayer(dg["DEM"], "x").rasterUnitsPerPixelX() - 10) < 0.01
assert run("upland_diagnose", "_default", **U)["PONDED_ACRES"] > 0.5
dd = run("upland_design", "_default", **U); assert dd["PONDED_ACRES_AFTER"] == 0 and dd["CUT_YD3"] > 0
# Elevation maps load as singleband pseudocolor with the hypsometric ramp
def loaded(alg, out, **k):
    ctx = QgsProcessingContext(); ctx.setProject(QgsProject.instance()); t = "%s/styled_%s_%s.tif" % (OUT, alg, out)
    ctx.addLayerToLoadOnCompletion(t, QgsProcessingContext.LayerDetails("x", QgsProject.instance(), out)); k[out] = t
    a = QgsApplication.processingRegistry().algorithmById("uplandleveling:" + alg)
    for i, o in enumerate(a.destinationParameterDefinitions()): k.setdefault(o.name(), "%s/st%d.%s" % (OUT, i, {"rasterDestination": "tif", "fileDestination": "html"}.get(o.type(), "gpkg")))
    processing.run("uplandleveling:" + alg, k, context=ctx, feedback=FB())
    y = QgsRasterLayer(t, "x"); ctx.layerToLoadOnCompletionDetails(t).postProcessor().postProcessLayer(y, ctx, FB()); return y
def hyps(y, ground):
    r = y.renderer(); s = r.shader().rasterShaderFunction(); c = s.colorRampItemList(); v = arr(ground); v = v[np.isfinite(v)]
    assert r.type() == "singlebandpseudocolor" and c[0].color.name() == "#2f7a3e" and c[-1].color.name() == "#8a5629" and s.sourceColorRamp() is not None
    assert c[0].value == r.classificationMin() < r.classificationMax() == c[-1].value and v.min() - .01 <= c[0].value < c[-1].value <= v.max() + .01, (c[0].value, c[-1].value, v.min(), v.max())
    y.setExtent(y.extent()); st = QgsMapSettings(); st.setLayers([y]); st.setExtent(y.extent()); st.setOutputSize(QSize(700, 500)); j = QgsMapRendererParallelJob(st); j.start(); j.waitForFinished(); return j.renderedImage()
from qgis.PyQt.QtCore import QSize
hyps(QgsProject.instance().mapLayersByName("Practice DEM")[0], U["DEM"])
hyps(loaded("grid_survey", "DEM", CELL=10, **P3), gs["DEM"]).save(OUT + "/surface.png")
hyps(loaded("upland_design", "DESIGN", CELL=10, **U), U["DEM"]).save(OUT + "/design.png")
# Clear message for a DEM in degrees
geo = pr.run("gdal:warpreproject", {"INPUT": U["DEM"], "TARGET_CRS": "EPSG:4326", "OUTPUT": OUT + "/geo.tif"})["OUTPUT"]
try:
    run("upland_diagnose", "_geo", DEM=geo, FIELD=F); raise SystemExit("should have failed")
except QgsProcessingException as x:
    print("     refused:", str(x)[:70])
# Styling when results load into a project
ctx = QgsProcessingContext(); ctx.setProject(QgsProject.instance())
t = OUT + "/styled.tif"
ctx.addLayerToLoadOnCompletion(t, QgsProcessingContext.LayerDetails("cf", QgsProject.instance(), "CUTFILL"))
processing.run("uplandleveling:upland_design", dict(U, DESIGN=OUT + "/d.tif", CUTFILL=t, ZONES="memory:", REPORT=OUT + "/x.html"), context=ctx)
lay = QgsRasterLayer(t, "x"); ctx.layerToLoadOnCompletionDetails(t).postProcessor().postProcessLayer(lay, ctx, FB())
assert lay.renderer().type() == "singlebandpseudocolor"
plug.unload()
print("ALL QGIS TESTS PASSED", flush=True)
os._exit(0)  # some QGIS builds crash while a bare script shuts down
