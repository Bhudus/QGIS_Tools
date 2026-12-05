"""Synthetic field: lighter tile stripes 1.5 m wide every 18 m at azimuth 30 deg,
on a soil-pattern background with noise; a main at azimuth 120 deg."""
import math, os, sys, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from existing_tile_finder.core import lines as L

def field(dx=0.6, n=700, spacing=18.0, az=30.0, seed=1):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] * dx
    north = (n * dx) - y                       # row 0 at top
    t = math.radians(az)
    off = -x * math.cos(t) + north * math.sin(t)
    d = (off % spacing); d = np.minimum(d, spacing - d)
    stripes = 6.0 * np.exp(-d**2 / (2 * 0.65**2))
    t2 = math.radians(az + 90)
    off2 = -x * math.cos(t2) + north * math.sin(t2) - 200
    main = 6.0 * np.exp(-off2**2 / (2 * 0.8**2))
    bg = 40 * np.sin(x / 60) + 30 * np.cos(north / 45) + 0.05 * x
    img = 100 + bg + stripes + main + rng.normal(0, 3, (n, n))
    mask = np.hypot(x - n*dx/2, north - n*dx/2) < n*dx*0.47
    gt = (500000.0, dx, 0.0, 4400000.0 + n * dx, 0.0, -dx)
    return img, mask, gt

def test_find():
    img, mask, gt = field()
    t0 = time.time()
    z = L.detrend(img, mask, 60 / 0.6)
    sc, ang = L.line_strength(z, 2.0 / 0.6, 20 / 0.6, 24, "lighter")
    edge = mask.copy()
    lines = L.trace(sc, ang, gt, threshold=2.5, min_len=40, gap=15, angle_tol=15)
    dirs = L.directions(lines)
    s_acf, s_gap, nsel = L.spacing(lines, dirs[0][0])
    print("time %.1fs lines %d total %.0f m dirs %s spacing acf %s gap %s (%d)" % (
        time.time() - t0, len(lines), sum(l["length"] for l in lines),
        [(round(a, 1), round(s, 2)) for a, s in dirs], s_acf, s_gap, nsel))
    assert L.adiff(dirs[0][0], 30) < 3, dirs
    assert any(L.adiff(l["azimuth"], 120) < 3 and l["length"] > 150 for l in lines)
    assert s_acf and abs(s_acf - 18) <= 1.0, s_acf
    assert s_gap and abs(s_gap - 18) <= 1.5, s_gap

def test_noise_only():
    rng = np.random.default_rng(3)
    img = rng.normal(100, 3, (300, 300)); mask = np.ones_like(img, bool)
    gt = (0, 0.6, 0, 180, 0, -0.6)
    z = L.detrend(img, mask, 100)
    sc, ang = L.line_strength(z, 3.3, 33, 24, "lighter")
    lines = L.trace(sc, ang, gt, threshold=2.5, min_len=40)
    print("noise lines", len(lines))
    assert len(lines) <= 2

def test_simplify_join():
    a = [(0, 0), (10, 0.1), (20, 0)]
    assert L.simplify(a, 0.5) == [(0, 0), (20, 0)]
    j = L.join_lines([[(0, 0), (20, 0)], [(30, 0.5), (50, 0.5)], [(20, 10), (20, 30)]], 12, 15)
    assert len(j) == 2 and any(len(l) == 4 for l in j)

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
