"""Checks of core/lateral.py: the NEH 650-19 worked example and soil property helpers.

Run: python test/test_lateral.py (no QGIS needed).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import lateral as L  # noqa: E402


def close(a, b, tol):
    assert abs(a - b) <= tol, (a, b)


def test_handbook_example():
    # NEH 650-19 (2015) example: Glencoe, 5-in tile at 4 ft, impermeable layer at 10 ft,
    # Ksat 0.153 in/h, f 0.011, surface storage 0.1 in, re 0.034 ft, 14 days, 12 in.
    k = 0.153 * 24 / 12                       # in/h -> ft/day
    r = L.lateral_effect(k, 14, 4.0, 10.0, 0.011, 1.0, 0.1, 0.034)
    close(r["f_adj"], 0.0193, 0.0001)
    close(r["s_est"], 231, 1.0)               # handbook: S' = 231 ft
    close(r["de"], 4.78, 0.03)                # handbook: de = 4.78 ft
    close(r["s"], 212, 1.0)                   # handbook: S = 212 ft
    close(r["le"], 106, 0.5)                  # handbook: Le = 106 ft (105 rounded)


def test_moody_branches():
    close(L.moody_de(6.0, 231.0, 0.034), 4.80, 0.02)
    # a/S > 0.3 branch: de = pi S / (8 (ln(S/re) - 1.15))
    import math
    close(L.moody_de(20.0, 40.0, 0.017), math.pi * 40 / (8 * (math.log(40 / 0.017) - 1.15)), 1e-9)


def test_no_solution_cases():
    assert L.lateral_effect(1.0, 14, 4.0, 3.0, 0.03)["le"] is None      # barrier above drain
    assert L.lateral_effect(1.0, 14, 0.8, 10.0, 0.03)["le"] is None     # drawdown reaches drain
    assert L.lateral_effect(None, 14, 4.0, 10.0, 0.03)["le"] is None


def test_drainable_porosity_uniform():
    # uniform soil: summed f lies between theta_s - theta(h = 30 cm) and theta_s - theta(0)
    p = (0.08, 0.45, 0.004, 1.43)
    f = L.drainable_porosity([(0, 200, p)], 30.48)
    hi = p[1] - L.vg_theta(30.48, *p)
    assert 0 < f < hi, (f, hi)
    # midpoint estimate (handbook text) is close to the 1 cm summation
    mid = p[1] - L.vg_theta(15.24, *p)
    close(f, mid, 0.25 * mid)


def test_weighted_ksat():
    hz = [(0, 30, 10.0), (30, 100, 2.0), (100, 150, None), (150, 200, 1.0)]
    # 0-30: 10, 30-100: 2, 150-200 continues to 300: (10*30 + 2*70 + 1*150)/250
    close(L.weighted_ksat(hz, 300), (300 + 140 + 150) / 250 * L.UMS_TO_FT_DAY, 1e-9)
    close(L.weighted_ksat(hz, 50), (300 + 2 * 20) / 50 * L.UMS_TO_FT_DAY, 1e-9)


def test_head_porosity():
    p = (0.08, 0.45, 0.004, 1.43)
    f = L.drainable_porosity_head([(0, 200, p)], 30.48)
    close(f, p[1] - L.vg_theta(30.48, *p), 1e-12)
    # two layers in the top 30.48 cm: thickness-weighted
    q = (0.05, 0.40, 0.02, 1.6)
    f2 = L.drainable_porosity_head([(0, 10, p), (10, 100, q)], 30.48)
    exp = ((p[1] - L.vg_theta(30.48, *p)) * 10 + (q[1] - L.vg_theta(30.48, *q)) * 20.48) / 30.48
    close(f2, exp, 1e-12)


def test_mapunit_max_and_cap():
    opts = dict(drain_ft=4.0, t_days=14, drawdown_ft=1.0, surface_in=0.0, re_ft=0.017,
                barrier_ft=10.0, max_le_ft=500.0)
    hz = [(0, 30), (30, 200)]
    tight = [((0.09, 0.48, 0.0075, 1.54), 16.6), ((0.09, 0.48, 0.0075, 1.54), 16.6)]
    a = L.soil_lateral_effect({"compname": "A"}, hz, None, tight, opts)
    assert a["le_ft"] is not None and a["le_ft"] < 500
    # an organic minor component above 10% governs; one under 10% is left out
    o = L.soil_lateral_effect({"compname": "Muck", "taxsuborder": "Hemists"}, hz, None, tight, opts)
    assert o["le_ft"] == 250.0
    assert L.mapunit_lateral_effect([(85, a, "A"), (15, o, "Muck")]) == (250.0, "Muck")
    assert L.mapunit_lateral_effect([(92, a, "A"), (8, o, "Muck")]) == (a["le_ft"], "A")
    # cap
    big = [((0.05, 0.40, 0.02, 1.6), 5000.0)] * 2
    c = L.soil_lateral_effect({"compname": "B"}, hz, None, big, opts)
    assert c["le_ft"] == 500.0 and "capped" in c["note"]
    # restrictive layer above the default barrier is used
    r = L.soil_lateral_effect({"compname": "A"}, hz, 6 * 30.48, tight, opts)
    close(r["barrier_ft"], 6.0, 1e-9)


def test_organic_table():
    assert L.organic_setback("Saprists", 4.0)[0] == 70
    close(L.organic_setback("Saprists", 3.5)[0], 65, 1e-9)
    assert L.organic_setback("Hemists", 4.0)[0] == 250.0
    assert L.organic_setback("Aquolls", 4.0)[0] is None


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    r = L.lateral_effect(0.153 * 24 / 12, 14, 4.0, 10.0, 0.011, 1.0, 0.1, 0.034)
    print("handbook example: S' {:.1f}  de {:.2f}  S {:.1f}  Le {:.1f} ft".format(
        r["s_est"], r["de"], r["s"], r["le"]))
