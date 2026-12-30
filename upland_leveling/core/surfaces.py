# -*- coding: utf-8 -*-
"""Survey points to a surface, by any of three methods. NumPy only.

mincurv_core.py and natneigh_core.py are unchanged copies from the Surface
Interpolation plugin 1.2.0 (github.com/Bhudus/QGIS_Tools).
"""
import math

import numpy as np

from . import engine, mincurv_core, natneigh_core

PLANE, NATURAL, CURVATURE = 0, 1, 2
NAMES = ["Local plane fit", "Natural neighbor", "Minimum curvature"]


def _quiet(*_):
    return None


def make(method, x, y, z, left, top, cell, nr, nc, inside, tension=0.0,
         triangulate=natneigh_core.triangulate_scipy, max_iter=1000,
         progress=None, log=None, cancelled=None):
    """Surface on a grid whose top-left corner is (left, top).

    inside: cells that are needed. Returns (grid, number of cells that natural
    neighbor could not reach and local plane fitting filled instead).
    """
    r, c = np.nonzero(inside)
    cx, cy = left + (c + 0.5) * cell, top - (r + 0.5) * cell
    out = np.full((nr, nc), np.nan)
    if method == PLANE:
        out[r, c] = engine.grid_points(x, y, z, cx, cy)
        return out, 0
    kw = dict(progress=progress, log=log or _quiet, cancelled=cancelled)
    if method == NATURAL:
        a, b, h = natneigh_core.dedupe_points(x, y, z)
        g = natneigh_core.natural_neighbor_grid(
            a, b, h, triangulate(a, b), left, top, cell, nr, nc, **kw)
        gap = ~np.isfinite(g[r, c])
        out[r, c] = g[r, c]
        if gap.any():
            out[r[gap], c[gap]] = engine.grid_points(
                x, y, z, cx[gap], cy[gap])
        return out, int(gap.sum())
    # Minimum curvature ignores points off its grid, so widen the grid to
    # take in the survey points just outside the boundary.
    near = 3.0 * math.sqrt(nr * nc / float(max(len(x), 1))) * cell
    use = ((x > left - near) & (x < left + nc * cell + near)
           & (y < top + near) & (y > top - nr * cell - near))
    if use.sum() < 6:
        raise ValueError("Too few survey points near the boundary.")

    def pad(d, small):
        return max(small, int(math.ceil(d / cell)) + 1)
    w = pad(left - x[use].min(), 2)
    e = pad(x[use].max() - left - nc * cell, 2)
    n = pad(y[use].max() - top, 2)
    s = pad(top - nr * cell - y[use].min(), 2)
    g = mincurv_core.minimum_curvature_grid(
        x[use], y[use], z[use], left - w * cell, top + n * cell, cell,
        nr + n + s, nc + w + e, tension=tension, max_iter=max_iter, **kw)
    out[r, c] = g[n:n + nr, w:w + nc][r, c]
    return out, 0


def odd_points(x, y, z, least=0.005):
    """Points that disagree sharply with their neighbors.

    A wrong point also spoils the check of the good points beside it. So each
    odd point is checked again against the points that are not odd, and is
    good after all if it agrees with them. No other point is ever removed:
    around a real low spot, each removal would make the next point look odd.

    Returns (difference from the neighbors, odd in the first check, wrong
    after the second check). Differences of wrong points are from the good
    points only. Differences up to least are never odd.
    """
    e = z - engine.grid_points(x, y, z, x, y, leave_one_out=True)
    limit = max(5 * 1.4826 * float(np.median(np.abs(e - np.median(e)))), least)
    odd = np.abs(e) > limit
    wrong = odd.copy()
    for _ in range(10):
        if not wrong.any() or (~wrong).sum() < 6:
            break
        k = ~wrong
        d = np.empty(len(z))
        d[wrong] = z[wrong] - engine.grid_points(
            x[k], y[k], z[k], x[wrong], y[wrong])
        d[k] = z[k] - engine.grid_points(
            x[k], y[k], z[k], x[k], y[k], leave_one_out=True)
        new = odd & (np.abs(d) > limit)     # only ever puts points back
        if (new == wrong).all():
            break
        wrong = new
    if wrong.any() and (~wrong).sum() >= 6:
        k = ~wrong
        e[wrong] = z[wrong] - engine.grid_points(
            x[k], y[k], z[k], x[wrong], y[wrong])
    return e, odd, wrong


def left_out_error(method, x, y, z, spacing, tension=0.0,
                   triangulate=natneigh_core.triangulate_scipy, folds=10,
                   progress=None, cancelled=None):
    """Errors at points left out of the fit, a tenth of them at a time.

    Points close together are left out together, so that a repeated shot
    does not make the surface look better than it is. Every method uses the
    same groups, so their figures can be compared.
    """
    key = np.column_stack([np.floor(x / (0.3 * spacing)),
                           np.floor(y / (0.3 * spacing))]).astype(np.int64)
    _, g = np.unique(key, axis=0, return_inverse=True)
    g = g.ravel()
    folds = min(folds, g.max() + 1)
    part = np.random.default_rng(1).permutation(g.max() + 1)[g] % folds
    err = np.full(len(z), np.nan)
    cell = spacing / 6.0
    left, top = x.min() - 2 * cell, y.max() + 2 * cell
    nc = max(8, int(math.ceil((x.max() - left) / cell)) + 2)
    nr = max(8, int(math.ceil((top - y.min()) / cell)) + 2)
    if method != PLANE and nr * nc > 400000:       # scattered points
        f = math.sqrt(nr * nc / 400000.0)
        cell, nc, nr = cell * f, int(nc / f) + 3, int(nr / f) + 3
    for k in range(folds):
        if cancelled and cancelled():
            return err
        t = part == k
        if method == PLANE:
            p = engine.grid_points(x[~t], y[~t], z[~t], x[t], y[t])
        else:
            fc, fr = (x[t] - left) / cell - 0.5, (top - y[t]) / cell - 0.5
            j = np.clip(fc.astype(int), 0, nc - 2)
            i = np.clip(fr.astype(int), 0, nr - 2)
            need = np.zeros((nr, nc), bool)
            for a in (0, 1):
                for b in (0, 1):
                    need[i + a, j + b] = True
            q, _ = make(method, x[~t], y[~t], z[~t], left, top, cell, nr, nc,
                        need, tension, triangulate, 500, cancelled=cancelled)
            u, v = fc - j, fr - i
            p = ((q[i, j] * (1 - u) + q[i, j + 1] * u) * (1 - v)
                 + (q[i + 1, j] * (1 - u) + q[i + 1, j + 1] * u) * v)
        err[t] = z[t] - p
        if progress:
            progress((k + 1.0) / folds)
    return err
