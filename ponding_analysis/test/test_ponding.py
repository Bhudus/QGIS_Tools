"""Checks of core/ponding.py (no QGIS needed).

    python3 ponding_analysis/test/test_ponding.py
"""
import heapq
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import ponding as P  # noqa: E402

CELL = 5.0
Y, X = np.mgrid[0:80, 0:100]


def bowl(x, y, r, low, top=10.0):
    return low + (top - low) * (np.hypot(X - x, Y - y) / r) ** 2


def terrain(z, thr=0.25, valid=None):
    return P.Terrain(z, np.ones(z.shape, bool) if valid is None else valid, CELL, thr)


def rough(seed, n=70):
    """A random surface with ponds inside ponds."""
    r = np.random.default_rng(seed)
    z = np.zeros((n, n))
    for w, a in ((12, 3.0), (6, 1.2), (3, 0.5), (1, 0.1)):
        k = np.exp(-0.5 * (np.arange(-3 * w, 3 * w + 1) / w) ** 2)
        k /= k.sum()
        g = r.normal(size=(n + 6 * w, n + 6 * w))
        g = np.apply_along_axis(np.convolve, 0, g, k, "valid")
        g = np.apply_along_axis(np.convolve, 1, g, k, "valid")
        z += a * g / g.std()
    return z


def priority_flood(z, valid):
    """Filled DEM by an independent method."""
    rim = P.rim_cells(valid)
    f = np.full(z.shape, np.inf)
    h = []
    for i, j in zip(*np.nonzero(rim)):
        f[i, j] = z[i, j]
        h.append((z[i, j], i, j))
    heapq.heapify(h)
    while h:
        e, i, j = heapq.heappop(h)
        for a, b in P._D8:
            a, b = a + i, b + j
            if 0 <= a < z.shape[0] and 0 <= b < z.shape[1] and valid[a, b] and np.isinf(f[a, b]):
                f[a, b] = max(e, z[a, b])
                heapq.heappush(h, (f[a, b], a, b))
    return f


def test_fill_matches_priority_flood():
    for seed in range(8):
        z = rough(seed)
        if seed % 2:
            z = np.round(z, 1)                           # flats and ties
        v = np.ones(z.shape, bool)
        if seed > 4:
            v[20:30, 40:50] = False                      # NoData inside
        for thr in (0.0, 0.3):
            t = terrain(z, thr, v)
            f = priority_flood(z, v)
            assert np.allclose(t.fill.reshape(z.shape)[v], f[v])
            assert math.isclose(sum(k.cap for k in t.tops), (f - z)[v].sum() * 25)


def test_storm_keeps_all_the_water():
    for seed in range(8):
        z = np.round(rough(seed), 2)
        for thr in (0.0, 0.3):
            t = terrain(z, thr)
            for ro in (0.01, 0.1, 0.5, 5.0, 500.0):
                res, gone = t.storm(ro)
                held = sum(v for r in res.values() for _, v in r["pools"])
                assert math.isclose(held + gone, z.size * 25 * ro, rel_tol=1e-9)
                quick = t.fill_depths(np.array([ro]))
                for k in t.tops:
                    r = res[id(k)]
                    assert math.isclose(r["inflow"], quick[id(k)][0], rel_tol=1e-9)
                    assert math.isclose(sum(v for _, v in r["pools"]),
                                        min(r["inflow"], k.cap), rel_tol=1e-9)
                    seen = np.concatenate([n.cells for n, _ in r["pools"]] or [np.zeros(0)])
                    assert len(np.unique(seen)) == len(seen)     # pools do not overlap
            assert all(math.isclose(r["inflow"] - r["overflow"], k.cap, rel_tol=1e-6)
                       for k in t.tops for r in [res[id(k)]])


def two_lobes():
    """A: deep, B: shallower, joined at 9.0 and spilling out at 10."""
    z = np.minimum(np.minimum(bowl(30, 40, 16, 7.0), bowl(60, 40, 16, 8.0)), 10.0)
    z[38:43, 40:52] = np.minimum(z[38:43, 40:52], 9.0)
    z[40, 75:] = 9.999                                   # the way out, on B's side
    z[1:-1, 1:-1] = np.where(z[1:-1, 1:-1] >= 10, 10 + 0.001 * np.abs(Y - 40)[1:-1, 1:-1],
                             z[1:-1, 1:-1])
    return z


def test_nested_pond():
    t = terrain(two_lobes())
    big = max(t.tops, key=lambda k: k.cap)
    assert len(big.kids) == 2 and all(abs(k.spill - 9.0) < 1e-9 for k in big.kids)
    A, B = sorted(big.kids, key=lambda k: k.low)
    assert (A.low, B.low) == (7.0, 8.0)
    # a storm that overfills B only: the rest goes to A
    ro = 1.2 * B.cap / (B.cells_in * 25)
    if A.cells_in * 25 * ro + 0.2 * B.cap < A.cap:
        pools = dict((id(n), v) for n, v in t.storm(ro)[0][id(big)]["pools"])
        assert math.isclose(pools[id(B)], B.cap)
        assert math.isclose(pools[id(A)], A.cells_in * 25 * ro + 0.2 * B.cap)
    assert [n for n, _ in t.names(big, "1")] == ["1", "1.1", "1.2"]
    assert not terrain(two_lobes(), thr=1.5).tops[-1].kids       # merged by the threshold


