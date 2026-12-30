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


# --------------------------------------------------------------------------
# Finding a main canal from the ground
# --------------------------------------------------------------------------
def border(mask):
    """Cells of mask beside its edge."""
    p = np.pad(mask, 1)
    return mask & ~(p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])


def low_line(z, mask, end=None, least=0.03):
    """The line that gathers the most ground on its way to `end`.

    end: (row, column); the lowest cell on the edge of mask if None. Goes up
    from there, always along the branch with the most ground behind it, until
    less than `least` of the mask is left behind it. Returns rows and columns
    from the end upwards. With -z it is the line along the highest ground.
    """
    from . import engine          # engine imports this file
    if end is None:
        end = np.unravel_index(
            np.argmin(np.where(border(mask), z, np.inf)), z.shape)
    out = np.zeros(z.shape, bool)
    out[end] = True
    _, parent, order, _ = engine.priority_flood(z, mask, out, 1.0)
    parent = parent.ravel()
    behind = np.ones(z.size)
    for i in order[::-1]:
        if parent[i] >= 0:
            behind[parent[i]] += behind[i]
    best = {}
    for i in order:
        q = parent[i]
        if q >= 0 and (q not in best or behind[i] > behind[best[q]]):
            best[q] = i
    path = [int(np.ravel_multi_index(end, z.shape))]
    while path[-1] in best and behind[best[path[-1]]] >= least * len(order):
        path.append(int(best[path[-1]]))
    return np.column_stack(np.unravel_index(path, z.shape))


def level_stretch(dist, step, window):
    """(first, last) of the part of a line that runs along the low line.

    dist: distance to the low line at points `step` apart. Both ends are cut
    back while the line runs almost straight towards or away from it.
    """
    k = max(1, int(round(window / step)))
    n = len(dist)
    i = np.arange(n)
    a, b = np.maximum(i - k, 0), np.minimum(i + k, n - 1)
    steep = np.abs(dist[b] - dist[a]) > 0.85 * step * (b - a)
    e = np.diff(np.r_[0, (~steep).astype(int), 0])
    runs = [[int(q), int(r) - 1] for q, r in zip(
        np.flatnonzero(e == 1), np.flatnonzero(e == -1))]
    # An end piece shorter than the steep piece next to it is only a corner.
    while len(runs) > 1:
        if runs[0][1] - runs[0][0] < runs[1][0] - runs[0][1]:
            runs.pop(0)
        elif runs[-1][1] - runs[-1][0] < runs[-1][0] - runs[-2][1]:
            runs.pop()
        else:
            break
    if not runs:
        return 0, n - 1
    a, b = runs[0][0], runs[-1][1]
    trim = k // 2 if b - a > 3 * k else 0        # the last bit of the corner
    return a + (trim if a else 0), b - (trim if b < n - 1 else 0)


def smooth_line(x, y, width):
    """Rounds off steps shorter than about `width`; both ends stay put."""
    d = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
    if d[-1] == 0:
        return x, y
    n = max(8, int(np.ceil(4 * d[-1] / width)))
    t = np.linspace(0, d[-1], n + 1)
    a = np.column_stack([np.interp(t, d, x), np.interp(t, d, y)])
    # mirrored through the end points, so that the ends do not move
    full = np.vstack([2 * a[0] - a[:0:-1], a, 2 * a[-1] - a[-2::-1]])
    w = np.exp(-0.5 * ((t[:, None] - np.r_[-t[:0:-1], t, 2 * d[-1] - t[-2::-1]])
                       / (0.5 * width)) ** 2)
    a = w @ full / w.sum(1, keepdims=True)
    return a[:, 0], a[:, 1]
