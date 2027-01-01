# -*- coding: utf-8 -*-
"""Checks catchments, flows and water yield against known answers."""
import math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))
from importlib import import_module
pk = os.path.basename(HERE)
terrain, flow = import_module(pk + ".core.terrain"), import_module(pk + ".core.flow")
near = lambda a, b, t: np.testing.assert_allclose(a, b, atol=t)

# A V-shaped valley 41 cells wide: sides 10%, bed 1%, draining south. The catchment of a bed cell
# is every row above it (and the outer walls), so the area is known exactly.
R, C, cell = 80, 41, 30.
rr, cc = np.mgrid[0:R, 0:C]
z = 100 + np.abs(cc - 20) * 3.0 * 10 + (R - rr) * .3        # steep sides, so water runs straight to the bed
bad = np.zeros_like(z, bool)
t = terrain.catchment(z, bad, cell, (60, 23), reach=150, stream_ha=5)
r, c = divmod(t["outlet"], C); assert (c, abs(r - 60) <= 1) == (20, True), (r, c)
M = t["inside"]; assert M[1:r - 22, 1:-1].all() and not M[r + 1:].any(); assert t["cut"]        # it reaches the grid edge
# With a rim round it, the same valley is closed off and must not be reported as cut
Z = np.full((R + 10, C + 10), 0.0); Z[5:-5, 5:-5] = z
d = np.zeros_like(Z); q = np.minimum.reduce([np.arange(R + 10)[:, None] + np.zeros(C + 10), np.arange(C + 10)[None] + np.zeros((R + 10, 1)), np.arange(C + 10)[::-1][None] + np.zeros((R + 10, 1))])
Z = np.where(q < 5, 800 - (5 - q) * 40, Z); Z[-5:, :] = np.where(np.abs(np.arange(C + 10) - 25) < 2, 90, 800)[None]
t = terrain.catchment(Z, np.zeros_like(Z, bool), cell, (60, 25), 150, 5); assert not t["cut"] and t["on_stream"]
# From the valley alone, less the sides running diagonally below the outlet, to the valley and its ridge cells
assert 54 * C * 900 / 1e6 <= t["area_km2"] <= 58 * (C + 2) * 900 / 1e6, t["area_km2"]
# Longest path: down the bed plus along a side
assert t["path_m"] > 55 * cell and t["path_m"] < (55 + 25) * cell * 1.42 and t["path"][-1] == t["outlet"]
# A pit in the bed must not stop the water, and flat ground must drain
P = Z.copy(); P[30:33, 24:27] -= 40; P[40:46, 22:29] = P[46, 25]
u = terrain.catchment(P, np.zeros_like(P, bool), cell, (60, 25), 150, 5); near(u["area_km2"], t["area_km2"], .02)
# Every cell drains to the edge without loops, on rough ground with a hole of missing data
rng = np.random.default_rng(1); n = 90; z = rng.normal(size=(n, n)).cumsum(0).cumsum(1) * .1; bad = np.zeros_like(z, bool); bad[40:50, 40:46] = True
to, order = terrain.flood(z, bad); assert len(order) == (~bad).sum(); to, F = terrain.steepest(z, bad, to, order); acc, seq = terrain.accumulate(to, order, F)
near(acc[(to < 0) & ~bad.ravel()].sum(), (~bad).sum(), 1e-6)
for i in order[::37]:
    k = 0
    while to[i] >= 0: assert F.ravel()[to[i]] <= F.ravel()[i]; i = to[i]; k += 1; assert k < n * n
# upstream() agrees with following every cell down
out = int(np.argmax(np.where(to >= 0, acc, 0))); inside = terrain.upstream(to, seq, out); near(inside.sum(), acc[out], 1e-6)
# Known streams steer the flow
z = np.fromfunction(lambda r, c: 50 - r * .1 + 0 * c, (40, 40)); b = np.zeros((40, 40), bool); b[:, 30] = True
v = terrain.catchment(z, np.zeros_like(b), 30, (35, 28), 150, 5, b); assert v["outlet"] % 40 == 30

