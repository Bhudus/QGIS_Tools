import math, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from existing_tile_finder.core import georef as G

def test_helmert_affine_poly():
    rng = np.random.default_rng(0)
    src = rng.uniform(0, 500, (8, 2))
    th = math.radians(12); k = 1.7
    dst = np.column_stack([k*(math.cos(th)*src[:,0]-math.sin(th)*src[:,1])+1000,
                           k*(math.sin(th)*src[:,0]+math.cos(th)*src[:,1])+2000])
    for m in ("helmert", "affine", "poly2"):
        t = G.fit(src, dst, m)
        assert t["rms"] < 1e-6, (m, t["rms"])
    t = G.fit(src, dst, "helmert")
    assert abs(t["scale"] - k) < 1e-9 and abs(t["rotation"] - 12) < 1e-9
    noisy = dst.copy(); noisy[3] += (30, 0)
    t = G.fit(src, noisy, "affine")
    assert int(np.argmax(t["residuals"])) == 3

def test_place_and_gt():
    gt = G.place(1000, 500, (0, 0, 200, 200), 0)
    assert abs(gt[1] - 0.2) < 1e-12 and abs(gt[5] + 0.2) < 1e-12
    assert abs(gt[0]) < 1e-9 and abs(gt[3] - 150) < 1e-9
    gtr = G.place(1000, 500, (0, 0, 200, 200), 30)
    c, r = G.to_pixel(gtr, 100, 100)
    assert abs(c - 500) < 1e-6 and abs(r - 250) < 1e-6
    # fit maps placed scan onto truth; composed gt sends pixels to truth
    src = [(0, 150), (200, 150), (200, 50), (0, 50)]
    dst = [(1000 + x * 2, 5000 + y * 2) for x, y in src]
    t = G.fit(src, dst, "affine")
    g2 = G.geotransform_for_affine(t, gt)
    x = g2[0] + 1000 * g2[1] + 500 * g2[2]; y = g2[3] + 1000 * g2[4] + 500 * g2[5]
    assert abs(x - 1400) < 1e-6 and abs(y - 5100) < 1e-6, (x, y)

def test_too_few():
    try:
        G.fit([(0, 0), (1, 1)], [(0, 0), (1, 1)], "affine"); assert False
    except ValueError:
        pass

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
