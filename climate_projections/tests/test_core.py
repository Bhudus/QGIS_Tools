# -*- coding: utf-8 -*-
"""Checks the calculations against known answers, and the download against a stand-in server. No QGIS."""
import datetime as dt
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(HERE, "tests")]
from importlib import import_module                                                # noqa: E402
pk = os.path.basename(HERE)
net, nex, w, crop, report = (import_module(pk + ".core." + k) for k in ("net", "nex", "weather", "crop", "report"))
import server                                                                     # noqa: E402
from make_demo import make                                                        # noqa: E402

net._use_urllib = "qgis.core" not in sys.modules
net.time = type("T", (), {"sleep": staticmethod(lambda s: None)})


def near(a, b, tol):
    assert abs(a - b) <= tol, (a, b)


# FAO 56: example 8 (20 S, 3 September), and example 18 (Brussels, 6 July)
near(float(w.ra(np.array([246]), -20)[0]), 32.2, .1)
d = w.Daily(dt.date(2001, 7, 6), {"tmin": [12.3], "tmax": [21.5], "rain": [0], "srad": [22.07], "rh": [100 * 1.409 / 1.997], "wind": [10 / 3.6]})
near(w.wind2(d)[0], 2.078, .005); near(w.vapour(d)[0], 1.409, .002); near(w.eto(d, 50.8, 100)[0], 3.88, .03)
near(w.dewpoint(np.array([1.409]))[0], 12.05, .1)                                 # es(12.05) = 1.41
x = make(1995, 2014, 5)
hi, lo = w.eto(x, 8, 50).mean(), w.eto(x, 8, 450).mean(); print("ETo at 50 and 450 m: %.2f and %.2f mm a day" % (hi, lo)); assert abs(hi / lo - 1) < .03

# Calendars
v = np.arange(365.); u = w.year_days
assert len(nex.to_calendar(v, 2001)) == 365 and len(nex.to_calendar(v, 2004)) == 366
assert nex.to_calendar(v, 2004)[59] == 58.5 and nex.to_calendar(v, 2004, True)[59] == 0 and nex.to_calendar(v, 2004)[60] == 59
z = np.random.default_rng(1).random(360)
for y in (2001, 2004):
    t = nex.to_calendar(z, y, True); assert len(t) == u(y); near(t.sum(), z.sum(), 1e-9)
    assert t[-1] == z[-1] and nex.to_calendar(z, y)[0] == z[0]

# Correction: the past takes on the local record; the change of the climate model stays
obs = make(1985, 2014, 1); h = make(1985, 2014, 2, .7, 1.2); f = make(2031, 2060, 3, .7 * 1.15, 1.2, 2.0)
local = {k: dict(zip(obs.ord.tolist(), obs.v[k] + (1 if k != "rain" else 0))) for k in ("rain", "tmin", "tmax")}
p, (q,), done, span = w.correct(h, [f], local)
assert done == ["rain", "tmin", "tmax"] and span == (1985, 2014, 30)
S = lambda d: d.v["rain"].sum() / 30                                              # noqa: E731
near(S(p) / S(obs), 1, .01); near((p.v["rain"] >= 1).mean(), (obs.v["rain"] >= 1).mean(), .004)
near(np.percentile(p.v["rain"], 99.5), np.percentile(obs.v["rain"], 99.5), 2.5)
for m in range(1, 13):
    near(p.v["rain"][p.month == m].sum() / obs.v["rain"][obs.month == m].sum(), 1, .03)
print("rain: model %.0f, corrected %.0f, local %.0f; change %.1f%% before, %.1f%% after" % (S(h), S(p), S(obs), 100 * S(f) / S(h) - 100, 100 * S(q) / S(p) - 100))
near(S(q) / S(p), S(f) / S(h), .05)
near(q.v["tmax"].mean() - p.v["tmax"].mean(), f.v["tmax"].mean() - h.v["tmax"].mean(), .02); near(p.v["tmin"].mean(), obs.v["tmin"].mean() + 1, .02)
assert (q.v["tmin"] <= q.v["tmax"]).all() and q.v["srad"] is not f.v["srad"] and (q.v["srad"] == f.v["srad"]).all()
# A record for part of the past, with gaps
part = {"rain": {o: r for o, r in local["rain"].items() if dt.date.fromordinal(o).year >= 1999 and o % 40}}
p2, (q2,), _, sp = w.correct(h, [f], part); assert sp == (1999, 2014, 16) and p2.v["rain"].max() < 400; near(S(p2) / S(obs), 1, .06); near(S(q2) / S(p2), S(f) / S(h), .08)
try:
    w.correct(h, [f], {"rain": {o: r for o, r in local["rain"].items() if dt.date.fromordinal(o).year >= 2008}}); raise SystemExit("short record accepted")
