# -*- coding: utf-8 -*-
"""Known-answer tests. Run from the plugin folder: python tests/test_engine.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from core import engine as e
from core import canals as cn
from core import surfaces as sf


def field(nr=80, nc=100, sx=0.0, sy=0.002, noise=0.0, seed=1):
    r, c = np.indices((nr, nc)).astype(float)
    z = 10 - sy * r - sx * c
    if noise:
        g = np.random.default_rng(seed).normal(0, 1, (nr, nc))
        z += noise * e.smooth(g, np.ones_like(g, bool), 1, 12) * 5
    return z, np.ones((nr, nc), bool)


def bottom(mask):
    o = np.zeros_like(mask); o[-1] = True
    return o


def test_ponding_volume_of_a_known_pit():
    z, m = field(sy=0.0)
    z[20:30, 40:60] -= 0.15
    s = e.drainage_check(z, m, e.edge_cells(m), 2.0, 0.001, 0.01)
    assert s["n_ponds"] == 1
    assert abs(s["pond_area"] - 10 * 20 * 4) < 1e-6
    assert abs(s["pond_volume"] - 10 * 20 * 4 * 0.15) < 1e-6


def test_plane_fit_recovers_plane():
    z, m = field(sx=0.001, sy=0.002)
    p, s, az = e.fit_plane(z, m, 1.0)
    assert np.allclose(p, z, atol=1e-9)
    assert abs(s - np.hypot(0.001, 0.002)) < 1e-9
    assert abs(az - np.degrees(np.arctan2(0.001, -0.002)) % 360) < 1e-6


def test_smoothing_leaves_a_plane_alone():
    z, m = field(sx=0.003, sy=0.002)
    m[:30, :20] = False
    s = e.smooth(z, m, 1.0, 20)
    assert np.nanmax(abs(s - z)[m]) < 1e-4


def test_paddy_worked_example():
    # JICA Sierra Leone rice package: 100 x 100 m plot, 0.2 m fall: 250 m3
    r = (np.arange(200) + 0.5) / 200
    z = np.repeat((0.2 * r)[:, None], 200, 1)
    d, p = e.level_plots(z, np.ones((200, 200), int), 0.5, 1.0, 0, False)
    assert abs(p[0]["cut"] - 250) < 0.1 and abs(p[0]["fill"] - 250) < 0.1


def test_balance_ratio_and_extra_fill():
    z, m = field(noise=0.05)
    p, _, _ = e.fit_plane(z, m, 1.0)
    h = e.balance_offset(z, p, m, 1.0, 1.3, 20.0)
    cut, fill = e.cut_fill(z, p + h, m, 1.0)
    assert abs(cut / (fill + 20) - 1.3) < 1e-3


def test_min_earthwork_drains_and_is_optimal():
    z, m = field(noise=0.08, sy=0.0005)
    o = bottom(m)
    _, par, order, dist = e.priority_flood(z, m, o, 1.0)
    d = e.min_earthwork_surface(z, m, par, order, dist, 0.001)
    assert abs(np.nanmean(d) - z.mean()) < 1e-9          # cut = fill
    c = e.drainage_check(d, m, o, 1.0, 0.001, 1e-6)
    assert c["pond_max"] < 1e-9 and c["slow_pct"] == 0
    fp, x = par.ravel(), d.ravel()
    i = np.flatnonzero(fp >= 0)
    assert ((x[i] - x[fp[i]]) - 0.001 * (dist.ravel()[i] - dist.ravel()[fp[i]])).min() > -1e-9
    # Compare with a general-purpose solver on a small case
    try:
        from scipy.optimize import lsq_linear
    except ImportError:
        return
    z, m = z[:9, :9], m[:9, :9]
    o = bottom(m)
    _, par, order, dist = e.priority_flood(z, m, o, 1.0)
    d = e.min_earthwork_surface(z, m, par, order, dist, 0.001)
    n = z.size; A = np.zeros((n, n)); f, D = par.ravel(), dist.ravel()
    # x = sum of increments down the path; increments >= slope * step
    for k in range(n):
        j = k
        while j >= 0:
            A[k, j] = 1; j = f[j]
    lb = np.where(f >= 0, 0.001 * (D - D[np.maximum(f, 0)]), -np.inf)
    s = lsq_linear(A, z.ravel(), (lb, np.full(n, np.inf)), tol=1e-14)
    assert abs(((d.ravel() - z.ravel()) ** 2).sum() - 2 * s.cost) < 1e-6


def test_floors_hold():
    z, m = field(noise=0.08, sy=0.0005)
    o = bottom(m); fl = np.where(o, z + 0.05, np.nan)
    d, info = e.smoothing_design(z, m, o, fl, 1.0, 0.001, 15, 1.2)
    assert (d[o] - fl[o]).min() > -1e-6
    assert e.drainage_check(d, m, o, 1.0, 0.001, 1e-4)["pond_max"] < 1e-9


def test_smoothing_ratio():
    z, m = field(noise=0.05, sy=0.002)
    d, info = e.smoothing_design(z, m, bottom(m), None, 1.0, 0.001, 15, 1.3)
    assert info["ratio_met"]
    assert abs(info["cut"] / info["fill"] - 1.3) < 0.05


def test_swales_are_broad():
    z, m = field(sy=0.0015)
    r, c = np.indices(z.shape)
    z = z - 0.3 * np.exp(-((r - 40) ** 2 + (c - 50) ** 2) / 72.0)
    o = bottom(m)
    n, _ = e.smoothing_design(z, m, o, None, 1.0, 0.001, 0, 1.0)
    w, i = e.smoothing_design(z, m, o, None, 1.0, 0.001, 0, 1.0, swale=20)
    assert i["groove"] < 0.01
    # Side slopes across the swale, 20 cells downstream of the pit
    side = lambda d: np.abs(np.diff(d[58])).max()
    assert side(w) < 0.25 * side(n)
    s = e.drainage_check(w, m, o, 1.0, 0.001, 1e-4)
    assert s["pond_max"] < 1e-9 and s["slow_pct"] == 0


def test_open_edges():
    z, _ = field(sy=0.002)
    m = np.zeros_like(z, bool); m[10:-10, 10:-10] = True
    o, fl, known = e.open_edges(z, m)
    assert known and o[-11, 50] and not o[10, 50]


def test_point_gridding():
    g = np.random.default_rng(0)
    x, y = g.uniform(0, 100, (2, 300)); z = 5 + 0.01 * x - 0.02 * y
    q = e.grid_points(x, y, z, np.array([50., 5.]), np.array([50., 95.]))
    assert np.allclose(q, [4.5, 3.15], atol=1e-3)
    l = e.grid_points(x, y, z, x, y, leave_one_out=True)
    assert np.sqrt(np.mean((l - z) ** 2)) < 2e-3


def test_height_jump():
    g = np.random.default_rng(3)
    x, y = g.uniform(0, 1000, (2, 400))
    z = 55 - 0.003 * y + g.normal(0, 0.05, 400)
    assert e.find_height_jump(x, y, z) is None
    s = (x < 400) & (g.random(400) < 0.6)
    n, top, off, sd = e.find_height_jump(x, y, z - 15.8 * s)
    assert n == s.sum() and abs(off - 15.8) < 0.05
    # A real 5 m bank between two flat terraces is not a datum error
    t = 50 + 5 * np.clip((x - 450) / 100, 0, 1) + g.normal(0, 0.05, 400)
    assert e.find_height_jump(x, y, t) is None


def test_plot_layout_and_drain_order():
    r, c = np.indices((100, 160)).astype(float)
    z = 20 + 0.01 * r + 0.0005 * c
    m = np.ones(z.shape, bool)
    lab = e.plot_layout(z, m, 1.0, 0.2, 1000, 100)
    n = np.bincount(lab.ravel())[1:]
    assert (lab > 0).all() and n.min() >= 100 and n.max() < 1400
    drain = np.zeros_like(m); drain[0] = True
    d, p = e.level_plots(z, lab, 1.0, 1.1, 0.1, True, drain)
    assert all(q["drains_to"] is not None for q in p)
    assert max(q["range_before"] for q in p) < 0.45
    for q in p:
        assert abs(q["cut"] - 1.1 * (q["fill"] + q["bund_vol"])) < 0.05


def test_canal_levels():
    s = np.linspace(0, 100, 101)
    g = 20 - 0.002 * s
    g[40:50] -= 0.10                               # a dip on the way
    b = cn.run_down(g - 0.5, s, 0.001)
    assert (np.diff(b) <= -0.001 + 1e-12).all() and (g - b).min() > 0.5 - 1e-9
    assert abs((g - b)[0] - 0.5) < 1e-9 and (g - b)[60] > 0.5
    # 100 m of 0.5 m deep canal, 0.3 m bottom, 1:1 sides: 0.4 m2 x 100 m
    assert abs(cn.trapezoid_volume(np.full(101, .5), s, .3, 1) - 40) < 1e-9


def test_main_canal_line():
    r, c = np.indices((60, 120)).astype(float)
    z = 50 - 0.004 * c + 0.01 * np.abs(r - 30 - 10 * np.sin(c / 25))
    m = np.ones(z.shape, bool); m[:4] = m[-4:] = False
    p = cn.low_line(z, m)
    assert p[0, 1] == 119 and p[-1, 1] < 25                # outlet to the head
    assert np.abs(p[:, 0] - 30 - 10 * np.sin(p[:, 1] / 25)).max() <= 1.5
    assert tuple(cn.low_line(z, m, (30, 0))[0]) == (30, 0)  # outlet given
    # Up one side, along, and down the other: only the middle runs along
    d = np.r_[np.arange(0, 50), np.full(100, 50), np.arange(50, 0, -1)] * 1.0
    a, b = cn.level_stretch(d, 1.0, 5)
    assert 45 <= a <= 55 and 145 <= b <= 155
    assert cn.level_stretch(np.full(40, 9.0), 1.0, 5) == (0, 39)
    x, y = cn.smooth_line(np.arange(0, 100.0), np.arange(100) % 2 * 1.0, 20)
    assert np.allclose((x[0], y[0], x[-1], y[-1]), (0, 0, 99, 1))
    n = len(x) // 4; assert np.ptp(y[n:-n]) < .35


def test_irrigation_and_barrier():
    lab = np.zeros((20, 41), int)
    lab[:, :10], lab[:, 10:20], lab[:, 21:31], lab[:, 31:] = 1, 2, 3, 4
    z = np.choose(lab, [0, 9.9, 10.0, 9.8, 9.6]).astype(float)
    canal = np.zeros(lab.shape, bool); canal[:, 20] = True
    w = np.full(lab.shape, np.nan); w[:, 20] = 10.05
    drain = np.zeros(lab.shape, bool); drain[:, 40] = True
    bed = np.where(drain, 9.2, np.nan)
    _, p = e.level_plots(z, lab, 1.0, 1.0, 0, False, drain, 0.02, 2,
                         canal, bed, w, 0.1)
    # Water 10.05 covers plot 3 (9.8) but not plot 2 (10.0) by 10 cm
    assert [q["water_from"] for q in p] == [None, None, 0, 3]
    # The canal separates plots 2 and 3, so 1 and 2 cannot drain across it
    assert [q["drains_to"] for q in p] == [None, None, 4, 0]
    bed[drain] = 9.55                              # drain too shallow
    _, p = e.level_plots(z, lab, 1.0, 1.0, 0, False, drain, 0.02, 2,
                         canal, bed, w, 0.1)
    assert p[3]["drains_to"] is None


def test_odd_points():
    g = np.random.default_rng(4)
    x, y = g.uniform(0, 100, 500), g.uniform(0, 100, 500)
    z = 50 + 0.01 * x - 0.006 * y + 0.2 * np.sin(x / 25) + g.normal(0, .01, 500)
    _, odd, wrong = sf.odd_points(x, y, z)
    assert wrong.sum() <= 3                          # a clean survey
    k = g.choice(500, 12, False)
    add = g.choice([-1, 1], 12) * g.uniform(.4, 1.2, 12)
    zz = z.copy(); zz[k] += add
    e1, odd, wrong = sf.odd_points(x, y, zz)
    assert wrong[k].all() and wrong.sum() <= 15 and odd.sum() > 1.5 * wrong.sum()
    assert np.abs(e1[k] - add).max() < 0.08          # the size of each mistake
    # Without them the surface is as good as if they had never been made
    m = np.ones((50, 50), bool)
    r, c = np.indices(m.shape)
    a, b = (c + .5) * 2, 100 - (r + .5) * 2
    want = 50 + 0.01 * a - 0.006 * b + 0.2 * np.sin(a / 25)
    for q in range(3):
        rms = [np.sqrt(((sf.make(q, x[i], y[i], h[i], 0, 100, 2.0, 50, 50, m)[0]
                         - want) ** 2).mean())
               for h, i in ((z, z > 0), (zz, z > 0), (zz, ~wrong))]
        assert rms[2] < 1.2 * rms[0] and rms[1] > 3 * rms[2], (sf.NAMES[q], rms)
    # Two mistakes side by side, and a survey with no error at all
    zz = z.copy(); i = np.argmin(np.hypot(x - 50, y - 50))
    j = np.argsort(np.hypot(x - x[i], y - y[i]))[:2]; zz[j] += .8
    assert sf.odd_points(x, y, zz)[2][j].all()
    assert not sf.odd_points(x, y, 50 + 0.01 * x)[2].any()
    # Around a real hollow, only points odd at first may go
    h = z - .4 * np.exp(-((x - 30) ** 2 + (y - 60) ** 2) / 20)
    _, odd, wrong = sf.odd_points(x, y, h)
    assert odd.any() and not (wrong & ~odd).any()


def test_three_surface_methods():
    g = np.random.default_rng(0)
    x, y = g.uniform(-10, 110, 400), g.uniform(-110, 10, 400)
    f = lambda a, b: 50 + 0.01 * a - 0.006 * b
    m = np.ones((50, 50), bool)
    r, c = np.indices(m.shape)
    want = f((c + .5) * 2, -(r + .5) * 2)
    bump = lambda a, b: 0.3 * np.sin(a / 25) * np.cos(b / 25)
    truth = want + bump((c + .5) * 2, -(r + .5) * 2)
    for k in range(3):
        q, n = sf.make(k, x, y, f(x, y), 0, 0, 2.0, 50, 50, m)
        assert np.abs(q - want).max() < 1e-3, sf.NAMES[k]       # a slope
        q, n = sf.make(k, x, y, f(x, y) + bump(x, y), 0, 0, 2.0, 50, 50, m)
        assert np.sqrt(((q - truth) ** 2).mean()) < 0.01, sf.NAMES[k]
        e1 = sf.left_out_error(k, x, y, f(x, y) + bump(x, y), 6.0)
        assert np.isfinite(e1).all() and np.sqrt((e1 ** 2).mean()) < 0.03
    # Natural neighbor stops at the outermost points; the rest is filled
    i = (x > 30) & (x < 70)
    q, n = sf.make(1, x[i], y[i], f(x, y)[i], 0, 0, 2.0, 50, 50, m)
    assert n > 500 and np.isfinite(q).all()


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            t = time.time(); f(); print("ok  %-48s %.2fs" % (k, time.time() - t))
