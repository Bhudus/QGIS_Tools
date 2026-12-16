"""Run: python3 drainage_water_recycling/test/test_core.py (needs numpy, no QGIS)."""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core import reservoir as R, soil as So  # noqa: E402


def close(a, b, rel=1e-3):
    assert abs(a - b) <= rel * max(abs(b), 1e-12), (a, b)


def test_volume_by_layers():
    L, W, D, z, n = 500.0, 300.0, 10.0, 3.0, 20000
    by = sum(R.water_area(L, W, D, z, (i + .5) * D / n) for i in range(n)) * D / n
    close(R.volume(L, W, D, z), by, 1e-6)
    t = R.stage_table(L, W, D, z, 700.0)
    close(t[-1][3] * 43560, by, 1e-6)
    assert t[0][3] == 0 and t[0][0] == 690.0 and t[-1][0] == 700.0


def test_flat_ground_by_hand():
    """Cut and fill on level ground from frustum volumes."""
    L, W, D, zi, zo, F, C = 400.0, 260.0, 10.0, 3.0, 3.0, 2.0, 10.0
    s = R.Shape(L, W, D, zi, zo, F, C, cell=1.0)
    g = np.full(s.d.shape, 100.0)
    full = 101.5                                     # water 1.5 ft above ground
    cut, fill = s.earthwork(g, full)
    close(cut, R.volume(L, W, D, zi, 1.5), 3e-3)     # dug below ground = water below ground
    def ring(h):                                     # area of fill h ft above the ground
        o, i = 2 * (s.out + (3.5 - h) * zo), 2 * (h - 1.5) * zi
        return (L + o) * (W + o) - (L + i) * (W + i)
    by = sum(ring((k + .5) * 3.5 / 700) for k in range(700)) * 3.5 / 700
    close(fill, by, 1e-2)


def test_balance_and_water_level():
    L, W = R.dimensions(3 * 43560, 1.5)
    close(L * W, 3 * 43560)
    s = R.Shape(L, W, 10.0, 3.0, 3.0, 2.0, 10.0)
    g = 100.0 + 0.01 * s.u + 0.005 * s.v
    full = s.balance(g, 1.2)
    e = s.evaluate(g, full)
    close(e["cut"], 1.2 * e["fill"], 1e-3)
    assert e["ties_in"] and 100 < full < 108
    close(R.ground_slope(s, g), 100 * math.hypot(.01, .005), 1e-6)
    low = g[np.abs(s.d - s.out) < 8].min()
    assert abs(e["bank_ft"] - (full + 2 - low)) < 0.2


def test_fit_depth():
    assert R.fit_depth(100.0, 10.0, 3.0) == 10.0
    assert R.fit_depth(40.0, 10.0, 3.0) == 5.0


def test_points_turn():
    s = R.Shape(200.0, 100.0, 5.0, 3.0, 3.0, 1.0, 8.0)
    x, y = s.points(1000.0, 2000.0, math.pi / 2)
    close(x.mean(), 1000.0)
    assert (y.max() - y.min()) > (x.max() - x.min())
    c = R.corners(R.box_at(200, 100, 0), 0, 0, math.pi / 2)
    assert max(abs(p[1]) for p in c) == 100 and max(abs(p[0]) for p in c) - 50 < 1e-9


def test_soil():
    hz = [{"top": 0, "bottom": 50.8, "ksat": 9.0, "awc": .22},
          {"top": 50.8, "bottom": 152.4, "ksat": 2.0, "awc": .16}]
    s = So.summarize(hz, None)
    close(s["awc"], (20 * .22 + 16 * .16) / 36)
    assert s["ksat_high"] == 2.0 and So.seepage_class(2.0) == "low" and So.seepage_class(20) == "high"
    assert So.summarize([], None) is None


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
