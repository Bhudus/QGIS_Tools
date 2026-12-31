# -*- coding: utf-8 -*-
"""Runs every tool in QGIS. Needs a Python that can import qgis."""
import os, sys, tempfile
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
name = os.path.basename(HERE); pk = import_module(name)


class Iface:
    def __init__(self): self.m = QMenu("Plugins"); self.w = QMainWindow()
    def pluginMenu(self): return self.m
    def mainWindow(self): return self.w


plug = pk.classFactory(Iface()); plug.initGui()
print("QGIS", Qgis.QGIS_VERSION, "menu items", len(plug.menu.actions()))
exec(compile(open(os.path.join(HERE, "tests", "test_core.py"), encoding="utf-8").read().replace("__file__", repr(os.path.join(HERE, "tests", "test_core.py"))), "test_core", "exec"))
OUT = os.environ.get("RD_OUT") or tempfile.mkdtemp(); os.makedirs(OUT, exist_ok=True)
D = os.path.join(HERE, "demo") + os.sep


class FB(QgsProcessingFeedback):
    def pushInfo(self, t): print("    ", t)
    def pushWarning(self, t): print("   ! ", t)
    def reportError(self, t, f=False): pass


def run(alg, tag="", **k):
    print("==", alg, tag)
    a = QgsApplication.processingRegistry().algorithmById("rainfalldesign:" + alg)
    for o in a.destinationParameterDefinitions():
        k.setdefault(o.name(), os.path.join(OUT, "%s%s_%s%s" % (alg, tag, o.name(), {"REPORT": ".html", "OUT": ""}.get(o.name(), ".csv"))))
    return processing.run("rainfalldesign:" + alg, k, feedback=FB())


JOBS.clear(); cs.WAIT = .01; cs.fetch.__defaults__ = cs.fetch.__defaults__[:3] + (.01, cs.STALL)
g = run("get_rainfall", PLACE=1, FROM=1981, TO=2026)
assert open(g["OUTPUT"]).read().startswith("date,rain_mm\n1981-01-01,1.0")
g = run("get_rainfall", "_pt", PLACE=0, POINT="700000,880000 [EPSG:32628]", FROM=2020, TO=2021)
x, y = list(JOBS.values())[-1][3]["coordinates"]; assert abs(x + 13.18) < .05 and abs(y - 7.96) < .05, (x, y)
for bad in (dict(PLACE=0), dict(PLACE=1, FROM=2020, TO=2010), dict(PLACE=0, POINT="0,60 [EPSG:4326]")):
    try: run("get_rainfall", "_bad", **bad); raise SystemExit("accepted %s" % bad)
    except QgsProcessingException as e: print("     refused:", e)
c = run("compare_gauge", SATELLITE=D + "practice_satellite.csv", GAUGE=D + "practice_gauge.csv", NAME="Practice data, made up")
r = run("rainfall_report", INPUT=c["OUTPUT"], SOURCE=1, NAME="Practice data, made up", MARGIN=20)
r2 = run("rainfall_report", "_sat", INPUT=D + "practice_satellite.csv", NAME="Practice data, made up")
r3 = run("rainfall_report", "_gauge", INPUT=D + "practice_gauge.csv", ORDER=1, SOURCE=2, MARGIN=0, NAME="Gauge <A & B>")
assert "STORMS" in r and "STORMS" not in r3 and "Provisional" in open(r2["REPORT"], encoding="utf-8").read()
assert "&lt;A &amp; B&gt;" in open(r3["REPORT"], encoding="utf-8").read() and "nan" not in open(r["REPORT"], encoding="utf-8").read()
assert len(open(r["STORMS"]).readlines()) == 25 and len(open(r["MONTHS"]).readlines()) == 32
f = run("crop_weather", INPUT=D + "practice_satellite.csv", WEATHER=D + "practice_weather.csv", PLACE=1, NAME="Practice, made up")
print("    ", sorted(os.path.relpath(os.path.join(a, x), f["OUT"]) for a, _, b in os.walk(f["OUT"]) for x in b))
t = open(f["REPORT"], encoding="utf-8").read(); assert "nan" not in t and "your weather file" in t
f = run("crop_weather", "_nasa", INPUT=D + "practice_gauge.csv", ORDER=1, SOURCE=2, PLACE=0, POINT="-11.74,7.96 [EPSG:4326]", CODE="b7", KINDS=[1]); assert os.path.exists(os.path.join(f["OUT"], "DSSAT", "B7OB1308.WTH"))
f = run("crop_weather", "_years", INPUT=g["OUTPUT"], PLACE=1, FROM=2020, TO=2021)
for bad in (dict(PLACE=0), dict(PLACE=1, FROM=1970), dict(PLACE=1, FROM=2015, TO=2012), dict(PLACE=1, CODE="B-"), dict(PLACE=1, WEATHER=D + "practice_satellite.csv")):
    try: run("crop_weather", "_bad", INPUT=D + "practice_satellite.csv", **bad); raise SystemExit("accepted %s" % bad)
    except QgsProcessingException as e: print("     refused:", e)
plug.unload(); assert QgsApplication.processingRegistry().providerById("rainfalldesign") is None
print("QGIS: all tools ran")
