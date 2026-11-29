"""Tests of the transformation core (no QGIS needed).

    python -m pytest local_to_world/test      or      python local_to_world/test/test_core.py
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core as C  # noqa: E402

US_FT = 1200.0 / 3937.0


def _truth():
    # local survey in US ft on an assumed 5000/5000 origin, north 12.5 deg off;
    # world: State Plane in US ft (unit factor 1), ground-to-grid 0.99996
    return C.from_reference(5000.0, 5000.0, 1_050_000.0, 1_250_000.0, 12.5, 1.0, 0.99996)


def test_reference_point_maps_exactly():
    T = _truth()
    x, y = T.apply(5000.0, 5000.0)
    assert abs(x - 1_050_000.0) < 1e-9 and abs(y - 1_250_000.0) < 1e-9


def test_rotation_convention_local_north_azimuth():
    # 100 ft due local north lands at azimuth 12.5 deg (clockwise from grid north)
    T = C.from_reference(0, 0, 0, 0, 12.5, 1.0)
    x, y = T.apply(0.0, 100.0)
    assert abs(math.degrees(math.atan2(x, y)) - 12.5) < 1e-9
    assert abs(math.hypot(x, y) - 100.0) < 1e-9
    # and local east lands at azimuth 102.5
    x, y = T.apply(100.0, 0.0)
    assert abs(math.degrees(math.atan2(x, y)) - 102.5) < 1e-9


def test_inverse_round_trip():
    T = _truth()
    e = np.array([4800.0, 5123.4, 6000.0])
    n = np.array([5200.0, 4987.6, 4500.0])
    x, y = T.apply(e, n)
    e2, n2 = T.inverse(x, y)
    assert np.allclose(e, e2) and np.allclose(n, n2)


def test_qtransform_args_match_apply():
    T = _truth()
    m11, m12, m21, m22, dx, dy = T.qtransform_args()
    e, n = 5432.1, 4876.5
    x, y = T.apply(e, n)
    assert abs(m11 * e + m21 * n + dx - x) < 1e-6
    assert abs(m12 * e + m22 * n + dy - y) < 1e-6


def test_fit_recovers_transformation_exactly():
    T = _truth()
    loc = [(5000, 5000), (5600, 5100), (5300, 5900), (4700, 5600)]
    wor = [tuple(map(float, T.apply(e, n))) for e, n in loc]
    F, info = C.fit_control(loc, wor, 1.0)
    assert abs(F.rotation - 12.5) < 1e-9
    assert abs(info["scale_factor"] - 0.99996) < 1e-12
    assert info["rms"] < 1e-6 and info["dof"] == 4


def test_fit_with_metric_crs_and_us_feet():
    # local US ft, world metres: unit factor applied before fitting, scale ~1
    T = C.from_reference(1000, 1000, 400_000.0, 4_480_000.0, -3.0, US_FT)
    loc = [(1000, 1000), (1800, 1100), (1300, 2000)]
    wor = [tuple(map(float, T.apply(e, n))) for e, n in loc]
    F, info = C.fit_control(loc, wor, US_FT)
    assert abs(info["scale_factor"] - 1.0) < 1e-9
    assert abs(((F.rotation + 180) % 360 - 180) - (-3.0)) < 1e-8
    assert C.scale_warning(info["scale_factor"]) is None


def test_fixed_scale_fit_and_residuals():
    T = _truth()
    rng = np.random.default_rng(1)
    loc = [(5000, 5000), (5600, 5100), (5300, 5900), (4700, 5600), (5100, 5400)]
    wor = [tuple(np.array(T.apply(e, n), dtype=float) + rng.normal(0, 0.03, 2))
           for e, n in loc]
    F, info = C.fit_control(loc, wor, 1.0, fixed_scale=0.99996)
    assert abs(F.scale - 0.99996) < 1e-12
    assert abs(F.rotation - 12.5) < 0.01
    assert 0.0 < info["rms"] < 0.1 and info["dof"] == 7


def test_bad_control_point_is_flagged():
    T = _truth()
    loc = [(5000, 5000), (5600, 5100), (5300, 5900), (4700, 5600), (5100, 5400), (5500, 5600)]
    wor = [list(map(float, T.apply(e, n))) for e, n in loc]
    rng = np.random.default_rng(2)
    for w in wor:
        w[0] += rng.normal(0, 0.02)
        w[1] += rng.normal(0, 0.02)
    wor[3][0] += 5.0                               # one point 5 ft off
    chk = C.check_control(loc, wor, 1.0)
    assert chk[3][1] and not any(chk[i][1] for i in (0, 1, 2, 4, 5)), chk
    assert 4.5 < chk[3][0] < 5.5
    chk = C.check_control(loc, wor, 1.0, tolerance=1.0)
    assert chk[3][1].startswith("over tolerance")
    # two points: nothing to check against
    assert C.check_control(loc[:2], wor[:2], 1.0)[0] == (None, "")


def test_two_points_and_errors():
    F, info = C.fit_control([(0, 0), (100, 0)], [(10, 10), (10, 110)], 1.0)
    assert abs(F.rotation - 270.0) < 1e-9          # local east points grid north
    for bad in ([(0, 0)], [(5, 5), (5, 5)]):
        try:
            C.fit_control(bad, [(0, 0)] * len(bad), 1.0)
        except C.LocalToWorldError:
            pass
        else:
            raise AssertionError("expected an error")


def test_scale_warning_units():
    assert "metres" in C.scale_warning(0.3048)
    assert "feet, not metres" in C.scale_warning(3.28084)
    assert "ppm" in C.scale_warning(1.01)
    assert C.scale_warning(0.99996) is None


def test_parse_pnezd_comma_with_header():
    text = "Point,Northing,Easting,Elevation,Description\n" \
           "1,5000.000,5000.000,100.000,CP1\n" \
           "2,5123.456,4987.654,98.765,TILE OUTLET, 6 IN\n" \
           "3,5200,5100\n"
    pts, skipped = C.parse_points(text, "PNEZD")
    assert skipped == [1] and len(pts) == 3
    assert pts[1]["id"] == "2" and pts[1]["n"] == 5123.456 and pts[1]["e"] == 4987.654
    assert pts[1]["desc"] == "TILE OUTLET, 6 IN"
    assert pts[2]["z"] is None and pts[2]["desc"] == ""


def test_parse_whitespace_and_orders():
    text = "101  4987.6  5123.4  99.10  EDGE OF ROAD\n102\t4990\t5130\t99.2\tFENCE\n"
    pts, _ = C.parse_points(text, "PENZD")
    assert pts[0]["e"] == 4987.6 and pts[0]["n"] == 5123.4
    assert pts[0]["desc"] == "EDGE OF ROAD"
    pts, _ = C.parse_points("5000 5000 100\n5010 5005 101\n", "NEZD")
    assert pts[1]["id"] == "2" and pts[1]["z"] == 101.0
    pts, _ = C.parse_points("7,5000,5000,GPS 1\n", "PNED")
    assert pts[0]["z"] is None and pts[0]["desc"] == "GPS 1"


def test_format_round_trip():
    pts, _ = C.parse_points("1,5000,5000,100,CP1\n2,5010.5,4990.25,,X\n", "PNEZD")
    out = C.format_points(pts, "PNEZD", 3)
    assert out.splitlines()[1] == "2,5010.500,4990.250,,X"
    again, _ = C.parse_points(out, "PNEZD")
    assert [p["n"] for p in again] == [p["n"] for p in pts]


def test_angles_and_shift():
    assert C.parse_angle("12 30 00") == 12.5
    assert abs(C.parse_angle("12°30'36\"") - 12.51) < 1e-9
    assert C.parse_angle("-1-30-0") == -1.5
    assert C.parse_angle("") == 0.0
    assert C.dms(12.51) == "12°30'36.0\""
    med, mad, n = C.robust_shift([1.0, 1.1, 0.9, 50.0, None])
    assert abs(med - 1.05) < 1e-9 and n == 4
    assert abs(C.elevation_factor(250.0) - 0.99996076) < 1e-7


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
