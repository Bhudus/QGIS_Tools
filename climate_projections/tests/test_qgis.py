# -*- coding: utf-8 -*-
"""Runs both tools in QGIS. Needs a Python that can import qgis."""
import csv, json, os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(HERE, "tests")]
from qgis.core import *
from qgis.PyQt.QtWidgets import QMenu, QMainWindow
app = QgsApplication([], True); app.initQgis()
sys.path.append(os.path.join(QgsApplication.pkgDataPath(), "python", "plugins"))
import processing
from processing.core.Processing import Processing
Processing.initialize()
from importlib import import_module
import server
name = os.path.basename(HERE); pk = import_module(name); nex = import_module(name + ".core.nex"); net = import_module(name + ".core.net")


class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def mainWindow(self): return self.w


plug = pk.classFactory(Iface()); plug.initGui()
print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
OUT = os.environ.get("CP_OUT") or tempfile.mkdtemp(); D = os.path.join(HERE, "demo") + os.sep
seen = []


class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t); seen.append(t)
    def reportError(self, t, f=False): pass


def run(alg, **k):
    print("==", alg); seen.clear()
    return processing.run("climateprojections:" + alg, k, feedback=FB())


def refused(alg, **k):
    try: run(alg, **k)
    except QgsProcessingException as e: print("     refused:", str(e)[:120]); return
    raise SystemExit("accepted %s" % k)


nex.BASE = server.start(); net.time = type("T", (), {"sleep": staticmethod(lambda s: None)})
N = nex.MODELS.index; F = os.path.join(OUT, "bo")
Q = dict(PLACE=1, SCENARIOS=[1], MODELS=[N("GFDL-ESM4"), N("UKESM1-0-LL"), N("CESM2")], PAST_FROM=1996, PAST_TO=2006, FROM=2031, TO=2041, FOLDER=F)
server.state.update(asked=0, fail_after=100)                                    # the server goes away part of the way
r = run("get_climate", **Q); assert r["RUNS"] == 1 and any("same folder" in t for t in seen)
server.state.update(asked=0, fail_after=None)
r = run("get_climate", **Q); assert r["RUNS"] == 4 and any("CESM2" in t for t in seen) and server.state["asked"] < 270
assert not os.path.exists(os.path.join(F, "unfinished"))
server.state["asked"] = 0; run("get_climate", **Q); assert server.state["asked"] < 5       # all here already
refused("get_climate", **dict(Q, PLACE=2)); refused("get_climate", **dict(Q, TO=2050)); refused("get_climate", **dict(Q, PLACE=0)); refused("get_climate", **dict(Q, MODELS=[], FOLDER=F + "x"))
r = run("get_climate", **dict(Q, PLACE=0, POINT="-13.05,8.6 [EPSG:4326]", MODELS=[N("GFDL-ESM4")], SCENARIOS=[1, 3], FROM=2050, TO=2051, FOLDER=F + "2")); assert r["RUNS"] == 3
r = run("weather_files", FOLDER=F, LOCAL="", ELEV=100, OUT=F + "_files"); h = open(r["REPORT"], encoding="utf-8").read(); assert "Not checked against local rain" in h and "NASA has no humidity" in h
r = run("weather_files", FOLDER=F + "2", KINDS=[1], ELEV=20, OUT=F + "2_files"); assert not os.path.exists(F + "2_files/AquaCrop") and any(x.startswith("SLP5") for x in os.listdir(F + "2_files/DSSAT"))
r = run("weather_files", FOLDER=D + "climate", LOCAL=D + "practice_rain.csv", ORDER=0, ELEV=60, CODE="pr", OUT=os.path.join(OUT, "practice"))
h = open(r["REPORT"], encoding="utf-8").read(); assert "Corrected against" in h and "nan" not in h
s = list(csv.DictReader(open(r["SUMMARY"], encoding="utf-8"))); assert len(s) == 6 and all(x["rain_mm"] for x in s)
A = sorted(os.listdir(os.path.join(OUT, "practice", "AquaCrop"))); assert len(A) == 6 * 4 + 2 and "SSP2-45.CO2" in A, A
B = sorted(os.listdir(os.path.join(OUT, "practice", "DSSAT"))); assert len(B) == 8 and "PRP09520.WTH" in B, B
refused("weather_files", FOLDER=D, OUT=F + "z"); refused("weather_files", FOLDER=F, LOCAL=D + "climate/climate_site.json", OUT=F + "z"); refused("weather_files", FOLDER=F, CODE="LONG", OUT=F + "z"); refused("weather_files", FOLDER=F, OUT=F)
plug.unload(); assert QgsApplication.processingRegistry().providerById("climateprojections") is None
print("QGIS: all tools ran")