def test_level_and_curve():
    t = terrain(two_lobes())
    big = max(t.tops, key=lambda k: k.cap)
    for f in (0.01, 0.3, 0.77, 1.0):
        h = t.level_of(big, f * big.cap)
        assert math.isclose(np.clip(h - big.z, 0, None).sum() * 25, f * big.cap, rel_tol=1e-9)
    h, d, a, v = t.curve(big)
    assert v[0] == 0 and math.isclose(v[-1], big.cap) and (np.diff(v) >= 0).all()


def test_ponding_time_by_soil_alone():
    """At a uniform rate the water falls at that rate everywhere, passes or not."""
    t = terrain(two_lobes())
    big = max(t.tops, key=lambda k: k.cap)
    rate = np.full(t.z.size, 0.5 / 12 / 24)
    cells, hours = t.recede([(big, big.cap)], rate)
    assert len(np.unique(cells)) == len(cells) == big.z.size
    assert np.allclose(hours, (big.spill - t.z[cells]) / rate[0], rtol=1e-6)


def test_ponding_time_with_an_orifice():
    """Against stepping the water balance in time, with uneven soil."""
    z = np.where(np.hypot(X - 40, Y - 40) < 20, bowl(40, 40, 20, 8.0), 10 + 0.001 * X)
    t = terrain(z)
    k = max(t.tops, key=lambda q: q.cap)
    rate = (0.2 + 0.6 * (X.ravel() > 40)) / 12 / 24
    for cap in (None, 0.06 * 3600):
        q = {"cell": k.low_cell, "k": P.orifice_k(2.0), "cap": cap}
        cells, hours = t.recede([(k, k.cap)], rate, [q])
        h, time, dt = k.spill, 0.0, 0.002
        dry = {}
        while h > k.low + 1e-4:
            n = max(np.searchsorted(k.z, h, side="left"), 1)
            f = q["k"] * math.sqrt(h - k.low)
            loss = rate[k.cells[:n]].sum() * 25 + (min(f, cap) if cap else f)
            h -= loss * dt / (n * 25)
            time += dt
            dry[n] = time
        assert abs(hours.max() - time) < 0.01 * time, (hours.max(), time)


def test_blind_inlet_is_steady():
    z = np.where(np.hypot(X - 40, Y - 40) < 20, bowl(40, 40, 20, 8.0), 10 + 0.001 * X)
    t = terrain(z)
    k = max(t.tops, key=lambda q: q.cap)
    q = {"cell": k.low_cell, "k": None, "cap": k.cap / 48.0}
    _, hours = t.recede([(k, k.cap)], np.full(t.z.size, 1e-9), [q])
    assert abs(hours.max() - 48) < 0.3


def test_spill_order_and_rain_to_fill():
    # two ponds on a slope: the upper one spills into the lower
    base = 12 - 0.02 * X
    z = base.copy()
    for x in (30, 65):
        r = np.hypot(X - x, Y - 40)
        z = np.where(r < 10, np.minimum(z, 12 - 0.02 * x - 1.5 * (1 - (r / 10) ** 2)), z)
    # a swale carrying the upper pond's overflow to the lower one
    z[40, 40:56] -= 0.05
    t = terrain(z)
    big = sorted((k for k in t.tops if k.depth > 0.5), key=lambda k: -k.low)
    assert len(big) == 2
    path, to = t.spill_path(big[0], {id(k) for k in big})
    assert to is big[1] and path[0] == big[0].out_from
    path, to = t.spill_path(big[1], {id(k) for k in big})
    assert to is None and t.lab[path[-1]] == 0
    own = [P.cn_runoff(np.arange(0, 20, .001), 80).searchsorted(12 * k.cap / t.drain_area(k)) / 1e3
           for k in big]
    got = P.rain_to_fill(t, big, 80)
    assert abs(got[id(big[0])] - own[0]) < 0.02
    assert got[id(big[1])] < own[1] + 0.02               # the overflow helps to fill it
    assert t.is_open(big[0])                             # the slope goes on past the DEM


def test_curve_number():
    assert abs(float(P.cn_runoff(3.0, 78)) - (3 - .2 * 2.8205) ** 2 / (3 + .8 * 2.8205)) < 1e-3
    assert float(P.cn_runoff(0.3, 78)) == 0
    assert math.isclose(float(P.cn_runoff(2.0, 100)), 2.0)


if __name__ == "__main__":
    for name, f in sorted(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print("ok", name)
