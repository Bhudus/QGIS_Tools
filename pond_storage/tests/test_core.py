# -*- coding: utf-8 -*-
"""Calculations against exact answers. No QGIS needed."""
import datetime as dt, math, os, sys, tempfile
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(HERE))
from importlib import import_module
pk = os.path.basename(HERE); S = import_module(pk + ".core.storage"); B = import_module(pk + ".core.balance")
near = lambda a, b, t=1e-6: np.testing.assert_allclose(a, b, atol=t, rtol=0)
# A V-shaped valley with slope s and sides m: a bund at x = 0 holds H^3 / (3 s m) on H^2 / (s m)
s, m, H = .01, .05, np.array([1., 1.5, 2.]); off = []
def valley(c, turn=0.0):
    x = np.arange(-60 + c / 2, 300, c); y = np.arange(-90 + c / 2, 90, c); X, Y = np.meshgrid(x, y); a = math.radians(turn)
    return 50 + s * (X * math.cos(a) + Y * math.sin(a)) + m * np.abs(-X * math.sin(a) + Y * math.cos(a))
pix = lambda xy, c: np.array([((x + 60) / c, (y + 90) / c) for x, y in xy])
for c in (2, 1):
    z = valley(c); P = S.pool(z, pix([(0, -55), (0, 55)], c)); A, V = S.curve(z, P["levels"], 50 + H, c * c); off.append(1 - V / (H ** 3 / (3 * s * m))); assert P["seed"][1] * c >= 60 - c
print("short by %s%% with 2 m cells, %s%% with 1 m" % tuple(np.round(100 * o, 1) for o in off)); assert (off[1] > 0).all() and (off[1] < .035).all() and (off[1] < .6 * off[0]).all()
z = valley(1, 20); a = math.radians(20); q = [(k * -math.sin(a), k * math.cos(a)) for k in (-55, 55)]; P = S.pool(z, pix(q, 1)); V = S.curve(z, P["levels"], [52], 1)[1][0]; assert abs(V / (8 / (3 * s * m)) - 1) < .05       # a slanting bund leaks nowhere
near(S.curve(z, S.pool(z, pix(q[::-1], 1))["levels"], [52], 1)[1][0], V, 1e-9)            # drawn from either end
# The deepest ground is away from the bund: the water fills from there, and a hollow beside the bund changes nothing
X, Y = np.meshgrid(np.arange(-59.5, 300), np.arange(-89.5, 90)); z = valley(1) - 1.2 * np.exp(-((X - 60) ** 2 + Y ** 2) / 200); z[(np.abs(X - 2) < 1) & (np.abs(Y) < 1)] -= .1
P = S.pool(z, pix([(0, -55), (0, 55)], 1)); q = z[:, 61:]; near(P["bottom"], q.min()); assert P["bottom"] < 49.5
A, V = S.curve(z, P["levels"], [49.7, 52], 1); assert V[0] > 5 and (np.diff(S.curve(z, P["levels"], np.arange(P["bottom"], 52, .05), 1)[1]) < 400).all(), V; near(V[1], np.maximum(52 - q, 0).sum(), .02 * V[1])
z = valley(1); z[:, :55] -= 3; P = S.pool(z, pix([(0, -20), (0, 20)], 1)); assert P["bottom"] > 49.9 and abs(P["spill"] - 51) < .08, P["bottom"]       # lower land on the dry side is not the pond
A = S.curve(z, P["levels"], [P["spill"] + 1e-6], 1)[0][0]; assert A < 1.1 * (51 - 50) ** 2 / (s * m), A       # nor is it counted when the water runs round
# A short bund: water gets round it where the ground is 51 m. A survey that stops upstream is not the same thing
P = S.pool(valley(1), pix([(0, -20), (0, 20)], 1)); assert not P["edge"] and abs(P["spill"] - 51) < .08, P["spill"]
z = valley(1); z[:, 160:] = np.nan; P = S.pool(z, pix([(0, -55), (0, 55)], 1)); assert P["edge"] and abs(P["spill"] - 51) < .05, P["spill"]
for bad in ([(0, 80), (40, 80)], [(900, 0), (900, 9)]):
    try: S.pool(valley(1), pix(bad, 1)); raise SystemExit("accepted")
    except S.StorageError as e: print("refused:", e)
