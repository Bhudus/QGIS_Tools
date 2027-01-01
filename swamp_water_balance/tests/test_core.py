# -*- coding: utf-8 -*-
"""Calculations: water is conserved, hand cases, and the answers move the right way. No QGIS needed."""
import datetime as dt, math, os, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(HERE))
from importlib import import_module
pk = os.path.basename(HERE); B = import_module(pk + ".core.balance"); R = import_module(pk + ".core.report")
near = lambda a, b, t=1e-6: np.testing.assert_allclose(a, b, atol=t, rtol=0)
first, n = dt.date(2001, 1, 1), 3652; day = np.array([(first + dt.timedelta(i)).timetuple().tm_yday for i in range(n)])
rng = np.random.default_rng(3); wetness = np.clip(np.sin((day - 100) / 230 * np.pi), 0, 1) * (day > 100) * (day < 330)
p = np.where(rng.random(n) < .75 * wetness, rng.exponential(18, n), 0); e = 4.2 - 1.2 * wetness

# One day of the swamp: nothing is lost, and hand values
w0 = rng.uniform(-200, 100, 5000); P, G, E = rng.exponential(10, 5000), rng.exponential(5, 5000), rng.uniform(1, 7, 5000)
w1, use, take, lost, spill = B.step(w0, P, G, E, 100.0, 100.0, 4.0, 200.0, .2); near(w0 + P + take - use - lost - spill, w1, 1e-9)
assert (w1 <= 100).all() and (w1 >= -200 - 1e-9).all() and (take <= G + 1e-9).all() and (use <= E + 1e-9).all()
near(B.step(np.array([10.]), 0, 3, 5, 100, 100, 4, 200, .2)[0], 4)                 # 10 + 3 - 5 - 4
near(B.step(np.array([-120.]), 0, 0, 5, 100, 100, 4, 200, .2)[1], 2.5)               # half of the 160 mm is left: half the use
near(B.runoff(np.array([100.]), 76), (100 - .2 * (25400 / 76 - 254)) ** 2 / (100 + .8 * (25400 / 76 - 254)))
# Hills: what comes in goes out. Steady rain of 10 and evaporation of 4 gives 6 a day; springs fall to 1/e in k days
q, s = B.hills(np.full(3000, 10.), np.full(3000, 4.), 40, 150, [20, 60]); near((q[:, None] + s)[-1], 6, 1e-6)
pp = np.r_[np.full(800, 10.), np.zeros(100)]; q, s = B.hills(np.r_[pp], np.full(900, 4.), 40, 150, [60]); near(s[861, 0] / s[801, 0], math.exp(-1), 1e-6)
q, s = B.hills(p, e, 76, 150, [30, 60, 120]); t = (q.sum() + s.sum(0)); assert np.ptp(t) < .02 * t.mean(); assert (s[:, 2][day == 90] > s[:, 0][day == 90]).all()
# The Valley Catchment plugin's monthly model gives a similar yearly total
if os.path.isdir(os.path.join(os.path.dirname(HERE), "valley_catchment")):
    V = import_module("valley_catchment.core.flow"); yr = np.array([(first + dt.timedelta(i)).year for i in range(n)]); mo = np.array([(first + dt.timedelta(i)).month for i in range(n)])
    M = np.array([[p[(yr == y) & (mo == m)].sum() for m in range(1, 13)] for y in range(2001, 2011)]); et = [e[mo == m].sum() / 10 for m in range(1, 13)]
    a, b = V.water_yield(M, et).sum() / 10, (q.sum() + s[:, 1].sum()) / 10; print("yearly flow, mm: monthly model %.0f, this one %.0f" % (a, b)); assert abs(a / b - 1) < .12
# A crop by hand: no rain, full soil, no hill water. It lives on the soil until half of it is gone
k = B.CROPS[4][2]; z = np.zeros(400); r = B.crop(4, [0], np.zeros(400), z, np.full(400, 5.), z, [1.0], 4, 200, 100)[0, 0]; need = [5 * v for m, v in k for _ in range(m)]
w, got = 0.0, 0.0
for d in need:
    u = d * min(1, (200 + w) / 100); w -= u; got += u
near(r, got / sum(need), 1e-9); assert .5 < r < 1
near(B.crop(4, [0], np.zeros(400), z, np.full(400, 5.), np.full(400, 6.), [1.0], 4, 200, 100), 1, 1e-9)      # enough from the hills
assert (np.diff(B.crop(0, [100, 400], np.zeros(n), p * 0, e, np.full(n, 2.), B.GRID, 4, 200, 100), axis=1) <= 1e-9).all()          # more land, less for each
near(B.best_area(np.array([[1, 1, 1, 1, .95, .85, .8, .7, .6, .5, .4, .3], [1.] * 12, [.5] * 12])), [.35, 1, 0], 1e-9)
# The whole study moves the right way
S = lambda **k: B.study(p, e, first, **dict(dict(km2=.5, ha=10, cn=76, soil=150, k=40, share=.3, seep=4, fill=200, pond=100, crop2=0, when2=0), **k))
a = S(); near(a["wet"].sum(1), 1, 1e-9); g = lambda r: r["area"][0][0]; print("rice planted 1 Jan: %.2f ha; driest month %.2f l/s" % (g(a), a["flow_dry"].min()))
assert g(S(k=100)) > g(a) and g(S(share=.6)) > g(a) and g(S(seep=1)) >= g(a) and g(S(km2=1)) > g(a) and g(S(crop2=5)) > g(a) and g(S(share=0)) == 0
assert a["plant"][0, 12] >= a["plant"][0, 0]; near(a["sens"][2][a["sens"][0].index(40)][a["sens"][1].index(.3)], g(a), 1e-9); near(a["seep"][1][a["seep"][0].index(4)], g(a), 1e-9)
# Measured flows find the springs again
q, s = B.hills(p, e, 76, 150, [90]); i = [1100, 1120, 1150, 1180]; f = [(first + dt.timedelta(j), float(s[j, 0] * .4 * 1000 / 86.4)) for j in i]; kk, m, off = B.fit_k(p, e, 76, 150, first, f, .4); print("springs of 90 days found as", kk); assert abs(kk / 90 - 1) < .06 and off < 1.05
T = tempfile.mkdtemp(); c = os.path.join(T, "f.csv")
open(c, "w").write("\ufefftype,site,date,flow_ls,rain_before\nStream flow,A,2003-02-01,3.5,none for a week\nStream flow,A,2003-02-09,30,raining now\nRain,A,2003-02-10,,\nStream flow,B,2003-02-01,9,none for a week\n")
assert B.read_flows(c, "a") == ([(dt.date(2003, 2, 1), 3.5)], 1)
for bad in ("", "C"):
    try: B.read_flows(c, bad); raise SystemExit("accepted")
    except B.WaterError as x: print("refused:", x)
assert len(B.at_dates(s * 1.0, first, [dt.date(2027, 2, 1)])) == 1
V = dict(ha=10, km2=.5, cn=76, soil=150, k=40, share=.3, seep=4, fill=200, pond=100, crop=0, when=0); t = R.report("<x>", V, a, 2001, 2010, None, []); assert "nan" not in t and "<x>" not in t
print("core OK")