# Runoff: P = 100 mm, CN 80 gives S = 63.5, Q = (100-12.7)^2 / (100+50.8) = 50.54 mm
near(flow.runoff(100, 80), 87.3 ** 2 / 150.8, 1e-9); assert flow.runoff(10, 70) == 0
near(flow.wet(70), 23 * 70 / 19.1, 1e-9)
near(flow.curve_number({"FOREST": 50, "BUSH": 0, "GRASS": 0, "CROPS": 50, "VILLAGE": 0, "SWAMP": 0}, 2), 77, 1e-9)
try: flow.curve_number({k: 10 for k, _, _ in flow.COVERS}, 1); raise SystemExit("60% accepted")
except terrain.ValleyError: pass
# Lag: L = 5000 ft, S = 2.5 in, Y = 4%: 5000^.8 x 3.5^.7 / (1900 x 2) = 0.576 h, Tc = 0.959 h
near(flow.tc_lag(5000 * .3048, .04, 80), 5000 ** .8 * 3.5 ** .7 / 3800 / .6, 1e-9); near(flow.tc_lag(5000 * .3048, .04, 80), .959, .01)
near(flow.tc_kirpich(1000, .01), .0195 * 1000 ** .77 * .01 ** -.385 / 60, 1e-12); near(flow.tc_kirpich(1000, .01), .391, .005)
# Storm: all the rain, and the wettest hour as described
for n, s in zip(flow.SHAPE_N, (.28, .35, .45)):
    h = flow.storm(100, n); near(h.sum(), 100, 1e-9); near(np.convolve(h, np.ones(20)).max(), 100 * s, 1); assert (h >= 0).all()
# Hydrograph: volume is runoff x area, and a short burst peaks at the textbook 0.208 A Q / Tp
for prf in flow.PEAK:
    q = flow.hydrograph(150, .33, 80, 5, 1.5, prf); near(q.sum() * flow.DT * 3600, float(flow.runoff(150, 80)) * 5000, 1)
old = flow.storm; flow.storm = lambda p, n: np.concatenate([[p], np.zeros(479)])
near(flow.hydrograph(100, 0, 99.99, 1, 2, 484).max(), .208 * 100 / (.025 + 1.2) * (100 - .01) / 100, .25); flow.storm = old
f = flow.flows({2: 80, 10: 120, 100: 180}, 5, 4000, .05, .01, 72); w = flow.flows({2: 80, 10: 120, 100: 180}, 5, 4000, .05, .01, 72, True, 2, 0)
for a, b in zip(f["rows"], w["rows"]): assert a["low"] <= a["peak"] <= a["high"] and b["peak"] > a["peak"] and b["high"] >= b["peak"]
assert flow.flows({10: 120}, 5, 4000, .05, .01, 72, bottom=1)["rows"][0]["peak"] < f["rows"][1]["peak"]

# Water yield: with rain always above evaporation, everything but evaporation leaves
R = np.full((30, 12), 200.); y = flow.water_yield(R, [100] * 12); near(y[5:].sum(1), 1200, 1e-6)
ys, rain = flow.read_months(os.path.join(HERE, "demo", "practice_months.csv")); assert len(ys) == 30
y = flow.water_yield(rain); share = y.sum() / rain.sum(); dry = (y[:, :4].sum() + y[:, 11].sum()) / y.sum()
print("yield %.0f%% of rain, December to April %.0f%% of flow" % (100 * share, 100 * dry)); assert .5 < share < .75 and .11 <= dry <= .17
s = flow.read_storms(os.path.join(HERE, "demo", "practice_storms.csv")); assert sorted(s) == [2, 5, 10, 25, 50, 100]
for g, p in ((flow.read_storms, "practice_months.csv"), (flow.read_months, "practice_storms.csv")):
    try: g(os.path.join(HERE, "demo", p)); raise SystemExit("wrong file accepted")
    except terrain.ValleyError: pass
print("core: all checks passed")