# Soil: flat ground, 2 m high, 1 m top, sides 2.5 and 2, 10 m long
near(S.earth(np.linspace(0, 10, 11), np.zeros(11), 2, 1, 2.5, 2), (10 * 2 * (1 + 2.25 * 2), 10, 2, 10))
h, A, V, soil, l, b = S.dug(20, 10, 2, 1.5, .5, 2000); near(V[-1], np.trapezoid(A, h) if hasattr(np, "trapezoid") else np.trapz(A, h), 1e-3); near(A[0], 14 * 4); near(soil, 2 / 6 * (200 + 4 * 17 * 7 + 56), 1e-6)
for bad in ((6, 6, 2, 2, .3), (20, 10, 1, 1, 1)):
    try: S.dug(*bad); raise SystemExit("accepted")
    except S.StorageError as e: print("refused:", e)
T = os.path.join(tempfile.mkdtemp(), "c.csv"); S.write_curve(T, h[::200], None, A[::200], V[::200], h[::200] * 0 + soil, h[-1]); C = S.read_curve(T); near(C[2], V[::200], .06); assert C[4] == 1.5
open(T, "w").write("a,b\n1,2\n")
try: S.read_curve(T); raise SystemExit("accepted")
except S.StorageError as e: print("refused:", e)
# Through the years. A straight-sided pond of 1000 m2 and 2 m, with no rain: it falls by 1.05 x 5 + 3 mm a day
first, n = dt.date(2001, 1, 1), 1461; yrs = [2001, 2002, 2003, 2004]; C = (np.array([0, 1, 2.]), np.array([1000, 1000, 1000.]), np.array([0, 1000, 2000.]), None, 2.0); o = np.zeros(n); e = np.full(n, 5.)
run = lambda p=o, areas=(0,), caps=(2000,), q=o, seep=3, other=0, eff=.6, c=5, when=0: S.last(p, e, yrs, first, C, list(caps), list(areas), q, seep, other, eff, c, when, 200., 50.)
v = run(q=np.where(np.arange(n) == 400, 1e5, 0))[0][:, 0, 0]; near(v[400], 2000); near(v[500], 2000 - 100 * 8.25, 1e-6); assert v[399] == 0 and v.min() >= 0
near(run(q=np.where(np.arange(n) == 400, 1e5, 0), other=2)[0][500, 0, 0], 2000 - 100 * 10.25, 1e-6)
near(run(q=np.full(n, 5.0), other=0)[0][-1, 0, 0], 0, 1e-9); near(run(q=np.full(n, 9.0))[0][-1, 0, 0], 2000, 1)
# A crop on dry soil with no rain: each ha needs its water / 0.6. Nothing is lost
v, r, y, sp = run(areas=(0, .05, .1, .3, 1, 3), q=np.where(np.arange(n) % 365 == 340, 1e4, 0)); assert y == yrs and (np.diff(r, axis=2)[:, 0, 1:] <= 1e-9).all() and r[1, 0, 1] > .95 and r[1, 0, 5] < .5
near(S.best_area(np.array([[1, 1, .95, .85], [1, .5, .4, .3], [0, .5, .4, .3]]), np.array([0, 1, 2, 3.])), [2.5, .2, 0], 1e-9)
g = np.where(np.arange(n) % 365 > 200, 3., 0); rn = np.where(np.arange(n) % 365 > 200, 12., 0); near(run(p=rn, q=g * 10, caps=(500, 2000))[0][364, :, 0], [500, 2000], 20)
# The bigger the pond, and the less it leaks, the more crop
k = [S.best_area(run(areas=np.r_[0, np.geomspace(.01, 5, 40)], q=np.where(np.arange(n) % 365 == 340, 1e4, 0), caps=(c,), seep=x)[1][1:, 0], np.r_[0, np.geomspace(.01, 5, 40)]).mean() for c, x in ((1000, 3), (2000, 3), (2000, .5), (2000, 10))]
print("crop, ha:", np.round(k, 2)); assert k[0] < k[1] < k[2] and k[3] < k[1]
need = sum(d * x for d, x in B.CROPS[5][2]) * 5 * B.ENOUGH; assert k[2] * 1e4 * need / 1000 / .6 < 2000 + k[2] * 1e4 * .2 / .6            # not more than pond and soil hold
print("core OK")