except w.ClimateError as e:
    print("refused:", e)

# CO2
c = crop.co2(); assert c["ssp585"][2100] > 1100 and c["ssp126"][2100] < 460 and c["historical"][2000] == c["ssp585"][2000] and len(c["ssp245"]) == 151
names = {crop.station("BO", m, s) for m in nex.MODELS for s in ["historical"] + nex.SCENARIOS}; assert len(names) == 175 and all(len(n) == 4 for n in names)

# Download
nex.BASE = server.start(); T = tempfile.mkdtemp(); log = []
get = lambda m, s, a, b, t="a", **k: nex.fetch(m, s, -11.74, 7.96, a, b, os.path.join(T, t), log.append, **k)       # noqa: E731
g = get("GFDL-ESM4", "historical", 2003, 2005)
assert len(g) == 1096 and g.cell == (-11.625, 7.875) and g.notes["rh"] == 3 and g.notes["srad"] == 3 and g.notes["missing"] == [] and not os.path.exists(os.path.join(T, "a"))
raw = server.values("GFDL-ESM4", "historical", "pr", 2003) * 86400
near(g.v["rain"][:365].sum(), raw[raw >= .1].sum(), .01); near(g.v["tmax"][5], server.values("GFDL-ESM4", "historical", "tasmax", 2003)[5] - 273.15, .001)
near(g.v["srad"][7], server.values("GFDL-ESM4", "historical", "rsds", 2003)[7] * .0864, .001)
k = get("UKESM1-0-LL", "ssp245", 2031, 2032); assert len(k) == 731 and k.notes["missing"] == ["rh"] and "rh" not in k.v and np.isfinite(w.eto(k, 8, 50)).all()
server.state["flaky"] = 7; get("GFDL-ESM4", "ssp245", 2031, 2033); server.state["flaky"] = 0             # some requests fail once
server.state.update(asked=0, fail_after=12)
try: get("GFDL-ESM4", "ssp245", 2031, 2035); raise SystemExit("no error")
except net.NetError: pass
kept = len(os.listdir(os.path.join(T, "a"))); assert kept >= 3
server.state.update(asked=0, fail_after=None); r = get("GFDL-ESM4", "ssp245", 2031, 2035); assert server.state["asked"] == 8 + 30 - kept, (server.state, kept)
for m, s in (("CESM2", "ssp245"), ("NESM3", "ssp245")):
    try: get(m, s, 2031, 2032); raise SystemExit("no error")
    except (w.ClimateError, net.NetError) as e: print("refused:", str(e).split("\n")[0])
try: nex.fetch("GFDL-ESM4", "ssp245", -1, 0, 2031, 2032, os.path.join(T, "sea")); raise SystemExit("sea accepted")
except w.ClimateError as e: print("refused:", e)
try: get("GFDL-ESM4", "ssp585", 2031, 2032, stop=lambda: True); raise SystemExit("not stopped")
except nex.Stopped: pass

# Files
w.write_csv(r, os.path.join(T, "r.csv")); r2 = w.read_csv(os.path.join(T, "r.csv")); assert len(r2) == len(r) and abs(r2.v["rain"] - r.v["rain"]).max() < .051
n = crop.write_aquacrop(T, r, w.eto(r, 8, 50), "Bo", "GFDL-ESM4", "ssp245"); assert n == "Bo_GFDL-ESM4_ssp245_2031-2035"
L = open(os.path.join(T, n + ".PLU")).read().splitlines(); assert len(L) == 8 + 1826 and L[4].startswith("  2031  :")
f = crop.write_dssat(T, r, "Bo", "GFDL-ESM4", "ssp245", "BO", 7.96, -11.74, 100); assert f == "BOP23105.WTH"
L = open(os.path.join(T, f)).read().splitlines(); assert len(L) == 5 + 1826 and L[5].startswith("2031001") and L[-1].startswith("2035365") and len(set(map(len, L[5:]))) == 1; print(L[3]); print(L[4]); print(L[5])
print("core: all checks passed")
