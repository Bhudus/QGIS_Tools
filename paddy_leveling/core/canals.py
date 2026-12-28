# -*- coding: utf-8 -*-
"""Canal bed and water levels. NumPy only; metres throughout."""
import numpy as np


def run_down(cap, s, grade):
    """Highest profile that never exceeds `cap` and falls at least `grade`.

    cap and s (distance) are listed from the upstream end. For a drain, cap is
    the ground minus the least depth, giving the shallowest bed that works.
    For an irrigation canal, cap is the highest water level the banks hold.
    """
    return np.minimum.accumulate(cap + grade * s) - grade * s


def trapezoid_volume(depth, s, bottom, side):
    """Soil dug for a canal of varying depth (negative depth = no digging)."""
    d = np.maximum(depth, 0)
    a = d * (bottom + side * d)
    return float((0.5 * (a[1:] + a[:-1]) * np.diff(s)).sum())


def fill_gaps(v):
    """Replace missing ground values along a line by interpolation."""
    ok = np.isfinite(v)
    if not ok.any():
        return None
    i = np.arange(len(v))
    return np.interp(i, i[ok], v[ok])


def spread(v, steps, fn):
    """Carry canal levels `steps` cells outward; fn is np.fmin or np.fmax."""
    for _ in range(steps):
        p = np.pad(v, 1, constant_values=np.nan)
        for q in (p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]):
            v = fn(v, q)
    return v
