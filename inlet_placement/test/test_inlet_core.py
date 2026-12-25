"""Checks of the pond shares and the falling-head drawdown (no QGIS needed).

    python3 inlet_placement/test/test_inlet_core.py
"""
import importlib
import math
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pkg = types.ModuleType("inlet_pkg")            # the modules without the QGIS __init__
pkg.__path__ = [HERE]
sys.modules["inlet_pkg"] = pkg
C = importlib.import_module("inlet_pkg.inlet_core")

CELL = 5.0
Y, X = np.mgrid[0:80, 0:80]


def bowl(x, y, r, bottom):
    return bottom + (10.0 - bottom) * (np.hypot(X - x, Y - y) / r) ** 2


def ponds(dem, threshold=0.75):
    lab, n = C.label_regions(10.0 - dem > threshold)
    return lab, n, C.pond_stats(dem, np.ones(dem.shape, bool), lab, n, CELL)


def simulate(s, d_in, cd=0.6, q_max=None, dt=5.0):
    """Hours to empty by stepping the water level down in time."""
    k = cd * math.pi * (d_in / 12) ** 2 / 4 * math.sqrt(2 * C.G)
    b = np.sort(s["bottom"])
    h, t = float(s["top"].max()), 0.0
    while h > 1e-4 and t < 1e7:
        area = np.searchsorted(b, h, side="left") * CELL * CELL
        q = k * math.sqrt(h)
        h -= (min(q, q_max) if q_max else q) * dt / area
        t += dt
    return t / 3600


def test_single_pond():
    dem = np.minimum(10.0, bowl(40, 40, 20, 8.0))
    _, n, (s,) = ponds(dem)
    assert n == 1 and s["pond_id"] == 1 and s["below"] < 1e-6
    assert math.isclose(s["volume"], (10 - dem).sum() * 25)
    assert math.isclose(s["volume"], s["pond_volume"])


def test_shared_pond_adds_up():
    dem = np.minimum(10.0, np.minimum(bowl(28, 40, 14, 8.0), bowl(52, 40, 14, 8.0)))
    _, n, st = ponds(dem)
    total = (10 - dem).sum() * 25
    assert n == 2 and st[0]["pond_id"] == st[1]["pond_id"]
    assert math.isclose(sum(s["volume"] for s in st), total)
    assert abs(st[0]["volume"] - st[1]["volume"]) < 0.05 * total     # alike lobes
    assert all(math.isclose(s["pond_volume"], total) for s in st)


def test_unequal_lobes_and_separate_pond():
    dem = np.minimum(10.0, np.minimum(bowl(24, 30, 16, 7.0), bowl(46, 30, 10, 8.5)))
    dem = np.minimum(dem, bowl(40, 66, 9, 8.0))
    _, n, st = ponds(dem)
    assert n == 3 and len({s["pond_id"] for s in st}) == 2
    assert math.isclose(sum(s["volume"] for s in st), (10 - dem).sum() * 25)
    assert st[0]["volume"] > 2 * st[1]["volume"]


def test_shape_factors():
    for p, factor in ((0, 2.0), (1, 4 / 3), (2, 1.2)):
        # ground heights whose stage-area curve is A ~ h^p
        u = (np.arange(200000) + 0.5) / 200000
        z = 2.0 * u ** (1 / p) if p else np.zeros_like(u)
        top = np.full(z.shape, 2.0)
        q = C.drawdown_flow(top, z, 1.0, 2.0, 24.0)
        mean = (top - z).sum() / 86400
        assert abs(q / mean - factor) < 0.01, (p, q / mean)


def test_orifice_meets_drawdown():
    dem = np.minimum(10.0, bowl(40, 40, 20, 8.0))
    s = ponds(dem)[2][0]
    q = C.drawdown_flow(s["top"], s["bottom"], CELL, s["depth"], 24.0)
    d = C.orifice_diameter(q, s["depth"])
    assert abs(C.drain_hours(s["top"], s["bottom"], CELL, d) - 24.0) < 1e-6
    assert abs(simulate(s, d) - 24.0) < 0.3
    for cap in (0.7 * q, 0.4 * q):                                   # the lead governs
        t = C.drain_hours(s["top"], s["bottom"], CELL, d, q_max=cap)
        assert t > 24.0 and abs(t - simulate(s, d, q_max=cap)) < 0.01 * t


def test_water_below_the_inlet():
    dem = np.minimum(10.0, bowl(40, 40, 20, 8.0))
    lab = ((X > 50) & (10 - dem > 0.2)).astype(int)                  # misses the deepest spot
    s = C.pond_stats(dem, np.ones(dem.shape, bool), lab, 1, CELL)[0]
    want = np.clip(s["low"] - dem, 0, None).sum() * 25
    assert want > 0 and math.isclose(s["below"], want, rel_tol=1e-6)


def test_dry_depression():
    dem = 10.0 + 0.01 * X
    lab = (np.hypot(X - 40, Y - 40) < 5).astype(int)
    s = C.pond_stats(dem, np.ones(dem.shape, bool), lab, 1, CELL)[0]
    assert s["volume"] == 0 and s["pond_id"] == 0
    assert C.drawdown_flow(s["top"], s["bottom"], CELL, s["depth"], 24.0) == 0


if __name__ == "__main__":
    for name, f in sorted(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print("ok", name)
